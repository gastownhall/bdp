//! Wire DTOs (serde) mirroring the BDP JSON rep at pin `b555931c`, plus conversions to/from
//! the runtime-native `bdp_primitives` types. The conversions are where trait↔wire friction
//! shows up — each awkward spot is tagged `FRICTION:` and logged in `NOTES.md`.
//!
//! DTOs live HERE, not in `bdp-primitives`: the shared trait stays free of serde/wire concerns,
//! and this crate owns the whole impedance-matching layer.

use std::sync::Arc;

use bytes::Bytes;
use serde::{Deserialize, Deserializer, Serialize, Serializer};
use serde_json::value::RawValue;

use bdp_primitives as p;

// ---- raw JSON passthrough -------------------------------------------------------

fn raw_to_value(r: &p::RawJson) -> Box<RawValue> {
    let s = std::str::from_utf8(&r.0).unwrap_or("").trim();
    let text = if s.is_empty() { "{}" } else { s };
    RawValue::from_string(text.to_string())
        .unwrap_or_else(|_| RawValue::from_string("null".to_string()).unwrap())
}

fn value_to_raw(v: &RawValue) -> p::RawJson {
    p::RawJson(Bytes::copy_from_slice(v.get().as_bytes()))
}

fn opt_raw_to_value(r: &p::RawJson) -> Option<Box<RawValue>> {
    if r.0.is_empty() {
        None
    } else {
        Some(raw_to_value(r))
    }
}

// ---- ResourceId <-> { scope?, id, rev? } ---------------------------------------

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireResourceId {
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub scope: Option<String>,
    pub id: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub rev: Option<String>,
}

impl WireResourceId {
    pub fn from_trait(r: &p::ResourceId) -> Self {
        Self {
            scope: match &r.scope {
                p::Scope::This => None, // FRICTION: `This` has no wire token; absence = operating scope
                p::Scope::Web => Some("web".to_string()),
                p::Scope::Named(n) => Some(n.0.to_string()),
            },
            id: r.id.0.to_string(),
            rev: r.rev.as_ref().map(|rv| rv.0.to_string()),
        }
    }
    pub fn to_trait(&self) -> p::ResourceId {
        p::ResourceId {
            scope: match self.scope.as_deref() {
                None => p::Scope::This,
                Some("web") => p::Scope::Web,
                Some(other) => p::Scope::Named(p::ScopeName(Arc::from(other))),
            },
            id: p::Id(Arc::from(self.id.as_str())),
            rev: self.rev.as_ref().map(|s| p::Rev(Arc::from(s.as_str()))),
        }
    }
}

// ---- DeleteResult (body of delete, 200) ----------------------------------------
//
// #515 referential-integrity. `delete`'s 200 stopped being empty: it carries a DeleteResult
// `{ rev?, cascaded: [ResourceRef], dryRun }` (core.lumen#DeleteResult, Lydia's spec shape).
//   - `rev` is the committed delete's revision (the tombstone rev), ABSENT under `dryRun` because a
//     preview commits nothing, so there is no rev to name. A reader branches on presence, never on a
//     sentinel. It MIRRORS the response `ETag` when present, the same construction `get`/`put` use.
//   - `cascaded` is the set of OTHER resources this delete reaped (cascade) or WOULD reap (dryRun) by
//     referential closure, each a `ResourceRef` (`{id, scope?}` — a reaped ref is unpinned: it names
//     the resource, not a revision of it). Empty under RESTRICT, where the delete only succeeds when
//     nothing points at the target.
//   - `dryRun` ECHOES the request mode so a caller that pipelines previews can tell a preview's result
//     from a commit's without tracking which it sent.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireDeleteResult {
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub rev: Option<String>,
    pub cascaded: Vec<WireResourceId>,
    #[serde(rename = "dryRun")]
    pub dry_run: bool,
}

impl WireDeleteResult {
    pub fn from_trait(r: &p::DeleteResult) -> Self {
        Self {
            // The committed rev rides on `target.rev`; a dry run leaves it absent (engine contract).
            rev: r.target.rev.as_ref().map(|rv| rv.0.to_string()),
            // A reaped ref names the resource by id (+ scope), unpinned — the rev it HAD is gone.
            cascaded: r.cascaded.iter().map(WireResourceId::from_trait).collect(),
            dry_run: r.dry_run,
        }
    }
    pub fn to_trait(&self) -> p::DeleteResult {
        p::DeleteResult {
            target: p::ResourceId {
                scope: p::Scope::This,
                // The target id is not carried in the body (the URL is authoritative); the client
                // fills it from the request path. Only the rev is read back here, onto a placeholder
                // id the caller overwrites. See `RemoteScope::delete`.
                id: p::Id(Arc::from("")),
                rev: self.rev.as_ref().map(|s| p::Rev(Arc::from(s.as_str()))),
            },
            cascaded: self.cascaded.iter().map(|w| w.to_trait()).collect(),
            dry_run: self.dry_run,
        }
    }
}

// ---- CreateRequest (body of create/put) ----------------------------------------

/// The body of `create` AND `put`, and the two ops must answer DIFFERENTLY about one member.
///
/// THE INPUT IS CLOSED (core.lumen#create: "`create` input is closed — an envelope member Core
/// does not define is refused, not ignored"), so `deny_unknown_fields`. Without it this accepted
/// any member silently: `{"nonsenseMember": true}` returned 201.
///
/// AND `retired` IS DECLARED HERE ONLY SO THE HANDLERS CAN DIVERGE. core.lumen#rep: "`retired` is
/// SERVICE-MANAGED — minted only by `delete`, **refused on `create` and ignored on `put`**". With
/// `deny_unknown_fields` and no field, serde would refuse it for BOTH ops — right for `create`,
/// wrong for `put`, which must IGNORE a read-only member ("so a `get` → `put` round-trip of a whole
/// representation is safe"). **serde can only answer once for both ops**, so the divergence cannot
/// live in the type: the field is admitted here, never read into the trait body, and `do_create`
/// faults on it while `do_put` drops it. Pattern taken from the cleanroom, which hit this first.
///
/// That makes the divergence a CONVENTION held by two handlers rather than an invariant, so both
/// arms are guarded — the `put`-ignores one especially, since it is the one a later refactor would
/// collapse into "refuse everywhere" with nothing failing.
#[derive(Debug, Clone, Serialize, Deserialize)]
/// CLOSEDNESS IS NOT THE ONLY EVIDENCE-DROPPING SHAPE, and the other one this type does NOT catch:
/// a DUPLICATE member. Measured 2026-11-27, both arms:
///   `{"type":"note","type":"OVERWRITTEN",...}`  -> REJECTED, `duplicate field \`type\``. serde's
///     derive catches duplicates on the ENVELOPE, so `deny_unknown_fields`' sibling guarantee holds
///     for the members named here.
///   `{...,"body":{"a":1,"a":2},...}`             -> ACCEPTED. `body` is raw, so the duplicate
///     survives the envelope parse and one value is silently dropped downstream.
/// The guarantee stops at the envelope boundary, and a resource BODY is where dropping evidence
/// costs most -- a caller sends two values for one key and is told 200. The TS estate had a test
/// for exactly this ("JSON parser refuses duplicate members rather than dropping evidence"),
/// deleted with `adbbdb20`; so this is a real gap, not a check waiting to be relocated.
/// NOT FIXED: rejecting duplicates inside a raw body changes what requests this binding accepts,
/// which is wire behaviour under the 0.2.3-rc1 freeze.
/// CLOSES WHEN: post-freeze, the raw-body parse refuses duplicate members, and a gate case pins
/// both arms (envelope AND nested) so the envelope's passing arm cannot stand in for the body's.
#[serde(deny_unknown_fields)]
pub struct WireCreateRequest {
    #[serde(rename = "type")]
    // PathString — core.lumen#WriteBody `type: PathString`, the same erased `ref<BeadType>` path as
    // `rep.type`. A `get` -> `put` round-trip of a whole representation only validates if the read
    // type and the write type are the same PathString (core.lumen#put normative), so this aligns
    // with `WireBead.r#type`.
    pub r#type: String,
    /// The optional package AUTHORITY — `authority?: PackageRef` (core.lumen#WriteBody). A WRITABLE
    /// member Core defines, so the closed-input rule does NOT refuse it (it refuses only members Core
    /// does not define); a conformant subject admits, STORES and ECHOES it so it survives a
    /// `get` -> `put` round-trip (Lydia's #495 ruling). A separate axis from the `type` PATH:
    /// authority is the package namespace the type resolves within, not the type ref. Carried as a
    /// `ResourceRef` = `{id, scope?, rev?}`.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub authority: Option<WireResourceId>,
    /// ADMITTED, NEVER A PROPOSAL CHANNEL. `id` is a representation member, so it rides a
    /// `get` -> `put` round-trip of a whole representation and must parse here; but core.lumen#rep
    /// ("`id` joins this set -- ignored on `put` (the URL is authoritative) and refused on `create`
    /// as a bare representation member") gives it the READ-ONLY treatment on both writes. The
    /// caller-proposed identity is carried by `requested_id` below, "the one proposal channel".
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub id: Option<WireResourceId>,
    /// THE PROPOSAL CHANNEL, and it is TAGGED. core.lumen#RequestedId: "A TAGGED shape so the two
    /// arms are unambiguous on the wire -- a reader branches on `kind`, never inferring from which
    /// field is present." Shape taken from the generated producer
    /// (`specs/generated/schema/core.schema.json` `$defs/RequestedId`: `{kind, value}`, both
    /// required, `additionalProperties: false`), not hand-written from the prose.
    #[serde(rename = "requestedId", skip_serializing_if = "Option::is_none", default)]
    pub requested_id: Option<WireRequestedId>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    /// THE SPEC'S NAME. core.lumen's `rep<T>`: "a domain type contributes only `body`,
    /// never a new envelope member", and `put`'s body "stays exactly the resource
    /// representation" — so the input member is `body`, not `properties`.
    #[serde(rename = "body")]
    pub properties: Option<Box<RawValue>>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub metadata: Option<Box<RawValue>>,
    /// Admitted, never honored. See the type's own note: present only so `create` and `put` can
    /// answer differently about it.
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub retired: Option<bool>,
    /// THE REST OF THE SERVICE-MANAGED SET, admitted for the same reason and no other.
    ///
    /// WITHDRAWN CITATION, left visible because the correction is worth more than the claim was.
    /// This paragraph used to ground the set-wide refusal on "core.lumen names an envelope, not a
    /// member: 'The immutable envelope (`/id`, `/provenance`, `/createdAt`, `/retired`)'". The quote
    /// is real and it is from the `patch` DESCRIPTION — a patch-scoped clause, used here for a
    /// create-time rule. I read the source wider than my question, then wrote a confident paragraph
    /// around it, and it stood as this behaviour's stated reason for days until a peer read it back
    /// to me. The spec held the refutation one grep away: `/id` is in that same envelope and IS
    /// caller-proposable at `create` via `clientProposedId`, so envelope membership cannot decide
    /// create behaviour — and this file already carved `id` out by hand, which was the tell.
    ///
    /// THE REAL GROUNDING, which reaches the same behaviour by a different route:
    /// core.lumen#rep, as corrected by the write-model ruling (#468 @18ac8796),
    /// refuses a read-only member on `create` keyed on the `serviceManaged`/`computed` ACCESS MODE,
    /// and now says so explicitly, naming `id` as the counterexample a set-wide reading would break.
    /// `retired` was declared here first and the other two were left to `deny_unknown_fields`, which
    /// refused them — the right outcome for the wrong reason, under the unregistered `bad-request`.
    /// Both paths now carry the registered code, so neither depends on a member staying undeclared:
    /// the day #454 puts them in the representation, the explicit refusal still holds.
    ///
    /// THAT JUDGEMENT IS ABOUT THESE MEMBERS, NOT ABOUT `deny_unknown_fields`, which is correct on
    /// its own grounds and stays. I had proposed replacing it with one broader rule — ignore any
    /// representation member that is not writable, so a future envelope member would be tolerated
    /// automatically instead of refused. A peer measured why that is wrong and the reason is
    /// decisive: AT THE WIRE, A FUTURE ENVELOPE MEMBER AND A TYPO OF A WRITABLE ONE ARE THE SAME
    /// BYTES. `bodyy` is an unknown field exactly as a not-yet-invented member is, so "ignore the
    /// non-writable" would accept `bodyy` silently, write nothing, and report success — a caller's
    /// whole body dropped under a `200`. That is the defect I spent the day removing elsewhere
    /// (`export` accepting `?select=` and dropping the projection), and my simplification would
    /// have reintroduced it at the most-used write path.
    ///
    /// So the rule is two rules, and they are not reducible: REFUSE unknowns (closed input, which
    /// is what this attribute does) and IGNORE the known service-managed set on `put`. The set has
    /// to be enumerated precisely because membership is what distinguishes a member from a mistake,
    /// and no shape test can recover that distinction once the bytes are the same. That is the exact trap I identified for `retired` and then guarded `retired` alone
    /// against; a peer's rule is the general form — a guard over one member of a NAMED SET is two
    /// omissions wearing one assertion.
    ///
    /// `id` IS NOW IN THIS SET, and the sentence that used to stand here is the exact claim the
    /// spec moved out from under. It read: "`id` is deliberately NOT here: it is immutable after
    /// creation but legitimately caller-proposed AT creation (\"Caller-proposed id optional\"), so
    /// the envelope's membership and `create`'s rule differ on exactly that one member." That was
    /// true of the PRE-ruling model. core.lumen#rep now says the opposite in terms: "`id` joins
    /// this set -- ignored on `put` (the URL is authoritative) and refused on `create` as a bare
    /// representation member -- because the caller-proposed identity is carried instead by
    /// `create`'s `requestedId`, the one proposal channel."
    ///
    /// SO THE EXEMPTION BECAME A SET MEMBER, NOT A SECOND RULE. The refusal is handled in
    /// `create_refusal` below rather than in this list, because it carries a different REASON
    /// string -- a writer is not told `id` is service-managed (it is not), but that the proposal
    /// rides `requestedId`. The spec is explicit that this does not narrow `clientProposedId`:
    /// "a client proposes through `requestedId`, not by forging an `id` into the representation."
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub provenance: Option<Box<RawValue>>,
    #[serde(rename = "createdAt", skip_serializing_if = "Option::is_none", default)]
    pub created_at: Option<Box<RawValue>>,
}

/// `create`'s caller-proposed identity, the TAGGED [[core.lumen#RequestedId]].
///
/// `deny_unknown_fields` mirrors the generated schema's `additionalProperties: false`, and `kind`
/// is kept as a `String` rather than an enum ON PURPOSE: an arm this binding does not support must
/// be DECLINED `400` naming it (core.lumen#create: "declines an unsupported arm `400`
/// (`invalid-parameter`) naming it, so a client discovers per-arm support only by proposing"), and
/// a serde enum would turn an unsupported-but-VALID arm into an unparseable body -- `prefix` would
/// answer `malformed-request` instead of naming the arm. The two faults are different and both land
/// on 400, so collapsing them tells a client its JSON is broken when its JSON is fine.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct WireRequestedId {
    pub kind: String,
    pub value: String,
}

/// Why a `create` input must be refused. `create`'s input is CLOSED (core.lumen#create), and the
/// two arms differ in the REASON they hand the caller, not in the `(status, code)` pair -- which is
/// why this is an enum rather than a member name.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CreateRefusal {
    /// A service-managed representation member supplied at birth: `retired`, `provenance`,
    /// `createdAt`.
    ServiceManaged(&'static str),
    /// A BARE representation `id`. The proposal rides `requestedId`.
    BareId,
}

impl WireCreateRequest {
    /// The create-time refusal, if any, IN A FIXED ORDER, and the order is load-bearing.
    ///
    /// `BareId` IS CHECKED FIRST so a stale probe FAILS LOUD rather than passing for the old
    /// reason. Every closedness case in the gate used to carry a bare `id` as inert scaffolding
    /// (seven of the nine `/-/create` calls did). With the service-managed arm first, such a probe
    /// would still see `400 invalid-parameter` -- the right pair for the wrong member -- and go on
    /// passing while testing nothing. With `BareId` first, the one case that reads the DETAIL
    /// (`the refusal must say why`) reddens and names the scaffolding. A probe must carry exactly
    /// the member it is about.
    pub fn create_refusal(&self) -> Option<CreateRefusal> {
        if self.id.is_some() {
            return Some(CreateRefusal::BareId);
        }
        for (name, present) in [
            ("retired", self.retired.is_some()),
            ("provenance", self.provenance.is_some()),
            ("createdAt", self.created_at.is_some()),
        ] {
            if present {
                return Some(CreateRefusal::ServiceManaged(name));
            }
        }
        None
    }

    pub fn from_body(id: Option<&p::Id>, body: &p::CreateBody) -> Self {
        Self {
            // 0.2.3: the wire `type` carries the PATH (the domain `kind`), a PathString
            // (core.lumen#WriteBody `type: PathString`). The domain `r#type` ref is ERASED on the
            // wire — reconstructed from the path on read — so a writer sends neither the
            // `{scope,id,rev}` ref nor the pre-0.2.3 `kind` member.
            r#type: body.kind.0.to_string(),
            // The package authority rides as a `ResourceRef`, echoed from storage on reads.
            authority: body.authority.as_ref().map(WireResourceId::from_trait),
            // THE PROPOSAL MOVED OFF `id`. A well-formed client no longer forges one: it sends the
            // tagged `requestedId` with the `exact` arm, which is what this binding's own server
            // now refuses a bare `id` in favour of. `put` passes `None` here and so sends neither.
            id: None,
            requested_id: id
                .map(|i| WireRequestedId { kind: "exact".to_string(), value: i.0.to_string() }),
            properties: opt_raw_to_value(&body.properties),
            metadata: opt_raw_to_value(&body.metadata),
            // A CLIENT NEVER SENDS IT. `retired` is service-managed: minted only by `delete`,
            // refused on `create`, ignored on `put`. It exists on this type for the server's
            // handlers to diverge on, so the client side always writes None.
            retired: None,
            provenance: None,
            created_at: None,
        }
    }
    /// The proposed id (if any) and the CreateBody.
    ///
    /// THE PROPOSAL IS READ FROM `requested_id`, NEVER FROM `id`. A bare `id` is a representation
    /// member here and is read-only on both writes (ignored on `put`, refused on `create`), so
    /// honouring it would be the forging channel core.lumen#rep closed.
    ///
    /// ONLY THE `exact` ARM LOWERS. The trait is `create(Option<Id>, CreateBody)` -- an exact id or
    /// nothing -- so there is no place for `prefix` to go, and returning `None` for it would MINT A
    /// SERVER ID while the caller believes it asked for a leaf under a prefix: a silent drop under
    /// a 201. The handlers therefore decline `prefix` `400` BEFORE calling this
    /// (core.lumen#create), and this function's `None` for a non-`exact` arm is unreachable from
    /// the HTTP surface rather than a tolerated outcome.
    pub fn into_body(self) -> (Option<p::Id>, p::CreateBody) {
        let proposed = self
            .requested_id
            .filter(|r| r.kind == "exact")
            .map(|r| p::Id(Arc::from(r.value.as_str())));
        let body = p::CreateBody {
            // `kind == type`: both derive from the single wire `type` PathString (the kind-path).
            // The ref is erased, so the domain `r#type` is reconstructed from that same path.
            kind: p::Kind(Arc::from(self.r#type.as_str())),
            r#type: p::ResourceId::head(p::Scope::This, p::Id(Arc::from(self.r#type.as_str()))),
            // The package authority is a real ref the writer supplied; preserve it (not erased).
            authority: self.authority.map(|a| a.to_trait()),
            properties: self.properties.as_deref().map(value_to_raw).unwrap_or_default(),
            metadata: self.metadata.as_deref().map(value_to_raw).unwrap_or_default(),
        };
        (proposed, body)
    }
}

// ---- Provenance -----------------------------------------------------------------

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireProvenance {
    pub principals: Vec<Box<RawValue>>,
    pub inception: String,
    #[serde(rename = "committedAt")]
    pub committed_at: String,
    #[serde(rename = "previousRevision", skip_serializing_if = "Option::is_none", default)]
    pub previous_revision: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub message: Option<String>,
}

impl WireProvenance {
    pub fn from_trait(pr: &p::Provenance) -> Self {
        Self {
            principals: pr.principals.iter().map(|pp| raw_to_value(&pp.0)).collect(),
            inception: match pr.inception {
                p::Inception::Create => "create",
                p::Inception::Import => "import",
                p::Inception::Revive => "revive",
                p::Inception::Unknown => "unknown",
            }
            .to_string(),
            committed_at: pr.committed_at.0.to_string(),
            previous_revision: pr.previous_revision.as_ref().map(|r| r.0.to_string()),
            message: pr.message.clone(),
        }
    }
    pub fn to_trait(&self) -> p::Provenance {
        p::Provenance {
            principals: self.principals.iter().map(|v| p::Principal(value_to_raw(v))).collect(),
            inception: match self.inception.as_str() {
                "create" => p::Inception::Create,
                "import" => p::Inception::Import,
                "revive" => p::Inception::Revive,
                _ => p::Inception::Unknown,
            },
            committed_at: p::Timestamp(Arc::from(self.committed_at.as_str())),
            message: self.message.clone(),
            previous_revision: self.previous_revision.as_ref().map(|s| p::Rev(Arc::from(s.as_str()))),
        }
    }
}

// ---- representation (get response: Bead | Generic) ------------------------------

#[derive(Debug, Clone)]
// FLAT on the wire, discriminated STRUCTURALLY — the spec's `rep<T>` is a flat record, not an
// envelope-tagged union, so a conformant decoder never sees a `{"Bead": …}` wrapper. Custom
// Serialize/Deserialize (below) because serde's tagged forms buffer the input and cannot round-trip
// the raw-JSON (`RawValue`) property/metadata/body members — which is what forced the external tag
// before. Serialize emits the inner struct flat; Deserialize discriminates on `contentType`
// (a Generic carries it, a Bead does not) and reparses the raw object, preserving the RawValues.
pub enum WireRepresentation {
    Bead(WireBead),
    Generic(WireGeneric),
}

impl Serialize for WireRepresentation {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        match self {
            WireRepresentation::Bead(b) => b.serialize(s),
            WireRepresentation::Generic(g) => g.serialize(s),
        }
    }
}

impl<'de> Deserialize<'de> for WireRepresentation {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        use serde::de::Error;
        // Capture the whole object's raw JSON so the RawValue members survive (the tagged forms
        // cannot), then discriminate structurally and reparse the flat object into the variant.
        let raw: Box<RawValue> = Box::<RawValue>::deserialize(d)?;
        #[derive(Deserialize)]
        struct Disc {
            #[serde(rename = "contentType")]
            content_type: Option<serde::de::IgnoredAny>,
        }
        let disc: Disc = serde_json::from_str(raw.get()).map_err(D::Error::custom)?;
        if disc.content_type.is_some() {
            serde_json::from_str::<WireGeneric>(raw.get())
                .map(WireRepresentation::Generic)
                .map_err(D::Error::custom)
        } else {
            serde_json::from_str::<WireBead>(raw.get())
                .map(WireRepresentation::Bead)
                .map_err(D::Error::custom)
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireBead {
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub retired: Option<bool>,
    // `kind` is NOT a `rep<T>` envelope member — the envelope is CLOSED (core.lumen#rep: a domain
    // type contributes only `body`, never a new envelope member), so emitting a `kind` member is
    // non-conformant. Dropped here; the trait's `kind`, if needed internally, is the type path.
    pub id: WireResourceId,
    /// `authority?` — the optional package authority (core.lumen#rep / WriteBody), echoed from the
    /// stored representation so a writer's authority survives a `get` -> `put` round-trip (Lydia #495).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub authority: Option<WireResourceId>,
    #[serde(rename = "type")]
    // PathString (core.lumen#rep: `type: PathString`) — the type ref is ERASED on the wire to its
    // path string, not emitted as the `{scope,id,rev}` ref struct. Found by the playtest cross-check:
    // the reference emitted the struct while an independent impl (`bdp-rs`) emitted the string, and
    // the gate stayed green only because no response-shape case checked `type`.
    pub r#type: String,
    #[serde(rename = "storageClass", skip_serializing_if = "Option::is_none", default)]
    pub storage_class: Option<String>,
    /// `body`, per core.lumen's closed envelope — this emitted `properties`, a member
    /// `rep<T>` does not have, while omitting the `body` it requires always be present.
    #[serde(rename = "body")]
    pub properties: Box<RawValue>,
    pub metadata: Box<RawValue>,
    pub provenance: WireProvenance,
    #[serde(rename = "createdAt")]
    pub created_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireGeneric {
    pub kind: String,
    pub id: WireResourceId,
    #[serde(rename = "contentType")]
    pub content_type: String,
    pub body: Box<RawValue>,
    pub provenance: WireProvenance,
}

impl WireRepresentation {
    pub fn from_trait(rep: &p::Representation) -> Self {
        match rep {
            p::Representation::Bead {
                id, kind, r#type: _, authority, created_at, properties, metadata, provenance, retired, storage_class,
            } => WireRepresentation::Bead(WireBead {
                retired: retired.then_some(true),
                storage_class: storage_class.map(|class| match class {
                    p::StorageClass::Ephemeral => "ephemeral",
                    p::StorageClass::Intrinsic => "intrinsic",
                    p::StorageClass::Durable => "durable",
                }.to_string()),
                id: WireResourceId::from_trait(id),
                // `authority?` echoed from the stored rep (erased type ref is NOT this — it is the
                // package namespace the writer supplied, round-tripped verbatim).
                authority: authority.as_ref().map(WireResourceId::from_trait),
                // `type` is the KIND PATH PathString (Lydia ruling: e.g. "note", slash-delimited),
                // which the trait's `kind` already carries — NOT the `BeadType:`-prefixed ref id.
                r#type: kind.0.to_string(),
                properties: raw_to_value(properties),
                metadata: raw_to_value(metadata),
                provenance: WireProvenance::from_trait(provenance),
                created_at: created_at.0.to_string(),
            }),
            p::Representation::Resource { id, content_type, body, provenance } => {
                let body_json = match body {
                    p::Body::Text(t) => RawValue::from_string(
                        serde_json::to_string(t).unwrap_or_else(|_| "\"\"".to_string()),
                    )
                    .unwrap(),
                    p::Body::Binary(b) => RawValue::from_string(
                        serde_json::to_string(&String::from_utf8_lossy(b).into_owned())
                            .unwrap_or_else(|_| "\"\"".to_string()),
                    )
                    .unwrap(),
                };
                WireRepresentation::Generic(WireGeneric {
                    kind: "generic".to_string(),
                    id: WireResourceId::from_trait(id),
                    content_type: content_type.0.to_string(),
                    body: body_json,
                    provenance: WireProvenance::from_trait(provenance),
                })
            }
            // FRICTION: `Representation` is `#[non_exhaustive]`; a variant added upstream has no
            // wire mapping until this crate learns it. The spike degrades to an empty Generic.
            other => WireRepresentation::Generic(WireGeneric {
                kind: "unknown".to_string(),
                id: WireResourceId::from_trait(other.id()),
                content_type: "application/octet-stream".to_string(),
                body: RawValue::from_string("null".to_string()).unwrap(),
                provenance: WireProvenance {
                    principals: vec![],
                    inception: "unknown".to_string(),
                    committed_at: String::new(),
                    previous_revision: None,
                    message: None,
                },
            }),
        }
    }

    pub fn to_trait(self) -> p::Representation {
        match self {
            WireRepresentation::Bead(b) => p::Representation::Bead {
                id: b.id.to_trait(),
                retired: b.retired.unwrap_or(false),
                storage_class: match b.storage_class.as_deref() {
                    Some("durable") => Some(p::StorageClass::Durable),
                    Some("ephemeral") => Some(p::StorageClass::Ephemeral),
                    Some("intrinsic") => Some(p::StorageClass::Intrinsic),
                    _ => None,
                },
                // `kind` is not on the wire (rep's envelope is closed; core.lumen#rep), so the trait's
                // `kind` is taken from the type path here. The ref is erased, so reconstruct an
                // unpinned one whose id IS that path; scope and rev are not carried on the wire.
                kind: p::Kind(Arc::from(b.r#type.as_str())),
                r#type: p::ResourceId::head(p::Scope::This, p::Id(Arc::from(b.r#type.as_str()))),
                authority: b.authority.map(|a| a.to_trait()),
                created_at: p::Timestamp(Arc::from(b.created_at.as_str())),
                properties: value_to_raw(&b.properties),
                metadata: value_to_raw(&b.metadata),
                provenance: b.provenance.to_trait(),
            },
            WireRepresentation::Generic(g) => p::Representation::Resource {
                id: g.id.to_trait(),
                content_type: p::MediaType(Arc::from(g.content_type.as_str())),
                body: p::Body::Text(g.body.get().to_string()),
                provenance: g.provenance.to_trait(),
            },
        }
    }
}

// ---- BDP-* protocol-meta headers (Lydia's provisional envelope convention) -------
// The `BdpResult` envelope splits payload (body) from protocol-meta. Lydia's scheme: protocol
// meta → `BDP-*` response headers, data → body, outcome → status. This prototypes the header
// half so the envelope actually ROUND-TRIPS (NOTES §E: previously dropped). Extends the
// appendix's existing `BDP-Cause/Provenance/Transaction/Metadata` header family.

pub fn protocol_to_headers(meta: &p::ProtocolMeta) -> Vec<(String, String)> {
    let mut h = Vec::new();
    // (a) RATIFIED: rev rides as the entity `ETag` (quoted) — rev IS an ETag by construction
    // (opaque, equality-only, = content hash), so standard HTTP caching / If-Match just works.
    // BDP-Rev is dropped as redundant. (A rev that is NOT the response entity's own would need a
    // distinct header — not hit in this spike; flagged in BINDING.md.)
    if let Some(rev) = &meta.rev {
        h.push(("ETag".into(), format!("\"{}\"", rev.0)));
    }
    if let Some(head) = meta.head {
        h.push(("BDP-Head".into(), head.to_string()));
    }
    if let Some(txn) = &meta.transaction {
        h.push(("BDP-Transaction".into(), txn.0.to_string()));
    }
    // `BDP-Cursor` RETIRED (#942): a continuation is a minted cursor URL, carried in a Page's
    // `next` or a `Link: <cursor>; rel="next"` header, which the server writes where it mints one.
    // A scope's own internal cursor never reaches the wire.
    // (b) RATIFIED: one `BDP-Warning` header line per warning (HTTP multi-value; no comma-ambiguity).
    for w in &meta.warnings {
        h.push(("BDP-Warning".into(), format!("{}: {}", w.code, w.detail)));
    }
    h
}

/// The `rel="next"` target of a `Link` header (core.lumen D.6), if there is one.
pub fn link_next(v: &str) -> Option<String> {
    v.split(',').find_map(|part| {
        let (target, params) = part.trim().split_once(';')?;
        let rel_next = params.split(';').any(|p| {
            let p = p.trim();
            p == "rel=\"next\"" || p == "rel=next"
        });
        rel_next.then(|| target.trim().trim_start_matches('<').trim_end_matches('>').to_string())
    })
}

pub fn protocol_from_headers(resp: &crate::http::HttpResponse) -> p::ProtocolMeta {
    let mut m = p::ProtocolMeta::default();
    if let Some(v) = resp.header_value("etag") {
        m.rev = Some(p::Rev(Arc::from(v.trim_matches('"'))));
    }
    if let Some(v) = resp.header_value("bdp-head") {
        m.head = v.parse().ok();
    }
    if let Some(v) = resp.header_value("bdp-transaction") {
        m.transaction = Some(p::Transaction(Arc::from(v)));
    }
    if let Some(next) = resp.header_value("link").and_then(link_next) {
        m.cursor = Some(p::Cursor(Bytes::from(next.into_bytes())));
    }
    m.warnings = resp
        .header_values("bdp-warning")
        .into_iter()
        .map(|s| {
            let (code, detail) = s.split_once(": ").unwrap_or((s, ""));
            p::Warning { code: code.to_string(), detail: detail.to_string() }
        })
        .collect();
    m
}

// ---- Write (apply write-set arm) ------------------------------------------------
// Externally tagged with the spec's arm names (bCreate/bPut/bPatch/bDelete). 1:1 with the
// trait's `Write` enum — a clean seam (NOTES §F noted this alignment).

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum WireWrite {
    #[serde(rename = "bCreate")]
    Create { draft: WireCreateRequest },
    #[serde(rename = "bPut")]
    Put {
        resource: WireResourceId,
        body: WireCreateRequest,
        // The guards must round-trip here too. A batched write inside `apply` has no request line
        // of its own, so if the wire form omitted them an `apply` would silently drop a guard —
        // the same class of defect as a server that accepts `If-Match` and ignores it.
        #[serde(rename = "ifMatch", skip_serializing_if = "Option::is_none", default)]
        if_match: Option<String>,
        #[serde(rename = "ifAbsent", default, skip_serializing_if = "std::ops::Not::not")]
        if_absent: bool,
    },
    #[serde(rename = "bPatch")]
    Patch {
        resource: WireResourceId,
        patch: Box<RawValue>,
        #[serde(rename = "ifMatch", skip_serializing_if = "Option::is_none", default)]
        if_match: Option<String>,
    },
    #[serde(rename = "bDelete")]
    Delete {
        resource: WireResourceId,
        #[serde(rename = "ifMatch", skip_serializing_if = "Option::is_none", default)]
        if_match: Option<String>,
    },
}

impl WireWrite {
    pub fn from_trait(w: &p::Write) -> Self {
        match w {
            p::Write::Create { id, body } => WireWrite::Create {
                draft: WireCreateRequest::from_body(id.as_ref(), body),
            },
            p::Write::Put { target, body, guards } => WireWrite::Put {
                resource: WireResourceId::from_trait(target),
                body: WireCreateRequest::from_body(None, body),
                if_match: guards.if_revision.as_ref().map(|r| r.0.to_string()),
                if_absent: guards.if_absent,
            },
            p::Write::Patch { target, patch, if_rev } => WireWrite::Patch {
                resource: WireResourceId::from_trait(target),
                patch: raw_to_value(&patch.0),
                if_match: if_rev.as_ref().map(|r| r.0.to_string()),
            },
            p::Write::Delete { target, if_rev } => WireWrite::Delete {
                resource: WireResourceId::from_trait(target),
                if_match: if_rev.as_ref().map(|r| r.0.to_string()),
            },
        }
    }

    pub fn into_trait(self) -> p::Write {
        match self {
            WireWrite::Create { draft } => {
                let (id, body) = draft.into_body();
                p::Write::Create { id, body }
            }
            WireWrite::Put { resource, body, if_match, if_absent } => {
                let (_id, body) = body.into_body();
                p::Write::Put {
                    target: resource.to_trait(),
                    body,
                    guards: p::Guards {
                        if_revision: if_match.map(|s| p::Rev(std::sync::Arc::from(s.as_str()))),
                        if_absent,
                        precondition: None,
                    },
                }
            }
            WireWrite::Patch { resource, patch, if_match } => p::Write::Patch {
                target: resource.to_trait(),
                patch: p::JsonPatch(value_to_raw(&patch)),
                if_rev: if_match.map(|s| p::Rev(Arc::from(s.as_str()))),
            },
            WireWrite::Delete { resource, if_match } => p::Write::Delete {
                target: resource.to_trait(),
                if_rev: if_match.map(|s| p::Rev(Arc::from(s.as_str()))),
            },
        }
    }
}

// ---- Problem (RFC 9457 error body) ----------------------------------------------

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireProblem {
    pub r#type: String,
    pub title: String,
    pub status: u16,
    pub code: String,
    pub retry: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub detail: Option<String>,
    // RFC 9457 extension members. Populated per problem type so a client can branch on the general
    // `code` yet still see the specifics (not just a prose `detail`):
    //   - `limit-exceeded`: which advertised bound (`capability`/`limit`);
    //   - `invalid-parameter`: which advertised-`false` capability refused it (`capability`; no
    //     `limit`, because there is no bound to report — that is the whole difference). The value
    //     is `<op>.<field>` when a discovery field exists to read (`pull.selector`), and the bare
    //     `<op>` when NONE does — a `list` sub-option, a `cancel` argument the signature forbids.
    //     A bare op is therefore a signal, not a shrug: it says this refusal is not advertised
    //     anywhere, which is itself the defect (see `matches_condition` in bdp-inmem);
    //   - `constraint-violation`: which constraint (`constraint` discriminator, e.g. "uniqueness"),
    //     plus `property` and the existing holder (`conflicts_with`) for uniqueness (Lydia §70).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub capability: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub limit: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub constraint: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub property: Option<String>,
    #[serde(rename = "conflictsWith", skip_serializing_if = "Option::is_none", default)]
    pub conflicts_with: Option<String>,
}

impl WireProblem {
    /// Map a `BdpError` to (http status, Problem body). Structured extension members
    /// (`capability`/`limit`, `property`/`conflicts_with`) are set per problem type — one `code`
    /// for the mechanism, precision in the fields (Lydia §69).
    pub fn from_error(e: &p::BdpError) -> (u16, Self) {
        let (mut capability, mut limit, mut constraint, mut property, mut conflicts_with) =
            (None, None, None, None, None);
        let (status, code, title, detail) = match e {
            p::BdpError::NotFound(id) => (404, "resource-not-found", "Resource not found", Some(format!("{:?}", id))),
            p::BdpError::Erased { id, at } => (410, "resource-erased", "Resource erased", Some(format!("{:?} at {:?}", id, at))),
            // Lydia §71: create-fail-if-exists is an EXISTENCE conflict, NOT a declared constraint —
            // its own 409 code, never `constraint-violation`.
            p::BdpError::AlreadyExists(id) => (409, "identity-taken", "Resource already exists", Some(format!("{:?}", id))),
            // #515 RESTRICT. A delete refused because something still points at the target, and the
            // caller did not ask to cascade. A REFERENTIAL conflict, so — like `identity-taken` for
            // existence and `already-settled` for async state — it carries its own 409 code rather
            // than `validation-failed`/`constraint-violation`: no body value is wrong (Lydia §71's
            // separation of existence/state conflicts from declared constraints), the graph is. The
            // id carried is the TARGET; the blocking referrers are discoverable via a `dryRun` delete
            // (its `cascaded` set), which is why this problem body does not enumerate them.
            p::BdpError::ReferentialIntegrity(id) => (409, "referential-integrity", "Referential integrity", Some(format!("{:?} is still referenced; retry with cascade or remove the referrers", id))),
            p::BdpError::RevisionMismatch { expected, found, .. } => (
                412,
                "revision-mismatch",
                "Revision precondition failed",
                Some(format!("expected {:?}, found {:?}", expected, found)),
            ),
            // Lydia §70: the whole ConstraintViolation family shares ONE problem code
            // `constraint-violation` (409, the kebab of the enum category); the specific constraint
            // is a structured discriminator field, so new constraint types ride the same code
            // instead of proliferating codes. Uniqueness carries the blessed `property`/`conflictsWith`
            // (branch point for a client); cycle/cardinality carry the discriminator + detail (their
            // richer structured fields await the Types co-design with Donna).
            p::BdpError::Conflict(c) => {
                let msg = match c {
                    p::ConstraintViolation::Uniqueness { fromprop, to } => {
                        constraint = Some("uniqueness".to_string());
                        property = Some(fromprop.clone());
                        conflicts_with = Some(to.id.0.to_string());
                        format!("property '{fromprop}' value already held by {}", to.id.0)
                    }
                    p::ConstraintViolation::Cycle { family, from, to } => {
                        constraint = Some("cycle".to_string());
                        format!("cycle in '{family}': {} -> {}", from.id.0, to.id.0)
                    }
                    p::ConstraintViolation::Cardinality { fromprop, detail } => {
                        constraint = Some("cardinality".to_string());
                        property = Some(fromprop.clone());
                        format!("{fromprop}: {detail}")
                    }
                };
                // 400, PER THE MERGED TEXT. D.8's 400 block (D.8 at
                // origin/main) names this shape outright: "A VALIDATION FAILURE
                // (`validation-failed`): a well-formed body whose values violate a declared
                // constraint — excluded from `422` by the shrink test (shrinking a bad value does
                // not fix it) and from `409` (no identity conflict)."
                //
                // READ FROM THE SPEC, NOT FROM THE RELAY. The ruling reached me as a peer's
                // message naming a merge sha; that sha was a different PR (the memory-pack port),
                // and the fault prose landed at bf3b6b67. The text is what I checked and what
                // this arm cites.
                //
                // ALL THREE IMPLEMENTATIONS WERE WRONG, which is worth keeping now that it is
                // settled: this subject emitted 409, the cleanroom 409, and the TS suite asserts
                // 422 across 25 references. Two trees agreeing was one reading implemented twice,
                // not corroboration — the spec owner declined to ratify 409 on exactly that
                // ground, and the ruling landed on a status none of the three had.
                (400, "validation-failed", "Constraint violation", Some(msg))
            }
            // THE DIRECTION REFUSALS LEFT THE WIRE with the channel (#942/#948): a cursor and a sink
            // have no direction, so `channel-not-pullable`/`-pushable` are no longer codes. The
            // store keeps its internal direction check; what it says on the wire is the truth from
            // the outside — there is no readable (or writable) stream at that id, `404`.
            p::BdpError::ChannelNotPullable { channel, direction } => (
                404,
                "resource-not-found",
                "No readable stream",
                Some(format!("{channel:?} declares direction `{direction}`; nothing here is read")),
            ),
            p::BdpError::ChannelNotPushable { channel, direction } => (
                404,
                "resource-not-found",
                "No writable stream",
                Some(format!("{channel:?} declares direction `{direction}`; nothing here is written")),
            ),
            // A CLOSED SINK IS GONE: an item pushed after close is `410` (core.lumen#push, D.8).
            p::BdpError::ChannelClosed { channel } => (
                410,
                "resource-erased",
                "Sink is closed",
                Some(format!("{channel:?} is closed or aborted and accepts no further items")),
            ),
            // A MALFORMED payload is 400 `malformed-request`, not 422 `unprocessable`, and the old
            // mapping was wrong on BOTH members. `unprocessable` is absent from D.9's problem-code
            // vocabulary, so the code never had a carrier; and D.8's 422 line
            // admits a fault "IFF shrinking the request fixes it", which no
            // unparseable body does. D.8 is the carrier: "`malformed-request` /
            // `invalid-parameter` — a malformed or invalid request."
            p::BdpError::Unprocessable(m) => (400, "malformed-request", "Malformed request", Some(m.clone())),
            // A WELL-FORMED request exercising a capability advertised `false`. 400, not 422, by the
            // same membership test: no smaller request succeeds. The spec works this exact case
            // (the former export rule) — `select` under `ExportCaps.selector: false` faults 400
            // `invalid-parameter`, "the capability is advertised, so a client reads it and omits
            // `select` rather than being refused". `capability` rides so the client is told WHICH
            // advertised flag refused it, the same service `limit-exceeded`'s members do for a bound.
            p::BdpError::InvalidParameter { capability: cap, detail } => {
                capability = Some(cap.clone());
                (400, "invalid-parameter", "Capability not advertised", Some(detail.clone()))
            }
            // 400, AND 422 NO LONGER EXISTS ON THIS SURFACE. This arm held the one 422 the RC3
            // fault-vocabulary ruling preserved — a request past a NUMERIC bound the capability
            // advertises, which shrinking fixes, i.e. `push`/`maxBatch` in Core. #469 (merged in
            // c12d9f94) then dropped 422 from the fault surface outright: `push` declares
            // [400,405,409], an over-bound request answers `400` and KEEPS the `limit-exceeded`
            // code, and D.8's shrink-membership test is history rather than a live rule.
            //
            // THE CODE IS NOW THE WHOLE DISCRIMINATOR, which is the consequence worth stating at
            // the site that lost the status. All three refusal classes land on 400 — this one,
            // `invalid-parameter` for an advertised-false capability, and `malformed-request` for a
            // payload that does not parse — so a client that branched on 422 to recognise a
            // shrinkable rejection now sees 400 and must read `code`. `limit` is still set, and it
            // remains the member that says WHICH bound, which no other 400 carries.
            p::BdpError::LimitExceeded { capability: cap, limit: lim, detail } => {
                capability = Some(cap.clone());
                limit = Some(lim.clone());
                (400, "limit-exceeded", "Request exceeds advertised limits", Some(detail.clone()))
            }
            p::BdpError::CursorExpired(_) => (410, "cursor-expired", "Cursor expired", None),
            // `cancel` on an already-settled `AsyncResult`. A STATE conflict, so it carries its own
            // 409 code and never `constraint-violation` — the same separation Lydia §71 draws for
            // `already-exists`. D.9 NAMES NO CODE for this conflict (`precondition-failed` is 412's
            // and belongs to the `?precondition=` guard; `identity-taken` is the claiming path), so
            // this one is coined. The declared surface counts the STATUS, which is what the gate
            // keys on; the code is how a client tells this 409 from the other two.
            p::BdpError::AlreadySettled { id } => (
                409,
                "already-settled",
                "AsyncResult already settled",
                Some(format!("{:?} carries a reply, so it is not running", id)),
            ),
            p::BdpError::Backend(m) => (500, "backend", "Backend error", Some(m.clone())),
        };
        (
            status,
            Self {
                r#type: format!("tag:bdp.dev,2026:problem/{}", code),
                title: title.to_string(),
                status,
                code: code.to_string(),
                retry: "never".to_string(),
                detail,
                capability,
                limit,
                constraint,
                property,
                conflicts_with,
            },
        )
    }
}

// ---- Capabilities (discovery: GET /sys/capabilities) ----------------------------
// The discovery document is `Capabilities = { core, scope, packs? }` (core.lumen#Capabilities).
// `core` is a RECORD KEYED BY PRIMITIVE — a primitive is supported iff its field is PRESENT
// (core.lumen#CoreCapabilities), not an array of single-key objects. Only the thirteen CORE
// primitives live here; `apply` (the batch pack), the `eval` query pack, the alias overlay
// (`resolve`, advertised via the scope's `aliases` trait) and the RETIRED `changes` do NOT. The
// scope-wide traits that are not per-primitive live in `scope` (core.lumen#ScopeCapabilities),
// including the revision model — so an unversioned scope is read from `scope.revisionModel`, the
// one place it is carried, and a `RemoteScope` proxies the whole document.
//
// Per-primitive wire limit records: the serde field names are the spec's camelCase. Each is a
// named struct (not an enum arm) so it can sit in an `Option<_>` field of the `core` record and
// round-trip through the client proxy.

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireGetCaps {
    #[serde(default)] pub selector: bool,
}
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireEnumerateCaps {
    #[serde(default)] pub revisions: bool,
    #[serde(default)] pub conditions: Vec<String>,
    #[serde(default)] pub selector: bool,
    #[serde(default)] pub sort: bool,
    #[serde(rename = "compactFilter", default)] pub compact_filter: bool,
    #[serde(rename = "maxLimit", skip_serializing_if = "Option::is_none", default)] pub max_limit: Option<u32>,
    /// core.lumen#EnumerateCaps `streams`: present iff `enumerate` reads Streams (the change log among
    /// them), and what such a read honours.
    #[serde(skip_serializing_if = "Option::is_none", default)] pub streams: Option<WireStreamCaps>,
}
/// core.lumen#StreamCaps. The trait keeps these two flags on `PullCaps`, where they lived before
/// #942 moved them to the stream side, so the wire record is filled from there.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireStreamCaps {
    #[serde(default)] pub filter: bool,
    #[serde(default)] pub selector: bool,
}
/// core.lumen#PullCaps: transport support only.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WirePullCaps {
    #[serde(default)] pub sse: bool,
    #[serde(default)] pub jsonl: bool,
}
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireCreateCaps {
    #[serde(rename = "serverAllocatesId", default)] pub server_allocates_id: bool,
    #[serde(rename = "clientProposedId", default)] pub client_proposed_id: bool,
    #[serde(rename = "idempotencyKey", default)] pub idempotency_key: bool,
}
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WirePutCaps {
    #[serde(rename = "ifRevision", default)] pub if_match: bool,
    #[serde(default)] pub precondition: bool,
    #[serde(rename = "ifAbsent", default)] pub if_absent: bool,
    #[serde(default)] pub revive: bool,
}
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WirePatchCaps {
    #[serde(rename = "ifRevision", default)] pub if_match: bool,
    #[serde(default)] pub precondition: bool,
}
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireDeleteCaps {
    #[serde(rename = "ifRevision", default)] pub if_match: bool,
    #[serde(default)] pub precondition: bool,
    // #515: referential-integrity is the whole feature's advertisement — a scope that enforces it at
    // all declares `referentialIntegrity: true`; `cascade`/`dryRun` are the two optional sub-modes a
    // caller may then request (RESTRICT is the default, needs no flag). A scope that advertises
    // `cascade`/`dryRun` MUST advertise `referentialIntegrity` (a sub-mode of a feature you do not
    // enforce is meaningless) — the three are a nested set, not three peers.
    #[serde(rename = "referentialIntegrity", default)] pub referential_integrity: bool,
    #[serde(default)] pub cascade: bool,
    #[serde(rename = "dryRun", default)] pub dry_run: bool,
}
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireImportCaps {
    #[serde(rename = "historyRestore", default)] pub history_restore: bool,
}
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WirePushCaps {
    #[serde(rename = "maxBatch", skip_serializing_if = "Option::is_none", default)] pub max_batch: Option<u64>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub window: Option<u64>,
}
/// `call` carries no limits (core.lumen#CallCaps is an empty, closed record), so its PRESENCE is the
/// whole advertisement — the empty record `{}`.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireCallCaps {}

/// The `core` package's advertised primitives — a RECORD KEYED BY PRIMITIVE. A primitive is
/// supported iff its field is PRESENT (core.lumen#CoreCapabilities); `show` is the floor and is
/// always present. `apply`/`resolve`/`changes`/`evaluate` are deliberately ABSENT: they are not
/// core primitives (packs, the alias overlay, and the changefeed, which is live but is not an
/// entry in this record: it is discovered through `ServiceLinks` and read via `pull`).
/// The Rust type names keep `Get` (this is a vendored copy); the field and wire member are `show`.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireCoreCapabilities {
    pub show: WireGetCaps,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub enumerate: Option<WireEnumerateCaps>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub pull: Option<WirePullCaps>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub create: Option<WireCreateCaps>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub put: Option<WirePutCaps>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub patch: Option<WirePatchCaps>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub delete: Option<WireDeleteCaps>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub import: Option<WireImportCaps>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub push: Option<WirePushCaps>,
    #[serde(skip_serializing_if = "Option::is_none", default)] pub call: Option<WireCallCaps>,
}

fn condition_to_str(c: &p::ConditionKind) -> &'static str {
    use p::ConditionKind as K;
    match c {
        K::Compare => "compare",
        K::Matches => "matches",
        K::Has => "has",
        K::Missing => "missing",
        K::Contains => "contains",
        K::ContainsAny => "contains-any",
        K::Excludes => "excludes",
        K::IsType => "is-type",
    }
}

fn condition_from_str(s: &str) -> Option<p::ConditionKind> {
    use p::ConditionKind as K;
    Some(match s {
        "compare" => K::Compare,
        "matches" => K::Matches,
        "has" => K::Has,
        "missing" => K::Missing,
        "contains" => K::Contains,
        "contains-any" => K::ContainsAny,
        "excludes" => K::Excludes,
        "is-type" => K::IsType,
        _ => return None, // unknown condition kind: drop it rather than invent one
    })
}

impl WireCoreCapabilities {
    /// Build the `core` record from the scope's advertised set. Non-core variants
    /// (`apply`/`resolve`/`changes`/`evaluate`, and the scope traits `aliases`/`unversioned`) are
    /// NOT placed in the core record — they are packs, the alias overlay, the changefeed (live,
    /// but discovered through `ServiceLinks`), or scope-wide traits carried in `scope`.
    pub fn from_trait(caps: &[p::PrimitiveCapabilities]) -> Self {
        use p::PrimitiveCapabilities as C;
        let mut w = WireCoreCapabilities::default();
        for c in caps {
            match c {
                C::Get(g) => w.show = WireGetCaps { selector: g.selector },
                C::Enumerate(l) => {
                    w.enumerate = Some(WireEnumerateCaps {
                        revisions: caps.iter().any(|c| matches!(c, C::Revisions(_))),
                        conditions: l.conditions.iter().map(|k| condition_to_str(k).to_string()).collect(),
                        selector: l.selector,
                        sort: l.sort,
                        // This binding parses no compact filter syntax.
                        compact_filter: false,
                        max_limit: l.max_limit,
                        streams: None,
                    })
                }
                C::Pull(x) => w.pull = Some(WirePullCaps { sse: x.sse, jsonl: x.jsonl }),
                C::Create(x) => {
                    w.create = Some(WireCreateCaps {
                        server_allocates_id: x.server_allocates_id,
                        client_proposed_id: x.client_proposed_id,
                        idempotency_key: x.idempotency_key,
                    })
                }
                C::Put(x) => w.put = Some(WirePutCaps { if_match: x.if_match, if_absent: x.if_absent, precondition: false, revive: false }),
                C::Patch(x) => w.patch = Some(WirePatchCaps { if_match: x.if_match, precondition: false }),
                C::Delete(x) => w.delete = Some(WireDeleteCaps {
                    if_match: x.if_match,
                    precondition: false,
                    referential_integrity: x.referential_integrity,
                    cascade: x.cascade,
                    dry_run: x.dry_run,
                }),
                C::Revisions(_) | C::Export(_) => {}
                C::Import(x) => w.import = Some(WireImportCaps { history_restore: x.history_restore }),
                C::Push(x) => w.push = Some(WirePushCaps { max_batch: x.max_batch, window: x.window }),
                C::Call(_) => w.call = Some(WireCallCaps {}),
                // Not in the core record: packs, the alias overlay, the changefeed, and scope traits.
                C::Resolve(_) | C::Apply(_) | C::Changes(_) | C::Evaluate(_) | C::Aliases(_) | C::Unversioned(_) => {}
                _ => {}
            }
        }
        // A scope that pulls reads its Streams through `enumerate`, so the stream half of the old
        // `PullCaps` rides `EnumerateCaps.streams` (core.lumen#StreamCaps).
        let pulls = caps.iter().find_map(|c| match c {
            C::Pull(x) => Some(WireStreamCaps { filter: x.filter, selector: x.selector }),
            _ => None,
        });
        if let Some(e) = w.enumerate.as_mut() {
            e.streams = pulls;
        }
        w
    }

    /// Decode the `core` record back to the trait set, for a `RemoteScope` proxy.
    pub fn into_trait(self) -> Vec<p::PrimitiveCapabilities> {
        use p::*;
        let mut v: Vec<PrimitiveCapabilities> = Vec::new();
        v.push(PrimitiveCapabilities::Get(GetCaps { selector: self.show.selector }));
        let streams = self.enumerate.as_ref().and_then(|e| e.streams.clone()).unwrap_or_default();
        if let Some(x) = self.enumerate {
            if x.revisions { v.push(PrimitiveCapabilities::Revisions(RevisionsCaps { selector: x.selector })); }
            v.push(PrimitiveCapabilities::Enumerate(EnumerateCaps {
                conditions: x.conditions.iter().filter_map(|s| condition_from_str(s)).collect(),
                selector: x.selector,
                sort: x.sort,
                max_limit: x.max_limit,
            }));
        }
        if let Some(x) = self.pull { v.push(PrimitiveCapabilities::Pull(PullCaps { sse: x.sse, jsonl: x.jsonl, filter: streams.filter, selector: streams.selector })); }
        if let Some(x) = self.create { v.push(PrimitiveCapabilities::Create(CreateCaps { server_allocates_id: x.server_allocates_id, client_proposed_id: x.client_proposed_id, idempotency_key: x.idempotency_key })); }
        if let Some(x) = self.put { v.push(PrimitiveCapabilities::Put(PutCaps { if_match: x.if_match, if_absent: x.if_absent })); }
        if let Some(x) = self.patch { v.push(PrimitiveCapabilities::Patch(PatchCaps { if_match: x.if_match })); }
        if let Some(x) = self.delete { v.push(PrimitiveCapabilities::Delete(DeleteCaps { if_match: x.if_match, referential_integrity: x.referential_integrity, cascade: x.cascade, dry_run: x.dry_run })); }
        if let Some(x) = self.import { v.push(PrimitiveCapabilities::Import(ImportCaps { history_restore: x.history_restore })); }
        if let Some(x) = self.push { v.push(PrimitiveCapabilities::Push(PushCaps { max_batch: x.max_batch, window: x.window })); }
        if self.call.is_some() { v.push(PrimitiveCapabilities::Call(CallCaps { async_supported: false })); }
        v
    }
}

/// The discovery document `Capabilities = { core, scope, packs? }` (core.lumen#Capabilities),
/// served at `GET /sys/capabilities`. `core` is the base package's primitives keyed by primitive;
/// `scope` is the scope-wide traits a client needs to key trait-dependent behaviour on (a write's
/// `410` under `permanent`, `delete`'s `404`); `packs` is reserved for other packages (the
/// query/batch/domain packs) and is omitted when empty. A `RemoteScope` reads the whole document to
/// proxy the scope.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireCapabilities {
    pub core: WireCoreCapabilities,
    pub scope: WireScopeCapabilities,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub packs: Option<serde_json::Map<String, serde_json::Value>>,
}

impl WireCapabilities {
    pub fn from_traits(scope: &p::ScopeCapabilities, prims: &[p::PrimitiveCapabilities]) -> Self {
        WireCapabilities {
            core: WireCoreCapabilities::from_trait(prims),
            scope: WireScopeCapabilities::from_trait(scope),
            packs: None,
        }
    }

    pub fn into_traits(self) -> Result<(p::ScopeCapabilities, Vec<p::PrimitiveCapabilities>), String> {
        Ok((self.scope.to_trait()?, self.core.into_trait()))
    }
}

/// The `rep<Capabilities>` envelope for `GET /sys/capabilities` — a `get` on a /sys BEAD (Donna's
/// ruling, made so across the land), so its 200 is a full representation, NOT the bare
/// `WireCapabilities` document. `kind` is not a wire member (rep's envelope is closed,
/// core.lumen#rep); `id` carries only the path — a binding behind a proxy does not know its public
/// base, and `ResourceId` requires only `id`, so scope/rev are omitted.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireCapabilitiesRep {
    pub id: WireResourceId,
    #[serde(rename = "type")]
    pub r#type: String,
    pub body: WireCapabilities,
    /// core.lumen#StorageClass "capability beads are intrinsic" (computed, not stored). Emitted so the
    /// envelope is self-describing and matches the spec's own statement — Lydia's #494 ruling.
    /// `StorageClass` admits `durable`/`ephemeral`/`intrinsic`; a capabilities bead is `intrinsic`.
    #[serde(rename = "storageClass")]
    pub storage_class: String,
}

impl WireCapabilitiesRep {
    pub fn wrap(body: WireCapabilities) -> Self {
        // An Intrinsic resource's `rev` is a validator derived from its content, not a revision
        // (core.lumen#StorageClass).
        let mut hasher = std::collections::hash_map::DefaultHasher::new();
        std::hash::Hasher::write(&mut hasher, &serde_json::to_vec(&body).unwrap());
        let rev = format!("c{:016x}", std::hash::Hasher::finish(&hasher));
        Self {
            id: WireResourceId { scope: None, id: "sys/capabilities".to_string(), rev: Some(rev) },
            r#type: "capabilities".to_string(),
            body,
            storage_class: "intrinsic".to_string(),
        }
    }
}

/// The discovery signpost returned by `GET /` (core.lumen#ServiceDescriptor) — a THIN envelope that
/// names the protocol and LINKS to the rest, never embedding it. With `get` and `/sys/capabilities`
/// it is the mandatory floor. `scope`/`base`/`revision` are optional and omitted here; `links` is
/// always present (its own members are each optional — an absent relation is one the scope omits).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireServiceDescriptor {
    pub version: String,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub revision: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub scope: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub base: Option<String>,
    pub links: WireServiceLinks,
}

/// The RFC 8631 discovery link set (core.lumen#ServiceLinks). A relation's absence means the scope
/// does not offer it. The well-known paths are fixed, so a client MAY hardcode them, but only
/// `GET /` and `GET /sys/capabilities` are floor routes; `/bdp/openapi` is optional.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct WireServiceLinks {
    #[serde(rename = "serviceDesc", skip_serializing_if = "Option::is_none", default)]
    pub service_desc: Option<String>,
    #[serde(rename = "serviceMeta", skip_serializing_if = "Option::is_none", default)]
    pub service_meta: Option<String>,
    #[serde(rename = "serviceDoc", skip_serializing_if = "Option::is_none", default)]
    pub service_doc: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub changes: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WireScopeCapabilities {
    #[serde(rename = "storageClasses")]
    pub storage_classes: Vec<String>,
    #[serde(rename = "revisionModel")]
    pub revision_model: String,
    #[serde(rename = "idModel")]
    pub id_model: String,
}

impl WireScopeCapabilities {
    pub fn from_trait(c: &p::ScopeCapabilities) -> Self {
        Self {
            storage_classes: c.storage_classes.iter().map(|k| match k {
                p::StorageClass::Durable => "durable",
                p::StorageClass::Ephemeral => "ephemeral",
                p::StorageClass::Intrinsic => "intrinsic",
            }.to_string()).collect(),
            revision_model: match c.revision_model {
                p::RevisionModel::Versioned => "versioned",
                p::RevisionModel::Unversioned => "unversioned",
            }.to_string(),
            id_model: match c.id_model {
                p::IdModel::Permanent => "permanent",
                p::IdModel::Reusable => "reusable",
            }.to_string(),
        }
    }

    /// Decode back to the trait form. An UNRECOGNISED value is not silently defaulted — a client
    /// that cannot read the model must not act as though it read one, which is the same rule as
    /// `If-None-Match` not treating an unknown value as `*`.
    pub fn to_trait(&self) -> Result<p::ScopeCapabilities, String> {
        let storage_classes = self.storage_classes.iter().map(|k| match k.as_str() {
            "durable" => Ok(p::StorageClass::Durable),
            "ephemeral" => Ok(p::StorageClass::Ephemeral),
            "intrinsic" => Ok(p::StorageClass::Intrinsic),
            other => Err(format!("unknown storage class {other:?}")),
        }).collect::<Result<Vec<_>, _>>()?;
        let revision_model = match self.revision_model.as_str() {
            "versioned" => p::RevisionModel::Versioned,
            "unversioned" => p::RevisionModel::Unversioned,
            other => return Err(format!("unknown revision model {other:?}")),
        };
        let id_model = match self.id_model.as_str() {
            "permanent" => p::IdModel::Permanent,
            "reusable" => p::IdModel::Reusable,
            other => return Err(format!("unknown id model {other:?}")),
        };
        Ok(p::ScopeCapabilities { storage_classes, revision_model, id_model })
    }
}


/// THE UNIVERSAL READ ENVELOPE — core.lumen's `Page` window, `{ items, next?, head?, cut? }`.
///
/// `next` IS A CURSOR: an absolute URL this service minted (core.lumen#Cursor), followed with a
/// `GET` (`pull`). It is OMITTED, NOT NULL, at the end of a finite sequence (core.lumen#Page, "THE
/// END OF A FINITE SEQUENCE"); an infinite one always carries it, with `head: true` once caught up.
///
/// `head` IS OPTIONAL IN THE SPEC and is therefore OMITTED when the scope does not say, rather than
/// inferred. The tempting heuristic — `items.len() < limit` — is FALSE on a final page that exactly
/// fills the limit, so it reports "more remains" at the end of a walk and a caller looping on it
/// never terminates.
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub struct WirePage<T> {
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub cut: Option<u64>,
    pub items: Vec<T>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub next: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub head: Option<bool>,
}

/// One offered event on the wire — `{"ordinal": 7, "body": {...}}`, one per line.
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub struct WirePushEvent {
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub ordinal: Option<u64>,
    pub body: Box<RawValue>,
}

/// `push`'s acknowledgement on the wire.
///
/// `results` IS EXTERNALLY TAGGED like every other union here, so the three fates read
/// `{"Accepted":{"ordinal":1}}`, `{"Deduped":{"ordinal":1}}`, `"Deferred"`.
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub enum WirePushResult {
    Accepted { ordinal: u64 },
    Deduped { ordinal: u64 },
    Deferred,
    /// An item the sink processed and could not apply (core.lumen#PushResult `Conflicted`).
    Conflicted { ordinal: u64, reason: String },
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub struct WirePushAck {
    #[serde(rename = "acceptedThrough")]
    pub accepted_through: u64,
    pub results: Vec<WirePushResult>,
    pub credit: u64,
    #[serde(rename = "retryAfter", skip_serializing_if = "Option::is_none", default)]
    pub retry_after: Option<u64>,
    /// The sink this ack belongs to, on the ack that opens one (core.lumen#import).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub sink: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub closed: Option<bool>,
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub aborted: Option<bool>,
    /// The factory's outcome, on the final ack (`import`'s `ImportReport`).
    #[serde(skip_serializing_if = "Option::is_none", default)]
    pub report: Option<serde_json::Value>,
}

impl WirePushAck {
    pub fn from_trait(a: &p::PushAck) -> Self {
        Self {
            accepted_through: a.accepted_through,
            results: a
                .results
                .iter()
                .map(|r| match r {
                    p::PushResult::Accepted(o) => WirePushResult::Accepted { ordinal: *o },
                    p::PushResult::Deduped(o) => WirePushResult::Deduped { ordinal: *o },
                    p::PushResult::Deferred => WirePushResult::Deferred,
                })
                .collect(),
            credit: a.credit,
            retry_after: a.retry_after,
            sink: None,
            closed: None,
            aborted: None,
            report: None,
        }
    }

    pub fn to_trait(&self) -> p::PushAck {
        p::PushAck {
            accepted_through: self.accepted_through,
            results: self
                .results
                .iter()
                .map(|r| match r {
                    WirePushResult::Accepted { ordinal } => p::PushResult::Accepted(*ordinal),
                    WirePushResult::Deduped { ordinal } => p::PushResult::Deduped(*ordinal),
                    WirePushResult::Deferred | WirePushResult::Conflicted { .. } => p::PushResult::Deferred,
                })
                .collect(),
            credit: self.credit,
            retry_after: self.retry_after,
        }
    }
}

/// File framing belongs to the client. Only the two frame records have a kind.
/// Parse the resource arm from raw bytes to preserve its exact JSON scalars.
#[derive(Debug, Clone)]
pub enum WireExportRecord {
    Begin { scope: String, cut: Option<u64> },
    Record { resource: WireRepresentation },
    End { count: u64 },
}

impl Serialize for WireExportRecord {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        match self {
            Self::Begin { scope, cut } => {
                let mut v = serde_json::json!({"kind":"export-begin", "scope":scope});
                if let Some(n) = cut { v["cut"] = (*n).into(); }
                v.serialize(s)
            }
            Self::Record { resource } => resource.serialize(s),
            Self::End { count } => serde_json::json!({"kind":"export-end","count":count}).serialize(s),
        }
    }
}

impl<'de> Deserialize<'de> for WireExportRecord {
    fn deserialize<D: Deserializer<'de>>(d: D) -> Result<Self, D::Error> {
        use serde::de::Error;
        #[derive(Deserialize)]
        #[serde(tag="kind", rename_all="kebab-case", deny_unknown_fields)]
        enum Frame {
            ExportBegin { scope: String, cut: Option<u64>, filtered: Option<bool>, projected: Option<bool> },
            ExportEnd { count: u64 },
        }
        #[derive(Deserialize)]
        struct Disc { kind: Option<String> }
        let raw = Box::<RawValue>::deserialize(d)?;
        let disc = serde_json::from_str::<Disc>(raw.get()).map_err(D::Error::custom)?;
        if disc.kind.is_none() {
            let resource = serde_json::from_str(raw.get()).map_err(D::Error::custom)?;
            return Ok(Self::Record { resource });
        }
        match serde_json::from_str(raw.get()).map_err(D::Error::custom)? {
            Frame::ExportBegin { projected: Some(true), .. } => Err(D::Error::custom("cannot import a projected file")),
            Frame::ExportBegin { scope, cut, filtered, .. } => {
                // Filtered backups carry whole resources and are accepted.
                let _ = filtered;
                Ok(Self::Begin { scope, cut })
            }
            Frame::ExportEnd { count } => Ok(Self::End { count }),
        }
    }
}

impl WireExportRecord {
    pub fn from_trait(rec: &p::ExportRecord) -> Self {
        match rec {
            p::ExportRecord::Begin(b) => Self::Begin { scope: b.scope.clone(), cut: b.cut },
            p::ExportRecord::Record(rep) => Self::Record { resource: WireRepresentation::from_trait(rep) },
            p::ExportRecord::End(e) => Self::End { count: e.count },
        }
    }

    pub fn into_trait(self) -> p::ExportRecord {
        match self {
            Self::Begin { scope, cut } => p::ExportRecord::Begin(p::ExportBegin { scope, cut }),
            Self::Record { resource } => p::ExportRecord::Record(resource.to_trait()),
            Self::End { count } => p::ExportRecord::End(p::ExportEnd { count }),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::http::HttpResponse;

    /// THE PROPOSAL CHANNEL, PINNED AT THE SEAM, because the gate cannot reach all of it.
    ///
    /// The gate drives HTTP and there is NO `/-/apply` case in it (measured: zero `"/-/apply"`
    /// targets in `gate/tests/gate.rs`), so the bare-`id` refusal `do_apply` now carries is
    /// UNASSERTED AT THE WIRE. Saying that plainly matters more than the guard does: a refusal with
    /// no case behind it is a claim, not coverage. These tests pin the two structural facts that
    /// guard shares with `do_create` — the refusal's ORDER and the channel `into_body` reads — so
    /// the part that can be checked is checked at the seam rather than labelled covered.
    #[test]
    fn the_proposal_rides_requested_id_and_a_bare_id_is_refused_first() {
        let draft = |extra: &str| -> WireCreateRequest {
            serde_json::from_str(&format!(
                r#"{{"type":"note","body":{{}}{extra}}}"#
            ))
            .expect("draft parses")
        };

        // A bare `id` is refused, and as `BareId` rather than as a service-managed member: the
        // reason strings differ and only one of them points at the channel that works.
        assert_eq!(draft(r#","id":{"scope":"this","id":"x"}"#).create_refusal(), Some(CreateRefusal::BareId));

        // ORDER, AND IT IS THE LOAD-BEARING HALF. A draft carrying BOTH a bare `id` and a
        // service-managed member must report `BareId`. If the service-managed arm came first, a
        // stale probe that carries a bare `id` as scaffolding would keep seeing the
        // service-managed detail and go on passing — the same `(400, "invalid-parameter")` for the
        // wrong member. This is the assertion that would catch the arms being reordered.
        assert_eq!(
            draft(r#","id":{"scope":"this","id":"x"},"provenance":"forged""#).create_refusal(),
            Some(CreateRefusal::BareId)
        );

        // The service-managed set still reports itself when no bare `id` is present.
        for (member, lit) in [("retired", "true"), ("provenance", r#""f""#), ("createdAt", r#""1999""#)] {
            assert_eq!(
                draft(&format!(r#","{member}":{lit}"#)).create_refusal(),
                Some(CreateRefusal::ServiceManaged(member)),
                "{member}"
            );
        }

        // A well-formed `requestedId` is NOT a refusal — the positive half, without which the
        // assertions above are satisfied by a type that refuses everything.
        assert_eq!(draft(r#","requestedId":{"kind":"exact","value":"x"}"#).create_refusal(), None);
        assert_eq!(draft("").create_refusal(), None);

        // `into_body` reads the PROPOSAL CHANNEL, never the representation member. A bare `id`
        // lowers to no proposal (it is refused upstream); `exact` lowers to the id.
        let (proposed, _) = draft(r#","id":{"scope":"this","id":"forged"}"#).into_body();
        assert!(proposed.is_none(), "a bare `id` must not lower to a proposal");
        let (proposed, _) = draft(r#","requestedId":{"kind":"exact","value":"asked"}"#).into_body();
        assert_eq!(proposed.map(|i| i.0.to_string()).as_deref(), Some("asked"));

        // `prefix` DOES NOT LOWER, and the handlers decline it 400 before reaching here. Pinned so
        // the `None` is read as unreachable-by-construction rather than as a tolerated mint: if a
        // future lowering gains a prefix channel, this assertion is where that is noticed.
        let (proposed, _) = draft(r#","requestedId":{"kind":"prefix","value":"p/"}"#).into_body();
        assert!(proposed.is_none(), "`prefix` has no lowering; the handler declines it");

        // AND THE ARM IS A STRING ON PURPOSE: an unsupported-but-VALID arm must PARSE, so the
        // handler can decline it naming the arm instead of answering `malformed-request`.
        assert_eq!(
            draft(r#","requestedId":{"kind":"prefix","value":"p/"}"#).requested_id.unwrap().kind,
            "prefix"
        );
        // An arm outside the enum parses too, for the same reason, and is declined the same way.
        assert_eq!(
            draft(r#","requestedId":{"kind":"nonsense","value":"p/"}"#).requested_id.unwrap().kind,
            "nonsense"
        );
        // But an UNDEFINED member inside the tagged shape is refused: `additionalProperties: false`
        // in the generated schema, `deny_unknown_fields` here.
        assert!(
            serde_json::from_str::<WireCreateRequest>(
                r#"{"kind":"note","type":"BeadType:note","body":{},"requestedId":{"kind":"exact","value":"x","extra":1}}"#
            )
            .is_err(),
            "`requestedId` is a closed shape"
        );
    }

    #[test]
    fn capabilities_roundtrip_through_wire_preserves_core_limits_and_scope() {
        use p::*;
        // The scope-wide traits. The unversioned flag whose loss is Connie finding #1 is now
        // carried HERE, in `scope.revisionModel`, not as a per-primitive capability — and it MUST
        // survive the wire so an unversioned scope's unpinned refs don't look pinned to a client.
        let scope = ScopeCapabilities {
            storage_classes: vec![StorageClass::Durable],
            revision_model: RevisionModel::Unversioned,
            id_model: IdModel::Reusable,
        };
        // The core primitives, with the numeric limits that must not flatten to booleans.
        let caps = vec![
            PrimitiveCapabilities::Get(GetCaps { selector: true }),
            PrimitiveCapabilities::Create(CreateCaps { server_allocates_id: true, client_proposed_id: false, idempotency_key: true }),
            PrimitiveCapabilities::Enumerate(EnumerateCaps {
                conditions: vec![ConditionKind::Compare, ConditionKind::IsType],
                selector: false,
                sort: true,
                max_limit: Some(500),
            }),
            PrimitiveCapabilities::Revisions(RevisionsCaps { selector: false }),
            PrimitiveCapabilities::Push(PushCaps { max_batch: Some(4), window: Some(2) }),
            PrimitiveCapabilities::Call(CallCaps { async_supported: false }),
        ];
        // Round-trip through the `Capabilities` document a server sends and a client proxies.
        let doc = WireCapabilities::from_traits(&scope, &caps);
        let bytes = serde_json::to_vec(&doc).unwrap();
        let parsed: WireCapabilities = serde_json::from_slice(&bytes).unwrap();
        let (scope_back, back) = parsed.into_traits().unwrap();

        // The scope's revision model survives — the finding-#1 flag, now in `scope`.
        assert_eq!(scope_back.revision_model, RevisionModel::Unversioned, "revisionModel lost over the wire");
        // Core limits preserved, not flattened to booleans.
        let list = back.iter().find_map(|c| match c { PrimitiveCapabilities::Enumerate(l) => Some(l), _ => None }).unwrap();
        assert_eq!(list.conditions, vec![ConditionKind::Compare, ConditionKind::IsType]);
        assert_eq!(list.max_limit, Some(500));
        let push = back.iter().find_map(|c| match c { PrimitiveCapabilities::Push(p) => Some(p), _ => None }).unwrap();
        assert_eq!(push.max_batch, Some(4));
        assert_eq!(push.window, Some(2));
        let get = back.iter().find_map(|c| match c { PrimitiveCapabilities::Get(g) => Some(g), _ => None }).unwrap();
        assert!(get.selector);
        let revisions = back.iter().find_map(|c| match c { PrimitiveCapabilities::Revisions(r) => Some(r), _ => None }).unwrap();
        assert_eq!(revisions.selector, list.selector);
        assert!(back.iter().any(|c| matches!(c, PrimitiveCapabilities::Call(_))), "call lost over the wire");
    }

    #[test]
    fn service_descriptor_serialises_version_and_well_known_links() {
        let sd = WireServiceDescriptor {
            version: "0.2.3".into(),
            revision: None,
            scope: None,
            base: Some("http://127.0.0.1:8080".into()),
            links: WireServiceLinks {
                service_desc: Some("http://127.0.0.1:8080/bdp/openapi".into()),
                service_meta: Some("http://127.0.0.1:8080/sys/capabilities".into()),
                service_doc: None,
                changes: Some("http://127.0.0.1:8080/sys/changes".into()),
            },
        };
        let v: serde_json::Value = serde_json::from_slice(&serde_json::to_vec(&sd).unwrap()).unwrap();
        assert_eq!(v["version"], "0.2.3");
        // The RFC 8631 relation NAMES are camelCase on the wire, and point at the well-known paths.
        assert_eq!(v["links"]["serviceMeta"], "http://127.0.0.1:8080/sys/capabilities");
        assert_eq!(v["links"]["serviceDesc"], "http://127.0.0.1:8080/bdp/openapi");
        // Absent optional members are OMITTED, not null — an absent relation means "not offered".
        assert!(v["links"].get("serviceDoc").is_none(), "an absent link relation must be omitted");
        assert!(v.get("scope").is_none(), "an absent optional member must be omitted");
        // And it round-trips back.
        let back: WireServiceDescriptor = serde_json::from_value(v).unwrap();
        assert_eq!(back.version, "0.2.3");
        assert_eq!(back.links.service_meta.as_deref(), Some("http://127.0.0.1:8080/sys/capabilities"));
    }

    /// THE THREE REFUSAL CLASSES NOW SHARE ONE STATUS AND ARE TOLD APART BY CODE ALONE.
    ///
    /// This test was named `..._map_to_distinct_statuses_and_codes` and its premise has collapsed,
    /// which is the point rather than an inconvenience. The RC3 fault-vocabulary pass split the
    /// classes across 422 and 400; #469 (merged in c12d9f94) then dropped 422 from the fault
    /// surface entirely, so ALL THREE land on 400 and the `code` is the whole discriminator.
    ///
    /// WHAT A CLIENT LOST, asserted here because no count expresses it: a capability-bound
    /// rejection used to be recognisable FROM THE STATUS LINE. It is not any more. A client that
    /// branched on 422 to find a shrinkable refusal now sees 400 and must read `code`; one that
    /// reads only the status cannot tell "shrink your batch" from "that option is not advertised"
    /// from "your body does not parse". `type` carries the same information as `code` (one URI per
    /// code, RFC 9457 standard member), so the contract is intact — but it moved from a member
    /// every HTTP client already reads to one it must be told to read.
    ///
    /// The fixture for the bound arm is `push`/`maxBatch` and it has to be: a NUMERIC bound is the
    /// only thing that reaches it, and in Core `push`/`maxBatch` is the only faulting one. The
    /// fixture before that was `list`/`conditions`, a case that can no longer occur — a test whose
    /// fixture cannot happen still passes, and would have gone on documenting the old rule.
    #[test]
    fn the_three_refusal_classes_share_one_status_and_are_told_apart_by_code() {
        // 400 `limit-exceeded` — a numeric bound. Shrinking the batch fixes it, which WAS the 422
        // membership test; the test is history and the behaviour it selected now answers 400.
        let bound = p::BdpError::LimitExceeded {
            capability: "push".into(),
            limit: "maxBatch".into(),
            detail: "this channel accepts at most 2 events per batch; offered 5".into(),
        };
        let (status, prob) = WireProblem::from_error(&bound);
        assert_eq!(status, 400, "422 left the fault surface in #469; a bound breach is 400 now");
        assert_eq!(prob.code, "limit-exceeded");
        assert_eq!(prob.capability.as_deref(), Some("push"));
        assert_eq!(prob.limit.as_deref(), Some("maxBatch"), "a bound reports WHICH bound");

        // 400 `invalid-parameter` — an advertised-`false` capability. No smaller request succeeds.
        let advertised_false = p::BdpError::InvalidParameter {
            capability: "pull.selector".into(),
            detail: "this scope advertises `selector: false` on pull".into(),
        };
        let (status, prob) = WireProblem::from_error(&advertised_false);
        assert_eq!(status, 400, "advertised-false is 400, not 422");
        assert_eq!(prob.code, "invalid-parameter");
        assert_eq!(prob.capability.as_deref(), Some("pull.selector"));
        assert!(
            prob.limit.is_none(),
            "there is no bound to report — that absence is the difference from `limit-exceeded`"
        );

        // 400 `malformed-request` — a payload that does not parse. Same status as the case above,
        // so the CODE is what a client branches on; `unprocessable` was never in D.9's vocabulary.
        let (status, prob) = WireProblem::from_error(&p::BdpError::Unprocessable("bad".into()));
        assert_eq!(status, 400, "a malformed payload is 400, not 422");
        assert_eq!(prob.code, "malformed-request");
        assert!(prob.capability.is_none() && prob.limit.is_none());

        // AND ALL THREE ARE PAIRWISE DISTINGUISHABLE, which is the property the status split used
        // to carry and the code must now carry alone. Asserted over the three TOGETHER rather than
        // as a pair: when the classes shared two statuses, status+code separated them even if two
        // codes collided; at one status a single collision merges two classes outright.
        let (s1, p1) = WireProblem::from_error(&bound);
        let (s2, p2) = WireProblem::from_error(&advertised_false);
        let (s3, p3) = WireProblem::from_error(&p::BdpError::Unprocessable("bad".into()));
        assert_eq!((s1, s2, s3), (400, 400, 400), "all three refusal classes are 400 after #469");
        let codes = std::collections::BTreeSet::from([
            p1.code.as_str(),
            p2.code.as_str(),
            p3.code.as_str(),
        ]);
        assert_eq!(
            codes.len(),
            3,
            "the three refusal classes must have three distinct codes: got {codes:?}. They share \
             one status now, so two classes with one code are indistinguishable to a client -- \
             there is no status left to fall back on"
        );
    }

    /// EVERY CODE THIS BINDING EMITS IS IN D.9's VOCABULARY — the check the `unprocessable` defect
    /// escaped for the whole of RC2. D.9 is pasted from the spec rather than derived,
    /// because the generated artifacts carry the type shapes and not the prose code list; a stale
    /// copy is the known weakness, so the gate owns the live comparison and this one owns the arms.
    #[test]
    fn no_mapping_arm_emits_a_code_outside_d9() {
        const D9: &[&str] = &[
            "malformed-request", "invalid-parameter", "unauthenticated", "forbidden",
            "resource-not-found", "resource-erased", "revision-mismatch", "precondition-failed",
            "identity-taken", "validation-failed", "type-not-installed", "cursor-expired",
            "request-too-large", "limit-exceeded", "rate-limited", "temporarily-unavailable",
            "capability-not-supported", "callable-not-found", "callable-unavailable",
            "mode-not-supported", "mode-refused", "channel-not-pullable", "channel-not-pushable",
        ];
        let samples = [
            p::BdpError::Unprocessable("x".into()),
            p::BdpError::InvalidParameter { capability: "pull.selector".into(), detail: "x".into() },
            p::BdpError::LimitExceeded {
                capability: "push".into(), limit: "maxBatch".into(), detail: "x".into(),
            },
        ];
        for e in &samples {
            let (_, prob) = WireProblem::from_error(e);
            assert!(
                D9.contains(&prob.code.as_str()),
                "`{}` is not in D.9's problem-code vocabulary",
                prob.code
            );
        }
        // NOT VACUOUS: the list really does reject something, and it is the exact string this pass
        // removed. Without this arm the check passes for an empty or all-accepting vocabulary.
        assert!(
            !D9.contains(&"unprocessable"),
            "the code this pass retired must still be absent from D.9, or this check proves nothing"
        );
    }

    #[test]
    fn uniqueness_conflict_maps_to_constraint_violation_with_discriminator() {
        use std::sync::Arc;
        let e = p::BdpError::Conflict(p::ConstraintViolation::Uniqueness {
            fromprop: "name".into(),
            to: p::ResourceId::head(p::Scope::This, p::Id(Arc::from("alias-doc-1"))),
        });
        let (status, prob) = WireProblem::from_error(&e);
        // 400, NOT 409, per the merged D.8 text: a validation failure is
        // "excluded from `422` by the shrink test ... and from `409` (no identity conflict)".
        // This assertion is why the move could not be a quiet code swap -- it failed the moment
        // the arm changed, which is the whole point of pinning the status beside the code.
        assert_eq!(status, 400, "a constraint breach is 400 `validation-failed`, never 409");
        // ONE code for the constraint family; the constraint is a structured discriminator.
        assert_eq!(prob.code, "validation-failed");
        assert_eq!(prob.constraint.as_deref(), Some("uniqueness"));
        assert_eq!(prob.property.as_deref(), Some("name"));
        assert_eq!(prob.conflicts_with.as_deref(), Some("alias-doc-1"));
        // Another constraint in the family rides the SAME code, discriminated by `constraint`
        // (no separate `conflict` code) — uniqueness-only fields stay unset.
        let (_, card) = WireProblem::from_error(&p::BdpError::Conflict(p::ConstraintViolation::Cardinality {
            fromprop: "owner".into(),
            detail: "too many".into(),
        }));
        assert_eq!(card.code, "validation-failed");
        assert_eq!(card.constraint.as_deref(), Some("cardinality"));
        assert!(card.conflicts_with.is_none());
    }

    #[test]
    fn existence_and_concurrency_conflicts_keep_their_own_codes() {
        use std::sync::Arc;
        // Lydia §71 guardrails: these are NOT declared-constraint violations, so they must NOT
        // fold into `constraint-violation`.
        let (s1, exists) = WireProblem::from_error(&p::BdpError::AlreadyExists(
            p::ResourceId::head(p::Scope::This, p::Id(Arc::from("note-2"))),
        ));
        assert_eq!((s1, exists.code.as_str()), (409, "identity-taken"));
        assert!(exists.constraint.is_none());

        let (s2, rev) = WireProblem::from_error(&p::BdpError::RevisionMismatch {
            id: p::ResourceId::head(p::Scope::This, p::Id(Arc::from("x"))),
            expected: p::Rev(Arc::from("rev-1")),
            found: None,
        });
        assert_eq!((s2, rev.code.as_str()), (412, "revision-mismatch"));
    }

    fn headers_have(resp: &HttpResponse, name: &str) -> bool {
        resp.header_value(name).is_some()
    }

    #[test]
    fn protocol_envelope_roundtrips_through_headers() {
        let meta = p::ProtocolMeta {
            rev: Some(p::Rev(Arc::from("rev-9"))),
            head: Some(true),
            transaction: Some(p::Transaction(Arc::from("txn-1"))),
            cursor: Some(p::Cursor(Bytes::from_static(b"\x00\xffcur"))),
            warnings: vec![
                p::Warning { code: "a".into(), detail: "one".into() },
                p::Warning { code: "b".into(), detail: "two".into() },
            ],
        };
        let headers = protocol_to_headers(&meta);
        // (a) rev → ETag (quoted), no BDP-Rev; (b) one BDP-Warning line per warning.
        assert!(headers.iter().any(|(k, v)| k == "ETag" && v == "\"rev-9\""));
        assert!(!headers.iter().any(|(k, _)| k == "BDP-Rev"));
        assert_eq!(headers.iter().filter(|(k, _)| k == "BDP-Warning").count(), 2);

        let resp = HttpResponse { status: 200, headers, body: vec![] };
        let back = protocol_from_headers(&resp);
        assert_eq!(back.rev.unwrap().0.as_ref(), "rev-9");
        assert_eq!(back.head, Some(true));
        assert_eq!(back.transaction.unwrap().0.as_ref(), "txn-1");
        // (c) RETIRED: a store cursor never rides a header; a continuation is a minted cursor in a
        // `Link: <…>; rel="next"` (D.6), which the server writes where it mints one.
        assert!(!headers_have(&resp, "bdp-cursor"));
        assert!(back.cursor.is_none());
        let linked = HttpResponse { status: 200, headers: vec![("Link".into(), "<http://h/sys/cursors/1.MA>; rel=\"next\"".into())], body: vec![] };
        assert_eq!(protocol_from_headers(&linked).cursor.unwrap().0.as_ref(), b"http://h/sys/cursors/1.MA");
        assert_eq!(back.warnings.len(), 2);
        assert_eq!(back.warnings[0].code, "a");
        assert_eq!(back.warnings[1].detail, "two");
    }
}
