//! In-memory BDP scope — the **EPHEMERAL** substrate (volatile, local, never durable).
//!
//! The fifth backend. It mirrors postgres's event-sourced SEMANTICS entirely in RAM: an
//! append-only revision `log` is the source of truth, `by_id` indexes the head/revisions per
//! resource, a transaction (`apply`) is an atomic log-append, and the changefeed IS the log tailed
//! by a cursor. The win: no docker/external deps — tests are instant.
//!
//! **Storage class = EPHEMERAL.** The cleanroom's trait models only Durable; this backend is the
//! first Ephemeral one. v1 ships as a fully *versioned* scope (full history kept in RAM, so
//! pinned-rev `get`, a revision-bearing changefeed and history export mirror pg) — ephemerality is
//! a non-surfaced *instance* property (a restart loses everything). Whether a scope should DECLARE
//! its storage class through the trait is an open question routed to Lydia (see inmem-DESIGN-NOTE).
//!
//! **Concurrency.** `BdpScope` methods take `&self`, so state lives behind a `RwLock<Store>`. There
//! are no real async await points (pure RAM): every method does its work inside a synchronous lock
//! scope and drops the guard before returning (never held across an `.await` — there are none), so
//! the futures stay `Send`. Reads take a read guard; `create`/`put`/`patch`/`delete`/`apply` take
//! ONE write guard for the whole write-set. `apply` is atomic: it records the log length and each
//! touched resource's prior index entry, mutates real state incrementally (so later writes in the
//! set see earlier ones — pg's in-transaction visibility), and on any error truncates the log and
//! restores the touched entries → all-or-nothing, O(touched) rollback.
//!
//! **Wired (non-ref core):** get/resolve, create/put/patch/delete/apply, list/changes,
//! export/import. **Deferred until Donna pins the ref encoding:** edge derivation, acyclicity on
//! write, walk (the ref-dependent graph bit). Until then `Apply{acyclicity:false}` is advertised
//! and `walk` is not exposed. Ref detection, when it lands, is isolated in one function.

use std::collections::HashMap;
use std::sync::RwLock;

use bdp_primitives::*;
use bytes::Bytes;
use uuid::Uuid;

/// One revision in the append-only log — the runtime form of a `resources` row. `op == "delete"`
/// is a tombstone (no properties/metadata/type). `created_at` is the resource's first-seen
/// creation instant, carried across updates; `committed_at` is this revision's commit instant.
#[derive(Clone, Debug)]
struct Row {
    ordinal: u64,
    scope: String,
    id: String,
    rev: String,
    kind: String,
    type_scope: Option<String>,
    type_id: Option<String>,
    // The optional package authority (core.lumen#WriteBody), stored like `type` as scope+id.
    // `authority_id` None = the writer named no authority; Some = present (id required in a ref).
    authority_scope: Option<String>,
    authority_id: Option<String>,
    properties: Option<String>,
    metadata: Option<String>,
    op: String,
    prev_rev: Option<String>,
    transaction: String,
    created_at: String,
    committed_at: String,
}

/// The in-RAM store. `log` is the global append-only revision log (ordinal = index + 1) and is the
/// changefeed; `by_id` maps (scope, id) to that resource's revision positions in `log`, ascending
/// (so the head is the last one, and a pinned-rev read scans the id's few revisions).
#[derive(Clone, Default)]
struct Store {
    log: Vec<Row>,
    by_id: HashMap<(String, String), Vec<usize>>,
    /// Per-channel event streams, keyed `(scope, channel id)`.
    ///
    /// A SEPARATE LOG FROM `log`, and core.lumen says why in as many words: "A Channel bead's
    /// revision does NOT change when events arrive — the bead is not the stream. Appended events
    /// ride the channel's own stream, never the changefeed." Putting events in `log` would mint a
    /// revision per event on the channel resource and leak them into `/sys/changes`, which is the
    /// one thing that sentence forbids.
    channels: HashMap<(String, String), ChannelLog>,
}

/// A channel's declared facts, read from its bead.
struct ChannelDescriptor {
    direction: String,
    /// The lowest ordinal still resumable; a cursor below it faults `cursor-expired`.
    floor: u64,
    /// Terminal (closed/failed).
    closed: bool,
}

/// One channel's stream: its events by ordinal.
#[derive(Clone, Default)]
struct ChannelLog {
    /// `(ordinal, body)`, append-only and ordinal-ascending.
    ///
    /// EVENTS ARE NOT DROPPED when the retention floor rises. Retention governs what a READER may
    /// resume from, and discarding the events behind it would make the floor unobservable: a case
    /// could not then tell "expired cursor" from "nothing was ever there".
    events: Vec<(u64, String)>,
}

impl Store {
    /// The head (latest) row for (scope, id), if any.
    fn head(&self, scope: &str, id: &str) -> Option<&Row> {
        self.by_id
            .get(&(scope.to_string(), id.to_string()))
            .and_then(|v| v.last())
            .map(|&pos| &self.log[pos])
    }

    /// The row for a specific pinned rev of (scope, id), if any.
    fn at_rev(&self, scope: &str, id: &str, rev: &str) -> Option<&Row> {
        self.by_id
            .get(&(scope.to_string(), id.to_string()))
            .and_then(|v| v.iter().rev().map(|&pos| &self.log[pos]).find(|r| r.rev == rev))
    }

    /// Append one revision row, updating the `by_id` index.
    fn append(&mut self, row: Row) {
        let key = (row.scope.clone(), row.id.clone());
        let pos = self.log.len();
        self.log.push(row);
        self.by_id.entry(key).or_default().push(pos);
    }
}

/// The bead `kind` a minted `AsyncResult` carries. `cancel`'s parameter is a TYPED ref
/// (`unpinned<AsyncResult>`), so a target of any other kind does not resolve as a handle — which
/// is what makes a note's id a 404 here rather than a 409.
const ASYNC_RESULT_KIND: &str = "asyncResult";

/// The intrinsic stdlib `reflect` callable's operation id — its PATH-FROM-ROOT, which is its call
/// address. Served by the scope ITSELF — never seeded as an Operation bead — so a client can
/// discover a scope's members without a bootstrap write. It rides the same `POST /{op}/-/call`
/// route as every other callable. An installed package member lives at
/// `/sys/packages/<binding>/<name>`, and this subject installs stdlib at binding `stdlib`; the
/// short `stdlib/reflect` address is dropped and is not answered (#727).
const STDLIB_REFLECT_ID: &str = "sys/packages/stdlib/reflect";

/// The stdlib package authority `reflect` members carry. SUBJECT-CHOSEN: the conformance subject is
/// suite-internal (see conformance/Cargo.toml — "no upstream to track or re-vendor from"), so this
/// URI diverges from any product stdlib authority by design. `reflect`'s case reads only
/// `packageAuthority.id`, and self-calibrates the authority filter against this value.
const STDLIB_AUTHORITY: &str = "https://bdp.dev/packages/stdlib";

/// An opened, in-memory BDP scope, bound to one scope name (like `PgScope`). Cheap to construct;
/// `Default` gives a scope named `"inmem"`.
pub struct InMemScope {
    store: RwLock<Store>,
    scope_name: String,
    /// NARROW THE ADVERTISEMENT, never the behaviour. A scope constructed with
    /// [`InMemScope::restricted`] advertises `ifMatch`, `ifAbsent` and `clientProposedId` as
    /// FALSE while implementing exactly what it did before.
    ///
    /// WHY THE REFERENCE NEEDS THIS AT ALL. Three declared fault rows -- `create/422`, `put/422`,
    /// `patch/422` -- are the enforce side of a capability dual, and a subject that advertises
    /// every guard as supported can never produce one: there is nothing for it to refuse. The
    /// rows were not uncovered for want of a case; they were unreachable against a permissive
    /// subject, which is a property of the SUBJECT and not of the suite.
    ///
    /// Narrowing the advertisement rather than removing the implementation is what keeps the pair
    /// honest: the restricted scope still HONORS a guard it is handed directly, so a case proving
    /// the binding refuses one is proving the binding read the capability record, not that the
    /// store lost a feature.
    restricted_guards: bool,
}

impl Default for InMemScope {
    fn default() -> Self {
        Self::new("inmem")
    }
}

/// Per-SCOPE storage class (Lydia §78) — DISCOVERY METADATA, not a capability. Durability is a fact
/// about the scope (what a hybrid-query/cache planner consumes to tell an ephemeral cache from a
/// durable source), so it rides in discovery, distinct from the per-BEAD `storageClass` on `Bead`.
/// The local placeholder this used to define is RETIRED: `StorageClass` now lives in
/// `bdp-primitives` alongside `ScopeCapabilities`, which is the "trait/discovery surfacing" its
/// comment was waiting for. The value below is the one it said that surface would read.

impl InMemScope {
    pub fn new(scope_name: impl Into<String>) -> Self {
        Self {
            store: RwLock::new(Store::default()),
            scope_name: scope_name.into(),
            restricted_guards: false,
        }
    }

    /// The same store, advertising `ifMatch: false`, `ifAbsent: false` and
    /// `clientProposedId: false`. See [`InMemScope::restricted_guards`].
    pub fn restricted(scope_name: impl Into<String>) -> Self {
        Self { restricted_guards: true, ..Self::new(scope_name) }
    }

    /// This scope's storage class — `Ephemeral` (volatile, local, not a durable source). The
    /// inherent accessor that feeds discovery (Lydia §78); nothing about the versioned core changes.
    pub fn storage_class(&self) -> StorageClass {
        StorageClass::Ephemeral
    }

    /// A channel's declared descriptor — `direction` and its retention floor — read from the
    /// channel RESOURCE's body.
    ///
    /// THE DESCRIPTOR IS THE BEAD, not scope configuration, which is what core.lumen#Stream means
    /// by `Channel is Bead`: "A channel-descriptor bead body — its two event schemas, direction,
    /// and delivery characteristics. Its resource is `rep<Channel>`." So a test declares a channel
    /// by CREATING one, and `pull`/`push` read what it declared. Holding direction in scope state
    /// instead would let the two disagree with the resource a client can read.
    ///
    /// SIMPLIFIED IN ONE PLACE, and said so rather than implied: the spec's `retention: Retention`
    /// is modelled here as an optional `retentionFloor` ordinal, which is the only part of
    /// retention `pull` has an observable obligation about (a cursor below it faults). The schemas
    /// (`pushSchema`/`pullSchema`) are not modelled: this store validates no event payloads, so
    /// carrying them would be declaring a check that does not exist.
    fn channel_descriptor(&self, channel: &ResourceId) -> Result<ChannelDescriptor, BdpError> {
        let store = self.store.read().unwrap();
        let scope = self.scope_str(&channel.scope);
        let row = store
            .head(&scope, channel.id.0.as_ref())
            .ok_or_else(|| BdpError::NotFound(channel.clone()))?;
        if row.op == "delete" {
            return Err(BdpError::Erased {
                id: channel.clone(),
                at: Rev(row.rev.clone().into()),
            });
        }
        let body: serde_json::Value = row
            .properties
            .as_deref()
            .and_then(|p| serde_json::from_str(p).ok())
            .unwrap_or(serde_json::Value::Null);
        // A STREAM bead declares its `itemSchema` (core.lumen#Stream) and no direction: it is read
        // through `enumerate` and written only by this store, so internally it is `duplex`. A
        // resource that declares neither is not a stream, and `404` says so.
        let direction = match body.get("direction").and_then(|d| d.as_str()) {
            Some(d) => d.to_string(),
            None if body.get("itemSchema").is_some() => "duplex".to_string(),
            None => return Err(BdpError::NotFound(channel.clone())),
        };
        let floor = body.get("retentionFloor").and_then(|f| f.as_u64()).unwrap_or(0);
        // TERMINAL STATE IS DECLARED ON THE BEAD TOO, for the same reason as direction and for one
        // more: a `closed` flag on the in-memory event log would be set by NOTHING, since this
        // store has no close operation — a branch no request can reach, which reads as implemented
        // while being dead. Reading it from the descriptor makes the state something a client can
        // both set (by writing the channel) and observe (by reading it).
        let closed = body.get("closed").and_then(|c| c.as_bool()).unwrap_or(false);
        Ok(ChannelDescriptor { direction, floor, closed })
    }

    fn scope_str(&self, s: &Scope) -> String {
        match s {
            Scope::This => self.scope_name.clone(),
            Scope::Web => "WEB".to_string(),
            Scope::Named(n) => n.0.to_string(),
        }
    }

    /// Mint the `AsyncResult` bead a `?mode=async` call is accepted as.
    ///
    /// Members written are exactly `AsyncResult`'s declared ones. Two are worth stating:
    ///
    /// * `cause` and `callId` are STRINGS (`type Cause is string`, `type CallId is string`) and sit
    ///   at TOP LEVEL rather than inside `reply`, because the type keeps them there *"(queryable
    ///   while pending, before `reply`)"*. `cancel` reads them back and carries them into the Reply
    ///   it writes, which is what makes the settlement correlatable to the call.
    /// * `reply` is ABSENT, which is what "pending" means — *"the settlement, once it arrives
    ///   (absent while pending)"*, and `Outcome`'s normative line is explicit that a transient
    ///   state is NOT an arm, so there is no `running` outcome to write instead.
    ///
    /// **This store has no scheduler, so a minted handle stays pending forever.** That is what
    /// makes it cancellable at all, and it is also the limit of what this subject can reach: the
    /// race `cancel`'s 409 is really about — the operation settling on its own just before the
    /// cancel lands — needs something that settles, and nothing here does. The 409 is reached
    /// instead by cancelling twice, which is the same *state* (`reply` present) by a different road.
    ///
    /// `replyChannel: ref<Channel>` is required, so it is written — refs do not have to resolve
    /// locally, and this one does not: it names an INTRINSIC per-call stream this store never
    /// materializes. It is given an id derived from the handle's own (ids are free, slash-bearing
    /// strings per D.1, so this invents no noun root), and that derivation is **this subject's own
    /// naming with no spec basis** — flagged rather than dressed up. Nothing can observe it here:
    /// `pull` is not offered, so there is no primitive that would read the channel. The ref
    /// ENCODING (bare `{"id": …}`) is likewise the unpinned one the rest of this store uses.
    fn mint_async_result(
        &self,
        operation: &ResourceId,
        request: &Request,
    ) -> Result<ResourceId, BdpError> {
        let id = Uuid::new_v4().to_string();
        // `request: Request` is "the original request" — stored verbatim, as an opaque value. A
        // body that is not JSON would make the bead unstorable, so it is refused here rather than
        // written as a string that later readers would have to guess at.
        let request_json: serde_json::Value = serde_json::from_slice(request.0 .0.as_ref())
            .map_err(|e| BdpError::Unprocessable(format!("call request is not json: {e}")))?;
        let properties = serde_json::json!({
            "operation":    { "id": operation.id.0.to_string() },
            "cause":        format!("inmem-cause-{}", Uuid::new_v4()),
            "callId":       format!("inmem-call-{}", Uuid::new_v4()),
            "request":      request_json,
            "replyChannel": { "id": format!("{id}/reply") },
        });
        self.commit(&[Write::Create {
            id: Some(Id(id.into())),
            body: CreateBody {
                kind: Kind(ASYNC_RESULT_KIND.into()),
                r#type: ResourceId::head(Scope::This, Id("BeadType:asyncResult".into())),
                authority: None,
                properties: RawJson(Bytes::from(serde_json::to_vec(&properties).unwrap())),
                metadata: RawJson(Bytes::from_static(b"{}")),
            },
        }])
        .map(|mut v| v.pop().expect("one write, one ref"))
    }

    /// The `apply` boundary: a single exclusive write guard over the whole write-set with
    /// all-or-nothing rollback. Single writes go through here as a one-element set.
    fn commit(&self, writes: &[Write]) -> Result<Vec<ResourceId>, BdpError> {
        // Read the DECLARED id model rather than assuming one. Retirement semantics are
        // model-dependent — under `permanent` a retired id is spent, under `reusable` it is free —
        // so a write path that hard-coded either would be behaving on an undeclared basis, which
        // is the defect `delete_then_erased` was built on. Read it BEFORE taking the write guard:
        // `scope_capabilities` takes the read lock, and acquiring it under the write lock would
        // deadlock.
        let id_model = self.scope_capabilities().id_model;
        let mut store = self.store.write().unwrap();
        self.commit_locked(&mut store, writes, id_model)
    }

    /// The write-set apply, factored out so a caller that must compute WHAT to write under the same
    /// guard it writes under (the cascading `delete`) can hold the write lock across both steps
    /// instead of computing under a read lock, dropping it, and re-acquiring to write — a window in
    /// which another writer could change the dependent set out from under it. The caller passes the
    /// write guard and the pre-read `id_model`; this routine takes no lock of its own.
    fn commit_locked(
        &self,
        store: &mut Store,
        writes: &[Write],
        id_model: IdModel,
    ) -> Result<Vec<ResourceId>, BdpError> {
        let txn = Uuid::new_v4().to_string();

        let log_rollback = store.log.len();
        // first time a (scope,id) is touched, remember its prior index vec so we can restore it.
        let mut touched: HashMap<(String, String), Option<Vec<usize>>> = HashMap::new();
        let mut out = Vec::with_capacity(writes.len());

        for w in writes {
            // record the pre-state of the key this write targets (before any mutation).
            let key = write_key(self, w);
            touched.entry(key.clone()).or_insert_with(|| store.by_id.get(&key).cloned());

            match apply_one(&mut *store, &self.scope_name, w, &txn, id_model) {
                Ok(r) => out.push(r),
                Err(e) => {
                    // roll back: truncate the log and restore every touched index entry.
                    store.log.truncate(log_rollback);
                    for (k, prior) in touched {
                        match prior {
                            Some(v) => {
                                store.by_id.insert(k, v);
                            }
                            None => {
                                store.by_id.remove(&k);
                            }
                        }
                    }
                    return Err(e);
                }
            }
        }
        Ok(out)
    }
}

/// The (scope, id) a write targets — used to snapshot pre-state for rollback. A `Create` with no id
/// allocates a fresh uuid at apply time, so it can't collide and needs no snapshot; we key it on the
/// (fresh, unused) empty id, which `apply_one` will not touch under that key.
fn write_key(scope: &InMemScope, w: &Write) -> (String, String) {
    match w {
        Write::Create { id, .. } => (
            scope.scope_name.clone(),
            id.clone().map(|i| i.0.to_string()).unwrap_or_default(),
        ),
        Write::Put { target, .. }
        | Write::Patch { target, .. }
        | Write::Delete { target, .. } => (scope.scope_str(&target.scope), target.id.0.to_string()),
    }
}

/// Why a per-record `import` could not apply, for the `Conflicted` result's `reason` — it NAMES
/// the cause. A retired-target write (the defect gastownhall/bdp#452 was filed on) names the erased
/// target explicitly, so the per-record fate is self-describing and the folded tally agrees.
fn import_conflict_reason(e: &BdpError) -> String {
    match e {
        BdpError::Erased { id, at } => format!(
            "target `{}` is retired in the scope (erased at revision `{}`); a non-tombstone record \
             cannot apply to a spent id",
            id.id.0, at.0
        ),
        BdpError::AlreadyExists(id) => {
            format!("id `{}` is already taken by a live resource", id.id.0)
        }
        other => format!("record could not be applied: {other:?}"),
    }
}

/// Apply one write to the store in place (mutating real state so later writes in the same set see
/// it — pg's in-transaction visibility). Any `Err` leaves `commit` to roll the whole set back.
fn apply_one(
    store: &mut Store,
    scope_name: &str,
    w: &Write,
    txn: &str,
    id_model: IdModel,
) -> Result<ResourceId, BdpError> {
    match w {
        Write::Create { id, body } => {
            let scope = scope_name.to_string();
            let id_s = id.clone().map(|i| i.0.to_string()).unwrap_or_else(|| Uuid::new_v4().to_string());
            // a client-proposed id that already exists is an EXISTENCE conflict (409); a generated
            // uuid is fresh and can't collide.
            if id.is_some() && store.head(&scope, &id_s).is_some() {
                return Err(BdpError::AlreadyExists(ResourceId::head(
                    Scope::This,
                    Id(id_s.into()),
                )));
            }
            let rev = Uuid::new_v4().to_string();
            let now = now_rfc3339();
            let (ts, ti) = ref_parts(&body.r#type);
            let (auth_s, auth_i) = auth_parts(&body.authority);
            store.append(Row {
                ordinal: (store.log.len() + 1) as u64,
                scope: scope.clone(),
                id: id_s.clone(),
                rev: rev.clone(),
                kind: body.kind.0.to_string(),
                type_scope: ts,
                type_id: ti,
                authority_scope: auth_s,
                authority_id: auth_i,
                properties: Some(json_str(&body.properties)),
                metadata: Some(json_str(&body.metadata)),
                op: "create".into(),
                prev_rev: None,
                transaction: txn.into(),
                created_at: now.clone(),
                committed_at: now,
            });
            Ok(ResourceId::pinned(Scope::This, Id(id_s.into()), Rev(rev.into())))
        }
        Write::Put { target, body, guards } => {
            let scope = scope_str_of(scope_name, &target.scope);
            let id_s = target.id.0.to_string();
            let head = store.head(&scope, &id_s).cloned();

            // HONOUR THE GUARDS BEFORE MINTING ANYTHING. `put` previously accepted none, so an
            // `If-Match` was silently ignored and the write proceeded against a stale revision
            // while reporting success — a lost-update vector the client could not detect from the
            // result. A guard that is accepted and not enforced is worse than one that is refused.
            //
            // `ifRevision`: a stale value makes NO change and faults 412. A guard against a head
            // that does not exist cannot be satisfied, so that faults too.
            if let Some(want) = &guards.if_revision {
                let found = head.as_ref().map(|h| Rev(h.rev.clone().into()));
                let matches = found.as_ref().map(|f| f.0.as_ref() == want.0.as_ref()).unwrap_or(false);
                if !matches {
                    return Err(BdpError::RevisionMismatch {
                        id: target.clone(),
                        expected: want.clone(),
                        found,
                    });
                }
            }
            // `ifAbsent`: the write applies only if nothing is there. A live resource OR a
            // tombstone both count as present — a tombstoned id is spent, not free, so claiming it
            // is the same fault as a `create` collision. That keeps ONE id-taken handler on the
            // client for the whole claiming path.
            if guards.if_absent && head.is_some() {
                return Err(BdpError::AlreadyExists(target.clone()));
            }

            // DELETION IS TERMINAL under `permanent`: a bare `put` TARGETS the retired resource,
            // so it faults `410 Gone` and MUST NOT resurrect it. This arm used to classify a
            // tombstone head as a fresh "create", which revived a spent identity — the subject
            // contradicting a merged normative rule, not merely leaving a row uncovered.
            //
            // The CLAIMING path is already handled above and is a different fault: a `put` under
            // `ifAbsent` asserts the id is free, so a spent id is `identity-taken` (409). Rooting
            // cannot discriminate the two, since every `put` is id-rooted — the guard is what does.
            //
            // Under `reusable` a retired id IS free, so the same write legitimately creates. Hence
            // the branch on the declared model rather than one hard-coded answer.
            if let Some(h) = head.as_ref().filter(|h| h.op == "delete") {
                if id_model == IdModel::Permanent {
                    return Err(BdpError::Erased {
                        id: target.clone(),
                        at: Rev(h.rev.clone().into()),
                    });
                }
            }
            // A NO-CHANGE FULL-STATE WRITE IS A NO-OP. Computed before the revision is minted,
            // because minting one is exactly what must not happen. A tombstone head is excluded:
            // that path either faulted above (`permanent`) or legitimately creates (`reusable`).
            let kind_s = body.kind.0.to_string();
            let (ts, ti) = ref_parts(&body.r#type);
            let (auth_s, auth_i) = auth_parts(&body.authority);
            let props_s = json_str(&body.properties);
            let meta_s = json_str(&body.metadata);
            if let Some(h) = head.as_ref().filter(|h| h.op != "delete") {
                if unchanged_from(h, &kind_s, &ts, &ti, &props_s, &meta_s) {
                    return Ok(ResourceId::pinned(
                        target.scope.clone(),
                        target.id.clone(),
                        Rev(h.rev.clone().into()),
                    ));
                }
            }
            let (op, prev, created_at) = match &head {
                None => ("create", None, now_rfc3339()),
                // Reachable only under `reusable`, where a retired id is free to mint again.
                Some(h) if h.op == "delete" => ("create", None, now_rfc3339()),
                Some(h) => ("update", Some(h.rev.clone()), h.created_at.clone()),
            };
            let rev = Uuid::new_v4().to_string();
            store.append(Row {
                ordinal: (store.log.len() + 1) as u64,
                scope,
                id: id_s,
                rev: rev.clone(),
                kind: kind_s,
                type_scope: ts,
                type_id: ti,
                authority_scope: auth_s,
                authority_id: auth_i,
                properties: Some(props_s),
                metadata: Some(meta_s),
                op: op.into(),
                prev_rev: prev,
                transaction: txn.into(),
                created_at,
                committed_at: now_rfc3339(),
            });
            Ok(ResourceId::pinned(target.scope.clone(), target.id.clone(), Rev(rev.into())))
        }
        Write::Delete { target, if_rev } => {
            let scope = scope_str_of(scope_name, &target.scope);
            let id_s = target.id.0.to_string();
            let head = store.head(&scope, &id_s).cloned();

            // A NO-CHANGE DELETE MINTS NOTHING. `delete` is idempotent on an EXISTING resource, not
            // total (core.lumen, `delete`): deleting an id that NEVER existed faults `404` and MUST
            // NOT mint a tombstone, while deleting an already-retired resource is the idempotent case
            // and returns the SAME tombstone `Rev` without faulting — which is why `delete` alone
            // among the writes declares no `410`.
            //
            // Minting here retired an identity that was never admitted, and that is not cosmetic:
            // the id is then spent forever by normative rule ("a deleted resource's id stays
            // accounted for … and the id is never reused"), so under `idModel: permanent` ANY caller
            // able to call `delete` could permanently deny any unused id in the space — `create`
            // there faults identity-taken for all time. It also made the declared `404` unreachable,
            // and let a read answer `410 erased` for something that never existed.
            //
            // Found against this subject, confirmed live in the reference backends and fixed there
            // too. Verified red-then-green: with this block removed, `delete_never_existed_404` and
            // `delete_then_erased_needs_its_seed` both fail.
            if head.is_none() {
                return Err(BdpError::NotFound(target.clone()));
            }
            if let (Some(want), Some(h)) = (if_rev, &head) {
                if want.0.as_ref() != h.rev {
                    return Err(BdpError::RevisionMismatch {
                        id: target.clone(),
                        expected: want.clone(),
                        found: Some(Rev(h.rev.clone().into())),
                    });
                }
            }
            // Already retired — the idempotent case. Report the revision it is retired AT, so a
            // retry is identical to the first call and no second tombstone (or change row) appears.
            if let Some(h) = head.as_ref().filter(|h| h.op == "delete") {
                return Ok(ResourceId::pinned(
                    target.scope.clone(),
                    target.id.clone(),
                    Rev(h.rev.clone().into()),
                ));
            }
            let rev = Uuid::new_v4().to_string();
            let prev = head.as_ref().map(|h| h.rev.clone());
            let kind = head.as_ref().map(|h| h.kind.clone()).unwrap_or_default();
            let created_at = head.as_ref().map(|h| h.created_at.clone()).unwrap_or_else(now_rfc3339);
            store.append(Row {
                ordinal: (store.log.len() + 1) as u64,
                scope,
                id: id_s,
                rev: rev.clone(),
                kind,
                type_scope: None,
                type_id: None,
                authority_scope: None,
                authority_id: None,
                properties: None,
                metadata: None,
                op: "delete".into(),
                prev_rev: prev,
                transaction: txn.into(),
                created_at,
                committed_at: now_rfc3339(),
            });
            // (tombstone would drop the holder's edges — deferred with the graph increment.)
            Ok(ResourceId::pinned(target.scope.clone(), target.id.clone(), Rev(rev.into())))
        }
        Write::Patch { target, patch, if_rev } => {
            let scope = scope_str_of(scope_name, &target.scope);
            let id_s = target.id.0.to_string();
            let head = store.head(&scope, &id_s).cloned().ok_or_else(|| BdpError::NotFound(target.clone()))?;
            if head.op == "delete" {
                return Err(BdpError::Erased { id: target.clone(), at: Rev(head.rev.into()) });
            }
            if let Some(want) = if_rev {
                if want.0.as_ref() != head.rev {
                    return Err(BdpError::RevisionMismatch {
                        id: target.clone(),
                        expected: want.clone(),
                        found: Some(Rev(head.rev.clone().into())),
                    });
                }
            }
            // apply the RFC 6902 delta over a {properties, metadata} doc — the SAME shared applier
            // pg/fs/dolt use, so patch semantics can't diverge by backend.
            let cur_props = head.properties.clone().unwrap_or_else(|| "{}".into());
            let cur_meta = head.metadata.clone().unwrap_or_else(|| "{}".into());
            let props_v: serde_json::Value = serde_json::from_str(&cur_props)
                .map_err(|e| BdpError::Unprocessable(format!("patch: current properties not json: {e}")))?;
            let meta_v: serde_json::Value = serde_json::from_str(&cur_meta)
                .map_err(|e| BdpError::Unprocessable(format!("patch: current metadata not json: {e}")))?;
            // ROOT-ADDRESSED OVER THE REP, per core.lumen#patch: "JSON Patch over the resource
            // representation, ROOT-addressed (`/body/…`, `/metadata/…`, `/type`, `/authority`)".
            // This document was `{ properties, metadata }`, so the spec's own documented paths
            // FAILED (`replace /body/status` -> "target does not exist") while an unknown path
            // silently succeeded. The member is `body`.
            let mut doc = serde_json::json!({ "body": props_v, "metadata": meta_v });
            let patch_v: serde_json::Value = serde_json::from_slice(patch.0 .0.as_ref())
                .map_err(|e| BdpError::Unprocessable(format!("patch: patch document not json: {e}")))?;
            bdp_jsonpatch::apply_patch(&mut doc, &patch_v).map_err(BdpError::Unprocessable)?;
            let props_s = serde_json::to_string(doc.get("body").unwrap_or(&serde_json::Value::Null))
                .map_err(|e| BdpError::Unprocessable(e.to_string()))?;
            let meta_s = serde_json::to_string(doc.get("metadata").unwrap_or(&serde_json::Value::Null))
                .map_err(|e| BdpError::Unprocessable(e.to_string()))?;

            // THE SAME RULE, and reached by a different route: a delta can be well-formed and
            // still leave the document identical (`replace` with the value already there, `add` of
            // an existing member). kind and type carry over, so the comparison is really over the
            // patched body and metadata.
            if unchanged_from(&head, &head.kind, &head.type_scope, &head.type_id, &props_s, &meta_s) {
                return Ok(ResourceId::pinned(
                    target.scope.clone(),
                    target.id.clone(),
                    Rev(head.rev.clone().into()),
                ));
            }
            let rev = Uuid::new_v4().to_string();
            store.append(Row {
                ordinal: (store.log.len() + 1) as u64,
                scope,
                id: id_s,
                rev: rev.clone(),
                kind: head.kind.clone(), // kind/type/authority carry over (patch is a props+metadata delta)
                type_scope: head.type_scope.clone(),
                type_id: head.type_id.clone(),
                authority_scope: head.authority_scope.clone(),
                authority_id: head.authority_id.clone(),
                properties: Some(props_s),
                metadata: Some(meta_s),
                op: "update".into(),
                prev_rev: Some(head.rev.clone()),
                transaction: txn.into(),
                created_at: head.created_at.clone(),
                committed_at: now_rfc3339(),
            });
            Ok(ResourceId::pinned(target.scope.clone(), target.id.clone(), Rev(rev.into())))
        }
    }
}

// ---- helpers (shared with pg's conventions) -------------------------------------------------

fn scope_str_of(scope_name: &str, s: &Scope) -> String {
    match s {
        Scope::This => scope_name.to_string(),
        Scope::Web => "WEB".to_string(),
        Scope::Named(n) => n.0.to_string(),
    }
}

/// A write whose RESULT equals the head is a NO-OP: it keeps the revision, appends no row, and so
/// records no provenance and produces no event.
///
/// Two obligations say this, and they say it of ALL writes, not of `put`: "a full-state write that
/// changes nothing succeeds, keeps the revision, records no provenance, and produces no event; the
/// reply carries no `transaction`", and "one commit produces exactly one event per resource
/// changed ... a failed request and a no-change request produce no resource event".
///
/// ONE RULE, SO ONE HELPER. `put` and `patch` differ in how they COMPUTE the new content and not at
/// all in what a no-change outcome means, so mirroring the check into both arms would let the two
/// drift apart. The store appended unconditionally before this, so every idempotent re-write minted
/// a fresh revision AND published a changefeed event for a change that did not happen.
///
/// COMPARED AS PARSED JSON, NEVER AS STRINGS. `put` serializes the caller's object and `patch`
/// serializes a patched document, so two equal documents routinely differ byte-wise in key order
/// or spacing. A string compare would report "changed" for a write that changed nothing — the very
/// defect this closes — so the comparison is over `serde_json::Value`.
///
/// AN UNPARSEABLE SIDE IS TREATED AS CHANGED, not as equal. Mapping a parse failure to `Null` on
/// both sides would make two corrupt documents compare EQUAL and silently swallow a write.
fn unchanged_from(
    head: &Row,
    kind: &str,
    type_scope: &Option<String>,
    type_id: &Option<String>,
    properties: &str,
    metadata: &str,
) -> bool {
    fn same_json(stored: Option<&String>, incoming: &str) -> bool {
        let a = serde_json::from_str::<serde_json::Value>(stored.map(String::as_str).unwrap_or("{}"));
        let b = serde_json::from_str::<serde_json::Value>(incoming);
        match (a, b) {
            (Ok(x), Ok(y)) => x == y,
            _ => false,
        }
    }
    head.kind == kind
        && &head.type_scope == type_scope
        && &head.type_id == type_id
        && same_json(head.properties.as_ref(), properties)
        && same_json(head.metadata.as_ref(), metadata)
}

fn ref_parts(r: &ResourceId) -> (Option<String>, Option<String>) {
    let s = match &r.scope {
        Scope::This => None,
        Scope::Web => Some("WEB".to_string()),
        Scope::Named(n) => Some(n.0.to_string()),
    };
    (s, Some(r.id.0.to_string()))
}

/// Split an optional package `authority` into (scope, id) columns — `(None, None)` when absent, so a
/// writer that named no authority stores none and echoes none (round-trip safe).
fn auth_parts(a: &Option<ResourceId>) -> (Option<String>, Option<String>) {
    match a {
        Some(r) => ref_parts(r),
        None => (None, None),
    }
}

/// Reconstruct the optional `authority` ref from the row's stored columns. Present iff `authority_id`
/// is set (an id is required in a ref); scope reconstructed as `type` is, rev not stored.
fn authority_from_row(row: &Row) -> Option<ResourceId> {
    row.authority_id.clone().map(|id| ResourceId {
        scope: scope_from_opt(row.authority_scope.clone()),
        id: Id(id.into()),
        rev: None,
    })
}

fn scope_from_opt(s: Option<String>) -> Scope {
    match s.as_deref() {
        None => Scope::This,
        Some("WEB") => Scope::Web,
        Some(n) => Scope::Named(ScopeName(n.into())),
    }
}

fn json_str(r: &RawJson) -> String {
    if r.0.is_empty() {
        "{}".to_string()
    } else {
        String::from_utf8_lossy(&r.0).to_string()
    }
}

/// A revision row → a `Representation::Bead`. Shared by `get`, `changes` and `export`.
fn bead_from_row(scope: &Scope, id: &Id, row: &Row) -> Representation {
    Representation::Bead {
        retired: row.op == "delete",
        storage_class: Some(StorageClass::Ephemeral),
        id: ResourceId::pinned(scope.clone(), id.clone(), Rev(row.rev.clone().into())),
        kind: Kind(row.kind.clone().into()),
        r#type: ResourceId {
            scope: scope_from_opt(row.type_scope.clone()),
            id: Id(row.type_id.clone().unwrap_or_default().into()),
            rev: None,
        },
        authority: authority_from_row(row),
        created_at: Timestamp(row.created_at.clone().into()),
        properties: RawJson(Bytes::from(row.properties.clone().unwrap_or_else(|| "null".into()).into_bytes())),
        metadata: RawJson(Bytes::from(row.metadata.clone().unwrap_or_else(|| "{}".into()).into_bytes())),
        provenance: provenance_of(row),
    }
}

fn provenance_of(row: &Row) -> Provenance {
    Provenance {
        principals: vec![],
        inception: if row.op == "create" { Inception::Create } else { Inception::Unknown },
        committed_at: Timestamp(row.committed_at.clone().into()),
        message: None,
        previous_revision: row.prev_rev.clone().map(|p| Rev(p.into())),
    }
}

fn one(r: ResourceId) -> BdpResult<ResourceId> {
    let rev = r.rev.clone();
    BdpResult::ok(r).with_protocol(ProtocolMeta { rev, ..Default::default() })
}

/// Referential-integrity disposition of a relationship TYPE (core.lumen#rel) — `true` = `cascade`.
/// Reads the generated index `specs/generated/referential-integrity.json` (Lydia, gastownhall/bdp#515):
/// a flat `kind-path -> disposition` map, embedded at build time and looked up directly as
/// `index[stored.type]` with no prefix logic. The generator pre-resolves `/// referential-integrity:`
/// inheritance onto every rel type, so a stored leaf's OWN path resolves its effective disposition in
/// one lookup; a type absent from the index (or present as `dangle`) is `dangle`, the base behaviour.
///
/// THE KEY IS THE STORED `rep.type` PathString (core.lumen#rep, core.lumen#PathString) — a
/// slash-delimited, kebab-cased KIND-PATH, one segment per single-`is` refinement, with the
/// `rel`/`Bead` markers and modifiers contributing no segment (core.lumen#rel). `Blocks` is
/// `HardBlocking is ReadyAffecting is Dependency is rel<Issue,resource>`, so its stored type path is
/// `dependency/ready-affecting/hard-blocking/blocks` — the exact spelling core.lumen#rel uses as its
/// canonical `dependency/ready-affecting/*` capability-query example, so index + case + subject key
/// on one string. `ready-affecting` is the cascade-declaring ancestor; the generator pre-resolves
/// inheritance onto the four concrete leaves (blocks, conditional-blocks, waits-for, parent-child),
/// and the attribution edges stay dangle. A bead's type stores as `type_id` with `type_scope = None`
/// (the path is scope-`This`; pack identity rides `rep.authority`, not the path), so the scope arg is
/// unused.
fn referential_integrity_index() -> &'static std::collections::HashMap<String, String> {
    static INDEX: std::sync::OnceLock<std::collections::HashMap<String, String>> =
        std::sync::OnceLock::new();
    INDEX.get_or_init(|| {
        serde_json::from_str(include_str!(
            "../../../../specs/generated/referential-integrity.json"
        ))
        .expect("generated referential-integrity.json is a valid kind-path -> disposition map")
    })
}

fn is_cascade_typed(_type_scope: Option<&str>, type_id: Option<&str>) -> bool {
    type_id.is_some_and(|t| {
        referential_integrity_index().get(t).map(String::as_str) == Some("cascade")
    })
}

/// Extract `(scope?, id, pinned)` from a wire ref in a relationship body — a `{ id, scope?, rev? }`
/// object or a bare path string (the erased form). `None` if the value is not ref-shaped.
fn parse_body_ref(v: &serde_json::Value) -> Option<(Option<String>, String, bool)> {
    if let Some(s) = v.as_str() {
        return Some((None, s.to_string(), false)); // bare path string — unpinned
    }
    let obj = v.as_object()?;
    let id = obj.get("id")?.as_str()?.to_string();
    let scope = obj.get("scope").and_then(|s| s.as_str()).map(str::to_string);
    let pinned = obj.get("rev").and_then(|r| r.as_str()).is_some();
    Some((scope, id, pinned))
}

/// The LIVE (unpinned) nodes a relationship `row`'s structural `source`/`target` points at. A
/// pinned ref resolves to a fixed revision and never dangles, so it neither restricts nor reaps
/// (core.lumen#delete); a ref with no scope resolves in the edge's own scope. One edge may point at
/// up to two nodes (source and target); de-duplication of the resulting reverse edges is the BFS's
/// `seen` set, not this function's concern.
fn edge_points_to(row: &Row) -> Vec<(String, String)> {
    let Some(props) = row.properties.as_deref() else { return Vec::new() };
    let Ok(v) = serde_json::from_str::<serde_json::Value>(props) else { return Vec::new() };
    ["source", "target"]
        .iter()
        .filter_map(|member| {
            v.get(*member)
                .and_then(parse_body_ref)
                .and_then(|(ref_scope, ref_id, pinned)| {
                    (!pinned).then(|| (ref_scope.unwrap_or_else(|| row.scope.clone()), ref_id))
                })
        })
        .collect()
}

/// The transitive set of `cascade`-typed structural dependents that retiring `start` would reap
/// (core.lumen#delete): every LIVE cascade-typed edge whose `source`/`target` points at the target
/// or at anything transitively reaped by it. An already-tombstoned edge is not a standing dependent,
/// and reaping one then reaps the edges pointing at IT.
///
/// One pass builds the reverse "points-at" adjacency — node -> keys of live cascade-typed edges that
/// carry an unpinned ref to it — in O(N) over the store; the BFS below then visits each reaped edge
/// once via that index, for O(reaped + their in-edges). The earlier form rescanned the whole store
/// for every frontier node (O(N·K) for K reaped), which a wide or deep closure made quadratic. The
/// `seen` set bounds cycles and de-duplicates an edge that points at a node by both ends. Returned
/// in discovery order.
fn cascade_dependents(store: &Store, start: (String, String)) -> Vec<(String, String)> {
    let mut rev_adj: HashMap<(String, String), Vec<(String, String)>> = HashMap::new();
    for (key, positions) in &store.by_id {
        let Some(&pos) = positions.last() else { continue };
        let row = &store.log[pos];
        if row.op == "delete" {
            continue; // already tombstoned — not a standing dependent
        }
        if !is_cascade_typed(row.type_scope.as_deref(), row.type_id.as_deref()) {
            continue;
        }
        for node in edge_points_to(row) {
            rev_adj.entry(node).or_default().push(key.clone());
        }
    }

    let mut reaped: Vec<(String, String)> = Vec::new();
    let mut seen: std::collections::HashSet<(String, String)> = std::collections::HashSet::new();
    seen.insert(start.clone());
    let mut frontier = vec![start];
    while let Some(node) = frontier.pop() {
        let Some(edges) = rev_adj.get(&node) else { continue };
        for key in edges {
            if seen.insert(key.clone()) {
                reaped.push(key.clone());
                frontier.push(key.clone());
            }
        }
    }
    reaped
}

/// Validate a delete target's head: it must exist (else `404`), and if an `If-Match` revision was
/// given it must match the head (else `412`). Shared by the dry-run preview and the committing path
/// so both decide existence and the precondition identically, each under its own guard.
fn validate_delete_head(
    store: &Store,
    target_key: &(String, String),
    target: &ResourceId,
    if_rev: &Option<Rev>,
) -> Result<(), BdpError> {
    let head = match store.head(&target_key.0, &target_key.1) {
        None => return Err(BdpError::NotFound(target.clone())),
        Some(h) => h,
    };
    if let Some(want) = if_rev {
        if want.0.as_ref() != head.rev {
            return Err(BdpError::RevisionMismatch {
                id: target.clone(),
                expected: want.clone(),
                found: Some(Rev(head.rev.as_str().into())),
            });
        }
    }
    Ok(())
}

/// Current UTC time as an RFC 3339 instant (no external deps). `Timestamp` is opaque; ordering is
/// by `ordinal`, not this. Uses the days-from-civil algorithm.
fn now_rfc3339() -> String {
    let d = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default();
    let secs = d.as_secs() as i64;
    let days = secs.div_euclid(86_400);
    let rem = secs.rem_euclid(86_400);
    let (h, mi, s) = (rem / 3600, (rem % 3600) / 60, rem % 60);
    let (y, m, day) = civil_from_days(days);
    format!("{y:04}-{m:02}-{day:02}T{h:02}:{mi:02}:{s:02}Z")
}

fn civil_from_days(z0: i64) -> (i64, u32, u32) {
    let z = z0 + 719_468;
    let era = (if z >= 0 { z } else { z - 146_096 }) / 146_097;
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let m = (if mp < 10 { mp + 3 } else { mp - 9 }) as u32;
    (y + if m <= 2 { 1 } else { 0 }, m, d)
}

// ---- list filter evaluation (in-RAM, mirroring pg's #>> text semantics) ----------------------

/// The envelope document a `FieldPath` resolves against — the NINE ruled roots, every one of them
/// present as a key, so that root validity is STRUCTURAL here rather than a second list to keep in
/// step with the ruling.
///
/// core.lumen#listCondition closes the set: "the first segment names a root member: one of the resource's
/// CLOSED envelope fields … `id`, `authority`, `type`, `body`, `metadata`, `provenance`,
/// `createdAt`, `storageClass`, `retired`". core.lumen#listCondition then makes three things unconditional — the
/// filterable roots are EXACTLY that envelope; a first segment outside it faults `400`
/// (`invalid-parameter`), "a malformed filter, not an unsatisfied one"; and "a scope MUST NOT
/// resolve it against the body (so a filter on `["id"]` names the resource's identity, never a
/// body member called `id`)". A root that IS an envelope field but whose named SUB-member is
/// absent is a NO-MATCH, not a fault — so absence has to stay expressible, which is what a `null`
/// root below is.
///
/// AUTHORITY IS NOW EXPOSED — Lydia's #495 ruling made it a WRITABLE, stored member, so the row
/// carries `authority_scope`/`authority_id` and this doc states the ref when present (a filter on
/// `["authority","id"]` matches), `null` only when the writer named none. It is no longer the
/// no-value placeholder it was when `Representation::Bead` had no authority member.
///
/// TWO ROOTS REMAIN PRESENT BUT NOT EXPOSED — `null`, the no-match arm of core.lumen#listCondition — and neither is
/// invented:
///   `provenance`   carried on the rep, but its member NAMES live in
///                  `bdp-protocol::wire::WireProvenance` and this crate cannot see that crate —
///                  the dependency runs the other way — so any sub-member naming written here
///                  would be hand-written and unpinned, agreeing with the wire only by luck.
///                  TARGET: expose this root set and pin `provenance`'s sub-members against
///                  `WireProvenance`, in `bdp-protocol` where both are visible.
///   `storageClass` this scope advertises `ephemeral` and says so deliberately
///                  (`storage_class()`, and `storage_classes` in discovery), while the wire
///                  SYNTHESIZES `{"durable":{"versioned":true}}` onto every representation
///                  (`wire.rs`, `synth_storage_class`, because the trait rep has no home for it).
///                  A filter answering either value would agree with a different reader than the
///                  other, so this states NEITHER rather than pick a side in a disagreement that
///                  is not the roots ruling's to settle. TARGET: reconcile the synthesized
///                  per-resource `storageClass` with the scope's advertised set.
///
/// Builds one document per row, cloning `body`/`metadata` into it. That is a cost this in-RAM
/// reference subject can pay; a store with a real query layer would push the root selection down
/// instead of materializing the envelope.
fn envelope_document(
    props: &serde_json::Value,
    meta: &serde_json::Value,
    row: &Row,
) -> serde_json::Value {
    serde_json::json!({
        "id": row.id,
        "authority": match &row.authority_id {
            Some(id) => serde_json::json!({ "id": id, "scope": row.authority_scope }),
            None => serde_json::Value::Null,
        },
        "type": row.kind,
        "body": props,
        "metadata": meta,
        "provenance": serde_json::Value::Null,
        "createdAt": row.created_at,
        "storageClass": serde_json::Value::Null,
        // Computed from the row rather than hardcoded `false`, but THE `true` ARM IS UNREACHABLE
        // THROUGH `list`, which drops `row.op == "delete"` before the condition loop ever runs. So
        // no list-driven test can exercise it, and saying "tested" of a list case would be saying
        // it of an arm that cannot execute. `envelope_document` is tested directly on a delete row
        // instead; that is the only cover this arm has here.
        "retired": row.op == "delete",
    })
}

/// Resolve a `FieldPath` against the envelope document. The first segment names a root; the rest
/// walks object keys / array indices. `carrier` is the caller's parameter, for the refusal to name.
///
/// `Err(InvalidParameter)` — the first segment is not one of the nine ruled roots, or there is no
/// first segment at all (an empty `FieldPath` names no root). `Ok(None)` — a ruled root whose named
/// sub-member is absent, or a root this scope does not expose: a NO-MATCH for this resource, not a
/// fault. `Ok(Some(v))` — the value.
///
/// THE DEFAULT ARM IS GONE, AND IT WAS A WRONG ANSWER RATHER THAN A GAP. It read
/// `_ => (props, &segs[..])`, so `["nonsense"]` silently addressed the body and `["id"]` named a
/// body member called `id` instead of the resource's identity — the one move core.lumen#listCondition says a scope
/// MUST NOT make. Its own comment called it "a KNOWN RESIDUAL … what a scope answers for an
/// unaddressable path is not specified, so it is recorded rather than guessed": a leniency grounded
/// in the spec's SILENCE, and that silence ended when #468 landed core.lumen#listCondition and specified it
/// exactly. The citation it quoted was stale as well — it named FOUR roots
/// (`body`/`metadata`/`type`/`authority`) where the ruling closes NINE.
///
/// `Missing` is where the old arm did its most damage, and it is worth naming because it looks like
/// the harmless case: `missing ["nonsense"]` resolved against the body, found nothing, and reported
/// TRUE — so a typo in a root MATCHED EVERY RESOURCE IN THE SCOPE, with a 200. It now faults.
fn field_value(
    envelope: &serde_json::Value,
    carrier: &str,
    field: &FieldPath,
) -> Result<Option<serde_json::Value>, BdpError> {
    let segs = &field.0;
    let Some(root) = segs.first() else {
        return Err(BdpError::InvalidParameter {
            capability: carrier.into(),
            detail: "an empty `FieldPath` names no root member: the first segment must be one of \
                     the nine closed envelope fields (core.lumen#listCondition)"
                .into(),
        });
    };
    let Some(mut cur) = envelope.get(root.as_str()) else {
        return Err(BdpError::InvalidParameter {
            capability: carrier.into(),
            detail: format!(
                "`{root}` is not a root member: a `FieldPath`'s first segment must be one of the \
                 nine closed envelope fields — id, authority, type, body, metadata, provenance, \
                 createdAt, storageClass, retired (core.lumen#listCondition). It is NOT resolved \
                 against the body."
            ),
        });
    };
    for s in &segs[1..] {
        cur = match cur {
            serde_json::Value::Object(m) => match m.get(s) {
                Some(v) => v,
                None => return Ok(None),
            },
            serde_json::Value::Array(a) => match s.parse::<usize>().ok().and_then(|i| a.get(i)) {
                Some(v) => v,
                None => return Ok(None),
            },
            _ => return Ok(None),
        };
    }
    Ok(Some(cur.clone()))
}

/// The text form `#>>` returns: a string field yields the unquoted string; null → None (absent);
/// anything else → its compact JSON text.
fn text_of(v: &serde_json::Value) -> Option<String> {
    match v {
        serde_json::Value::Null => None,
        serde_json::Value::String(s) => Some(s.clone()),
        other => Some(other.to_string()),
    }
}

/// Compare two resources on ONE sort key. Present values compare lexically — v0 ordering is a string
/// compare (core.lumen#SortKey), the SAME text form `enumerate.where` conditions use via `text_of`, so a
/// field sorts the way it filters — reversed under `Desc`. A MISSING value (the field is absent on
/// that resource) sorts AFTER every present value regardless of direction: the ordering stays
/// consistent and a missing field never faults (the spec says it is ordered consistently, not that it
/// is an error). Two missing values tie; the caller breaks every tie on id, which is unique, so the
/// multi-key order is TOTAL and a page walk over it is deterministic.
fn cmp_sort_value(
    a: &Option<String>,
    b: &Option<String>,
    dir: SortDirection,
) -> std::cmp::Ordering {
    use std::cmp::Ordering;
    match (a, b) {
        (Some(x), Some(y)) => match dir {
            SortDirection::Asc => x.cmp(y),
            SortDirection::Desc => x.cmp(y).reverse(),
        },
        (Some(_), None) => Ordering::Less,
        (None, Some(_)) => Ordering::Greater,
        (None, None) => Ordering::Equal,
    }
}

/// The advertised selector flag for one read, READ rather than hardcoded.
///
/// This exists because the advertisement was DECORATIVE: across six selector-bearing reads, not
/// one consulted the flag it published. Two happened to agree with it and one did not, so the
/// fault was invisible to every test here — they all drive only the advertised value, so no arm
/// ever disagreed.
///
/// SCOPED TO THE THREE READS THE SPEC NAMES. the former export rule establishes that `get`/`list`/`pull`
/// advertise their own selector per-op and then states generally that "a scope advertising
/// `selector: false` faults a `select` request `400` (`invalid-parameter`)". That reaches `get`,
/// `pull` and `export`. It does NOT reach `changes` (not a declared operation), `revisions`
/// (`RevisionsCaps {}` carries no selector field at all) or `resolve` (also not among the 13
/// declared operationIds) — those are the unruled class, recorded and left alone rather than
/// answered by my picking a status for them.
///
/// Takes the caps SLICE rather than `&self` so both arms can be unit-tested without a scope whose
/// advertisement is hardcoded — the arm-with-no-path problem, avoided by construction.
///
/// Defaulting an unadvertised op to `false` is the SAFE direction: refuse rather than silently
/// decline to project.
/// Whether a read option is advertised, and whether a flag for it EXISTS at all.
///
/// `None` means no caps field advertises this option on this op — `RevisionsCaps` is `{ }`, so
/// nothing can advertise its `select`. D.8 (D.8, merged) covers that case
/// explicitly: "a `select` on a read whose caps carry no `selector` … BDP deliberately does not
/// advertise support at this sub-capability granularity … so a missing advertisement does not
/// change the fault, only a client's ability to predict it". So `None` and `Some(false)` take the
/// SAME status and code, and differ only in what the refusal can name.
fn advertised_option(caps: &[PrimitiveCapabilities], op: &str, field: &str) -> Option<bool> {
    caps.iter().find_map(|c| match (op, field, c) {
        ("get", "selector", PrimitiveCapabilities::Get(x)) => Some(x.selector),
        // `list` WAS MISSING HERE and the omission was invisible, because `advertised_selector`
        // ends in `.unwrap_or(false)`: no arm meant `None` meant "false", which is the RIGHT
        // ANSWER for this scope today (`EnumerateCaps { selector: false }`) for the WRONG REASON. Flip
        // that flag to true and the helper would still have said false. That is the decorative
        // -capability defect this function exists to prevent, surviving inside it for one op --
        // and `EnumerateCaps.selector` has existed all along, so the field was never the gap.
        //
        // FOUND BY CHECKING FOR SOMEONE ELSE'S BUG. A peer reported a shared helper that took an
        // `op` for its MESSAGE and then read ONE record's flag whatever op it was handed. Mine does
        // not have that shape -- it matches on the (op, field, variant) TRIPLE, so no op can read
        // another's record -- but looking for it surfaced the dual: not the wrong record, NO record,
        // with a default standing in for the answer. Their framing fits this exactly: invisible for
        // as long as it looks unnecessary. Nothing calls `advertised_selector(.., "list")` yet
        // because `BdpScope::list` is the one read whose signature carries no selector; the next
        // caller would have inherited a wrong answer.
        ("enumerate", "selector", PrimitiveCapabilities::Enumerate(x)) => Some(x.selector),
        ("export", "selector", PrimitiveCapabilities::Export(x)) => Some(x.selector),
        ("pull", "selector", PrimitiveCapabilities::Pull(x)) => Some(x.selector),
        ("pull", "filter", PrimitiveCapabilities::Pull(x)) => Some(x.filter),
        // `revisions` advertises its own selector per-op (core.lumen#EnumerateCaps, added in #487):
        // a scope advertising `selector: false` faults a `select` request `400`, exactly as
        // get/list/export do. Before #487 `RevisionsCaps` was `{}`, so this had no arm and the
        // refusal could only name the bare op; now the field exists and the refusal names it.
        ("revisions", "selector", PrimitiveCapabilities::Revisions(x)) => Some(x.selector),
        ("resolve", "selector", PrimitiveCapabilities::Resolve(x)) => Some(x.selector),
        _ => None,
    })
}

fn advertised_selector(caps: &[PrimitiveCapabilities], op: &str) -> bool {
    advertised_option(caps, op, "selector").unwrap_or(false)
}

/// What a supplied selector gets, given what the scope ADVERTISES for that read.
///
/// Both arms are errors, and that is the honest state of this subject rather than an oversight:
/// it implements NO projection anywhere. `get` discards its selector, and there is no projection
/// helper in this crate — so there is no arm in which a selector can be honoured.
///
/// THE `true` ARM IS NOT DEAD CODE AND IS NOT A SHRUG. A scope advertising `selector: true` here
/// would be claiming a capability that does not exist, and the failure mode it replaces is the
/// dangerous one: returning full representations under a projection request, with a 200. Failing
/// loudly makes a future flag flip a visible error instead of a silent lie. It is reachable and
/// pinned by `the_true_arm_refuses_loudly_rather_than_lying` below.
/// The refusal for a read option this scope does not honour.
///
/// `advertised: None` = no caps field exists for it, so `capability` carries the bare op: a client
/// cannot look this one up, which is itself the signal. Same status and code either way, per
/// D.8.
fn option_refusal(advertised: Option<bool>, op: &str, field: &str) -> BdpError {
    if advertised == Some(true) {
        return BdpError::Backend(format!(
            "{op} advertises `{field}: true`, but this subject implements no projection or \
             stream filtering at all. Refusing loudly rather than returning an answer to a \
             different request."
        ));
    }
    BdpError::InvalidParameter {
        capability: match advertised {
            Some(false) => format!("{op}.{field}"),
            _ => op.to_string(),
        },
        detail: match advertised {
            Some(false) => format!("this scope advertises `{field}: false` on {op}"),
            _ => format!(
                "{op} does not honour `{field}`, and no capability field advertises it — \
                 unsupported at a granularity BDP does not advertise (D.8)"
            ),
        },
    }
}

fn selector_refusal(advertised: bool, op: &str) -> BdpError {
    if advertised {
        return BdpError::Backend(format!(
            "{op} advertises `selector: true`, but this subject implements no projection at all — \
             `get` discards its selector and there is no projection helper. Refusing loudly rather \
             than returning full representations under a projection request."
        ));
    }
    BdpError::InvalidParameter {
        capability: format!("{op}.selector"),
        detail: format!("this scope advertises `selector: false` on {op}"),
    }
}

/// The RHS text of a `Compare`/condition value (mirrors pg `json_scalar_text`).
fn rhs_text(v: &RawJson) -> String {
    match serde_json::from_slice::<serde_json::Value>(&v.0) {
        Ok(serde_json::Value::String(s)) => s,
        Ok(serde_json::Value::Null) => String::new(),
        Ok(other) => other.to_string(),
        Err(_) => String::from_utf8_lossy(&v.0).to_string(),
    }
}

/// Does `row` satisfy one `ListCondition`? Mirrors pg's lowering: Compare/Matches use `#>>` text
/// comparison; Has/Missing test presence; IsType is the kind-path prefix.
///
/// BOTH refusal paths here are now `InvalidParameter` (400 `invalid-parameter`), and they are NOT
/// the same defect:
///   - an unadvertised condition KIND is a capability this scope declines by advertisement, the
///     case D.8's membership test and the former export rule settle;
///   - an unwired SUB-OPTION (`In`, `Glob`, `Regex`) is UNRULED, and TWO OF THE THREE READINGS
///     MAKE THE CARRIER BELOW WRONG. Saying that first, because it is the direction that costs
///     me: an earlier version of this note called it "a class D.8's dichotomy does not reach",
///     which framed the gap so that my own `invalid-parameter` survived it by default. It does
///     not survive by default.
///
/// D.8 lists THREE shapes reaching 400 — a bad body, AN INVALID PARAMETER VALUE, and a
/// write guard the operation does not define — then justifies the third: "no field exists that
/// could advertise it either way … The line is therefore drawn by the caps record, not by the
/// sentence — in an operation's vocabulary and advertised false is a decline it can state, outside
/// its vocabulary is malformed."
///
/// THE "THEREFORE" IS SCOPED TO THE GUARD CASE, which is the whole difficulty. D.8's example
/// (`If-None-Match` on `patch`) has BOTH properties at once — `PatchCaps` has no `ifAbsent` field
/// AND `ifAbsent` is not a parameter of `patch` — so it cannot discriminate "no caps field" from
/// "not in the signature", and the generalizing sentence was written where the two coincide.
/// Whether it extends to a value that is DECLARED but unadvertisable is exactly the open question.
///
/// Three readings, and only the first leaves this code as it stands:
///   (i)   shape 2, "an invalid parameter value" → `invalid-parameter`. Weakest of the three:
///         `"glob"` is not an invalid value, it is a valid one this scope cannot run.
///   (ii)  the caps-record sentence extends → no field at `op`/`using` granularity →
///         `malformed-request`. THIS MAKES THE CARRIER BELOW WRONG, and it is the reading with
///         the only NORMATIVE text behind it. Measured: `invalid-parameter` appears ZERO times in
///         ae703386's diff and twice in its commit MESSAGE, and the one code-relevant line that
///         diff does add says "declined at 400, not here" without choosing between the two 400
///         codes. So the competing naming lives in a message, not in the artefact — authority is
///         real (it is the owner's), but ae703386 deliberated the 405 boundary and named
///         `invalid-parameter` as its contrast case, never weighing a declared-but-unadvertisable
///         input. Wording reaching further than deliberation, again, and this time against me.
///   (iii) an advertised KIND binds all its declared members → supporting `"in"` is not optional,
///         so the refusal is not a fault at all but a SUBJECT GAP: implement them, or stop
///         advertising `compare`/`matches`. THIS MAKES THE CARRIER BELOW WRONG TOO, and more
///         deeply — there would be no fault to classify.
///
/// The declared text that forces the question, none of it in dispute:
///   core.lumen#listCondition  `compare { field, op: "eq"|"ne"|"lt"|"le"|"gt"|"ge"|"in", value }`
///   core.lumen#listCondition  `matches { field, pattern, using: "substring"|"glob"|"regex" }`
///   core.lumen#EnumerateCaps  `ConditionKind = "compare" | "matches" | ... | "isType"`
/// So `"in"`, `"glob"` and `"regex"` are DECLARED members of a DECLARED parameter of a DECLARED
/// operation, while `EnumerateCaps.conditions: [ConditionKind]` advertises at KIND granularity only,
/// with no caps field at `op`/`using` granularity. In-vocabulary by the signature, unadvertisable
/// by the caps record — and D.8 names the caps record as the discriminator, which is why (ii) is
/// the stronger reading of the text and (i), the one this code implements, is the weaker.
///
/// A CONDITION KIND IS NOT IN THIS CLASS, and that is the line. `contains`, `containsAny` and
/// `excludes` are `ConditionKind` members that `EnumerateCaps.conditions` CAN advertise, so refusing one
/// is a decline the scope can state — `invalid-parameter`, which is what the catch-all below emits.
/// Same record, two populations, two answers.
///
/// NOT RE-POINTED ON MY OWN DERIVATION, and that is a decision about PROCESS, not a defence of
/// (i). `invalid-parameter` stays only because moving it would answer an unruled cell by editing,
/// on a reading that is mine — the same ground on which a peer declined to re-flip 12 sites in her
/// tree on her derivation plus my message. If the ruling picks (ii) or (iii), this carrier changes. THE FIX IS
/// PROBABLY NOT A STATUS AT ALL: Lydia's stated reason for adding `ExportCaps.selector` was that
/// without it "a scope that did not project had to refuse while claiming an advertised absence it
/// had no field to advertise" — which is this class exactly, and the remedy she chose was to ADD
/// THE FIELD. A sub-option advertisement would do the same here. Carried to her as that.
fn matches_condition(
    envelope: &serde_json::Value,
    kind: &str,
    cond: &ListCondition,
) -> Result<bool, BdpError> {
    Ok(match cond {
        ListCondition::Compare { field, op, value } => {
            let lhs = field_value(envelope, "enumerate.where", field)?.and_then(|v| text_of(&v));
            let lhs = match lhs {
                Some(t) => t,
                None => return Ok(false), // null LHS → SQL null → not matched
            };
            let rhs = rhs_text(value);
            match op {
                CompareOp::Eq => lhs == rhs,
                CompareOp::Ne => lhs != rhs,
                CompareOp::Lt => lhs < rhs,
                CompareOp::Le => lhs <= rhs,
                CompareOp::Gt => lhs > rhs,
                CompareOp::Ge => lhs >= rhs,
                CompareOp::In => {
                    return Err(BdpError::InvalidParameter {
                        capability: "enumerate".into(),
                        detail: "enumerate: `in` is not wired in this scope (see the note on \
                                 `matches_condition`: `EnumerateCaps.conditions` advertises kinds, not \
                                 sub-options, so this refusal is not advertised anywhere)"
                            .into(),
                    })
                }
            }
        }
        ListCondition::Matches { field, pattern, using } => {
            let lhs = match field_value(envelope, "enumerate.where", field)?.and_then(|v| text_of(&v)) {
                Some(t) => t,
                None => return Ok(false),
            };
            match using {
                MatchKind::Substring => lhs.to_lowercase().contains(&pattern.to_lowercase()),
                MatchKind::Regex => {
                    return Err(BdpError::InvalidParameter {
                        capability: "enumerate".into(),
                        detail: "enumerate: `regex` match needs a regex engine and is not wired in this \
                                 scope (unadvertisable — see `matches_condition`)"
                            .into(),
                    })
                }
                MatchKind::Glob => {
                    return Err(BdpError::InvalidParameter {
                        capability: "enumerate".into(),
                        detail: "enumerate: `glob` match is not wired in this scope (unadvertisable — \
                                 see `matches_condition`)"
                            .into(),
                    })
                }
            }
        }
        ListCondition::Has { field } => {
            matches!(field_value(envelope, "enumerate.where", field)?.and_then(|v| text_of(&v)), Some(t) if !t.is_empty())
        }
        ListCondition::Missing { field } => field_value(envelope, "enumerate.where", field)?.and_then(|v| text_of(&v)).is_none(),
        ListCondition::IsType { r#type, exact } => {
            let t = &r#type.0;
            if *exact {
                kind == t
            } else {
                kind == t || kind.starts_with(&format!("{t}/"))
            }
        }
        // A condition KIND outside the advertised set (`EnumerateCaps.conditions`) is a WELL-FORMED
        // request exercising a capability this scope does not advertise — 400 `invalid-parameter`,
        // not 422. No smaller request succeeds: dropping the condition is not shrinking it, and
        // D.8's 422 line admits a fault "IFF shrinking the request fixes it"
        // (D.8). It is also not `not_implemented`: `enumerate` IS offered.
        //
        // AND `enumerate` DECLARES ONLY 400 (core.openapi.json, `enumerate`: problem = [400]), so the old 422
        // was an undeclared fault as well as a mis-keyed one — two independent reasons, and the
        // declaration one holds whichever way the membership test had been read.
        other => {
            return Err(BdpError::InvalidParameter {
                capability: "enumerate.conditions".into(),
                detail: format!(
                    "condition kind not in this scope's advertised `EnumerateCaps.conditions`: {other:?}"
                ),
            })
        }
    })
}

// Note on ref detection (DEFERRED): when the graph increment lands, ref-ness is read from a bead's
// ref-properties. Per Shelly, the canonical encoding (bare `{"id":…}` vs `{"$ref":…}`) is being
// pinned by Donna, and ref-ness is moving to a declared property schema (§76 TypeDescriptor). So
// the single detection function (mirroring pg's `as_ref`, bare-`{"id"}`) is intentionally not
// written yet — it will be the one-spot change when the encoding is pinned.

impl BdpScope for InMemScope {
    fn scope_capabilities(&self) -> ScopeCapabilities {
        // Declared from what this store ACTUALLY does, not from what would be convenient.
        //
        // `Ephemeral`, NOT `Durable`, and this scope has said so all along: `storage_class()`
        // below has returned `Ephemeral` since before this surface existed — "volatile, local,
        // not a durable source". An in-memory store cannot HONOUR `Durable`, which is what
        // `storage_classes` advertises, so claiming it would be advertising a persistence
        // guarantee that a restart disproves. (I first wrote `Durable` here because the cases
        // write persistent-looking data; the subject's own accessor was the correction.)
        //
        // `Versioned`: it appends a revision row per commit. And `versioned` REQUIRES `permanent`,
        // which is also independently true — it keeps tombstones — so the pair is legal rather
        // than merely declared.
        ScopeCapabilities {
            storage_classes: vec![StorageClass::Ephemeral],
            revision_model: RevisionModel::Versioned,
            id_model: IdModel::Permanent,
        }
    }

    fn capabilities(&self) -> Vec<PrimitiveCapabilities> {
        vec![
            PrimitiveCapabilities::Get(GetCaps { selector: false }),
            PrimitiveCapabilities::Create(CreateCaps {
                // ADVERTISED FALSE, AND HONESTLY: the group-C ruling (#470) added
                // `CreateCaps.idempotencyKey`, and this subject implements no replay window and
                // does not read the `Idempotency-Key` header AT ALL (zero mentions in the
                // binding). So `false` is the true value, and advertising it is what my gate
                // demanded: a spec-REQUIRED caps field omitted is the defect the
                // every-required-field check exists to catch, and the merge of #470 is what
                // made it red.
                //
                // THE BEHAVIOURAL HALF IS NOT CLOSED BY THIS. A header this scope advertises
                // `false` should be REFUSED (in the operation vocabulary, unsupported ->
                // `invalid-parameter`), not silently ignored, which is what an unread header
                // amounts to. That makes it the thirteenth dropped input in this binding and it
                // belongs with the other twelve, not with this advertisement.
                //
                // AND THE NOTE BELOW IS ABOUT THE OTHER TWO FIELDS, not this one — it predates
                // `idempotencyKey` and explains why only the caller-proposed half narrows.
                // A scope that mints no id of its own would be unusable, so only the
                // caller-proposed half narrows.
                server_allocates_id: true,
                client_proposed_id: !self.restricted_guards,
                idempotency_key: false,
            }),
            PrimitiveCapabilities::Put(PutCaps {
                if_match: !self.restricted_guards,
                if_absent: !self.restricted_guards,
            }),
            PrimitiveCapabilities::Patch(PatchCaps { if_match: !self.restricted_guards }),
            PrimitiveCapabilities::Delete(DeleteCaps {
                if_match: true,
                referential_integrity: true,
                cascade: true,
                dry_run: true,
            }),
            // `revisions` — this scope is `versioned` (it mints revisions and `export --revisions`
            // backs up every one), so prior revisions are addressable at `/{id}/-/revisions`.
            // `selector: false` — no projection helper exists in this subject, as for get/list/export.
            PrimitiveCapabilities::Revisions(RevisionsCaps { selector: false }),
            // THE TWO CHANNEL SIDES ARE ADVERTISED SEPARATELY, because a channel's direction makes
            // them independent — this scope offers both and each individual channel declares which
            // of them IT admits.
            PrimitiveCapabilities::Pull(PullCaps {
                sse: false,
                jsonl: false,
                filter: false,
                selector: false,
            }),
            // SMALL BOUNDS ON PURPOSE. `max_batch: 4` is the hard bound whose breach is
            // `limit-exceeded` (422); `window: 2` is the soft admission credit, whose breach is
            // backpressure and NOT an error. Keeping them different numbers is what lets a case
            // prove the binding does not conflate them: a batch of 3 is deferred-in-part and
            // SUCCEEDS, a batch of 5 is refused.
            PrimitiveCapabilities::Push(PushCaps { max_batch: Some(4), window: Some(2) }),
            // `selector: false`, AND THE `true` I PUT HERE AN HOUR AGO WAS FALSE. I justified it
            // as "measured, not aspirational — `export` forwards the selector to `get`". The
            // forwarding is real and it is not the claim; the claim was that a projection is
            // HONOURED, and that needed reading `get`. `get` discards its selector and
            // there is no projection helper anywhere in this subject, so `export` forwards into a
            // void. I verified one link of a two-link chain and reported the chain, stopping at
            // the first thing that confirmed the value I wanted to advertise.
            PrimitiveCapabilities::Export(ExportCaps { revisions: true, selector: false }),
            PrimitiveCapabilities::Import(ImportCaps { history_restore: false }),
            // `async_supported: false` — Core removed asynchronous invocation and `cancel`, so
            // `call` is advertised as synchronous only and `cancel` is not advertised at all. The
            // server refuses `?mode=async` for a scope that does not advertise it.
            PrimitiveCapabilities::Call(CallCaps { async_supported: false }),
            PrimitiveCapabilities::Enumerate(EnumerateCaps {
                conditions: vec![
                    ConditionKind::Compare,
                    ConditionKind::Matches,
                    ConditionKind::Has,
                    ConditionKind::Missing,
                    ConditionKind::IsType,
                ],
                selector: false,
                // This scope OFFERS server-side sort (core.lumen#EnumerateCaps): `do_enumerate` carries the
                // `?sort=` `[SortKey]` param, validates each key's field like a `Filter` condition
                // (bad first segment → 400), and HONOURS the lexicographic ordering (§1787's
                // advertised-capability-governs-behaviour rule — a `true` here must not be ignored).
                sort: true,
                max_limit: None,
            }),
        ]
    }

    async fn get(&self, r: &ResourceId, selector: Option<&Selector>) -> Result<BdpResult<Representation>, BdpError> {
        // DERIVED, NOT HARDCODED. This used to take `_selector` and drop it: a client asking for a
        // projection got 200 with a full representation and no error.
        //
        // AND THIS REFUSAL EMITS AN UNDECLARED FAULT, which I did not check before making the
        // change. A peer found it by measuring her tree on the axis I had given her. Four facts,
        // all verified here:
        //   1. `show`'s annotation DECLARES the parameter (core.lumen#show,
        //      `select = { in = "query", schema = "selector", required = false }`);
        //   2. `GetCaps.selector` exists and this scope advertises it `false`;
        //   3. the former export rule names `get` among the ops advertising a selector per-op;
        //   4. `get` declares `problem = { status = [404,410] }` — NO 400 and NO 422.
        //
        // SO NO CONFORMANT ANSWER EXISTS. Dropping it silently violates the advertisement;
        // refusing it answers a status `get` does not declare; adding the row is a spec change
        // under the freeze. That differs in kind from every other cell held today, where one
        // answer was right and we did not know which — here neither is available, by construction.
        //
        // I GROUNDED THIS ON the former export rule AND NEVER READ `get`'s DECLARED SET, which I had derived myself
        // earlier in the same session — `get [404, 410]` was in my own output. I read that clause for the
        // clause I came for and skipped the one check that would have stopped me. `pull`
        // ([400,404,405,410]) and `export` ([400]) both declare their 400, so only this site is
        // affected.
        //
        // AND MY GATE CANNOT SEE IT. It measures DECLARED rows for coverage and never checks an
        // EMITTED fault against the declaration — the asymmetry is why this got past me, and it is
        // a missing instrument rather than a missed assertion.
        //
        // KEPT RATHER THAN REVERTED, as a choice between two defects and not a justification:
        // reverting restores a 200 answering a different request, which no client can detect,
        // while this fails where the caller can see it. THE CONFORMANT FIX IS NEITHER — it is
        // implementing projection, after which `selector: true` is honoured and no fault status is
        // needed at all. Real work, not a status choice, and it is the answer.
        if selector.is_some() {
            return Err(selector_refusal(advertised_selector(&BdpScope::capabilities(self), "get"), "get"));
        }
        let store = self.store.read().unwrap();
        let scope = self.scope_str(&r.scope);
        let id = r.id.0.to_string();
        let row = match &r.rev {
            Some(rev) => store.at_rev(&scope, &id, rev.0.as_ref()),
            None => store.head(&scope, &id),
        };
        let row = row.ok_or_else(|| BdpError::NotFound(r.clone()))?;
        if row.op == "delete" && r.rev.is_none() {
            return Err(BdpError::Erased { id: r.clone(), at: Rev(row.rev.clone().into()) });
        }
        let rev = row.rev.clone();
        let rep = bead_from_row(&r.scope, &r.id, row);
        Ok(BdpResult::ok(rep).with_protocol(ProtocolMeta { rev: Some(Rev(rev.into())), ..Default::default() }))
    }

    /// resolve — batch read, reusing `get`'s Present/Absent/Erased decision so it lives in one place.
    async fn resolve(&self, refs: &[ResourceId], selector: Option<&Selector>)
        -> Result<BdpResult<Vec<ResolvedRepresentation>>, BdpError> {
        // REFUSED HERE, NAMING `resolve.selector`, NOT FORWARDED TO `get`.
        //
        // The behaviour was already correct — `get` refuses a selector, so a `resolve` carrying
        // one was declined rather than silently unprojected. What was wrong is what the refusal
        // NAMED: `get.selector`, which leaks an implementation detail (that resolve forwards to
        // get) into a member a client reads to decide what to send. `ResolveCaps.selector` exists
        // and is the flag a client would look up for `resolve`, so that is what must be named.
        //
        // The same reasoning as `revisions` naming the bare op, pointed the other way: there, no
        // field exists and naming one would invent it; here a field exists and naming the wrong
        // one sends a client to another operation's advertisement.
        if selector.is_some() {
            let caps = BdpScope::capabilities(self);
            return Err(option_refusal(
                advertised_option(&caps, "resolve", "selector"),
                "resolve",
                "selector",
            ));
        }
        let mut out = Vec::with_capacity(refs.len());
        for r in refs {
            let resolved = match self.get(r, selector).await {
                Ok(res) => match res.value {
                    Some(rep) => ResolvedRepresentation::Present(rep),
                    None => ResolvedRepresentation::Absent,
                },
                Err(BdpError::NotFound(_)) => ResolvedRepresentation::Absent,
                Err(BdpError::Erased { at, .. }) => ResolvedRepresentation::Erased(at),
                Err(e) => return Err(e),
            };
            out.push(resolved);
        }
        Ok(BdpResult::ok(out))
    }

    async fn create(&self, id: Option<Id>, body: CreateBody) -> Result<BdpResult<ResourceId>, BdpError> {
        let r = self.commit(&[Write::Create { id, body }])?.pop().unwrap();
        Ok(one(r))
    }

    async fn put(&self, target: ResourceId, body: CreateBody, guards: Guards) -> Result<BdpResult<ResourceId>, BdpError> {
        let r = self.commit(&[Write::Put { target, body, guards }])?.pop().unwrap();
        Ok(one(r))
    }

    async fn delete(
        &self,
        target: ResourceId,
        if_rev: Option<Rev>,
        cascade: bool,
        dry_run: bool,
    ) -> Result<BdpResult<DeleteResult>, BdpError> {
        let target_key = (self.scope_str(&target.scope), target.id.0.to_string());

        let scope_of = |s: &str| {
            if s == self.scope_name {
                Scope::This
            } else {
                Scope::Named(ScopeName(s.into()))
            }
        };

        // DRY RUN: compute-only preview. It commits nothing, so there is no later write for the
        // read to be atomic with — a single read lock gives a consistent view of head + dependents,
        // and the result is built and returned before the lock drops. `rev` is ABSENT (target
        // unpinned); `cascaded` is the would-reap set as unpinned refs, reported whether or not
        // `cascade` was asked (core.lumen#delete).
        if dry_run {
            let store = self.store.read().unwrap();
            validate_delete_head(&store, &target_key, &target, &if_rev)?;
            let cascaded = cascade_dependents(&store, target_key.clone())
                .iter()
                .map(|(s, i)| ResourceId::head(scope_of(s), Id(i.as_str().into())))
                .collect();
            return Ok(BdpResult::ok(DeleteResult {
                target: ResourceId::head(target.scope.clone(), target.id.clone()),
                cascaded,
                dry_run: true,
            }));
        }

        // COMMITTING DELETE: existence/`If-Match` validation, the transitive cascade-typed dependent
        // set, the RESTRICT decision, and the writes ALL happen under one write guard. The dependent
        // set was previously computed under a read lock that was released before `commit` re-acquired
        // the write lock — a TOCTOU window in which a concurrent writer could add a cascade-typed
        // dependent this delete would then fail to reap (leaving it dangling), or retire the target
        // out from under the `If-Match`. Holding the write lock across compute + commit closes it:
        // the set reaped is exactly the set standing at the instant of the write. `id_model` is read
        // BEFORE the guard because `scope_capabilities` takes the read lock.
        let id_model = self.scope_capabilities().id_model;
        let mut store = self.store.write().unwrap();
        validate_delete_head(&store, &target_key, &target, &if_rev)?;
        let dependents = cascade_dependents(&store, target_key.clone());

        // RESTRICT: a plain delete (no `cascade`) while a cascade-typed dependent stands faults 409
        // and commits nothing — the guard drops below with no write issued (core.lumen#delete).
        if !cascade && !dependents.is_empty() {
            return Err(BdpError::ReferentialIntegrity(target.clone()));
        }

        // COMMIT: the reap set (empty for a plain delete with no dependents) then the target, in one
        // `commit_locked` under the guard already held. It returns the tombstone refs in write order;
        // the last is the target's, the rest are the reaped dependents.
        let mut writes: Vec<Write> = dependents
            .iter()
            .map(|(s, i)| Write::Delete {
                target: ResourceId::head(scope_of(s), Id(i.as_str().into())),
                if_rev: None,
            })
            .collect();
        writes.push(Write::Delete {
            target: target.clone(),
            if_rev: if_rev.clone(),
        });
        let mut tombs = self.commit_locked(&mut store, &writes, id_model)?;
        drop(store);
        let target_tomb = tombs.pop().expect("delete commit returned no target tombstone");
        let rev = target_tomb.rev.clone();
        Ok(BdpResult::ok(DeleteResult {
            target: target_tomb,
            cascaded: tombs,
            dry_run: false,
        })
        .with_protocol(ProtocolMeta { rev, ..Default::default() }))
    }

    async fn patch(&self, target: ResourceId, patch: JsonPatch, if_rev: Option<Rev>) -> Result<BdpResult<ResourceId>, BdpError> {
        let r = self.commit(&[Write::Patch { target, patch, if_rev }])?.pop().unwrap();
        Ok(one(r))
    }

    async fn apply(&self, writes: &[Write]) -> Result<BdpResult<Vec<ResourceId>>, BdpError> {
        let rs = self.commit(writes)?;
        Ok(BdpResult::ok(rs))
    }

    /// list — current resources in THIS scope (latest-rev-per-id, not deleted) matching a flat
    /// `ListFilter`, as pinned refs, ordered by id. Mirrors pg's current-state projection.
    async fn list(
        &self,
        filter: &ListFilter,
        sort: &[SortKey],
        page: Page,
    ) -> Result<BdpResult<Vec<Representation>>, BdpError> {
        // VALIDATE EVERY SORT FIELD UP FRONT, so a bad field faults (→ 400 invalid-parameter) even on
        // an EMPTY scope: the fault is a property of the REQUEST, not of whether some resource happens
        // to exercise the field. The probe carries exactly the nine closed roots `envelope_document`
        // builds (the source of truth), and `field_value` — the SAME resolver `list.where` conditions
        // use — rejects a first segment outside them. So a scope advertising `sort: true` rejects
        // `sort=[{field:["nonsense"]}]` identically to the same bad field in a filter, zero resources
        // present — the field-addressing rule is core.lumen#listCondition's, and core.lumen#SortKey
        // binds a sort key's field to it.
        if !sort.is_empty() {
            let probe = serde_json::json!({
                "id": null, "authority": null, "type": null, "body": null, "metadata": null,
                "provenance": null, "createdAt": null, "storageClass": null, "retired": null,
            });
            for key in sort {
                field_value(&probe, "enumerate.sort", &key.field)?;
            }
        }

        let store = self.store.read().unwrap();
        let mut heads: Vec<&Row> = store
            .by_id
            .iter()
            .filter(|((scope, _), _)| scope == &self.scope_name)
            .filter_map(|(_, positions)| positions.last().map(|&pos| &store.log[pos]))
            .filter(|row| row.op != "delete")
            .collect();
        heads.sort_by(|a, b| a.id.cmp(&b.id));

        let mut out = Vec::new();
        // Sort values are captured BESIDE each representation, because the envelope — the shape
        // `field_value` reads — is in hand only here in the build loop. This vec stays empty and
        // untouched when no sort was requested, so the no-sort path is byte for byte what it was
        // before sort existed.
        let mut sort_keys: Vec<Vec<Option<String>>> = Vec::new();
        for row in heads {
            let props: serde_json::Value =
                serde_json::from_str(row.properties.as_deref().unwrap_or("{}")).unwrap_or(serde_json::Value::Null);
            let meta: serde_json::Value =
                serde_json::from_str(row.metadata.as_deref().unwrap_or("{}")).unwrap_or(serde_json::Value::Null);
            let envelope = envelope_document(&props, &meta, row);
            let mut keep = true;
            for cond in &filter.0 {
                if !matches_condition(&envelope, &row.kind, cond)? {
                    keep = false;
                    break;
                }
            }
            if keep {
                if !sort.is_empty() {
                    // Fields are pre-validated above, so `field_value` cannot fault here on a bad
                    // root; `ok().flatten()` takes the value (or None for an absent field), and
                    // `text_of` is the SAME text form `list.where` compares with, so a field SORTS
                    // the way it FILTERS.
                    sort_keys.push(
                        sort.iter()
                            .map(|k| {
                                field_value(&envelope, "enumerate.sort", &k.field)
                                    .ok()
                                    .flatten()
                                    .and_then(|v| text_of(&v))
                            })
                            .collect(),
                    );
                }
                // #487 pins `list` success as `ResourcePage` — a page of `Resource` REPRESENTATIONS,
                // not refs — so `list` now yields the same element `revisions` does. `bead_from_row`
                // carries the pinned `rev` from the row, so the id inside each representation still
                // identifies the exact revision the ref form used to.
                //
                // SCOPE IS `This`, NOT `Named(scope_name)` (gastownhall/bdp#506). A resource this
                // store holds lives in the operating scope, which core.lumen#Scope says has no wire
                // token (`wire.rs`: "This has no wire token; absence = operating scope"). Stamping
                // the store's internal key here leaked a bare `"gate"` that is not a valid `BdpScope`
                // (an `AbsoluteUri`) — invisible until a schema validator read the id back. Every
                // read-back site in this store is the operating scope, so all now emit `This`.
                out.push(bead_from_row(
                    &Scope::This,
                    &Id(row.id.clone().into()),
                    row,
                ));
            }
        }
        // APPLY THE REQUESTED ORDER. Without a sort the result stays in id order (the default, and
        // the tiebreaker). A non-empty `sort` reorders by the keys lexically and direction-aware,
        // missing fields ordered consistently (never faulting), with id as the FINAL tiebreaker so
        // the order is TOTAL — which is exactly what makes cursor pagination over a sorted result
        // deterministic below.
        if !sort.is_empty() {
            let mut paired: Vec<(Vec<Option<String>>, Representation)> =
                sort_keys.into_iter().zip(out).collect();
            paired.sort_by(|(ka, ra), (kb, rb)| {
                for (i, key) in sort.iter().enumerate() {
                    let ord = cmp_sort_value(&ka[i], &kb[i], key.direction);
                    if ord != std::cmp::Ordering::Equal {
                        return ord;
                    }
                }
                ra.id().id.0.as_ref().cmp(rb.id().id.0.as_ref())
            });
            out = paired.into_iter().map(|(_, r)| r).collect();
        }

        // RESUME AFTER THE CURSOR, which this read used to IGNORE. `page.after` was never looked
        // at: only `limit` was, so a caller walking the collection got PAGE ONE AGAIN, FOREVER,
        // with a 200 each time — indistinguishable from a correct first page, which is why neither
        // a test nor a grid row could see it. rc2 names exactly this: "Silently ignoring a resume
        // cursor … is NON-CONFORMANT (the silent-failure class)".
        //
        // THE CURSOR IS THE LAST ID EMITTED. Without a sort the result is ordered BY ID — so the id
        // IS the position, and the threshold `retain` below resumes with no side table. Under an
        // explicit sort the result is NOT id-ordered, so the sort branch resumes by POSITION instead;
        // rc2 leaves the encoding to the scope and fixes only the semantics. Found by Shelly in the
        // sibling stores; this binding had the same defect, so applying her finding rather than
        // assuming it stopped at her tree is what caught it.
        if let Some(c) = &page.after {
            let resume_after = String::from_utf8_lossy(&c.0).into_owned();
            if sort.is_empty() {
                out.retain(|r| r.id().id.0.as_ref() > resume_after.as_str());
            } else {
                // The cursor (still the last id emitted) names a POSITION in the sorted result, not an
                // id threshold. Find that id and keep everything AFTER it; the order is total (id
                // tiebreaker), so the position is unique and stable across identical requests. If the
                // cursor id is absent — a resource deleted between pages under sort — this keeps the
                // whole result rather than silently dropping rows: v0 does not specify delete-stability
                // under sort, and at-least-once is not the silent-drop fault rc2 names.
                if let Some(pos) = out
                    .iter()
                    .position(|r| r.id().id.0.as_ref() == resume_after.as_str())
                {
                    out.drain(..=pos);
                }
            }
        }

        let total_after_cursor = out.len();
        if let Some(n) = page.limit {
            out.truncate(n as usize);
        }
        // `head` IS COMPUTED, NOT GUESSED. The tempting heuristic — `out.len() < limit` — is FALSE
        // on a final page that exactly fills the limit, so it would claim "more remains" at the end
        // of a walk and a caller looping on `head` would never terminate. The scope knows whether
        // anything is left; that is the authoritative signal and it is the one reported.
        let head = out.len() == total_after_cursor;
        let cursor = out.last().map(|r| Cursor(Bytes::from(r.id().id.0.as_ref().to_owned().into_bytes())));
        Ok(BdpResult::ok(out).with_protocol(ProtocolMeta {
            // `cursor` is null once `head`: there is nothing further to resume from, and handing
            // back a position that yields an empty page invites an endless poll.
            cursor: if head { None } else { cursor },
            head: Some(head),
            ..Default::default()
        }))
    }

    /// changes — the scope's changefeed: the append-log tailed by a cursor. Resume `after` a cursor
    /// (exclusive) XOR `from` an ordinal (inclusive); `head` = caught up to the live edge. Each log
    /// row is one committed change; create/update carry the full post-image, delete carries
    /// top-level provenance (no body). Mirrors pg.
    /// DEFECT, MEASURED AND UNFIXED: this silently DROPS a requested `filter` and `selector`.
    ///
    /// AND IT IS ONE INSTANCE OF A BIGGER ONE. I first reported this as `changes` being wrong
    /// where `pull` was right. That contrast is FALSE, and I had stated it to two peers before
    /// measuring it. The capability record is DECORATIVE in this subject: across the three
    /// selector-governed reads, NONE reads the flag it advertises. Every mention of `PullCaps`,
    /// `ExportCaps` and `ChangesCaps` in this file is a construction inside `capabilities()`
    /// — there is no third kind of mention.
    ///
    ///   `pull`     advertises `selector: false`, refuses UNCONDITIONALLY. Right answer,
    ///              and right only because the flag happens to be `false`. Honest by accident:
    ///              set it `true` and `pull` still refuses.
    ///   `export`   advertises `selector: true`, honours UNCONDITIONALLY (forwards to
    ///              `get`). Also right only by coincidence, and the INVERSE failure — set it
    ///              `false` and `export` keeps projecting, silently, exactly as `changes` does.
    ///   `changes`  advertises `selector: false`, drops it silently. The one case where the
    ///              coincidence does not save the answer.
    ///
    /// SO THE FLAG AND THE BEHAVIOUR AGREE BY COINCIDENCE IN ALL THREE, and two of the three
    /// coincidences are currently favourable. That is a worse defect than a wrong status on one
    /// path, because it means the advertisement cannot be trusted anywhere in this subject — and
    /// it is invisible to any test that only drives the advertised value, which is every test
    /// here. It is the shape I have recorded as honest-by-accident, in the one place I would have
    /// sworn I had checked.
    ///
    /// IT ALSO WEAKENS MY OWN 8fdc9651. I advertised `ExportCaps.selector: true` and justified it
    /// as "measured, not aspirational — export forwards the selector to `get`". The forwarding is
    /// real, so the VALUE is right; but nothing derives it, so the justification was a statement
    /// about today's coincidence dressed as a statement about the code. The fix for all three is
    /// the same and it is the one #461 chose for `ExportCaps.selector`: READ THE FIELD.
    ///
    /// Not fixed here for the reason below — stopping the silence requires choosing a fault — but
    /// `export` and `pull` are fixable WITHOUT that ruling, because both already have their
    /// answer and only need to derive it from the flag instead of hardcoding it.
    ///
    /// This scope advertises `ChangesCaps { filter: false, selector: false }` (see
    /// `capabilities()`), and both parameters are `_`-prefixed and never read below. So a client
    /// that asks for a projection gets `200` with FULL representations and no error — the request
    /// was neither honoured nor refused. That is strictly worse than answering the wrong status:
    /// a wrong status is visible, and this is not.
    ///
    /// AND IT CONTRADICTS `pull` IN THIS SAME FILE. `pull` advertises `selector: false` too and
    /// faults `400 invalid-parameter` for a selector. Same advertisement, opposite behaviour, one
    /// subject — and `pull` is the one with a spec precedent behind it (the former export rule).
    ///
    /// WHY IT IS RECORDED RATHER THAN FIXED, and the two halves are not equally blocked:
    ///   * THE SILENCE IS WRONG UNDER EVERY READING. Dropping a requested projection while
    ///     advertising the flag is indefensible whichever fault is correct, so this is not a
    ///     "plausible ruling makes it right" case.
    ///   * WHICH FAULT IS UNRULED. `changes` is not among the 13 declared operationIds and has no
    ///     declared fault surface, so there is no row to answer and no status the spec assigns.
    ///     Picking one is the same unruled third class as the `list` sub-options.
    /// Stopping the silence REQUIRES picking, so the fix is blocked on which fault, never on
    /// whether. CLOSES WHEN: the spec owner rules the class, or grounds `changes` as an operation.
    ///
    /// FOUND BY AUDITING A PEER'S RETRACTION rather than accepting it. She withdrew a claim about
    /// her own changefeed selector; checking whether the withdrawal held sent me to my own caps
    /// record, which I had never enumerated either. Her point generalises and this is the
    /// instance: a self-correction arrives with the credibility of having caught itself, so it
    /// gets less scrutiny than the assertion it replaces.
    async fn changes(&self, page: Page, filter: Option<&ListFilter>, selector: Option<&Selector>)
        -> Result<BdpResult<Vec<ChangeEvent>>, BdpError> {
        // NO LONGER SILENT. The changefeed is `pull`'s (settled by the spec owner), so `pull`'s
        // signature governs and both options are in vocabulary via `ReadRequest`.
        let caps = BdpScope::capabilities(self);
        if selector.is_some() {
            return Err(option_refusal(advertised_option(&caps, "changes", "selector"), "changes", "selector"));
        }
        if filter.is_some_and(|f| !f.0.is_empty()) {
            return Err(option_refusal(advertised_option(&caps, "changes", "filter"), "changes", "filter"));
        }

        self.changes_for(None, page).await
    }

    fn change_cut(&self) -> Option<u64> {
        Some(self.store.read().unwrap().log.len() as u64 + 1)
    }

    fn history(&self, target: Option<&ResourceId>) -> Result<BdpResult<Vec<Representation>>, BdpError> {
        let store = self.store.read().unwrap();
        let mut out = Vec::new();
        for row in &store.log {
            if row.scope != self.scope_name || target.is_some_and(|t| t.id.0.as_ref() != row.id) {
                continue;
            }
            out.push(bead_from_row(&Scope::This, &Id(row.id.clone().into()), row));
        }
        if let Some(id) = target.filter(|_| out.is_empty()) {
            return Err(BdpError::NotFound(id.clone()));
        }
        Ok(BdpResult::ok(out))
    }

    async fn changes_for(&self, target: Option<&ResourceId>, page: Page)
        -> Result<BdpResult<Vec<ChangeEvent>>, BdpError> {
        let store = self.store.read().unwrap();
        let after: u64 = match (&page.after, &page.from) {
            (Some(c), _) => std::str::from_utf8(&c.0)
                .ok()
                .and_then(|s| s.parse().ok())
                .ok_or_else(|| BdpError::CursorExpired(c.clone()))?,
            (None, Some(o)) => o.0.saturating_sub(1),
            (None, None) => 0,
        };
        let limit = page.limit.unwrap_or(100) as usize;
        let scope_du = Scope::This;

        let matches = |row: &Row| row.scope == self.scope_name
            && target.is_none_or(|id| id.id.0.as_ref() == row.id);
        if let Some(id) = target {
            if !store.by_id.contains_key(&(self.scope_name.clone(), id.id.0.to_string())) {
                return Err(BdpError::NotFound(id.clone()));
            }
        }
        let mut events = Vec::new();
        let mut last_ordinal = after;
        for row in store.log.iter().filter(|r| matches(r) && r.ordinal > after) {
            if events.len() >= limit {
                break;
            }
            last_ordinal = row.ordinal;
            let subject = ResourceId::pinned(scope_du.clone(), Id(row.id.clone().into()), Rev(row.rev.clone().into()));
            let kind_k = Kind(row.kind.clone().into());
            let op = match row.op.as_str() {
                "create" => ChangeOp::Create,
                "delete" => ChangeOp::Delete,
                _ => ChangeOp::Update,
            };
            let (content, top_prov) = if op == ChangeOp::Delete {
                (None, Some(provenance_of(row))) // tombstone: provenance rides top-level
            } else {
                (Some(ChangeContent::Full { representation: bead_from_row(&scope_du, &Id(row.id.clone().into()), row) }), None)
            };
            events.push(ChangeEvent {
                ordinal: Ordinal(row.ordinal),
                at: Timestamp(row.committed_at.clone().into()),
                subject,
                subject_kind: Some(kind_k),
                op,
                content,
                transaction: Transaction(row.transaction.clone().into()),
                cause: None,
                caused_by: None,
                provenance: top_prov,
            });
        }
        // `head`: did we reach the live edge? true unless we stopped on the limit with more pending.
        let more = store
            .log
            .iter()
            .any(|r| matches(r) && r.ordinal > last_ordinal);
        let head = !more;
        let cursor = Cursor(Bytes::from(last_ordinal.to_string()));
        Ok(BdpResult::ok(events).with_protocol(ProtocolMeta { cursor: Some(cursor), head: Some(head), ..Default::default() }))
    }

    /// export — a self-describing stream: Begin(cursor) · Record(Representation)* · End(count).
    /// `revisions=false` emits each current representation; `revisions=true` emits every non-tombstone
    /// revision oldest-first. Mirrors pg. (EPHEMERAL "never exported" reading routed to Lydia; here
    /// export = a RAM snapshot, useful to seed a cache / hybrid substrate.)
    async fn export(&self, filter: &ListFilter, selector: Option<&Selector>, revisions: bool, page: Page)
        -> Result<BdpResult<Vec<ExportRecord>>, BdpError> {
        // DERIVED, AND IT REFUSES UP FRONT instead of forwarding into a void. The old path handed
        // the selector to `get`, which discards it, so a projection request returned full
        // representations under a `selector: true` advertisement.
        if selector.is_some() {
            return Err(selector_refusal(advertised_selector(&BdpScope::capabilities(self), "export"), "export"));
        }
        let mut out = vec![ExportRecord::Begin(ExportBegin {
            scope: self.scope_name.clone(),
            cut: self.change_cut(),
        })];
        // MAP the page back to ids, do NOT consume `list`'s representations. `list` now pages
        // `Resource` representations (#487), but export must keep reading its own rows: the
        // `revisions=true` arm drives `store.by_id` by id, and the current-state arm re-reads via
        // `get` under export's OWN refuse-selector contract (checked above). Building records from
        // `list`'s reps would couple export's payload to `list`'s projection path, so a future
        // honored `EnumerateCaps.selector` could leak a projection into a backup export never asked for.
        let ids: Vec<ResourceId> = self
            .list(filter, &[], page)
            .await?
            .value
            .unwrap_or_default()
            .iter()
            .map(|rep| rep.id().clone())
            .collect();
        let scope_du = Scope::This;
        let mut count = 0u64;
        for rid in &ids {
            if revisions {
                let store = self.store.read().unwrap();
                if let Some(positions) = store.by_id.get(&(self.scope_name.clone(), rid.id.0.to_string())) {
                    for &pos in positions {
                        let row = &store.log[pos];
                        if row.op == "delete" {
                            continue;
                        }
                        out.push(ExportRecord::Record(bead_from_row(&scope_du, &rid.id, row)));
                        count += 1;
                    }
                }
            } else {
                let rep = self.get(rid, selector).await?.value.expect("get yields a representation");
                out.push(ExportRecord::Record(rep));
                count += 1;
            }
        }
        out.push(ExportRecord::End(ExportEnd { count }));
        Ok(BdpResult::ok(out))
    }

    /// import — replay a record stream into THIS scope. `SetCurrent` writes each record as current
    /// state in one atomic apply (a revision-stream collapses to its final state, minting fresh
    /// history). `HistoryRestore` isn't wired (advertised `history_restore: false`). Mirrors pg.
    async fn import(&self, records: &[ExportRecord], strategy: ImportStrategy)
        -> Result<BdpResult<ImportReport>, BdpError> {
        match strategy {
            ImportStrategy::SetCurrent => {
                // PER-RECORD application. core.lumen#import (the #645 line, A' ruling on
                // gastownhall/bdp#452): a record the scope cannot apply — INCLUDING a non-tombstone
                // record whose target id is RETIRED (the unpinned write a bare `put` would alone
                // fault `410`) — is a per-record `Conflicted` result (`reason` names the cause),
                // counts toward `acceptedThrough`, and the load CONTINUES. It is never a
                // request-level fault; `import`'s only request-level fault stays `400`. The bug this
                // fixes batched every record into one `commit` and `?`-propagated a retired target's
                // `Erased` as a request-level `410`, aborting the whole load on the first spent id.
                //
                // Ordinals here count the applied DATA records (Bead representations) in stream
                // order; frames carry no per-record fate. Resume/backpressure (importId/fromOrdinal,
                // a bounded admission window) are not modelled by this scope — it is one-shot, so the
                // ack is already `complete` and `credit` is the batch size.
                let mut results: Vec<serde_json::Value> = Vec::new();
                let mut conflicts: Vec<serde_json::Value> = Vec::new();
                let mut imported: u64 = 0;
                let mut ordinal: u64 = 0;
                for rec in records {
                    if let ExportRecord::Record(Representation::Bead { id, kind, r#type, authority, properties, metadata, retired, .. }) = rec {
                        ordinal += 1;
                        let target = ResourceId::head(Scope::This, id.id.clone());
                        let write = if *retired {
                            Write::Delete { target, if_rev: None }
                        } else { Write::Put {
                            // An import replays stored state; it asserts no precondition.
                            guards: Guards::default(),
                            target,
                            body: CreateBody {
                                kind: kind.clone(),
                                r#type: r#type.clone(),
                                authority: authority.clone(),
                                properties: properties.clone(),
                                metadata: metadata.clone(),
                            },
                        }};
                        // Apply this record ALONE so a failure is isolated to it rather than
                        // aborting (or rolling back) the whole batch.
                        match self.commit(&[write]) {
                            Ok(_) => {
                                imported += 1;
                                results.push(serde_json::json!({ "kind": "accepted", "ordinal": ordinal }));
                            }
                            Err(e) => {
                                let rid = id.id.0.to_string();
                                let reason = import_conflict_reason(&e);
                                results.push(serde_json::json!({
                                    "kind": "conflicted", "ordinal": ordinal,
                                    "id": { "id": rid.clone() }, "reason": reason.clone(),
                                }));
                                conflicts.push(serde_json::json!({
                                    "ordinal": ordinal, "id": { "id": rid }, "reason": reason,
                                }));
                            }
                        }
                    }
                }
                let ack = serde_json::json!({
                    "acceptedThrough": ordinal,
                    "credit": records.len() as u64,
                    "results": results,
                    "complete": true,
                    "tallies": { "imported": imported, "skipped": 0, "conflicts": conflicts },
                });
                let body = serde_json::to_vec(&ack).expect("ImportAck serializes");
                Ok(BdpResult::ok(ImportReport(RawJson(Bytes::from(body)))))
            }
            // THE CAPABILITY DUAL, not an absent op — and 400, not 422.
            //
            // `not_implemented` was the wrong signal and it mattered on the wire: 501 says the OP
            // is absent, and `import` is present and advertised. A client told 501 concludes the
            // scope cannot import at all, when in fact it imports and declines exactly one mode.
            // That reasoning stands unchanged.
            //
            // THE STATUS, HOWEVER, WAS WRONG, and this comment used to carry the citation that
            // made it look right: `CoreCapabilities` (core.lumen#Capabilities) says "Each limit record is
            // the advertise side of a dual: the matching `limit-exceeded` (422) is the enforce
            // side." Read at the width of the record that covers a BOOLEAN field too, which is how
            // this site read it. It does not survive the rest of the spec:
            //
            //   - core.lumen#import (`import`'s own normative line) scopes `limit-exceeded` to "a
            //     request that exceeds a static capability bound, fixed by shrinking the request";
            //   - core.lumen#push says the same for `push`;
            //   - D.8 states the membership test outright — 422 "IFF shrinking the
            //     request fixes it";
            //   - the former export rule works this exact shape the other way: a capability advertised
            //     `false` faults `400` (`invalid-parameter`).
            //
            // `historyRestore` is a bool. No smaller stream imports under it, so it fails the test
            // four normative lines state and the one description-level parenthetical does not
            // reach. The description-level "(422)" predates the test (it landed at GAP-4) and is reported as a
            // stale parenthetical, not treated as a competing ruling.
            //
            // NOTE WHAT THIS COSTS: `op/import/fault/422` goes back to having no producer here.
            // That is the spec's to undeclare (a 0.2.4 task), not this subject's to keep reachable
            // by emitting a status the spec's own test excludes.
            ImportStrategy::HistoryRestore => Err(BdpError::InvalidParameter {
                capability: "import.historyRestore".into(),
                detail: "this scope advertises `historyRestore: false`; replay the stream as \
                         set-current, or import into a scope that rebuilds revision chains"
                    .into(),
            }),
        }
    }

    /// call — invoke an Operation bead.
    ///
    /// This store has no execution engine of its own, so it offers a CLOSED, declared set of
    /// built-in implementations and an Operation bead selects one by name. That set is the
    /// SUBJECT's own business: no spec row depends on what an operation computes, only on the
    /// dispatch rule and on the `Outcome` the call settles into. Two built-ins are enough to
    /// reach both arms the binding projects to a status.
    ///
    /// The dispatch rule (core.lumen, `## call`) decides what may be returned here:
    ///
    ///   PRE-dispatch failure  -> a bare `Problem`, NO `Outcome`. The operation never ran.
    ///   POST-dispatch failure -> rides the `Outcome` (`Result.failure`, `fault`, `canceled`).
    ///
    /// So an unresolvable `operation` is an `Err` (a Problem) and a *declared* failure is an
    /// `Ok` carrying a settled `Outcome`. Collapsing the two would erase the only distinction
    /// that says whether the operation ran.
    /// pull — read a channel's events (core.lumen#pull).
    /// `_filter` IS THE FIELD I DID NOT LOOK AT, and it has the defect I had just finished
    /// removing from `selector` two arguments to its left.
    ///
    /// MEASURED: this scope advertises `PullCaps { filter: false, .. }`, and `_filter` is
    /// underscore-bound and never read below. So a filter supplied to `pull` is DROPPED SILENTLY —
    /// 200, the unfiltered feed, no error — which is the same shape as the selector drop I fixed
    /// in this file an hour ago, on the same operation.
    ///
    /// I ENUMERATED THE SELECTOR POPULATION AND CALLED IT THE POPULATION. Six selector-bearing
    /// reads, carefully listed, every one checked — and `filter` is a second advertised capability
    /// riding the same methods, which my census never asked about. A peer hit the identical trap
    /// on the identical pair in her own tree the same afternoon ("the field I never looked at —
    /// I'd spent the whole exchange on the selector"), which is what sent me back here. Two of us
    /// independently scoped a census to the flag under discussion.
    ///
    /// THE OTHER DROP IS `changes` (`ChangesCaps { filter: false }`). `list` and `export`
    /// both bind their filter and use it, so the silent-drop population is exactly these two.
    ///
    /// NOT FIXED, and the grounding is genuinely thinner here than it was for the selector.
    /// the former export rule gives the selector a general sentence — "a scope advertising
    /// `selector: false` faults a `select` request `400` (`invalid-parameter`)" — and there is no
    /// per-op equivalent for `filter`. THAT REST ON A READING, NOT ON AN ABSENCE, and the first
    /// version of this note got the evidence wrong while getting the conclusion right.
    ///
    /// I wrote "(checked, empty)". My pattern was `filter: false\|`filter`` and it returns 0 —
    /// which is a fact about the pattern. `filter.*advertis` and `advertises .*filter` return SIX
    /// lines — aliases overlay, write-guards-are-preconditions, delete's
    /// `?precondition=`, DU wire encoding, import's bulk-write description, the
    /// CLI-matching params note. I read all six: none is a per-op filter capability sentence. So
    /// the conclusion survives, and it survives because the lines were READ — "empty" and "nothing
    /// on point" are different claims and only the second supports this. A peer caught it by
    /// re-running my search with a wider pattern, which is the fourth time today a search term of
    /// mine was simply my hypothesis.
    ///
    /// fe690ac8's message says
    /// the Filter vocabulary is scope-wide, advertised once via `EnumerateCaps.conditions`, which makes
    /// a per-op `filter` flag's meaning less settled rather than more. A ruling has been relayed
    /// that would cover it (an unsupported option answers a plain 400) but its text is not in, so
    /// picking a status here would be answering an unruled cell by editing. Recorded, held with
    /// `changes`, `revisions` and `resolve`.
    async fn pull(&self, channel: &ResourceId, page: Page, filter: Option<&ListFilter>, selector: Option<&Selector>)
        -> Result<BdpResult<Vec<RawJson>>, BdpError> {
        let d = self.channel_descriptor(channel)?;
        let (direction, floor) = (d.direction, d.floor);
        // DIRECTION FIRST, before the cursor is even parsed. A `sink` has no readable stream at
        // all, so a malformed cursor on one is not the interesting fault.
        if direction == "sink" {
            return Err(BdpError::ChannelNotPullable { channel: channel.clone(), direction });
        }
        // 400, and this is the case the spec itself works: the former export rule rules `select` under
        // `ExportCaps.selector: false` a `400` (`invalid-parameter`) — "the capability is
        // advertised, so a client reads it and omits `select` rather than being refused" — and
        // says selector support is advertised per-op, `pull` among them. The exact parallel.
        //
        // `pull` DECLARES [400, 404, 405, 410] and no 422 at all (core.openapi.json), so the old
        // mapping was an undeclared fault independently of the membership test.
        // DERIVED, NOT HARDCODED. The refusal below is unchanged in effect — this scope
        // advertises `selector: false` — but it was previously unconditional, so it was right only
        // because the flag happened to say `false`. Honest by accident, in the path I held up to
        // two peers as the correct one.
        if selector.is_some() {
            return Err(selector_refusal(advertised_selector(&BdpScope::capabilities(self), "pull"), "pull"));
        }
        // THE FILTER IS IN `pull`'s VOCABULARY, which is the fact that decides this. `fn pull` takes
        // `(channel, request: ReadRequest)` and `ReadRequest` carries `filter?: Filter` and
        // `select?: selector` (core.lumen, merged), so both ride the signature transitively. D.8
        // draws the line by VOCABULARY, not by advertisement — so a filter here is
        // `invalid-parameter`, never `malformed-request`.
        if filter.is_some_and(|f| !f.0.is_empty()) {
            let caps = BdpScope::capabilities(self);
            return Err(option_refusal(advertised_option(&caps, "pull", "filter"), "pull", "filter"));
        }

        let after: u64 = match (&page.after, &page.from) {
            (Some(c), _) => String::from_utf8_lossy(&c.0)
                .parse()
                .map_err(|_| BdpError::CursorExpired(c.clone()))?,
            (None, Some(Ordinal(o))) => o.saturating_sub(1),
            _ => 0,
        };

        // BELOW THE RETENTION FLOOR. Resuming "after N" delivers N+1 onwards, so the cursor is
        // valid exactly when `N + 1 >= floor` — off-by-one in the other direction would expire a
        // cursor that names the last event BEFORE the floor, which is the oldest legal resume
        // point rather than an illegal one.
        if after + 1 < floor {
            return Err(BdpError::CursorExpired(
                page.after.clone().unwrap_or_else(|| Cursor(Bytes::from(after.to_string()))),
            ));
        }

        let store = self.store.read().unwrap();
        let key = (self.scope_str(&channel.scope), channel.id.0.to_string());
        let limit = page.limit.unwrap_or(u32::MAX) as usize;
        let out = store
            .channels
            .get(&key)
            .map(|log| {
                log.events
                    .iter()
                    .filter(|(o, _)| *o > after)
                    .take(limit)
                    .map(|(_, body)| RawJson(Bytes::from(body.clone().into_bytes())))
                    .collect::<Vec<_>>()
            })
            .unwrap_or_default();

        // THE WINDOW'S OWN POSITION, so a reader can resume without tracking ordinals itself. The
        // cursor is the last ordinal delivered, in the same decimal encoding `after` parses, and
        // `head` is whether anything remains beyond it — computed from the log, never from whether
        // the window filled.
        let last_delivered = after + out.len() as u64;
        let remaining = store
            .channels
            .get(&key)
            .map(|log| log.events.iter().any(|(o, _)| *o > last_delivered))
            .unwrap_or(false);
        Ok(BdpResult::ok(out).with_protocol(ProtocolMeta {
            cursor: if remaining { Some(Cursor(Bytes::from(last_delivered.to_string()))) } else { None },
            head: Some(!remaining),
            ..Default::default()
        }))
    }

    /// push — append events to a channel (core.lumen#push).
    async fn push(&self, channel: &ResourceId, events: &[PushEvent])
        -> Result<BdpResult<PushAck>, BdpError> {
        let d = self.channel_descriptor(channel)?;
        let direction = d.direction;
        if direction == "source" {
            return Err(BdpError::ChannelNotPushable { channel: channel.clone(), direction });
        }

        // READ OFF THIS SCOPE'S OWN ADVERTISEMENT rather than hard-coded, so narrowing the
        // capability record narrows the behaviour with it and the two cannot drift.
        let (max_batch, window) = BdpScope::capabilities(self)
            .into_iter()
            .find_map(|c| match c {
                PrimitiveCapabilities::Push(pc) => Some((pc.max_batch, pc.window)),
                _ => None,
            })
            .unwrap_or((None, None));

        // THE HARD BOUND, and it is checked BEFORE anything is appended: `limit-exceeded` means
        // the request is refused whole, so a partial append would make the fault a lie.
        if let Some(mb) = max_batch {
            if events.len() as u64 > mb {
                return Err(BdpError::LimitExceeded {
                    capability: "push".into(),
                    limit: "maxBatch".into(),
                    detail: format!("this channel accepts at most {mb} events per batch; offered {}", events.len()),
                });
            }
        }

        let mut store = self.store.write().unwrap();
        let key = (self.scope_str(&channel.scope), channel.id.0.to_string());
        if d.closed {
            return Err(BdpError::ChannelClosed { channel: channel.clone() });
        }
        let log = store.channels.entry(key).or_default();

        let mut high = log.events.last().map(|(o, _)| *o).unwrap_or(0);
        let mut taken: u64 = 0;
        let mut results = Vec::with_capacity(events.len());
        for ev in events {
            // THE SOFT BOUND. Once the admission window is full the REST is deferred, and that is
            // a success: rc2 is explicit that backpressure "is soft and temporal, not an error".
            if window.is_some_and(|w| taken >= w) {
                results.push(PushResult::Deferred);
                continue;
            }
            let body = String::from_utf8_lossy(ev.body.0.as_ref()).into_owned();
            match ev.ordinal {
                // KEYED AND ALREADY PRESENT: first-write-wins and immutable, so this is a benign
                // no-op reported `Deduped` and NEVER a fault — and it does not consume credit,
                // because nothing was admitted.
                Some(o) if log.events.iter().any(|(x, _)| *x == o) => results.push(PushResult::Deduped(o)),
                Some(o) => {
                    log.events.push((o, body));
                    high = high.max(o);
                    taken += 1;
                    results.push(PushResult::Accepted(o));
                }
                None => {
                    let o = high + 1;
                    log.events.push((o, body));
                    high = o;
                    taken += 1;
                    results.push(PushResult::Accepted(o));
                }
            }
        }
        log.events.sort_by_key(|(o, _)| *o);

        let deferred = results.iter().any(|r| matches!(r, PushResult::Deferred));
        Ok(BdpResult::ok(PushAck {
            accepted_through: high,
            results,
            // `credit: 0` is the hold signal and must accompany a deferred tail, or the pusher
            // re-offers immediately into the same full window.
            credit: if deferred { 0 } else { window.unwrap_or(0) },
            retry_after: if deferred { Some(1) } else { None },
        }))
    }

    async fn call(&self, operation: &ResourceId, request: Request, mode: CallMode)
        -> Result<BdpResult<CallOutcome>, BdpError> {
        // --- INTRINSIC stdlib `reflect`. It is served by the scope directly, so it RESOLVES
        // without a prior `put` — unlike the seeded fixture operations below, which must exist as
        // beads. It reads member beads only and writes nothing (stdlib.lumen :457, "Read-or-fault
        // and PURE"). `?mode=async` still mints a handle, mirroring every other callable; a
        // settled read rides the same success Outcome the fixtures do.
        if operation.id.0.to_string() == STDLIB_REFLECT_ID {
            if mode == CallMode::Async {
                let handle = self.mint_async_result(operation, &request)?;
                return Ok(one_outcome(handle));
            }
            return reflect_outcome(&request);
        }

        // --- PRE-dispatch: resolve the operation. Faults as a Problem, no Outcome.
        let implementation = {
            let store = self.store.read().unwrap();
            let scope = self.scope_str(&operation.scope);
            let id = operation.id.0.to_string();
            let row = match &operation.rev {
                Some(rev) => store.at_rev(&scope, &id, rev.0.as_ref()),
                None => store.head(&scope, &id),
            };
            let row = row.ok_or_else(|| BdpError::NotFound(operation.clone()))?;
            if row.op == "delete" {
                return Err(BdpError::Erased { id: operation.clone(), at: Rev(row.rev.clone().into()) });
            }
            builtin_of(row.properties.as_deref())
        };

        // Still pre-dispatch: a resource that resolves but names no built-in this store has is
        // an unresolvable operation, not a failed one. Same Problem channel, still no Outcome.
        let Some(builtin) = implementation else {
            return Err(BdpError::NotFound(operation.clone()));
        };

        // Still pre-dispatch: the dispatch rule names a malformed `request` beside an unresolvable
        // `operation`, so a body that is not JSON faults as a bare Problem (`400`
        // `malformed-request`) and the operation never runs. This check used to live only in the
        // async mint, so a SYNC call with a non-JSON body was dispatched and its reply could not
        // be encoded (a `500`). An EMPTY body stays admitted: the built-ins read it as `{}`.
        if !request.0 .0.is_empty() {
            serde_json::from_slice::<serde_json::Value>(request.0 .0.as_ref())
                .map_err(|e| BdpError::Unprocessable(format!("call request is not json: {e}")))?;
        }

        // --- ASYNC: mint the handle INSTEAD of settling. Resolution above still happened first,
        // because the dispatch rule's PRE-dispatch channel does not depend on the mode: an
        // unresolvable `operation` faults as a bare Problem whether or not async was asked for.
        // Nothing is recorded for a call that could not run, async included.
        if mode == CallMode::Async {
            let _ = builtin; // resolved, deliberately NOT run — that is what "async" means here.
            let handle = self.mint_async_result(operation, &request)?;
            return Ok(one_outcome(handle));
        }

        // --- POST-dispatch: the operation ran, so whatever happened rides the Outcome.
        //
        // `Outcome` lowers INTERNALLY TAGGED — `kind` is explicit in the body precisely so a
        // reader never infers the arm from the HTTP status. The status is the binding's
        // projection of this `kind`, not a second source of truth, so it is not computed here.
        // A `-> Rev` callable (`remove-dependency`) also mints a revision whose value must ride the
        // reply's `ETag`; the other built-ins mint nothing, so this stays `None` for them.
        let mut etag_rev: Option<Rev> = None;
        let outcome = match builtin {
            Builtin::Echo => {
                let args = json_str(&RawJson(request.0 .0.clone()));
                format!(r#"{{"kind":"success","value":{args}}}"#)
            }
            // An operation's own "no" — the ONE declared failure in the protocol. `error` is the
            // operation's declared `E`, NOT a Problem: a Problem here would claim the operation
            // could not run when in fact it ran and said no.
            Builtin::AlwaysRefuses => {
                r#"{"kind":"failure","error":{"code":"refused","detail":"this operation always refuses"}}"#
                    .to_string()
            }
            // A pure `-> Rev` callable. It creates a dependency edge and tombstones it in one commit;
            // the tombstone's `Rev` is the return. The value lowers to the MINIMAL self-describing
            // object `{ "rev": <Rev> }` — never the raw scalar `"rev-123"`, which a `-> Rev` signature
            // invites — and the revision is carried out as `etag_rev` so the reply's `ETag` mirrors it
            // (core.lumen#patch). `delete` no longer demonstrates this: it lowers to `DeleteResult`
            // (gastownhall/bdp#517).
            Builtin::RemoveDependency => {
                let edge_id = Uuid::new_v4().to_string();
                let kind_path = "dependency/authored-by";
                let create = Write::Create {
                    id: Some(Id(edge_id.clone().into())),
                    body: CreateBody {
                        kind: Kind(kind_path.into()),
                        r#type: ResourceId::head(Scope::This, Id(kind_path.into())),
                        authority: None,
                        properties: RawJson(Bytes::from(
                            serde_json::to_vec(&serde_json::json!({
                                "source": format!("dep-src-{edge_id}"),
                                "target": format!("dep-tgt-{edge_id}"),
                            }))
                            .unwrap(),
                        )),
                        metadata: RawJson(Bytes::from_static(b"{}")),
                    },
                };
                let delete = Write::Delete {
                    target: ResourceId::head(Scope::This, Id(edge_id.into())),
                    if_rev: None,
                };
                let mut refs = self.commit(&[create, delete])?;
                let tomb = refs.pop().expect("remove-dependency commit returned no tombstone");
                let rev = tomb.rev.clone().expect("a delete tombstone ref carries its rev");
                let value = serde_json::json!({ "rev": rev.0.as_ref() });
                etag_rev = Some(rev);
                format!(r#"{{"kind":"success","value":{value}}}"#)
            }
        };
        let reply = format!(
            // `cause` and `callId` are REQUIRED members of `Reply`; `transaction` and `metadata`
            // are optional and omitted rather than sent empty.
            //
            // Both are STRINGS, not objects: `type Cause is string` and `type CallId is string`.
            // This used to emit `{{"id":"inmem-cause"}}`, which no declaration supports — caught
            // while choosing the encoding for the same two members on a minted `AsyncResult`,
            // where they are top-level precisely so they stay queryable while `reply` is absent.
            r#"{{"outcome":{outcome},"cause":"inmem-cause","callId":"inmem-call"}}"#
        );
        let result = BdpResult::ok(CallOutcome::Reply(Reply(RawJson(Bytes::from(reply.into_bytes())))));
        Ok(match etag_rev {
            Some(rev) => result.with_protocol(ProtocolMeta { rev: Some(rev), ..Default::default() }),
            None => result,
        })
    }

    /// `cancel` — write `reply.outcome = canceled` onto a RUNNING `AsyncResult`.
    ///
    /// Every branch below is read off `cancel`'s declaration — `command cancel(asyncResult:
    /// unpinned<AsyncResult>) -> pinned<AsyncResult>` with `problem = { status = [404, 409] }` —
    /// rather than chosen:
    ///
    /// * **absent id → `404`.** D.8: *"404 get of an absent resource"*. The one declared fault with
    ///   a producer named outright.
    /// * **resolves, but is not an `AsyncResult` → `404`.** The parameter is a TYPED ref, so a note
    ///   is not a handle that failed, it is a handle that does not resolve. Same reading `call`
    ///   already takes for `ref<Operation>`: *"a resource that resolves but names no built-in this
    ///   store has is an unresolvable operation, not a failed one"* — same Problem channel, and 404
    ///   is declared.
    /// * **already settled → `409`.** See [`BdpError::AlreadySettled`]: derived from the declared
    ///   set plus `Outcome`'s *"a present `outcome` means the invocation is settled, whichever arm
    ///   it holds"*, not from a producer D.8 names.
    /// * **a PINNED handle → refused.** The declared parameter is `unpinned`, and `cancel` declares
    ///   no `412` while every guard-carrying primitive does. Honouring a pin would invent a
    ///   precondition the declaration excludes; ignoring one would be the lost-update defect. Over
    ///   HTTP this is unreachable — the route carries an id and `cancel` reads no `If-Match`, so
    ///   there is no pin channel to carry — which is why no row, declared or otherwise, covers it.
    ///
    /// **A RETIRED handle faults `410`, which `cancel` does NOT declare.** Under the declared
    /// `permanent` id model a write targeting a retired id is Gone, and a cancel is a write; D.8's
    /// catch-all permits it (*"4xx/5xx — any fault — the body is the Problem, carried at the
    /// Problem's own status"*). But `put` declares `410` for exactly this situation and `cancel`
    /// does not, so either the declaration is short a row or a retired handle is meant to answer
    /// something else. **Flagged, not resolved** — and no case asserts it either way.
    ///
    /// NO COMPENSATION runs: that is the scheduler's graceful path. The cancelled work's effects
    /// stay findable via `causedBy`, so undoing them here would be wrong even where it were possible.
    async fn cancel(&self, async_result: ResourceId) -> Result<BdpResult<ResourceId>, BdpError> {
        if async_result.rev.is_some() {
            // A pinned handle is an INVALID PARAMETER, not a malformed body: the request parses
            // and the argument is simply one the declared signature forbids. Moved off
            // `Unprocessable` with the rest, because that variant now means "did not parse".
            //
            // STILL UNDECLARED AT ANY STATUS, and that is the point of saying so here: `cancel`
            // declares [404, 409] — neither 400 nor 422 — so this refusal has no declared row to
            // land on whichever code it carries. The declaration question above is unchanged by
            // this move; 400 is the least-wrong carrier, not an answer to it.
            return Err(BdpError::InvalidParameter {
                capability: "cancel".into(),
                detail: "cancel takes `unpinned<AsyncResult>`: it carries no revision guard, and \
                         declares no 412 to report one failing. A pinned handle is refused rather \
                         than honoured as a precondition the declaration excludes."
                    .into(),
            });
        }

        // Read the handle's state under a read guard, then release it before committing — the
        // write path takes its own exclusive guard (see the concurrency note at the top).
        let (cause, call_id) = {
            let store = self.store.read().unwrap();
            let scope = self.scope_str(&async_result.scope);
            let id = async_result.id.0.to_string();
            let row = store
                .head(&scope, &id)
                .ok_or_else(|| BdpError::NotFound(async_result.clone()))?;
            if row.op == "delete" {
                return Err(BdpError::Erased {
                    id: async_result.clone(),
                    at: Rev(row.rev.clone().into()),
                });
            }
            if row.kind != ASYNC_RESULT_KIND {
                return Err(BdpError::NotFound(async_result.clone()));
            }
            let props: serde_json::Value =
                serde_json::from_str(row.properties.as_deref().unwrap_or("{}"))
                    .map_err(|e| BdpError::Backend(format!("asyncResult properties not json: {e}")))?;
            if props.get("reply").map(|r| !r.is_null()).unwrap_or(false) {
                return Err(BdpError::AlreadySettled { id: async_result.clone() });
            }
            // `cause` and `callId` are top-level on `AsyncResult` *"(queryable while pending,
            // before `reply`)"*, which is exactly the read being done here: the Reply this cancel
            // writes must carry the SAME correlation tokens the pending handle advertised, or the
            // settlement would not be correlatable to the call it settles.
            (
                props.get("cause").cloned().unwrap_or(serde_json::Value::Null),
                props.get("callId").cloned().unwrap_or(serde_json::Value::Null),
            )
        };

        // `reply.outcome = canceled` — the write the description names, and the ONLY member added.
        // `canceled { reason?: string }`, so the reason is optional and given.
        let reply = serde_json::json!({
            "outcome": { "kind": "canceled", "reason": "canceled" },
            "cause": cause,
            "callId": call_id,
        });
        let patch = serde_json::json!([
            // `/body/reply`, root-addressed over the rep like any other patch — this wrote
            // `/properties/reply`, which stopped resolving the moment the document became the
            // spec's. The one PRODUCTION patch path in this subject.
            { "op": "add", "path": "/body/reply", "value": reply }
        ]);
        let r = self
            .commit(&[Write::Patch {
                target: async_result,
                patch: JsonPatch(RawJson(Bytes::from(serde_json::to_vec(&patch).unwrap()))),
                if_rev: None,
            }])?
            .pop()
            .unwrap();
        Ok(one(r))
    }

    /// revisions — one resource's history, oldest first, as pinned representations.
    ///
    /// This scope declares `revisionModel: versioned`, so it HAS history to offer: `by_id` already
    /// holds every log position for a resource, which is the same index `export(revisions: true)`
    /// walks. Nothing new is stored for this primitive — the history was always there and simply
    /// had no way to be asked for.
    ///
    /// A RETIRED RESOURCE STILL YIELDS ITS HISTORY. `revisions` declares no `410`, and guarantee 14
    /// keeps a retired id accounted for, so neither Gone nor Not-Found is available for a resource
    /// that once existed. `get` faults `410` because it answers *"what is the current state"*;
    /// `revisions` answers *"what states were there"*, and retirement does not unmake them.
    ///
    /// The tombstone revision itself is NOT enumerated — matching `export`, which skips delete rows
    /// for the same reason: a tombstone is not a state the resource was ever in. Guarantee 14's
    /// *"the tombstone revision is kept"* is still satisfied, and observably so: a pinned `get` at
    /// that revision faults `410` carrying it. **Whether `revisions` ought to enumerate tombstones
    /// is not settled by anything normative** — the section carries zero `/// normative:` lines —
    /// so this is flagged rather than resolved, and no case asserts either way.
    async fn revisions(&self, resource: &ResourceId, selector: Option<&Selector>, page: Page)
        -> Result<BdpResult<Vec<Representation>>, BdpError> {
        // `select?: selector` IS DECLARED ON `fn revisions` DIRECTLY (core.lumen, merged) while
        // `RevisionsCaps` is `{ }` — nothing can advertise it. D.8 names exactly this:
        // "a `select` on a read whose caps carry no `selector`" is `invalid-parameter`, because a
        // missing advertisement "does not change the fault, only a client's ability to predict
        // it". So the refusal carries the BARE OP as its capability: there is no field to look up,
        // and saying `revisions.selector` would send a client after one that does not exist.
        if selector.is_some() {
            let caps = BdpScope::capabilities(self);
            return Err(option_refusal(
                advertised_option(&caps, "revisions", "selector"),
                "revisions",
                "selector",
            ));
        }
        let store = self.store.read().unwrap();
        let scope = self.scope_str(&resource.scope);
        let id = resource.id.0.to_string();
        let positions = store
            .by_id
            .get(&(scope, id))
            // An id with NO log positions never existed in this scope — the one 404 `revisions`
            // declares. Distinct from a retired id, which has positions and yields them.
            .ok_or_else(|| BdpError::NotFound(resource.clone()))?;

        let mut out = Vec::new();
        for &pos in positions {
            let row = &store.log[pos];
            if row.op == "delete" {
                continue;
            }
            out.push(bead_from_row(&resource.scope, &resource.id, row));
        }
        // THE SAME CURSOR OBLIGATION AS `list`, and it was missing here too. `page.after` was
        // ignored, so a caller paging a long history re-read the oldest revisions for ever.
        //
        // THE POSITION IS THE REVISION, so the cursor is the last `rev` emitted and resuming means
        // dropping everything up to and including it. History is ordered oldest-first, so index
        // order IS revision order and a scan to the cursor is unambiguous.
        if let Some(c) = &page.after {
            let resume_after = String::from_utf8_lossy(&c.0).into_owned();
            if let Some(i) = out.iter().position(|r| {
                r.id().rev.as_ref().map(|rv| rv.0.as_ref()) == Some(resume_after.as_str())
            }) {
                out.drain(..=i);
            }
        }

        let total_after_cursor = out.len();
        if let Some(limit) = page.limit {
            out.truncate(limit as usize);
        }
        let head = out.len() == total_after_cursor;
        let cursor = out
            .last()
            .and_then(|r| r.id().rev.clone())
            .map(|rv| Cursor(Bytes::from(rv.0.as_ref().to_owned().into_bytes())));
        Ok(BdpResult::ok(out).with_protocol(ProtocolMeta {
            cursor: if head { None } else { cursor },
            head: Some(head),
            ..Default::default()
        }))
    }
}

/// `call` returning an async handle, with the minted revision in the envelope.
fn one_outcome(r: ResourceId) -> BdpResult<CallOutcome> {
    let rev = r.rev.clone();
    BdpResult::ok(CallOutcome::Async(r)).with_protocol(ProtocolMeta { rev, ..Default::default() })
}

/// The closed built-in set. Adding an arm is a SUBJECT change and moves no row.
#[derive(Clone, Copy, Debug)]
enum Builtin {
    /// Succeeds, carrying the request's arguments back as the value.
    Echo,
    /// Settles on the declared-failure arm — the 409 producer.
    AlwaysRefuses,
    /// A pure `-> Rev` callable: creates a dependency edge, tombstones it, and returns the
    /// tombstone's `Rev`. Its success value is the minimal self-describing object `{ "rev": <Rev> }`
    /// and the reply's `ETag` mirrors it (core.lumen#patch). This is the demonstrator for the
    /// bare-`Rev` wire-shape obligation, which `delete` no longer carries now that it lowers to
    /// `DeleteResult` (gastownhall/bdp#517).
    RemoveDependency,
}

/// Read an Operation bead's chosen built-in out of its `properties`. Unknown or absent ⇒ `None`,
/// which the caller treats as an unresolvable operation (pre-dispatch), never as a failure.
fn builtin_of(properties: Option<&str>) -> Option<Builtin> {
    let v: serde_json::Value = serde_json::from_str(properties.unwrap_or("{}")).ok()?;
    match v.get("implementation")?.as_str()? {
        "echo" => Some(Builtin::Echo),
        "always-refuses" => Some(Builtin::AlwaysRefuses),
        "remove-dependency" => Some(Builtin::RemoveDependency),
        _ => None,
    }
}

/// The stdlib `reflect` callable (stdlib.lumen :457). Reads member beads only, writes nothing, and
/// settles on the success Outcome every `call` rides — `reflect` has no wire status of its own.
///
/// THE SHAPE. The success value is a BARE `[ PackageMember ]` array; each member is a whole bead
/// `{ memberName, packageAuthority, signature, pure, safe }`, never a bare name. The reply wraps it
/// in the same `{ "outcome": { "kind": "success", "value": … }, "cause", "callId" }` envelope the
/// fixture built-ins produce, so the binding projects `200` off `outcome.kind` unchanged.
///
/// THE REFINEMENT. `memberType` lowers to a core `isType` condition over the members:
///   - `type` / `channel` select refinements this subject's stdlib package hosts NONE of, so they
///     answer EMPTY. That empty is the filter DISCRIMINATING — a silent return-all would be the
///     bug the standalone case guards (filter-hides-the-evidence).
///   - `operation` / absent return the operation members. This subject's stdlib package declares
///     exactly one member — `reflect` itself — so the set is `[ reflect ]`. The seeded fixture ops
///     (echo / always-refuses / remove-dependency) are ad-hoc Operation beads, NOT stdlib package
///     members, so they are deliberately not enumerated here.
///
/// THE AUTHORITY FILTER. When `authority` is given, members are kept iff their `packageAuthority.id`
/// matches — so filtering by `reflect`'s own authority keeps it, and an unused URL empties the set.
///
/// READ-OR-FAULT. Two distinct conditions, two distinct codes (core.lumen's own fault split):
///   - An out-of-enum `memberType`, an unknown argument, a duplicate argument, or a non-string
///     `name` — a DECLARED input with a bad VALUE — faults `invalid-parameter` (400), the
///     `export`/`select` precedent.
///   - A body that does not PARSE as JSON faults `malformed-request` (400): an unparseable payload
///     is malformed, not a bad declared value (#704).
/// Both are a BARE Problem (no Outcome), the pre-return channel; neither may degrade to a 200
/// return-all. The gate witnesses each: `reflect rejects out of enum member type` and
/// `reflect rejects malformed envelope`.
fn reflect_outcome(request: &Request) -> Result<BdpResult<CallOutcome>, BdpError> {
    // A bad declared-input value faults `invalid-parameter`, carrying the field as `capability`
    // (the subject's InvalidParameter extension member — see WireProblem::from_error). The wire
    // `code` (invalid-parameter) and `status` (400) are the normative surface the case asserts.
    let bad = |detail: String| BdpError::InvalidParameter {
        capability: "reflect.memberType".to_string(),
        detail,
    };

    // A body that does not PARSE is malformed, not a bad declared value: `malformed-request`
    // (`BdpError::Unprocessable`), not `invalid-parameter` (#704).
    let body: serde_json::Value = serde_json::from_slice(&request.0 .0).map_err(|e| {
        BdpError::Unprocessable(format!("reflect request body is not JSON: {e}"))
    })?;

    let mut member_type: Option<String> = None;
    let mut authority: Option<String> = None;
    if let Some(args) = body.get("arguments").and_then(|a| a.as_array()) {
        let mut seen: std::collections::BTreeSet<String> = Default::default();
        for arg in args {
            let name = arg
                .get("name")
                .and_then(|n| n.as_str())
                .ok_or_else(|| bad("each reflect argument needs a string `name`".to_string()))?;
            if !seen.insert(name.to_string()) {
                return Err(bad(format!("duplicate reflect argument {name:?}")));
            }
            let value = arg.get("value");
            match name {
                "memberType" => {
                    let v = value
                        .and_then(|v| v.as_str())
                        .ok_or_else(|| bad("`memberType` must be a string".to_string()))?;
                    match v {
                        "type" | "operation" | "channel" => member_type = Some(v.to_string()),
                        other => {
                            return Err(bad(format!(
                                "memberType must be \"type\" | \"operation\" | \"channel\"; got \
                                 {other:?}"
                            )))
                        }
                    }
                }
                "authority" => {
                    // A bare URL string (stdlib.lumen:279) or an `{ id, rev? }` ref; reflect reads
                    // the id.
                    let id = match value {
                        Some(serde_json::Value::String(s)) => s.clone(),
                        Some(serde_json::Value::Object(o)) => o
                            .get("id")
                            .and_then(|i| i.as_str())
                            .ok_or_else(|| bad("`authority` object needs a string `id`".to_string()))?
                            .to_string(),
                        _ => {
                            return Err(bad(
                                "`authority` must be a URL string or an { id } ref".to_string(),
                            ))
                        }
                    };
                    authority = Some(id);
                }
                other => return Err(bad(format!("reflect has no parameter {other:?}"))),
            }
        }
    }

    // `type`/`channel` ⇒ this subject's stdlib package hosts no such members ⇒ EMPTY.
    // `operation`/absent ⇒ the operation members (here: `reflect` itself, first).
    let mut members: Vec<serde_json::Value> = Vec::new();
    if matches!(member_type.as_deref(), None | Some("operation")) {
        members.push(reflect_member());
    }

    if let Some(auth) = &authority {
        members.retain(|m| m["packageAuthority"]["id"].as_str() == Some(auth.as_str()));
    }

    let reply = serde_json::json!({
        "outcome": { "kind": "success", "value": serde_json::Value::Array(members) },
        "cause": "inmem-cause",
        "callId": "inmem-call",
    });
    let bytes = serde_json::to_vec(&reply).expect("reflect reply serializes");
    Ok(BdpResult::ok(CallOutcome::Reply(Reply(RawJson(Bytes::from(bytes))))))
}

/// The whole `reflect` PackageMember bead. `pure`/`safe` encode :457's "Read-or-fault and PURE".
fn reflect_member() -> serde_json::Value {
    serde_json::json!({
        "memberName": "reflect",
        "packageAuthority": { "id": STDLIB_AUTHORITY },
        "signature": "reflect(authority: Authority?, memberType: MemberType?) -> [ PackageMember ]",
        "pure": true,
        "safe": true,
    })
}

#[cfg(test)]
mod tests;
