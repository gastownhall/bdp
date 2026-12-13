//! The SERVER: wraps any `impl BdpScope` and exposes its primitives over HTTP per the pinned
//! wire mapping (inline `/// openapi` markers in `bdp.lumen` @ b555931c).
//!
//! Mapped: get / create / put / patch / delete / enumerate / export / revisions / call / apply /
//! discovery / pull. Still answering `501`: eval, and the transports `pull` does not implement.
//!
//! Generic over `S: BdpScope` (not `dyn`): the trait's `async fn`s are not dyn-safe without
//! boxing, and a spike needs no runtime polymorphism.

use bdp_primitives as p;
use bdp_primitives::BdpScope;

use crate::http::{read_request, write_response, HttpRequest, HttpResponse};
use crate::wire::{WireCreateRequest, WireExportRecord, WireProblem, WireRepresentation, WireResourceId, WireWrite};

/// The BDP protocol version this subject implements — reported in the `GET /` ServiceDescriptor.
/// The conformance surface's version is read gate-side from the spec's `info.version`; this is the
/// subject's own claim of what it speaks.
const BDP_VERSION: &str = "0.2.3";

pub struct Server<S: BdpScope> {
    scope: S,
    /// The scope's public base URL (e.g. "http://127.0.0.1:PORT"). When set, `create` emits an
    /// ABSOLUTE `Location` (the ratified form); absent, it falls back to the relative spike form.
    public_base: Option<String>,
    /// The cursors and sinks this subject has minted. See [`Minted`].
    minted: std::sync::Mutex<Minted>,
}

/// The one family Core sanctions writes under inside a reserved root: the alias beads at
/// `sys/aliases/{name}`, and only while the scope advertises `aliases` (core.lumen#Alias).
const ALIAS_ROOT: &str = "sys/aliases/";

/// What a minted cursor reads (core.lumen#Cursor: "bound to one stream and the selection it came
/// from").
///
/// THE BINDING HOLDS THEM, NOT THE STORE. A finite sequence's values are wire representations,
/// and the store has no wire form; the store's windowed `list`/`revisions` reads are what the
/// sequence is taken OVER. So the cursor table lives where the wire form does — the state is the
/// service's choice (core.lumen#Cursor, [cursor-state-service-choice]), and this subject keeps it
/// keyed by the cursor rather than encoding it in the URL.
///
/// A FINITE SEQUENCE IS A SNAPSHOT TAKEN AT `enumerate`, which is what makes "fetching the same
/// cursor again never skips a value" true by construction: a later write to the scope cannot move
/// a delivered position.
#[derive(Clone)]
enum Sequence {
    /// `enumerate` of the scope, or `revisions`: every value, first to last.
    Snapshot(std::sync::Arc<Vec<serde_json::Value>>),
    /// An infinite Stream bead the store keeps, read through the store's own `pull`.
    Stream(p::ResourceId),
    /// The rest of an `export`, read through the store's own `export` (`revisions` selects history).
    Export { revisions: bool },
}

/// One sink an `import` minted (core.lumen#Sink): private to the caller it answered, so it has
/// exactly one writer.
struct SinkState {
    strategy: p::ImportStrategy,
    /// Every record accepted so far, in ordinal order. Applied as a whole when the sink closes:
    /// the store's `import` is all-or-nothing over a whole export, and the sink is where the
    /// export is reassembled from its pushes.
    records: Vec<p::ExportRecord>,
    accepted_through: u64,
    /// The final ack, once the sink is closed or aborted. A retry of the close returns it again;
    /// a new item faults `410`.
    outcome: Option<crate::wire::WirePushAck>,
}

/// The cursors and sinks this subject has minted. Serials are never reused, so a serial below
/// `next` that is no longer held was minted and has EXPIRED (`410`), while one never minted names
/// nothing (`404`).
#[derive(Default)]
struct Minted {
    next: u64,
    sequences: std::collections::BTreeMap<u64, Sequence>,
    sinks: std::collections::HashMap<u64, std::sync::Arc<tokio::sync::Mutex<SinkState>>>,
}

/// How many finite sequences this subject holds before the oldest expires. A finite cursor lives
/// as long as the service decides (core.lumen#Cursor, [cursor-validity]); this is that decision.
const HELD_SEQUENCES: usize = 256;

impl Minted {
    fn serial(&mut self) -> u64 {
        let s = self.next;
        self.next += 1;
        s
    }

    fn hold(&mut self, seq: Sequence) -> u64 {
        let s = self.serial();
        self.sequences.insert(s, seq);
        while self.sequences.len() > HELD_SEQUENCES {
            let oldest = *self.sequences.keys().next().expect("non-empty");
            self.sequences.remove(&oldest);
        }
        s
    }
}

/// A cursor token: `{serial}.{position}`, the position base64url so any store cursor fits one
/// path segment. Opaque to a caller (core.lumen#Cursor).
fn cursor_token(serial: u64, position: &str) -> String {
    format!("{serial}.{}", crate::http::b64url_encode(position.as_bytes()))
}

fn read_cursor_token(tok: &str) -> Option<(u64, String)> {
    let (s, pos) = tok.split_once('.')?;
    let serial = s.parse().ok()?;
    let pos = String::from_utf8(crate::http::b64url_decode(pos)).ok()?;
    Some((serial, pos))
}

/// The `next` a window carries: the cursor's absolute URL, with the window size the selection
/// asked for so a follower keeps it unless it overrides `limit` (core.lumen#Cursor).
fn cursor_url(base: &str, serial: u64, position: &str, limit: Option<u32>) -> String {
    let mut url = format!("{base}/{}{}", crate::route::CURSOR_ROOT, cursor_token(serial, position));
    if let Some(l) = limit {
        url.push_str(&format!("?limit={l}"));
    }
    url
}

/// The Page or jsonl answer of one window, with `Cache-Control: no-store` (core.lumen#pull,
/// [pull-no-store]). In jsonl the continuation rides `Link: <next>; rel="next"` (D.6).
fn window_response(items: Vec<serde_json::Value>, next: Option<String>, head: Option<bool>, jsonl: bool) -> HttpResponse {
    let resp = if jsonl {
        let mut body = Vec::new();
        for v in &items {
            body.extend_from_slice(&serde_json::to_vec(v).unwrap());
            body.push(b'\n');
        }
        let r = HttpResponse::jsonl(200, body);
        match &next {
            Some(n) => r.header("link", &format!("<{n}>; rel=\"next\"")),
            None => r,
        }
    } else {
        let page = crate::wire::WirePage { items, next, head };
        HttpResponse::json(200, serde_json::to_vec(&page).unwrap())
    };
    resp.header("cache-control", "no-store")
}

fn not_minted(what: &str, tok: &str) -> HttpResponse {
    HttpResponse::json(
        404,
        problem_body(404, "resource-not-found", &format!("`{tok}` names no {what} this service minted")),
    )
}

impl<S: BdpScope> Server<S> {
    pub fn new(scope: S) -> Self {
        Self { scope, public_base: None, minted: std::sync::Mutex::new(Minted::default()) }
    }

    /// Set the scope's public base URL so `create` can emit an absolute `Location`.
    pub fn with_public_base(mut self, base: impl Into<String>) -> Self {
        self.public_base = Some(base.into());
        self
    }

    /// Accept-and-handle loop. Sequential by design (spike); each connection is one
    /// request/response then close. Runs until the listener errors or the future is dropped.
    pub async fn serve(&self, listener: tokio::net::TcpListener) -> std::io::Result<()> {
        loop {
            let (mut stream, _peer) = listener.accept().await?;
            match read_request(&mut stream).await {
                Ok(req) => {
                    let resp = self.handle(req).await;
                    let _ = write_response(&mut stream, &resp).await;
                }
                Err(_) => { /* malformed request: drop the connection */ }
            }
        }
    }

    /// Route one request to a primitive and encode the outcome. Routing goes through
    /// `route::parse_raw`: the nine paths the generated OpenAPI binds, with the action fence
    /// (`/-/`) matched on the RAW path. The pre-0.2.3 `/verb` sub-path convention is retired;
    /// `:verb` survives ONLY for the surfaces the OpenAPI does not bind (discovery, `apply`,
    /// `eval`, `resolve-alias`), which are this subject's own and not spec'd (see `route.rs`).
    pub async fn handle(&self, req: HttpRequest) -> HttpResponse {
        // Every response names the request's cause: the caller's `BDP-Cause`, or one minted here
        // (core.lumen D.6).
        let cause = req.header("bdp-cause").map(str::to_string).unwrap_or_else(mint_cause);
        let resp = problem_content_type(self.dispatch(req).await);
        if resp.header_value("BDP-Cause").is_some() {
            return resp;
        }
        resp.header("BDP-Cause", &cause)
    }

    async fn dispatch(&self, req: HttpRequest) -> HttpResponse {
        use crate::route::Route;
        let (route, _style) = crate::route::parse_raw(&req.method, &req.raw_path, &req.path);
        match route {
            Route::Get(id) => self.do_get(&req, &id).await,
            Route::ScopeCreate => self.do_create(&req).await,
            Route::Put(id) => self.do_put(&req, &id).await,
            Route::Patch(id) => self.do_patch(&req, &id).await,
            Route::Delete(id) => self.do_delete(&req, &id).await,
            Route::ScopeApply => self.do_apply(&req).await,
            Route::ScopeCapabilities => self.do_capabilities(&req),
            Route::ServiceDescriptor => self.do_service_descriptor(),
            Route::ScopeResolveAlias => self.do_resolve_alias(&req).await,
            Route::ScopeEnumerate => self.do_enumerate(&req).await,
            Route::StreamEnumerate(ref id) => self.do_enumerate_stream(&req, id).await,
            Route::ScopeExport => self.do_export(&req).await,
            Route::ScopeEval => unmapped("eval not mapped in the spike"),
            Route::ScopeImport => self.do_import(&req).await,
            Route::Pull(ref id) => self.do_pull(&req, id).await,
            Route::Push(ref id) => self.do_push(&req, id).await,
            Route::Revisions(id) => self.do_revisions(&req, &id).await,
            // The fence split succeeded but named no known action, or named one with the wrong
            // method / id-ness. 404 rather than 400: the request is well-formed and simply names
            // nothing, which is what the spec says.
            Route::UnknownAction => HttpResponse::json(
                404,
                problem_body(404, "resource-not-found", "no such protocol action past the fence"),
            ),
            // The id LEFT of the fence contains a bare `-` segment, which no resource-id segment
            // may be — a literal hyphen-only segment must arrive as `%2D`. Malformed id, so 400.
            Route::InvalidFencedId => HttpResponse::json(
                400,
                problem_body(400, "bad-request", "a resource-id segment may not be a bare `-`"),
            ),
            Route::Call(op_path) => self.do_call(&req, &op_path).await,
            Route::Unroutable => {
                HttpResponse::json(400, problem_body(400, "bad-request", "Unroutable request"))
            }
        }
    }

    /// THE RESERVED-ROOT REFUSAL (core.lumen#PathString, #925): "WRITES UNDER A RESERVED ROOT ARE
    /// REFUSED BY DEFAULT". A client `create`, `put`, `patch` or `delete` whose id — for `create`,
    /// whose `requestedId`, either arm — lies under `sys` or `bdp` is refused `400
    /// invalid-parameter`, unless the resource that owns the path sanctions the verb. Core
    /// sanctions exactly one family: the alias writes at `sys/aliases/{name}`, and only while the
    /// scope advertises `aliases`. Nothing under `sys/packages/` is sanctioned.
    ///
    /// WHY HERE, IN THE WIRE HANDLERS, AND NOT IN THE STORE. The rule binds CLIENT writes. The
    /// subject's own system resources are not client writes and never pass through here: the
    /// channels `enumerate`/`revisions` open under `sys/channels/` live in this binding's
    /// `OpenedChannels`, not the store, and the intrinsic stdlib `reflect` at
    /// `sys/packages/stdlib/reflect` is served by the scope without a bead. A check in the store's
    /// `put` would also bind every internal commit, which is not what the rule says.
    ///
    /// `exact` is whether the write names its id exactly: `put`/`patch`/`delete` always do, and a
    /// `create` does only on the `exact` arm. An alias's name is always the caller's
    /// (core.lumen#Alias: a `create` under `sys/aliases/` with the `prefix` arm is refused), so a
    /// `prefix` proposal is refused even where aliases are sanctioned.
    fn reserved_root_refusal(&self, verb: &str, id: &str, exact: bool) -> Option<HttpResponse> {
        if !crate::route::is_reserved_root(id) {
            return None;
        }
        let alias_name = id.trim_start_matches('/').strip_prefix(ALIAS_ROOT).unwrap_or("");
        if exact && !alias_name.is_empty() && self.scope_advertises_aliases() {
            return None;
        }
        Some(refuse_reserved_root(verb, id))
    }

    /// Does the wrapped scope ADVERTISE `aliases`? Read from `capabilities()`, never assumed.
    fn scope_advertises_aliases(&self) -> bool {
        self.scope.capabilities().iter().any(|c| matches!(c, p::PrimitiveCapabilities::Aliases(_)))
    }

    /// Capability discovery: advertise the wrapped scope's REAL `capabilities()` so a client (e.g.
    /// `RemoteScope`) can proxy them instead of guessing. Per Donna's advertised⟹implemented ruling
    /// the wire representation of the scope must be faithful — this is what makes that possible.
    fn do_capabilities(&self, req: &HttpRequest) -> HttpResponse {
        // An Intrinsic is not pinnable, at any rev (core.lumen#StorageClass).
        if req.query.get("revision").is_some() {
            return intrinsic_not_pinnable();
        }
        let caps = crate::wire::WireCapabilities::from_traits(
            &self.scope.scope_capabilities(),
            &self.scope.capabilities(),
        );
        // `/sys/capabilities` is a `get` on a /sys bead, so the 200 is a `rep<Capabilities>`
        // envelope — the capabilities document rides in `body`, not at the root (Donna's ruling).
        let rep = crate::wire::WireCapabilitiesRep::wrap(caps);
        let etag = format!("\"{}\"", rep.id.rev.as_deref().unwrap_or_default());
        if req.header("if-none-match").map(str::trim) == Some(etag.as_str()) {
            return HttpResponse::new(304).header("ETag", &etag);
        }
        HttpResponse::json(200, serde_json::to_vec(&rep).unwrap()).header("ETag", &etag)
    }

    /// `GET /` — the discovery signpost. Returns a THIN ServiceDescriptor
    /// (core.lumen#ServiceDescriptor): the protocol version and typed links to the well-known
    /// resources, never the resources themselves. With `get` and `/sys/capabilities` it is the
    /// mandatory floor.
    fn do_service_descriptor(&self) -> HttpResponse {
        // The link set is absolute per the spec, built from the scope's public base — the same
        // source `create` uses for an absolute `Location`. Absent a base, the relations are
        // omitted, and `base` is then also omitted rather than guessed.
        //
        // ONLY `serviceMeta` is advertised, because `/sys/capabilities` is the only one of these
        // paths this subject actually routes. `serviceDesc` (`/bdp/openapi`) and `changes`
        // (`/sys/changes`) are both omitted: neither has a match arm, so both fall through to
        // `Route::Unroutable` and are answered `400 bad-request` — advertising either would send
        // a client that follows the relation to a request this server refuses, and would blame
        // that client for a defect of ours.
        //
        // Omitting them is the honest and the conformant answer. Both are OPTIONAL members of
        // core.lumen#ServiceLinks, and that type is explicit that a relation's absence means the
        // service does not offer it. Neither path is part of the mandatory floor either — that
        // floor is `get`, the `GET /` ServiceDescriptor and a readable `/sys/capabilities`
        // (core.lumen#ServiceDescriptor), which is exactly what remains advertised here.
        let links = match &self.public_base {
            Some(b) => crate::wire::WireServiceLinks {
                service_desc: None,
                service_meta: Some(format!("{b}/sys/capabilities")),
                service_doc: None,
                changes: None,
            },
            None => crate::wire::WireServiceLinks::default(),
        };
        let wire = crate::wire::WireServiceDescriptor {
            version: BDP_VERSION.to_string(),
            revision: None,
            scope: None,
            base: self.public_base.clone(),
            links,
        };
        HttpResponse::json(200, serde_json::to_vec(&wire).unwrap())
    }

    /// aliases capability: resolve `?name=` to the stored target ref (resource-model.md §65). The
    /// body is a bare ref (the stored target, with its own pinning); not advertised ⇒ 501, so a
    /// caller falls back to list(kind=alias)+get.
    async fn do_resolve_alias(&self, req: &HttpRequest) -> HttpResponse {
        let Some(name) = req.query.get("name") else {
            return HttpResponse::json(400, problem_body(400, "bad-request", "resolve-alias requires a ?name= parameter"));
        };
        match self.scope.resolve_alias(name).await {
            Ok(res) if res.not_implemented => unmapped("resolve_alias not implemented by this scope"),
            Ok(res) => match res.value {
                Some(reference) => {
                    let wire = WireResourceId::from_trait(&reference);
                    attach(HttpResponse::json(200, serde_json::to_vec(&wire).unwrap()), &res.protocol)
                }
                None => unmapped("resolve_alias not implemented by this scope"),
            },
            Err(e) => problem_response(&e),
        }
    }

    /// THE FOUR SELECTOR PARAMS ARE NOW CARRIED. `get` declares five query params
    /// (core.lumen#show — `revision`, `include`, `omit`, `expand`, `select`) and this binding read
    /// only the first, passing `None` for the selector. A client projecting a read got `200` and a
    /// full representation: the silent-failure class, and four of this binding's dropped inputs at
    /// one site.
    async fn do_get(&self, req: &HttpRequest, id_seg: &str) -> HttpResponse {
        let rid = resource_id_from(id_seg, req.query.get("revision").map(|s| s.as_str()));
        let selector = selector_from(req);
        match self.scope.get(&rid, selector.as_ref()).await {
            Ok(res) => {
                let protocol = res.protocol.clone();
                match res.value {
                    Some(rep) => {
                        let wire = WireRepresentation::from_trait(&rep);
                        let body = serde_json::to_vec(&wire).unwrap();
                        let mut r = attach(HttpResponse::json(200, body), &protocol);
                        // Representation carries its own rev; surface it as the ETag when the
                        // envelope didn't already (the read's validator).
                        if protocol.rev.is_none() {
                            if let Some(rv) = rep_rev(&rep) {
                                r = r.header("ETag", &format!("\"{}\"", rv));
                            }
                        }
                        r
                    }
                    None => unmapped("get not implemented by this scope"),
                }
            }
            Err(e) => problem_response(&e),
        }
    }

    async fn do_apply(&self, req: &HttpRequest) -> HttpResponse {
        let wwrites: Vec<WireWrite> = match serde_json::from_slice(&req.body) {
            Ok(w) => w,
            Err(e) => return HttpResponse::json(400, problem_body(400, "bad-request", &format!("bad write-set: {e}"))),
        };
        // THE CHANNEL THAT JUST CLOSED, CLOSED HERE TOO. `bCreate` carries the same
        // `WireCreateRequest`, and `into_body` no longer reads a bare `id`. Without this check a
        // batched create carrying one would be ACCEPTED and the id silently replaced by a minted
        // one -- the removal of a working channel turned into a silent drop, which is worse than
        // the forging it replaces.
        //
        // SCOPED TO `BareId` DELIBERATELY. `apply`'s `bCreate` does not refuse the service-managed
        // members either (`retired`/`provenance`/`createdAt` ride through `into_body` and are
        // dropped), but that gap PRE-DATES this change and closing it is a separate obligation with
        // its own cases. Fixing it here would hide which half this commit is answerable for.
        if wwrites.iter().any(|w| matches!(w, WireWrite::Create { draft } if draft.id.is_some())) {
            return HttpResponse::json(
                400,
                problem_body(
                    400,
                    "invalid-parameter",
                    "a `bCreate` write carries a bare `id`; the caller-proposed identity rides \
                     `requestedId` (core.lumen#rep), and a bare `id` is refused on `create` in a \
                     write-set exactly as it is on `POST /-/create`",
                ),
            );
        }
        // A write-set is made of the same four writes, so the reserved-root refusal holds for each
        // member (core.lumen#PathString); one refused member refuses the whole set, before commit.
        for w in &wwrites {
            let (verb, id, exact) = match w {
                WireWrite::Create { draft } => match draft.requested_id.as_ref() {
                    Some(r) => ("create", r.value.as_str(), r.kind == "exact"),
                    None => continue,
                },
                WireWrite::Put { resource, .. } => ("put", resource.id.as_str(), true),
                WireWrite::Patch { resource, .. } => ("patch", resource.id.as_str(), true),
                WireWrite::Delete { resource, .. } => ("delete", resource.id.as_str(), true),
            };
            if let Some(refusal) = self.reserved_root_refusal(verb, id, exact) {
                return refusal;
            }
        }
        let writes: Vec<p::Write> = wwrites.into_iter().map(|w| w.into_trait()).collect();
        match self.scope.apply(&writes).await {
            Ok(res) if res.not_implemented => unmapped("apply not implemented by this scope"),
            Ok(res) => {
                let protocol = res.protocol.clone();
                let refs = res.value.unwrap_or_default();
                let wire: Vec<WireResourceId> = refs.iter().map(WireResourceId::from_trait).collect();
                let body = serde_json::to_vec(&wire).unwrap();
                attach(HttpResponse::json(200, body), &protocol)
            }
            Err(e) => problem_response(&e),
        }
    }

    async fn do_create(&self, req: &HttpRequest) -> HttpResponse {
        let wreq: WireCreateRequest = match serde_json::from_slice(&req.body) {
            Ok(w) => w,
            Err(e) => return write_body_parse_refusal("CreateRequest", &e),
        };
        // `retired` IS REFUSED ON CREATE, which is half of a divergence `put` holds the other end
        // of. core.lumen#rep: "`retired` is SERVICE-MANAGED — minted only by `delete`, refused on
        // `create` and ignored on `put`"; and "a write can neither forge nor clear a tombstone".
        //
        // WHY HERE AND NOT IN SERDE. `create` and `put` share `WireCreateRequest`, so serde can
        // only answer ONCE for both ops — `deny_unknown_fields` with no field refuses it for both,
        // which is right here and wrong for `put`, whose rule is that a read-only member is
        // "IGNORED, never faulted — so a `get` → `put` round-trip of a whole representation is
        // safe". The field is therefore admitted on the type and the two handlers diverge.
        //
        // The two normative lines collide on this one cell and BOTH survive it: `put`'s rationale
        // is round-trip safety, and a round-trip never CREATES, so it does not reach create; the
        // tombstone rationale does, because `retired: true` at birth forges one. The specific
        // carves out of the general.
        // THE SET, NOT THE MEMBER. `provenance` and `createdAt` were refused only incidentally, by
        // `deny_unknown_fields`, under the unregistered `bad-request` and only while undeclared.
        // AND `id` JOINED THE SET, which is the half that changed. core.lumen#rep: "`id` joins
        // this set -- ignored on `put` (the URL is authoritative) and refused on `create` as a bare
        // representation member -- because the caller-proposed identity is carried instead by
        // `create`'s `requestedId`, the one proposal channel." The ordering and the reason strings
        // live in `WireCreateRequest::create_refusal`; see its note on why `BareId` is first.
        if let Some(r) = wreq.create_refusal() {
            let detail = match r {
                crate::wire::CreateRefusal::ServiceManaged(m) => format!(
                    "`{m}` is service-managed: the service sets it and a writer never does. A \
                     `create` cannot forge it. (`put` ignores the whole set instead — the \
                     round-trip case.)"
                ),
                crate::wire::CreateRefusal::BareId => {
                    // THE REFUSAL NAMES THE REPLACEMENT, because this one is the only member of
                    // the set a caller has a legitimate intent for. Telling it `id` is read-only
                    // and stopping there would read as "this scope will not let me choose an id",
                    // which is false -- and is exactly the misreading core.lumen#rep forecloses:
                    // "Refusing a bare `id` on `create` therefore does NOT break
                    // `clientProposedId`: a client proposes through `requestedId`, not by forging
                    // an `id` into the representation."
                    "a bare `id` is refused on `create`: it is a representation member, and the \
                     caller-proposed identity rides `requestedId` instead — the one proposal \
                     channel. Send `\"requestedId\": {\"kind\": \"exact\", \"value\": \"…\"}` (or \
                     `\"prefix\"` where the scope mints a leaf). (`put` ignores a body `id`: the URL \
                     is authoritative.)"
                        .to_string()
                }
            };
            return HttpResponse::json(400, problem_body(400, "invalid-parameter", &detail));
        }
        // THE DUAL ON `clientProposedId`, AND IT IS NOW KEYED ON `requestedId`. A scope advertising
        // it false mints its own ids, so a caller-supplied one is refused rather than quietly
        // overwritten -- a create that silently allocated a DIFFERENT id than the one asked for
        // would hand back a Location the caller did not request and could not predict.
        //
        // READ BEFORE `into_body()`, AND THE ARM MATTERS. The cap governs the MEMBER, so it is
        // checked against `requested_id.is_some()` -- not against the lowered `Option<Id>`, which
        // is `None` for the `prefix` arm. Keying it on the lowered value would let a `prefix`
        // proposal through a scope advertising `clientProposedId: false` and have it mint an id
        // anyway: the refusal would skip the one arm it cannot lower.
        // A `requestedId` under a reserved root is refused whichever arm carries it
        // (core.lumen#PathString). Checked before the arm and `clientProposedId` declines, so the
        // refusal names the root rather than an arm this scope happens not to support.
        if let Some(r) = wreq.requested_id.as_ref() {
            if let Some(refusal) = self.reserved_root_refusal("create", &r.value, r.kind == "exact") {
                return refusal;
            }
        }
        let requested_arm = wreq.requested_id.as_ref().map(|r| r.kind.clone());
        if requested_arm.is_some() && self.create_caps().is_some_and(|cc| !cc.client_proposed_id) {
            return unadvertised(
                "create",
                "clientProposedId",
                "this scope advertises `clientProposedId: false`; omit `requestedId` and read the \
                 minted id from the response",
            );
        }
        // PER-ARM SUPPORT IS DISCOVERED BY PROPOSING, and that is the single bool's accepted cost.
        // core.lumen#create: "`clientProposedId` advertises that `requestedId` is honored but does
        // NOT distinguish its RequestedId arms: a scope advertising it MAY support a subset —
        // `exact` but not `prefix`, say — and declines an unsupported arm `400`
        // (`invalid-parameter`) naming it". This binding lowers to `create(Option<Id>, CreateBody)`
        // and so supports `exact` only; `prefix` has nowhere to go and is DECLINED rather than
        // silently minted.
        if let Some(arm) = requested_arm.as_deref().filter(|a| *a != "exact") {
            return unadvertised(
                "create",
                "requestedId.kind",
                &format!(
                    "`requestedId.kind: \"{arm}\"` is not supported here. `clientProposedId` is one \
                     bool across both arms, so per-arm support is discovered by proposing; this \
                     scope honors `exact` only"
                ),
            );
        }
        // INPUT-DEFENSE ON `authority.scope` (gastownhall/bdp#510). `Scope` is the closed union
        // `oneOf[null, AbsoluteUri, const "uri"]` (#506); a value outside it — a bare word like
        // `"peerstore"` — has NO canonical `Scope` form, so it cannot be normalized at read.
        // `authority` is writable (#495), so admitting such a value and echoing it on a later `get`
        // would emit a `Resource` whose `authority.scope` fails `#/$defs/Scope`: a non-conformant
        // EMISSION, and conformance is a property of what the server emits, never inherited-as-excuse
        // from the client (Lydia). Donna ruled input-defense a MUST on create, so validate the value
        // HERE and refuse the un-normalizable one `400`. Create INPUT only: `to_trait` is shared with
        // the storage-echo read path and must not reject a value it is merely reflecting back.
        if let Some(scope) = wreq.authority.as_ref().and_then(|a| a.scope.as_deref()) {
            if !scope_is_conformant(scope) {
                return HttpResponse::json(
                    400,
                    problem_body(
                        400,
                        "invalid-parameter",
                        &format!(
                            "`authority.scope` {scope:?} is not a `Scope`: the closed union admits \
                             only an absolute URI (a peer store) or the token `\"uri\"` \
                             (core.lumen#Scope, #506). A bare word has no canonical form, so it \
                             cannot be stored and echoed conformantly and is refused here rather \
                             than emitted non-conformant on a later `get`."
                        ),
                    ),
                );
            }
        }
        let (proposed, body) = wreq.into_body();
        match self.scope.create(proposed, body).await {
            Ok(res) if res.not_implemented => unmapped("create not implemented by this scope"),
            Ok(res) => {
                let (wire, loc) = write_result_wire(&res);
                let location = match &self.public_base {
                    Some(base) => format!("{base}{loc}"), // absolute (ratified)
                    None => loc,                           // relative (spike fallback)
                };
                let body = serde_json::to_vec(&wire).unwrap();
                attach(HttpResponse::json(201, body).header("location", &location), &res.protocol)
            }
            Err(e) => problem_response(&e),
        }
    }

    /// `GET /-/enumerate` — a CHANNEL FACTORY over the scope's current resources
    /// (core.lumen#enumerate).
    ///
    /// The answer is a `Page` (`ResourcePage`): the first matches in `items` and, when more remain,
    /// a `channel` holding EVERY match from the first, with a `cursor` just after `items`. When
    /// every match fits, neither. `limit: 0` sends no items and ALWAYS names a channel, with no
    /// cursor. The answer carries `Cache-Control: no-store`, because each request opens its own
    /// channel. See [`OpenedChannels`] for what the channel is and why it is a snapshot.
    ///
    /// THE SELECTION TRAVELS ONCE (core.lumen#enumerate): `where`, `sort` and the projection are
    /// checked HERE, and a fault in any of them is raised by `enumerate`, never by a later `pull`.
    ///
    /// A `where` FILTER IS REFUSED, NOT IGNORED. `InMemScope::list` really does evaluate
    /// conditions — but this binding has no wire encoding for a `Filter`. Accepting the parameter
    /// and enumerating everything would hand back an unfiltered answer to a caller who believes
    /// they filtered: the same defect as `do_put` reading no `If-Match` (#419). So an un-encodable
    /// filter is an un-offered capability, and `RemoteScope` advertises
    /// `EnumerateCaps { conditions: [] }` over this binding, so a client learns that from
    /// discovery rather than from a 501.
    ///
    /// A PROJECTION IS REFUSED for the same reason, and it was silently dropped while this read was
    /// `list`: nothing here read `select`/`include`/`omit`/`expand`. This subject implements no
    /// projection, so a scope advertising `EnumerateCaps.selector: false` declines it `400`, the
    /// advertised-false rule `export` states (core.lumen#export).
    async fn do_enumerate(&self, req: &HttpRequest) -> HttpResponse {
        // ONE PATTERN: core.lumen#Transport, "`transport` is a parameter of `pull` only" — the first
        // answer of `enumerate` is a `Page`, and a `transport` header sent to it is not read.
        if req.query.contains_key("where") {
            return unmapped(
                "enumerate `where` filtering is not carried by this binding — no wire encoding for \
                 a Filter is pinned, so the capability is not offered here rather than ignored",
            );
        }
        let limit = match parse_limit(req) {
            Ok(l) => l,
            Err(resp) => return resp,
        };
        // `?sort=` IS CARRIED, unlike `where`. #548 pins `sort` as a request parameter a scope
        // advertises (`EnumerateCaps.sort`), and the capability already rides discovery, so this
        // binding offers the ordering rather than declining it. A bad field reaches the scope and
        // faults there (even on an empty scope); a malformed `sort` value faults in `parse_sort`.
        let sort = match parse_sort(req) {
            Ok(s) => s,
            Err(resp) => return resp,
        };
        let caps = self.enumerate_caps();
        if selector_from(req).is_some() {
            return if caps.as_ref().is_some_and(|c| c.selector) {
                unmapped("enumerate advertises a projection this binding cannot carry")
            } else {
                unadvertised(
                    "enumerate",
                    "selector",
                    "`EnumerateCaps.selector` is advertised false: this scope does not project, \
                     so a `select` on `enumerate` is declined rather than answered unprojected",
                )
            };
        }
        // EVERY MATCH, walked to the end of the store's own windows: the channel holds the whole
        // sequence from its first value, so the first answer is cut from it rather than the other
        // way round.
        let mut values: Vec<serde_json::Value> = Vec::new();
        let mut after: Option<p::Cursor> = None;
        loop {
            let page = p::Page { after: after.clone(), from: None, limit: None };
            match self.scope.list(&p::ListFilter(vec![]), &sort, page).await {
                Ok(res) if res.not_implemented => return unmapped("enumerate not implemented by this scope"),
                Ok(res) => {
                    let Some(reps) = res.value else { return unmapped("enumerate returned no value") };
                    let empty = reps.is_empty();
                    values.extend(reps.iter().map(|r| {
                        serde_json::to_value(WireRepresentation::from_trait(r)).expect("a representation serializes")
                    }));
                    match res.protocol.cursor {
                        // An empty window that still claims a cursor would loop for ever.
                        Some(c) if !empty => after = Some(c),
                        _ => break,
                    }
                }
                Err(e) => return problem_response(&e),
            }
        }
        self.first_answer(req, values, limit, caps.and_then(|c| c.max_limit))
    }

    /// This scope's `EnumerateCaps`, if `enumerate` is advertised at all.
    fn enumerate_caps(&self) -> Option<p::EnumerateCaps> {
        self.scope.capabilities().into_iter().find_map(|c| match c {
            p::PrimitiveCapabilities::Enumerate(e) => Some(e),
            _ => None,
        })
    }

    /// The base this subject mints URLs under: its public base, else the `Host` the request named.
    fn base(&self, req: &HttpRequest) -> String {
        match (&self.public_base, req.header("host")) {
            (Some(b), _) => b.trim_end_matches('/').to_string(),
            (None, Some(h)) => format!("http://{h}"),
            (None, None) => "http://localhost".to_string(),
        }
    }

    /// The first answer of a finite sequence, cut from EVERY value it holds (core.lumen#enumerate,
    /// [enumerate-page-and-next]): the first `limit` values in `items`, and `next` — a cursor just
    /// after them — while more remain. `limit: 0` sends no items and a cursor at the start. When
    /// every value fits there is no `next`: that is the end of a finite sequence.
    ///
    /// An absent `limit` is the service's choice, bounded by `maxLimit` when one is advertised
    /// (core.lumen#Page, "Windows"); this subject chooses everything up to that bound.
    fn first_answer(
        &self,
        req: &HttpRequest,
        values: Vec<serde_json::Value>,
        limit: Option<u32>,
        max_limit: Option<u32>,
    ) -> HttpResponse {
        let total = values.len();
        let window = match (limit, max_limit) {
            (Some(l), Some(m)) => l.min(m) as usize,
            (Some(l), None) => l as usize,
            (None, Some(m)) => m as usize,
            (None, None) => total,
        };
        if window >= total && limit != Some(0) {
            return window_response(values, None, None, false);
        }
        let items = values[..window].to_vec();
        let base = self.base(req);
        let serial = self.minted.lock().unwrap().hold(Sequence::Snapshot(std::sync::Arc::new(values)));
        let next = cursor_url(&base, serial, &window.to_string(), limit.filter(|l| *l > 0));
        window_response(items, Some(next), None, false)
    }

    /// `GET /{stream}/-/enumerate` — read a Stream bead (core.lumen#Stream,
    /// [stream-read-with-enumerate]). The answer is the first window and a `next` that always
    /// continues, because the Stream is infinite; `from` picks the start ([stream-start-from]) and
    /// with none it starts at the oldest retained value. `sort` is refused: a Stream's order is its
    /// own ([stream-order-fixed]).
    async fn do_enumerate_stream(&self, req: &HttpRequest, id_seg: &str) -> HttpResponse {
        if req.query.contains_key("sort") {
            return HttpResponse::json(
                400,
                problem_body(400, "invalid-parameter", "a Stream's order is its own, so `sort` is refused on it"),
            );
        }
        if req.query.contains_key("where") || selector_from(req).is_some() {
            return unadvertised(
                "enumerate",
                "streams",
                "`EnumerateCaps.streams` advertises neither `filter` nor `selector`, so a Stream read \
                 declines `where` and a projection rather than answering them unapplied",
            );
        }
        let limit = match parse_limit(req) {
            Ok(l) => l,
            Err(resp) => return resp,
        };
        let from = match req.query.get("from") {
            None => None,
            Some(raw) => match raw.parse::<u64>() {
                Ok(o) => Some(p::Ordinal(o)),
                Err(_) => {
                    return HttpResponse::json(
                        400,
                        problem_body(400, "invalid-parameter", &format!("`from` must be an ordinal; got `{raw}`")),
                    )
                }
            },
        };
        let stream = resource_id_from(id_seg, None);
        self.read_stream(req, stream, p::Page { after: None, from, limit }, limit, None).await
    }

    /// One window of an infinite Stream, from the store's own `pull`, and the cursor that
    /// continues it. `serial` is the cursor's own when this is a `pull`; an `enumerate` mints one.
    async fn read_stream(
        &self,
        req: &HttpRequest,
        stream: p::ResourceId,
        page: p::Page,
        limit: Option<u32>,
        serial: Option<u64>,
    ) -> HttpResponse {
        let jsonl = req.header("transport").is_some_and(|t| t.trim().eq_ignore_ascii_case("jsonl"));
        let start = page
            .after
            .as_ref()
            .map(|c| String::from_utf8_lossy(&c.0).into_owned())
            .or_else(|| page.from.as_ref().map(|p::Ordinal(o)| o.saturating_sub(1).to_string()))
            .unwrap_or_else(|| "0".to_string());
        match self.scope.pull(&stream, page, None, None).await {
            Ok(res) if res.not_implemented => unmapped("pull not implemented by this scope"),
            Ok(res) => {
                let Some(values) = res.value else { return unmapped("pull returned no value") };
                let items: Vec<serde_json::Value> = values
                    .iter()
                    .map(|e| serde_json::from_slice(e.0.as_ref()).unwrap_or(serde_json::Value::Null))
                    .collect();
                // AN INFINITE STREAM ALWAYS CONTINUES: past the last value read, or where this
                // window started when it read nothing.
                let position = match &res.protocol.cursor {
                    Some(c) => String::from_utf8_lossy(&c.0).into_owned(),
                    None => (start.parse::<u64>().unwrap_or(0) + items.len() as u64).to_string(),
                };
                let base = self.base(req);
                let serial = serial.unwrap_or_else(|| self.minted.lock().unwrap().hold(Sequence::Stream(stream.clone())));
                let next = cursor_url(&base, serial, &position, limit);
                let head = Some(res.protocol.head.unwrap_or(res.protocol.cursor.is_none()));
                window_response(items, Some(next), head, jsonl)
            }
            Err(e) => problem_response(&e),
        }
    }

    /// `GET <cursor>` — `pull` follows a cursor this subject minted (core.lumen#pull,
    /// [pull-at-the-cursor]). The cursor is the whole address: it is bound to its sequence and the
    /// selection it came from, and the caller may override only `limit`.
    ///
    /// `transport`: `page` (the default) answers a `Page` with its own `next`; `jsonl` answers one
    /// run of lines and `Link: <next>; rel="next"` while the sequence continues. `sse` is refused
    /// as UNIMPLEMENTED (`501`): this subject advertises `PullCaps.sse: false`, and a `400` would
    /// be a false statement about the spec, where `sse` is legal on `pull`.
    async fn do_pull(&self, req: &HttpRequest, tok: &str) -> HttpResponse {
        let jsonl = match req.header("transport").map(|f| f.trim().to_ascii_lowercase()).as_deref() {
            None | Some("") | Some("page") => false,
            Some("jsonl") => true,
            Some("sse") => return unmapped("pull `transport=sse` is not implemented by this binding"),
            Some(other) => {
                return HttpResponse::json(
                    400,
                    problem_body(400, "invalid-parameter", &format!("`transport` must be page | jsonl | sse; got `{other}`")),
                )
            }
        };
        let limit = match parse_limit(req) {
            Ok(l) => l,
            Err(resp) => return resp,
        };
        let Some((serial, position)) = read_cursor_token(tok) else { return not_minted("cursor", tok) };
        let held = {
            let table = self.minted.lock().unwrap();
            match table.sequences.get(&serial) {
                Some(seq) => Ok(seq.clone()),
                None if serial < table.next && !table.sinks.contains_key(&serial) => Err(true),
                None => Err(false),
            }
        };
        let seq = match held {
            Ok(seq) => seq,
            // MINTED AND EXPIRED is `410`; never minted is `404` (core.lumen#pull,
            // [pull-unknown-or-expired]). The client restarts from the enumerate URL.
            Err(true) => {
                return HttpResponse::json(
                    410,
                    problem_body(410, "cursor-expired", &format!("`{tok}` has expired; restart the read")),
                )
            }
            Err(false) => return not_minted("cursor", tok),
        };
        match seq {
            Sequence::Snapshot(values) => {
                let Some(start) = position.parse::<usize>().ok().filter(|s| *s <= values.len()) else {
                    return not_minted("cursor", tok);
                };
                let end = match limit {
                    Some(l) => start.saturating_add(l as usize).min(values.len()),
                    None => values.len(),
                };
                let next = (end < values.len())
                    .then(|| cursor_url(&self.base(req), serial, &end.to_string(), limit.filter(|l| *l > 0)));
                window_response(values[start..end].to_vec(), next, None, jsonl)
            }
            Sequence::Stream(stream) => {
                let after = Some(p::Cursor(bytes::Bytes::from(position.into_bytes())));
                self.read_stream(req, stream, p::Page { after, from: None, limit }, limit, Some(serial)).await
            }
            Sequence::Export { revisions } => {
                let after = Some(p::Cursor(bytes::Bytes::from(position.into_bytes())));
                self.export_window(req, revisions, p::Page { after, from: None, limit }, Some(serial)).await
            }
        }
    }

    /// One run of an `export`, as jsonl, and the `Link` cursor that continues it while the store
    /// says more remains (core.lumen#export).
    async fn export_window(&self, req: &HttpRequest, revisions: bool, page: p::Page, serial: Option<u64>) -> HttpResponse {
        let limit = page.limit;
        match self.scope.export(&p::ListFilter(vec![]), None, revisions, page).await {
            Ok(res) if res.not_implemented => unmapped("export not implemented by this scope"),
            Ok(res) => match res.value {
                Some(records) => {
                    let items: Vec<serde_json::Value> = records
                        .iter()
                        .map(|rec| serde_json::to_value(WireExportRecord::from_trait(rec)).unwrap())
                        .collect();
                    let next = res.protocol.cursor.as_ref().map(|c| {
                        let serial = serial.unwrap_or_else(|| self.minted.lock().unwrap().hold(Sequence::Export { revisions }));
                        cursor_url(&self.base(req), serial, &String::from_utf8_lossy(&c.0), limit)
                    });
                    window_response(items, next, None, true)
                }
                None => unmapped("export returned no value"),
            },
            Err(e) => problem_response(&e),
        }
    }

    /// `POST <sink>` — `push` writes to a sink an `import` minted (core.lumen#push).
    ///
    /// Each line is a `PushEvent<ExportRecord>`. An item whose ordinal is at or below
    /// `acceptedThrough` is `Deduped` ([push-idempotent-ordinal]); an unkeyed item takes the next.
    /// `final=true`, or the `ExportEnd` record, closes the sink and applies the reassembled export;
    /// `abort=true` abandons it and carries no items ([push-abort-explicit]). A body that ends with
    /// neither is an interruption: the sink stays open ([push-eof-is-interruption]).
    async fn do_push(&self, req: &HttpRequest, tok: &str) -> HttpResponse {
        let bad = |code: &str, detail: &str| HttpResponse::json(400, problem_body(400, code, detail));
        match req.header("transport").map(|f| f.trim().to_ascii_lowercase()).as_deref() {
            None | Some("") | Some("page") | Some("jsonl") => {}
            Some(other) => return bad("invalid-parameter", &format!("`push` takes page | jsonl; got `{other}`")),
        }
        let flag = |name: &str| query_bool(req, name);
        let (final_, abort) = match (flag("final"), flag("abort")) {
            (Ok(f), Ok(a)) => (f, a),
            (Err(r), _) | (_, Err(r)) => return r,
        };
        let Some(serial) = tok.parse::<u64>().ok() else { return not_minted("sink", tok) };
        if !req.body.iter().all(|b| b.is_ascii_whitespace()) {
            let media_type = req
                .header("content-type")
                .and_then(|ct| ct.split(';').next().map(|m| m.trim().to_ascii_lowercase()))
                .unwrap_or_default();
            if media_type != "application/jsonl" {
                return bad("bad-request", &format!("push requires application/jsonl, got `{media_type}`"));
            }
        }
        let mut items: Vec<(Option<u64>, p::ExportRecord)> = Vec::new();
        for line in String::from_utf8_lossy(&req.body).lines().filter(|l| !l.trim().is_empty()) {
            let ev: crate::wire::WirePushEvent = match serde_json::from_str(line) {
                Ok(ev) => ev,
                Err(e) => return bad("malformed-request", &format!("bad push item line: {e}")),
            };
            match serde_json::from_str::<WireExportRecord>(ev.body.get()) {
                Ok(rec) => items.push((ev.ordinal, rec.into_trait())),
                Err(e) => return bad("malformed-request", &format!("an import sink takes ExportRecords: {e}")),
            }
        }
        if abort && !items.is_empty() {
            return bad("invalid-parameter", "an `abort` push carries no items");
        }

        let handle = {
            let table = self.minted.lock().unwrap();
            let expired = serial < table.next;
            let Some(sink) = table.sinks.get(&serial) else {
                return if expired && !table.sequences.contains_key(&serial) {
                    HttpResponse::json(410, problem_body(410, "resource-erased", &format!("sink `{tok}` has expired")))
                } else {
                    not_minted("sink", tok)
                };
            };
            sink.clone()
        };
        // Serialize only this sink through the store commit. A competing close
        // or abort observes its terminal ack, never an intermediate state.
        let mut sink = handle.lock().await;
        if let Some(done) = &sink.outcome {
            // A RETRY OF THE CLOSE gets the final ack again; a NEW item after it is `410`.
            let new_item = items.iter().any(|(o, _)| o.map_or(true, |o| o > done.accepted_through));
            if new_item {
                return HttpResponse::json(
                    410,
                    problem_body(410, "resource-erased", &format!("sink `{tok}` is closed and takes no new item")),
                );
            }
            return HttpResponse::json(200, serde_json::to_vec(done).unwrap());
        }
        let mut results = Vec::new();
        let mut ended = false;
        for (ordinal, rec) in items {
            let o = ordinal.unwrap_or(sink.accepted_through + 1);
            if o <= sink.accepted_through {
                results.push(crate::wire::WirePushResult::Deduped { ordinal: o });
            } else if o == sink.accepted_through + 1 && !ended {
                ended = matches!(rec, p::ExportRecord::End(_));
                sink.records.push(rec);
                sink.accepted_through = o;
                results.push(crate::wire::WirePushResult::Accepted { ordinal: o });
            } else {
                // A gap, or past the end record: deferred, re-offered from `acceptedThrough + 1`.
                results.push(crate::wire::WirePushResult::Deferred);
            }
        }
        let mut ack = crate::wire::WirePushAck {
            accepted_through: sink.accepted_through,
            results,
            credit: if ended || final_ || abort { 0 } else { 64 },
            retry_after: None,
            sink: None,
            closed: None,
            aborted: None,
            report: None,
        };
        if abort {
            ack.aborted = Some(true);
            sink.outcome = Some(ack.clone());
            return HttpResponse::json(200, serde_json::to_vec(&ack).unwrap());
        }
        if !(ended || final_) {
            return HttpResponse::json(200, serde_json::to_vec(&ack).unwrap());
        }
        let records = &sink.records;
        let strategy = sink.strategy;
        // CLOSE: the reassembled export must be WHOLE — begun, and ended by `ExportEnd`.
        if !matches!(records.last(), Some(p::ExportRecord::End(_))) {
            return bad("malformed-request", "the sink closed without an ExportEnd, so the export is truncated");
        }
        match self.scope.import(records, strategy).await {
            Ok(res) if res.not_implemented => unmapped("import not implemented by this scope"),
            Ok(res) => {
                let Some(report) = res.value else { return unmapped("import returned no value") };
                ack.closed = Some(true);
                ack.report = serde_json::from_slice(report.0 .0.as_ref()).ok();
                sink.outcome = Some(ack.clone());
                sink.records.clear();
                attach(HttpResponse::json(200, serde_json::to_vec(&ack).unwrap()), &res.protocol)
            }
            Err(e) => problem_response(&e),
        }
    }

    /// `GET /-/export` — the scope as JSONL. `?revisions=true` emits every revision in order.
    ///
    /// The declared content type is `application/jsonl`, so the body is newline-delimited records
    /// and NOT a JSON array. Begin and End frame the stream: the cursor the export is consistent
    /// as of, and the record count, which is what makes it a backup rather than a read.
    /// This scope's `PutCaps` / `PatchCaps` / `CreateCaps`, if advertised at all.
    fn put_caps(&self) -> Option<p::PutCaps> {
        self.scope.capabilities().into_iter().find_map(|c| match c {
            p::PrimitiveCapabilities::Put(pc) => Some(pc),
            _ => None,
        })
    }

    fn patch_caps(&self) -> Option<p::PatchCaps> {
        self.scope.capabilities().into_iter().find_map(|c| match c {
            p::PrimitiveCapabilities::Patch(pc) => Some(pc),
            _ => None,
        })
    }

    fn create_caps(&self) -> Option<p::CreateCaps> {
        self.scope.capabilities().into_iter().find_map(|c| match c {
            p::PrimitiveCapabilities::Create(cc) => Some(cc),
            _ => None,
        })
    }

    /// `POST /-/import` — the bulk WRITE side, and the last declared primitive this binding left
    /// unmapped. The reference has implemented `import` all along and `route.rs` has parsed the
    /// path all along; only the handler was missing, so `op/import` and its three fault rows were
    /// uncoverable against a scope that implements the op.
    ///
    /// THE MEDIA TYPE IS FIXED, NOT NEGOTIATED. rc2 (#448) added the `request = { contentType =
    /// "application/jsonl" }` that core.lumen was missing, so there is now exactly one acceptable
    /// request type and no lenient-reading rationale left.
    ///
    /// A WRONG OR ABSENT MEDIA TYPE IS `415` (`unsupported-media-type`), ruled 2026-12-11:
    /// `import` declares `415`, present-or-fault exactly as a direct `patch` (core.lumen D.7, D.8;
    /// see `do_patch`). It answered `400` before that ruling.
    async fn do_import(&self, req: &HttpRequest) -> HttpResponse {
        const JSONL: &str = "application/jsonl";
        // `?strategy=` carries the merge mode. An unknown value is malformed rather than
        // unsupported: the vocabulary is closed, so a third name is not a capability question.
        let strategy = match req.query.get("strategy").map(|s| s.as_str()) {
            None | Some("set-current") => p::ImportStrategy::SetCurrent,
            Some("history-restore") => p::ImportStrategy::HistoryRestore,
            Some(other) => {
                return HttpResponse::json(
                    400,
                    problem_body(
                        400,
                        "bad-request",
                        &format!(
                            "unknown import strategy `{other}`; the vocabulary is \
                             set-current | history-restore"
                        ),
                    ),
                )
            }
        };

        // AN EMPTY BODY OPENS A SINK (core.lumen#import, [import-sink-factory]): the ack names a
        // fresh sink, private to this caller, and the records are pushed to it.
        if req.body.iter().all(|b| b.is_ascii_whitespace()) {
            let base = self.base(req);
            let serial = {
                let mut table = self.minted.lock().unwrap();
                let serial = table.serial();
                table.sinks.insert(
                    serial,
                    std::sync::Arc::new(tokio::sync::Mutex::new(SinkState {
                        strategy, records: Vec::new(), accepted_through: 0, outcome: None,
                    })),
                );
                serial
            };
            let ack = crate::wire::WirePushAck {
                accepted_through: 0,
                results: Vec::new(),
                credit: 64,
                retry_after: None,
                sink: Some(format!("{base}/{}{serial}", crate::route::SINK_ROOT)),
                closed: None,
                aborted: None,
                report: None,
            };
            return HttpResponse::json(200, serde_json::to_vec(&ack).unwrap());
        }

        let media_type = req
            .header("content-type")
            .and_then(|ct| ct.split(';').next().map(|m| m.trim().to_ascii_lowercase()))
            .unwrap_or_default();
        if media_type != JSONL {
            let got = if media_type.is_empty() { "no Content-Type" } else { &media_type };
            return HttpResponse::json(
                415,
                problem_body(
                    415,
                    "unsupported-media-type",
                    &format!("import requires {JSONL}, got {got}"),
                ),
            );
        }

        // ONE-SHOT: records inline open, push and close in one request, so they must be a WHOLE
        // export, and the answer is the final ack carrying the import's report.
        let records = match parse_import_jsonl(&req.body) {
            Ok(r) => r,
            Err(detail) => {
                return HttpResponse::json(400, problem_body(400, "bad-request", &detail))
            }
        };
        let n = records.len() as u64;
        match self.scope.import(&records, strategy).await {
            Ok(res) if res.not_implemented => unmapped("import not implemented by this scope"),
            Ok(res) => match res.value {
                Some(report) => {
                    let ack = crate::wire::WirePushAck {
                        accepted_through: n,
                        results: (1..=n).map(|o| crate::wire::WirePushResult::Accepted { ordinal: o }).collect(),
                        credit: 0,
                        retry_after: None,
                        sink: None,
                        closed: Some(true),
                        aborted: None,
                        report: serde_json::from_slice(report.0 .0.as_ref()).ok(),
                    };
                    attach(HttpResponse::json(200, serde_json::to_vec(&ack).unwrap()), &res.protocol)
                }
                None => unmapped("import returned no value"),
            },
            Err(e) => problem_response(&e),
        }
    }

    async fn do_export(&self, req: &HttpRequest) -> HttpResponse {
        // REFUSED, AND WITH A DECLARED STATUS. This refused only `where`, and did it with
        // `unmapped()` — a `501`. Two defects in one site:
        //
        // 1. `select` WAS NOT REFUSED AT ALL. Donna's export ruling (B) says a history export
        //    refuses `select`/`where` together; half the refusal was missing, so `?select=` was
        //    accepted and silently dropped — the caller's projection vanishing with a `200`, which
        //    is the defect the `after`/`limit` comment below was written about.
        // 2. THE `501` WAS WRONG, AND THE REASON THIS COMMENT GAVE WAS ALSO WRONG. It read:
        //    "`export` DECLARES EXACTLY ONE FAULT, `400`; a `501` from here is a status the
        //    generated contract does not publish, so the refusal was itself a divergence." That is
        //    the closed-set reading, and `problem = { status = [...] }` is not closed -- D.8's own
        //    last row is "4xx/5xx any fault, carried at the Problem's own status", and D.8 requires
        //    a 405 from `patch` whose declared set omits 405. Absence from the enumeration never
        //    forbade the status.
        //    RE-GROUNDED POSITIVELY, which is what the conclusion actually needs: refusing a
        //    parameter is a DECLINE, and D.8's 400 row (core.lumen#d8-400) puts a decline the op can state at `400`
        //    (`invalid-parameter`) -- so `400` is right because a rule REQUIRES it here, not
        //    because a list failed to mention `501`. Category (1) under the test recorded on
        //    `import_wrong_media_type_415`: load-bearing on closure, conclusion re-groundable.
        //
        // I had a tidier design — `400` for a history export (the spec refuses projection) and
        // `501` for a current-state one (ruling B says honour it, this binding cannot) — and the
        // asymmetry does carry the real semantic difference. It also ADDS an undeclared status to
        // keep a `501` I am meant to be removing, so it is the wrong trade: a caller reading
        // `core.openapi.json` sees no `where`/`select` parameter on this operation at all
        // (gastownhall/bdp#450), which makes `400` a true statement about the published contract
        // rather than a convenient one.
        //
        // AND THE REFUSAL IS UNCONDITIONAL FOR A STRONGER REASON THAN I FIRST WROTE. I had this
        // as "ruling B's current-state half is not implemented because the projection has no wire
        // channel", which is true and understates it: `export` declares THREE of its own inputs —
        // `where?`, `select?` AND `revisions?` — and the annotation lowers none of them, all three
        // being registered in the gate's `UNCARRIED_INPUTS`. `revisions` is the DISCRIMINATOR
        // ruling B turns on (current state vs history), so the binding cannot express which branch
        // a caller is asking for. There is exactly one reachable branch here, which is why this is
        // not a choice between B's two halves at all.
        //
        // (The handler does read `?revisions=` below, under a spelling the contract does not
        // publish. That keeps the operation useful and is left alone deliberately — but it is why
        // no conformance case may use `?revisions=` to reach the history branch: a case over an
        // undeclared spelling asserts against a contract nobody can read.)
        //
        // CLOSES WHEN: #450 lowers these parameters, at which point the current-state branch must
        // honour projection and self-label partial instead of refusing.
        if req.query.contains_key("where") || req.query.contains_key("select") {
            return HttpResponse::json(
                400,
                problem_body(
                    400,
                    "bad-request",
                    "export refuses `where` and `select`: a history export rejects projection, and \
                     this binding lowers neither parameter, so there is no declared way to supply \
                     one",
                ),
            );
        }

        // rc2 NAMES THIS FAULT, which is what makes it a producer rather than a guess: "`export`
        // honors only `after`, `limit` and `transport` of `request`; `request.filter`,
        // `request.select` and `request.from` are rejected `400` — filtering and projection are the
        // op's own `where`/`select`, and a snapshot resumes by cut `Cursor`, not a fresh ordinal."
        //
        // `from` IS THE UNAMBIGUOUS ONE and the only one asserted here. `select` and `filter` as
        // query names are ambiguous over this binding: export ALSO declares its own `select?` and
        // `where?`, and those are not lowered into the generated params at all
        // (gastownhall/bdp#450), so a `?select=` could be either the rejected `request.select` or
        // the op's own parameter arriving by a spelling nobody declared. `from` has no such
        // double: export declares no ordinal parameter of its own, and a snapshot resumes by cut
        // cursor, so `?from=` can only be `request.from`.
        if req.query.contains_key("from") {
            return HttpResponse::json(
                400,
                problem_body(
                    400,
                    "bad-request",
                    "export rejects `from`: a snapshot resumes by its cursor, not by a fresh \
                     ordinal",
                ),
            );
        }

        let revisions = req.query.get("revisions").map(|s| s == "true").unwrap_or(false);

        // `limit` IS HONORED, and the rest of a cut export is `pull`ed from the cursor its `Link`
        // names (core.lumen#export); `after` left with #942 — a saved position is a cursor.
        let page = p::Page {
            after: None,
            from: None,
            limit: match parse_limit(req) {
                Ok(l) => l,
                Err(resp) => return resp,
            },
        };
        self.export_window(req, revisions, page, None).await
    }

    /// `GET /{id}/-/revisions` — one resource's history, oldest first, as a CHANNEL FACTORY: the
    /// first revisions in a `Page` and, when more remain or `limit` is `0`, the channel holding
    /// every revision (core.lumen#revisions). The same first-answer rules as `enumerate`.
    ///
    /// The id is taken from the path and NOT from a `?revision=` pin: a pinned read is `get`'s job
    /// and asking for the history *of one revision* is incoherent. So `revisions` deliberately
    /// ignores that query parameter rather than honouring it.
    ///
    /// `limit` is the one window control the opening request takes; `revisions` no longer takes
    /// `after`, because the rest of the history is `pull`ed from the channel it opens.
    async fn do_revisions(&self, req: &HttpRequest, id_seg: &str) -> HttpResponse {
        let rid = resource_id_from(id_seg, None);
        if &*rid.id.0 == "sys/capabilities" {
            return intrinsic_not_pinnable();
        }
        let limit = match parse_limit(req) {
            Ok(l) => l,
            Err(resp) => return resp,
        };
        // THE PROJECTION TRAVELS ONCE, on the `revisions` request (core.lumen#revisions), so it is
        // handed to the scope here and refused there when `RevisionsCaps.selector` is false. It was
        // dropped on this path before, answering a projected request with full representations.
        let selector = selector_from(req);
        // A CHANNEL FACTORY, as `enumerate` is (core.lumen#revisions): every revision, oldest
        // first, walked to the end of the store's own windows, then the first answer cut from it.
        let mut values: Vec<serde_json::Value> = Vec::new();
        let mut after: Option<p::Cursor> = None;
        loop {
            let page = p::Page { after: after.clone(), from: None, limit: None };
            match self.scope.revisions(&rid, selector.as_ref(), page).await {
                Ok(res) if res.not_implemented => return unmapped("revisions not implemented by this scope"),
                Ok(res) => {
                    let Some(reps) = res.value else { return unmapped("revisions returned no value") };
                    let empty = reps.is_empty();
                    values.extend(reps.iter().map(|r| {
                        serde_json::to_value(WireRepresentation::from_trait(r)).expect("a representation serializes")
                    }));
                    match res.protocol.cursor {
                        Some(c) if !empty => after = Some(c),
                        _ => break,
                    }
                }
                Err(e) => return problem_response(&e),
            }
        }
        // `RevisionsCaps` carries no `maxLimit`, so the first answer is bounded by `limit` alone.
        self.first_answer(req, values, limit, None)
    }

    /// `POST /{opPath}/-/call`.
    ///
    /// The status is a PROJECTION of the settled `Outcome`'s arm, computed here and nowhere else:
    ///
    ///   success  -> 200   failure -> 409   fault -> the Problem's OWN status   canceled -> 409
    ///
    /// Two consequences worth stating, because both are easy to get wrong and neither is
    /// observable from the status alone:
    ///
    /// 1. A 409 here carries a `Reply`, NOT a `Problem`. It is the only >=400 response in this
    ///    binding whose body is not a Problem, because a declared failure is the operation's own
    ///    "no" — it ran, and `Outcome.failure.error` is its declared `E`.
    /// 2. `kind` stays explicit in the body. The spec requires that a reader never infer the arm
    ///    from the status, so this projection is deliberately one-way: it reads `kind` to choose a
    ///    status and never rewrites the body to match.
    ///
    /// `Outcome` is the one sanctioned OPEN union, so an arm this binding does not recognise is
    /// not an error — it is a settled outcome that is not `success`, which is what 409 says.
    async fn do_call(&self, req: &HttpRequest, op_path: &str) -> HttpResponse {
        // `mode` is a declared query param (`"sync" | "async"`), and THE REQUEST LINE IS WHERE
        // THIS BINDING CARRIES THE DISPOSITION. The body's `Request.async` member declares the
        // same thing and is deliberately not read here — see `p::CallMode` for which of the two
        // spec declarations this follows and why the other reading stays live. An unrecognised
        // value is a malformed parameter rather than an un-offered mode, so it is 400.
        let mode = match req.query.get("mode").map(|s| s.as_str()) {
            None | Some("sync") => p::CallMode::Sync,
            Some("async") => p::CallMode::Async,
            Some(other) => {
                return HttpResponse::json(
                    400,
                    problem_body(
                        400,
                        "bad-request",
                        &format!("mode must be \"sync\" or \"async\", got {other:?}"),
                    ),
                )
            }
        };
        // Asking for a mode the scope does not ADVERTISE is unimplemented, not malformed — so 501,
        // not 400. Read off `capabilities()` rather than hard-coded: this is the same
        // advertised⟹implemented rule the rest of the binding follows, applied in the direction
        // that matters here (not-advertised ⟹ refused), so a scope that cannot mint a handle never
        // has to answer a request for one.
        if mode == p::CallMode::Async && !self.scope_supports_async_call() {
            return unmapped("async call (?mode=async) is not advertised by this scope");
        }
        let operation = resource_id_from(op_path, None);
        let request = p::Request(p::RawJson(bytes::Bytes::from(req.body.clone())));
        match self.scope.call(&operation, request, mode).await {
            Ok(res) if res.not_implemented => unmapped("call not implemented by this scope"),
            Ok(res) => match res.value {
                // A SYNC answer to an ASYNC request is refused, not relabelled. The caller asked
                // for a handle it could later `cancel`; a 200 would tell it the call is done while
                // it believes it holds a running operation. D.9 names the code —
                // `mode-refused`, the mode was understood and not honoured — as distinct from
                // `mode-not-supported` (the 501 above), where the scope never offered it.
                //
                // **NOT 409, and that is forced rather than preferred.** `call/409` is the one
                // `>=400` row in this whole binding whose body is declared to be a `Reply` and not
                // a `Problem` — it is the operation's own "no", which a caller branches on. So a
                // bare Problem at 409 from `call` is unrepresentable here: a conformant client
                // reads the status as a declared failure and looks for an `outcome` that is not
                // there. (Found by removing the minting and watching this branch come back through
                // the client as a `Reply` with no arm.) D.8 gives `mode-refused` no status, so the
                // catch-all applies — *"any fault — the body is the Problem, carried at the
                // Problem's own status"* — and the status says WHOSE fault it is: the server
                // already checked `asyncSupported` above, so reaching here means the scope
                // advertised a mode and did not honour it. The request was fine; the subject
                // contradicted its own discovery, and no change the caller could make would help.
                Some(p::CallOutcome::Reply(_)) if mode == p::CallMode::Async => HttpResponse::json(
                    500,
                    problem_body(
                        500,
                        "mode-refused",
                        "?mode=async was requested and the scope settled synchronously; it \
                         advertises asyncSupported and did not mint an AsyncResult",
                    ),
                ),
                Some(p::CallOutcome::Reply(reply)) => {
                    let status = status_for_outcome(&reply.0 .0);
                    attach(HttpResponse::json(status, reply.0 .0.to_vec()), &res.protocol)
                }
                // An ASYNC answer to a SYNC request is refused for the mirror-image reason: the
                // request line asked for a settled Reply and the caller would otherwise read a
                // 202 it never asked for. The request line is authoritative in BOTH directions,
                // which is what makes it a single source of truth rather than a hint.
                Some(p::CallOutcome::Async(_)) if mode == p::CallMode::Sync => HttpResponse::json(
                    500,
                    problem_body(
                        500,
                        "mode-refused",
                        "the scope minted an AsyncResult for a sync call; ?mode=async was not \
                         requested",
                    ),
                ),
                // THE ASYNC ACCEPT. D.8: *"202 call ?mode=async — Location: the AsyncResult URL;
                // body: no outcome yet"*, and the declared response schema is `rep<AsyncResult>` —
                // so the body is the handle's REPRESENTATION, not a `Reply` and not a bare ref.
                // The scope hands back the minted ref, so the representation is read back through
                // `get`; a handle that cannot be read straight after minting would not be a handle.
                Some(p::CallOutcome::Async(reference)) => {
                    let rep = match self.scope.get(&reference, None).await {
                        Ok(r) => match r.value {
                            Some(rep) => rep,
                            None => return unmapped("the minted AsyncResult is not readable"),
                        },
                        Err(e) => return problem_response(&e),
                    };
                    let body = serde_json::to_vec(&WireRepresentation::from_trait(&rep)).unwrap();
                    let loc = format!("/{}", reference.id.0);
                    let location = match &self.public_base {
                        Some(base) => format!("{base}{loc}"),
                        None => loc,
                    };
                    attach(
                        HttpResponse::json(202, body).header("location", &location),
                        &res.protocol,
                    )
                }
                None => unmapped("call returned no outcome"),
            },
            // A bare Problem with NO Outcome — the pre-dispatch channel. The operation never ran.
            Err(e) => problem_response(&e),
        }
    }

    /// Does the wrapped scope ADVERTISE async `call`? Read from `capabilities()`, never assumed.
    fn scope_supports_async_call(&self) -> bool {
        self.scope
            .capabilities()
            .iter()
            .any(|c| matches!(c, p::PrimitiveCapabilities::Call(c) if c.async_supported))
    }

    async fn do_put(&self, req: &HttpRequest, id_seg: &str) -> HttpResponse {
        let wreq: WireCreateRequest = match serde_json::from_slice(&req.body) {
            Ok(w) => w,
            Err(e) => return write_body_parse_refusal("CreateRequest", &e),
        };
        let target = resource_id_from(id_seg, None);
        if let Some(refusal) = self.reserved_root_refusal("put", id_seg, true) {
            return refusal;
        }
        // `requestedId` ON `put` IS REFUSED, NOT IGNORED, and it is the ONE member of this shared
        // type that is neither writable nor ignorable. core.lumen#put: "`requestedId` is the one
        // `WriteBody` member that is neither: it is a `create`-only input, NOT a representation
        // member — a `get` never returns one, so no round-trip carries it — and on `put` the URL is
        // authoritative. Supplied on `put` it is therefore REFUSED `400` (`invalid-parameter`), NOT
        // ignored: a client that confuses which operation proposes an identity is told, rather than
        // silently obeyed-then-dropped."
        //
        // THIS IS THE SIBLING ARM OF THE CREATE FLIP, and it is why the member could not be added
        // to this shared type without touching `put`. A `requestedId` admitted here and dropped by
        // `into_body` (which lowers only `create`'s proposal) would answer 200 to a caller who
        // believes it renamed the resource -- the silent-drop defect, introduced onto the field
        // beside the one being fixed. The round-trip rationale does NOT cover it: a `get` never
        // returns `requestedId`, so no round-trip can carry one.
        if wreq.requested_id.is_some() {
            return HttpResponse::json(
                400,
                problem_body(
                    400,
                    "invalid-parameter",
                    "`requestedId` is a `create`-only input, not a representation member: a `get` \
                     never returns one, so no round-trip carries it, and on `put` the URL is \
                     authoritative. It is refused rather than ignored so a client that confused \
                     the two operations is told.",
                ),
            );
        }
        // A BARE BODY `id` STAYS IGNORED HERE -- the other end of the same divergence. core.lumen#rep
        // gives `id` the read-only treatment on both writes, and read-only on `put` means IGNORED,
        // never faulted, "so a `get` → `put` round-trip of a whole representation is safe".
        let (_proposed, body) = wreq.into_body();
        // GUARDS RIDE THE REQUEST LINE, never the body. Read them here: before this, `do_put`
        // read no headers at all, so an `If-Match` was accepted and ignored and the client got a
        // `200` believing it held a concurrency guard.
        let guards = p::Guards {
            if_revision: req.header("if-match").map(|s| p::Rev(std::sync::Arc::from(s))),
            // `If-None-Match: *` is the only form that means "apply only if absent". Any other
            // value is an entity-tag precondition this scope does not implement, so it is NOT
            // silently treated as `*` — that would be the same failure being fixed here.
            if_absent: req.header("if-none-match").map(|v| v.trim() == "*").unwrap_or(false),
            precondition: None,
        };
        if let Some(pc) = self.put_caps() {
            if guards.if_revision.is_some() && !pc.if_match {
                return unadvertised(
                    "put",
                    "ifMatch",
                    "this scope advertises `ifMatch: false`; retry without `If-Match`",
                );
            }
            if guards.if_absent && !pc.if_absent {
                return unadvertised(
                    "put",
                    "ifAbsent",
                    "this scope advertises `ifAbsent: false`; retry without `If-None-Match: *`",
                );
            }
        }
        match self.scope.put(target, body, guards).await {
            Ok(res) if res.not_implemented => unmapped("put not implemented by this scope"),
            Ok(res) => {
                let (wire, _loc) = write_result_wire(&res);
                let body = serde_json::to_vec(&wire).unwrap();
                attach(HttpResponse::json(200, body), &res.protocol)
            }
            Err(e) => problem_response(&e),
        }
    }

    async fn do_patch(&self, req: &HttpRequest, id_seg: &str) -> HttpResponse {
        // SPEC BASIS (cited, not inferred): core.lumen's media-type appendix —
        //   "application/json-patch+json  the direct `patch` body (RFC 6902). REQUIRED means
        //    PRESENT-OR-FAULT: a direct `patch` whose `Content-Type` names another media type, OR
        //    OMITS THE HEADER, faults `415`. Absence is not the lenient case — a requirement that
        //    bites only when you declare something else can be evaded by declaring nothing, and an
        //    omission must never downgrade a guarantee."
        // and the lowering annotation `request = { contentType = "application/json-patch+json" }`.
        //
        // The word REQUIRED is in the MERGED text; the clarification above only settles which way its
        // ambiguity falls. So this check does not depend on an unmerged ruling — the merged spec
        // already requires the header, and a reading that let an absent one through was the weaker
        // of the two available readings rather than the plain one.
        //
        // This check is the ONLY producer of op/patch/fault/415 — the well-formed client always
        // sends the right type (client.rs), so the row is unreachable without validating here.
        //
        // So ABSENT, EMPTY and WRONG all fault 415, and one mistake gets one fault: a client that
        // erred either way sees 415 rather than 415-or-422 depending on how it erred. An earlier
        // version of this check exempted an absent header, on the narrower reading that the old
        // fault clause named only "another media type"; that ambiguity was flagged rather than
        // closed here, and the spec has since ruled present-or-fault.
        const JSON_PATCH: &str = "application/json-patch+json";
        // Compare the media type only; parameters such as `; charset=utf-8` are not part of it.
        // An absent header yields the empty string, which is != JSON_PATCH and so faults.
        let media_type = req
            .header("content-type")
            .and_then(|ct| ct.split(';').next().map(|m| m.trim().to_ascii_lowercase()))
            .unwrap_or_default();
        if media_type != JSON_PATCH {
            let got = if media_type.is_empty() { "no Content-Type" } else { &media_type };
            return HttpResponse::json(
                415,
                problem_body(
                    415,
                    "unsupported-media-type",
                    &format!("patch requires {JSON_PATCH}, got {got}"),
                ),
            );
        }
        // OUT-OF-VOCABULARY GUARD → 400, not 422. `ifAbsent` (`If-None-Match: *`) is a field of
        // `PutCaps` and of NEITHER `PatchCaps` NOR `DeleteCaps` (core.lumen) — so on a patch it is
        // not an advertised option carrying a bad value, it is an input the operation does not
        // define, and no capability field exists that could ever advertise it either way. A 422
        // here would claim `limit-exceeded`, which means a request past an ADVERTISED bound.
        //
        // This is the SECOND independent producer of op/patch/fault/400; the non-array body below
        // is the first. `SurfaceId` is `(op, status)` and cannot tell them apart, so neither case
        // discharges the other — see the coverage note in gate/src/lib.rs.
        if req.header("if-none-match").is_some() {
            return HttpResponse::json(
                400,
                problem_body(
                    400,
                    "malformed-request",
                    "patch defines no `ifAbsent` guard: `If-None-Match` is not a patch parameter",
                ),
            );
        }
        // A JSON-Patch document is an ARRAY of operations (RFC 6902 §3). Anything else is a bad
        // body, which D.8 names as a `400` trigger in as many words ("a patch that is not a
        // JSON-Patch array"). This check is the first producer of op/patch/fault/400.
        //
        // WHAT THIS REPLACES, and why the old behaviour read as sound: the body fell through to
        // the applier, which answered 422 — and a case recorded that 422 as coverage of
        // op/patch/fault/422, the CAPABILITY-BOUND fault (`limit-exceeded`, a request past an
        // advertised bound). A malformed body is never that. The row was covered for the wrong
        // reason, and the status alone could not show it.
        match serde_json::from_slice::<serde_json::Value>(&req.body) {
            Ok(serde_json::Value::Array(_)) => {}
            _ => {
                return HttpResponse::json(
                    400,
                    problem_body(
                        400,
                        "malformed-request",
                        "a JSON Patch document must be an array of operations (RFC 6902)",
                    ),
                )
            }
        }
        if let Some(refusal) = self.reserved_root_refusal("patch", id_seg, true) {
            return refusal;
        }
        let target = resource_id_from(id_seg, None);
        let patch = p::JsonPatch(p::RawJson(bytes::Bytes::copy_from_slice(&req.body)));
        let if_rev = req.header("if-match").map(|s| p::Rev(std::sync::Arc::from(s)));
        if if_rev.is_some() && self.patch_caps().is_some_and(|pc| !pc.if_match) {
            return unadvertised(
                "patch",
                "ifMatch",
                "this scope advertises `ifMatch: false` on patch; retry without `If-Match`",
            );
        }
        match self.scope.patch(target, patch, if_rev).await {
            Ok(res) if res.not_implemented => unmapped("patch not implemented by this scope"),
            Ok(res) => {
                let (wire, _loc) = write_result_wire(&res);
                attach(HttpResponse::json(200, serde_json::to_vec(&wire).unwrap()), &res.protocol)
            }
            Err(e) => problem_response(&e),
        }
    }

    async fn do_delete(&self, req: &HttpRequest, id_seg: &str) -> HttpResponse {
        // OUT-OF-VOCABULARY GUARD → 400. `DeleteCaps` carries `ifRevision` and `precondition` and
        // no `ifAbsent`, so `If-None-Match` is an input `delete` does not define. Same rule as
        // `patch` above, and the producer of op/delete/fault/400.
        //
        // This row was undeclared by rulings #2/#3 because its ORIGINAL producer — a malformed id
        // under the retired `id:verb` convention — died with that convention. That was true and
        // incomplete: a second producer was in the spec the whole time, in the shape of the
        // capability record rather than of a sentence, so reading D.8's prose could not find it.
        if req.header("if-none-match").is_some() {
            return HttpResponse::json(
                400,
                problem_body(
                    400,
                    "malformed-request",
                    "delete defines no `ifAbsent` guard: `If-None-Match` is not a delete parameter",
                ),
            );
        }
        if let Some(refusal) = self.reserved_root_refusal("delete", id_seg, true) {
            return refusal;
        }
        let target = resource_id_from(id_seg, None);
        let if_rev = req.header("if-match").map(|s| p::Rev(std::sync::Arc::from(s)));
        // #515: the two referential-integrity sub-modes ride the REQUEST LINE as query bools, never
        // the (absent) body — same placement as `export`'s `?revisions=`. Absent = the RESTRICT
        // default. A value that is present but is neither `true` nor `false` is OUT OF VOCABULARY and
        // faults 400 rather than reading as `false`: the lenient `== "true"` read turned the typo
        // `?dryRun=tru` into `false`, which silently COMMITS a delete the caller asked only to
        // preview — a flag whose near-miss destroys data. Same disposition as the undefined guard
        // above (core.lumen#delete).
        let cascade = match query_bool(req, "cascade") {
            Ok(v) => v,
            Err(resp) => return resp,
        };
        let dry_run = match query_bool(req, "dryRun") {
            Ok(v) => v,
            Err(resp) => return resp,
        };
        match self.scope.delete(target, if_rev, cascade, dry_run).await {
            Ok(res) if res.not_implemented => unmapped("delete not implemented by this scope"),
            Ok(res) => {
                // The 200 body is the DeleteResult `{ rev?, cascaded, dryRun }`; the committed rev
                // also rides the `ETag` via the protocol meta (attach), so a caller gets it both as
                // the entity tag and in the body, the same rev by construction.
                let dr = res.value.as_ref().expect("delete returned no DeleteResult");
                let wire = crate::wire::WireDeleteResult::from_trait(dr);
                attach(HttpResponse::json(200, serde_json::to_vec(&wire).unwrap()), &res.protocol)
            }
            Err(e) => problem_response(&e),
        }
    }
}

// ---- helpers --------------------------------------------------------------------

/// Attach the `BdpResult` protocol-meta as `BDP-*` response headers (Lydia's envelope convention).
fn attach(mut resp: HttpResponse, meta: &p::ProtocolMeta) -> HttpResponse {
    for (k, v) in crate::wire::protocol_to_headers(meta) {
        resp = resp.header(&k, &v);
    }
    resp
}

/// Read a query-string boolean flag strictly: absent is `false`, `"true"`/`"false"` are the two
/// accepted spellings, and any OTHER present value faults `400 malformed-request` instead of reading
/// as `false`. The lenient `== "true"` read made every non-`true` spelling — the typo `tru` among
/// them — mean `false`, which on `dryRun` turns a preview into a committed delete. A flag whose bad
/// value changes what the operation DOES must be refused, not defaulted.
fn query_bool(req: &HttpRequest, name: &str) -> Result<bool, HttpResponse> {
    match req.query.get(name).map(|s| s.as_str()) {
        None => Ok(false),
        Some("true") => Ok(true),
        Some("false") => Ok(false),
        Some(other) => Err(HttpResponse::json(
            400,
            problem_body(
                400,
                "malformed-request",
                &format!("`{name}` must be `true` or `false`, got `{other}`"),
            ),
        )),
    }
}

fn resource_id_from(id_seg: &str, revision: Option<&str>) -> p::ResourceId {
    p::ResourceId {
        scope: p::Scope::This,
        id: p::Id(std::sync::Arc::from(id_seg)),
        rev: revision.map(|r| p::Rev(std::sync::Arc::from(r))),
    }
}

fn rep_rev(rep: &p::Representation) -> Option<String> {
    rep.id().rev.as_ref().map(|r| r.0.to_string())
}

/// Build the wire pinned ref the write ops return. RESOLVED (RECONCILE §1): the base write return
/// is now the bare pinned `ResourceId` (rev = the minted revision), matching the wire contract.
/// `created`/`op` are no longer on the return — create-vs-update lives on the changefeed
/// (`ChangeEvent.op`), so a `RemoteScope` reproduces the write return faithfully.
fn write_result_wire(res: &p::BdpResult<p::ResourceId>) -> (WireResourceId, String) {
    let reference = res.value.as_ref().expect("write op returned no value");
    let mut wire = WireResourceId::from_trait(reference);
    if wire.rev.is_none() {
        if let Some(rev) = &res.protocol.rev {
            wire.rev = Some(rev.0.to_string());
        }
    }
    let loc = format!("/{}", wire.id);
    (wire, loc)
}

/// A fault whose body is a `Problem` is served as `application/problem+json` (core.lumen D.8).
/// Decided from the body, because a `call` fault may carry an `Outcome` instead.
fn problem_content_type(mut resp: HttpResponse) -> HttpResponse {
    let is_problem = resp.status >= 400
        && serde_json::from_slice::<serde_json::Value>(&resp.body)
            .map(|v| v["code"].is_string() && v["status"] == resp.status)
            .unwrap_or(false);
    if is_problem {
        resp.headers.retain(|(k, _)| !k.eq_ignore_ascii_case("content-type"));
        resp = resp.header("content-type", "application/problem+json");
    }
    resp
}

fn mint_cause() -> String {
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
    format!("cause-{}", NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed))
}

fn intrinsic_not_pinnable() -> HttpResponse {
    HttpResponse::json(
        400,
        problem_body(400, "invalid-parameter", "an Intrinsic resource keeps no revisions"),
    )
}

fn problem_response(e: &p::BdpError) -> HttpResponse {
    let (status, prob) = WireProblem::from_error(e);
    HttpResponse::json(status, serde_json::to_vec(&prob).unwrap())
}

fn problem_body(status: u16, code: &str, detail: &str) -> Vec<u8> {
    let prob = WireProblem {
        r#type: format!("tag:bdp.dev,2026:problem/{}", code),
        title: detail.to_string(),
        status,
        code: code.to_string(),
        retry: "never".to_string(),
        detail: Some(detail.to_string()),
        capability: None,
        limit: None,
        constraint: None,
        property: None,
        conflicts_with: None,
    };
    serde_json::to_vec(&prob).unwrap()
}

/// A wire `authority.scope` string conforms to `#/$defs/Scope`'s non-`null` arms: the literal
/// `"uri"` token, or an absolute URI (`AbsoluteUri`, `format: uri`). Absence — the `null` arm,
/// meaning `This` — never reaches here. Kept deliberately narrow and local: `do_create` is the one
/// place that must refuse an un-normalizable input, and matching the two non-`null` arms is enough.
/// The gate validates the full body against the generated schema independently; this is the
/// subject's own first line of defense.
fn scope_is_conformant(scope: &str) -> bool {
    scope == "uri" || is_absolute_uri(scope)
}

/// The RFC 3986 absolute-URI shape that `format: uri` turns on: a `scheme`
/// (`ALPHA *( ALPHA / DIGIT / "+" / "-" / "." )`) followed by `:` and a non-empty remainder. Not a
/// full URI parser — it need only separate a real URI (`https://peer.example/store`) from a bare
/// token (`peerstore`, `web`), which is exactly the line `#/$defs/Scope` draws.
fn is_absolute_uri(s: &str) -> bool {
    let Some((scheme, rest)) = s.split_once(':') else {
        return false;
    };
    if rest.is_empty() {
        return false;
    }
    let mut chars = scheme.chars();
    matches!(chars.next(), Some(c) if c.is_ascii_alphabetic())
        && chars.all(|c| c.is_ascii_alphanumeric() || matches!(c, '+' | '-' | '.'))
}

/// Project a settled `Outcome`'s arm onto an HTTP status, reading the INTERNALLY-TAGGED `kind`.
///
/// A `fault` carries a Problem at the Problem's own status, so that status comes out of the
/// nested Problem rather than being a constant — which is exactly why a status cannot identify
/// the arm in reverse: a 409 is a declared failure, but a fault could also be a 409 if that is
/// what its Problem says.
fn status_for_outcome(reply_body: &[u8]) -> u16 {
    let Ok(v) = serde_json::from_slice::<serde_json::Value>(reply_body) else {
        return 500;
    };
    let outcome = &v["outcome"];
    match outcome["kind"].as_str() {
        Some("success") => 200,
        Some("fault") => outcome["problem"]["status"].as_u64().unwrap_or(500) as u16,
        // `failure`, `canceled`, and any arm added later: settled, and not success.
        _ => 409,
    }
}

/// Read an `application/jsonl` import body, REFUSING a stream that is not whole.
///
/// SERVER-SIDE AND SEPARATE from the client's `parse_export_jsonl`, deliberately. The client parses
/// what it RECEIVES and the server parses what it is SENT; sharing one function would make a single
/// leniency apply to both directions at once, and these two have different obligations — a reader
/// that takes a truncated export must refuse it (core.lumen `ExportEnd`: "a reader that takes a
/// whole export lacking it refuses it (`400`)"), while an importer additionally has to accept
/// rc2's CHUNKED form, where `ExportBegin` appears only in the first batch and `ExportEnd` only in
/// the last.
///
/// CHUNKING IS NOT IMPLEMENTED HERE AND SO IS NOT PRETENDED AT: this binding accepts only the
/// one-shot form, which is the whole stream, and rejects a stream lacking its terminator. When
/// `importId`/`fromOrdinal` resume lands, the terminator check becomes conditional on being the
/// final batch — and until then a conditional check would be a branch nothing takes.
fn parse_import_jsonl(body: &[u8]) -> Result<Vec<p::ExportRecord>, String> {
    let text = String::from_utf8_lossy(body);
    let mut out = Vec::new();
    for line in text.lines().filter(|l| !l.trim().is_empty()) {
        let rec: WireExportRecord = serde_json::from_str(line)
            .map_err(|e| format!("bad import line: {e}"))?;
        out.push(rec.into_trait());
    }
    match out.last() {
        Some(p::ExportRecord::End(_)) => Ok(out),
        None => Err("import carried no lines at all; a whole export is framed by Begin and End, \
                     so this stream is truncated"
            .into()),
        Some(_) => Err("the import stream does not end with ExportEnd, so it is truncated and \
                        MUST NOT be applied as whole"
            .into()),
    }
}

/// `?limit=` as a number, or the D.8 `invalid-parameter` fault.
///
/// AN INVALID PARAMETER VALUE IS A 400, and D.8 says so in as many words: "`malformed-request` /
/// `invalid-parameter` — a malformed or invalid request. Three shapes reach it. A BAD BODY … AN
/// INVALID PARAMETER VALUE. Or A WRITE GUARD THE OPERATION DOES NOT DEFINE".
///
/// EVERY CALLER USED `.and_then(|s| s.parse().ok())`, which SILENTLY DROPPED a bad value and
/// answered 200 over the caller's whole collection. That is the same defect as a silently dropped
/// selector and worse than refusing: `?limit=abc` meant "give me everything" instead of "that is
/// not a number". It also left `list/400` (now `enumerate/400`) and `revisions/400` with no
/// producer — two declared fault rows whose only reachable path had been turned into a success.
/// The selector a read asks for, from any of the four query params that carry one.
///
/// THEY ARE ONE CAPABILITY, SO THEY ARE CARRIED TOGETHER. core.lumen#selector: the three selector
/// fields "lower to the baseline params `?include=`, `?omit=` (comma-separated JSON Pointers) and
/// `?expand=` (comma-separated names)", and "`?select=<URL-encoded selector JSON>` is the complete
/// form". Carrying only `select` would refuse one spelling of the request while silently ignoring
/// the other three — WORSE than dropping all four, because a client that got a 200 from
/// `?include=/body` would conclude projection works.
///
/// PRESENCE IS THE SIGNAL, not content. `?include=` with an empty value still asked for a
/// projection, so it still produces a selector; refusing is the safe direction here, the same one
/// `do_enumerate` takes for an un-encodable `where`.
///
/// WHAT THIS REACHES: `InMemScope::get` already answers
/// `InvalidParameter { capability: "get.selector" }` for a selector it does not advertise, and the
/// one production `GetCaps` advertises `selector: false`. So the producer was reachable all along
/// and this binding was the only thing in the way — `op/get/fault/400` was uncovered, not
/// producerless, and a register entry of mine said otherwise for a reason that was never true.
///
/// THIS SUBJECT NEVER PARSES THE SELECTOR, which is a limitation and not a shortcut. The refusal
/// fires on presence, so a malformed `?select=` and a well-formed one are indistinguishable here,
/// and `?select=` arriving alongside the baseline params is not reconciled — the spec calls
/// `select` "the complete form" without ruling the combination. Both become real questions when
/// projection is implemented, and neither is answerable by picking a status now.
fn selector_from(req: &HttpRequest) -> Option<p::Selector> {
    let raw = |b: Vec<u8>| p::Selector(p::RawJson(bytes::Bytes::from(b)));
    if let Some(complete) = req.query.get("select") {
        return Some(raw(complete.clone().into_bytes()));
    }
    let mut doc = serde_json::Map::new();
    for field in ["include", "omit", "expand"] {
        if let Some(v) = req.query.get(field) {
            let items = v
                .split(',')
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(|s| serde_json::Value::String(s.to_string()))
                .collect();
            doc.insert(field.to_string(), serde_json::Value::Array(items));
        }
    }
    if doc.is_empty() {
        return None;
    }
    Some(raw(serde_json::to_vec(&serde_json::Value::Object(doc)).expect("a map of string arrays")))
}

fn parse_limit(req: &HttpRequest) -> Result<Option<u32>, HttpResponse> {
    match req.query.get("limit") {
        None => Ok(None),
        Some(raw) => raw.parse::<u32>().map(Some).map_err(|_| {
            HttpResponse::json(
                400,
                problem_body(
                    400,
                    "invalid-parameter",
                    &format!("`limit` must be a non-negative integer; got `{raw}`"),
                ),
            )
        }),
    }
}

/// `?sort=` DECODE. The parameter is a percent-encoded JSON array of sort keys —
/// `[{"field":["body","name"],"direction":"asc"}]` — because `[SortKey]` is a structured value and
/// this binding has no flat spelling for a `FieldPath` array (the same reason `where` has none). The
/// wire SHAPE is judged here: a non-array, a non-object key, a `field` that is not an array of
/// strings, or a `direction` other than `"asc"`/`"desc"` is `400 invalid-parameter` — a MALFORMED
/// parameter, D.8's second 400 row. What is NOT judged here is whether the first segment NAMES a real
/// root: that is a property of the envelope contract, so the scope's `list` faults it (identically to
/// a filter's field) even on an empty scope, and the one check lives in one place. An absent `?sort=`
/// is the empty order, not a fault.
fn parse_sort(req: &HttpRequest) -> Result<Vec<p::SortKey>, HttpResponse> {
    let Some(raw) = req.query.get("sort") else {
        return Ok(Vec::new());
    };
    let bad = |detail: &str| -> HttpResponse {
        HttpResponse::json(400, problem_body(400, "invalid-parameter", detail))
    };
    let value: serde_json::Value = serde_json::from_str(raw)
        .map_err(|_| bad("`sort` must be a JSON array of sort keys"))?;
    let arr = value
        .as_array()
        .ok_or_else(|| bad("`sort` must be a JSON array of sort keys"))?;
    let mut keys = Vec::with_capacity(arr.len());
    for elem in arr {
        let obj = elem
            .as_object()
            .ok_or_else(|| bad("each sort key must be an object `{ field, direction? }`"))?;
        let field = obj
            .get("field")
            .and_then(|f| f.as_array())
            .ok_or_else(|| bad("a sort key's `field` must be an array of path segments"))?;
        let mut segs = Vec::with_capacity(field.len());
        for s in field {
            segs.push(
                s.as_str()
                    .ok_or_else(|| bad("each `field` segment must be a string"))?
                    .to_string(),
            );
        }
        let direction = match obj.get("direction") {
            None | Some(serde_json::Value::Null) => p::SortDirection::Asc,
            Some(serde_json::Value::String(d)) if d == "asc" => p::SortDirection::Asc,
            Some(serde_json::Value::String(d)) if d == "desc" => p::SortDirection::Desc,
            Some(_) => return Err(bad("`direction` must be \"asc\" or \"desc\"")),
        };
        keys.push(p::SortKey { field: p::FieldPath(segs), direction });
    }
    Ok(keys)
}

/// The ENFORCE side of the capability dual, read off `capabilities()` and never hard-coded. A
/// guard whose field is advertised FALSE is refused — not honored anyway, and not answered `501`,
/// which says the whole op is absent.
///
/// IT IS `400 invalid-parameter`, NOT `422 limit-exceeded`, and this helper used to carry the
/// citation that made 422 look right: `CoreCapabilities` (core.lumen#Capabilities), "Each limit record is
/// the advertise side of a dual: the matching `limit-exceeded` (422) is the enforce side." Four
/// normative lines say otherwise for a BOOLEAN field — core.lumen#push and :1552 both scope
/// `limit-exceeded` to a request "that exceeds a static capability bound, fixed by shrinking the
/// request"; D.8 states the membership test outright; and core.lumen#export works this
/// exact shape as `400` (`invalid-parameter`). `ifMatch: false` is a bool: no smaller request
/// succeeds, so dropping the guard is not shrinking it.
///
/// AND D.8 STATES THIS SPLIT VERBATIM, which is a better carrier than the derivation this comment
/// originally gave. D.8: "The line is therefore drawn by the caps record, not by
/// the sentence — in an operation's vocabulary and advertised false is a decline it can state,
/// outside its vocabulary is malformed." I reached the same split from core.lumen#export's selector precedent
/// plus the D.9 vocabulary argument and did not find this line until afterwards; a reader is owed
/// the direct carrier, not my route to it.
///
/// THE DISTINCTION THIS HELPER USED TO DRAW BY STATUS IS NOW DRAWN BY CODE, and it survives
/// intact — both sides verified in this file, not assumed:
///
///   - an OUT-OF-VOCABULARY guard is `400 malformed-request` (server.rs:908-925 and :971-987):
///     `ifAbsent` is a field of `PutCaps` and of NEITHER `PatchCaps` NOR `DeleteCaps`, so on a
///     patch it is an input the operation does not define, and no advertisement could ever have
///     offered or refused it;
///   - an ADVERTISED-FALSE guard is `400 invalid-parameter` (here): the field EXISTS, this scope
///     says it does not support it, and a client can read that from discovery before asking.
///
/// A client still branches on the two — it just reads `code`, which it had to read anyway to tell
/// `invalid-parameter` from the other producers of 400 on these ops.
///
/// `capability` carries `<op>.<field>` so the member names the flag a caller can look up in
/// discovery, the same key shape the gate's `required_caps_fields()` uses.
fn unadvertised(op: &str, field: &str, detail: &str) -> HttpResponse {
    problem_response(&p::BdpError::InvalidParameter {
        capability: format!("{op}.{field}"),
        detail: detail.into(),
    })
}

/// The refusal for a write body that will not parse — `create` and `put` SHARE it, because the
/// ruling gives them the same two codes and a copy at each site is how two sites drift apart.
///
/// TWO DIFFERENT FAULTS WEAR ONE serde ERROR. core.lumen#rep, as corrected by the
/// write-model ruling (materialized in #468 @95451584): `create`'s input is closed and `put`'s is
/// too, so an envelope member Core does not define is refused `400` (`invalid-parameter`) on
/// either. But a body that is not JSON, whose member has the wrong type, or that repeats a member
/// is OUTSIDE the vocabulary altogether — `malformed-request` under the merged #466 line — and
/// answering `invalid-parameter` there would name a parameter the caller never managed to send.
///
/// This one arm used to answer `bad-request` for BOTH, which was unregistered in D.9 as well as
/// undiscriminating: one of the fourteen `bad-request` sites, and the only one the ruling reaches.
///
/// THE DISCRIMINATOR IS serde's MESSAGE TEXT, which is not a stable API, and that fragility is
/// deliberate rather than overlooked — it is why the test asserts BOTH arms. If an upgrade reworded
/// `unknown field`, this would silently relabel every closedness violation as malformed: the
/// quieter of the two failures, and the one a status-only assertion cannot see, since both are 400.
/// THE TWO CODES ARE WRITTEN OUT AS LITERALS, and a `code` variable would be the bug. My first
/// version of this helper passed `problem_body(400, code, ..)` with the code computed above — and
/// the gate's own site scanner, which reads LITERAL `(status, code)` pairs out of this file, could
/// not see it. Two visible sites collapsed into one invisible one: the site count fell 26 -> 24 and
/// the unregistered-code count fell 16 -> 14, which reads exactly like "two sites repaired" while
/// the truth was "two sites stopped being checked". `the_http_binding_parse_is_not_vacuous` caught
/// it and named the trap in its own failure text. So: one literal per arm, no indirection, and the
/// registry checks keep their reach over this file.
fn write_body_parse_refusal(what: &str, e: &serde_json::Error) -> HttpResponse {
    let msg = e.to_string();
    let detail = format!("bad {what}: {msg}");
    if msg.starts_with("unknown field") {
        HttpResponse::json(400, problem_body(400, "invalid-parameter", &detail))
    } else {
        HttpResponse::json(400, problem_body(400, "malformed-request", &detail))
    }
}

/// The reserved-root refusal itself (core.lumen#PathString). ONE literal site for all four writes
/// and `apply`, so the gate's direct-producer scan sees it as `(400, "invalid-parameter")`.
fn refuse_reserved_root(verb: &str, id: &str) -> HttpResponse {
    let detail = format!(
        "`{verb}` of `{id}` is refused: a write under a reserved root (`sys`, `bdp`) is refused \
         unless the resource that owns the path sanctions it (core.lumen#PathString). Core \
         sanctions only the alias writes at `sys/aliases/{{name}}`, and only while the scope \
         advertises `aliases`; nothing under `sys/packages/` is sanctioned."
    );
    HttpResponse::json(400, problem_body(400, "invalid-parameter", &detail))
}

fn unmapped(detail: &str) -> HttpResponse {
    HttpResponse::json(501, problem_body(501, "not-implemented", detail))
}

#[cfg(test)]
mod outcome_projection_tests {
    use super::status_for_outcome;

    fn status(outcome: &str) -> u16 {
        status_for_outcome(format!(r#"{{"outcome":{outcome}}}"#).as_bytes())
    }

    #[test]
    fn success_is_200_and_a_declared_failure_is_409() {
        assert_eq!(status(r#"{"kind":"success","value":1}"#), 200);
        assert_eq!(status(r#"{"kind":"failure","error":{"code":"no"}}"#), 409);
    }

    /// A `fault` rides the Outcome at the PROBLEM'S OWN status, so this arm is the only one whose
    /// status is data rather than a constant. No wire case reaches it — this subject's built-ins
    /// never fault — so without this test the branch would be live and unexercised.
    #[test]
    fn a_fault_carries_the_problems_own_status() {
        assert_eq!(status(r#"{"kind":"fault","problem":{"status":422}}"#), 422);
        assert_eq!(status(r#"{"kind":"fault","problem":{"status":403}}"#), 403);
    }

    /// Why a status can NEVER identify the arm in reverse: a fault whose Problem says 409 is
    /// indistinguishable by status from a declared failure, and the two mean opposite things
    /// (undeclared vs. the operation's own "no"). Hence `kind` explicit in the body.
    #[test]
    fn a_409_fault_and_a_409_failure_are_the_same_status() {
        assert_eq!(status(r#"{"kind":"fault","problem":{"status":409}}"#), 409);
        assert_eq!(status(r#"{"kind":"failure","error":{}}"#), 409);
    }

    /// `Outcome` is the one sanctioned OPEN union — a reader MUST tolerate an unrecognized arm.
    /// An unknown arm is still settled and still not success, so it projects to 409 rather than
    /// being an error. A future arm therefore needs no change here.
    #[test]
    fn an_unrecognized_arm_is_tolerated_not_rejected() {
        assert_eq!(status(r#"{"kind":"deadlined","after":"PT1S"}"#), 409);
    }

    /// A body that is not a Reply at all is the subject's own bug, not a protocol outcome.
    #[test]
    fn an_unparseable_body_is_a_server_error() {
        assert_eq!(status_for_outcome(b"not json"), 500);
    }
}
