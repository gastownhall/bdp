//! Routing prototype for Lydia's provisional HTTP binding (RECONCILE §5). The spec gives abstract
//! `pathItem`s (`scope`/`resource`/…) + a projection rule, and several ops collide on one
//! (method, pathItem) pair — `create`/`apply`/`eval`/`import` all POST `scope`; `enumerate`/`export`
//! both GET `scope`; `get`/`revisions` both GET `resource`. Something must disambiguate the route.
//!
//! Two candidate conventions, BOTH parsed here so the spike can compare them head-to-head:
//!   * **custom-method suffix** (AIP-style): `POST /{scope}:apply`, `GET /{scope}/{id}:revisions`.
//!   * **sub-path**:                          `POST /{scope}/apply`, `GET /{scope}/{id}/revisions`.
//!
//! Finding (see BINDING.md): the sub-path form is AMBIGUOUS with resource ids — `GET /{scope}/export`
//! is indistinguishable from `get` of a resource whose id is `export`, and sub-path verbs steal
//! those ids. The `:verb` suffix carries no such collision (`:` is not an id character here). That
//! asymmetry is the recommendation.

/// A resolved route. `{id}` segments are percent-decoded by the HTTP layer before parsing.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Route {
    // The four the generated OpenAPI binds at the scope root, all behind the action fence.
    ScopeCreate,            // POST /-/create
    ScopeEnumerate,         // GET  /-/enumerate
    /// `enumerate` of a Stream bead, `/sys/changes` among them (core.lumen#Stream): the same
    /// operation as the scope form, with the Stream's id left of the fence.
    StreamEnumerate(String), // GET  /{stream}/-/enumerate
    ScopeImport,            // POST /-/import
    ScopeExport,            // GET  /-/export
    // NOT bound by the OpenAPI's nine paths, so these stay on `:verb` as this subject's own
    // surface. Moving them to the fence would invent spec; see `BINDING.md`.
    ScopeApply,             // POST /:apply
    ScopeEval,              // POST /:eval
    ScopeCapabilities,      // GET  /sys/capabilities   (discovery)
    ServiceDescriptor,      // GET  /                   (the discovery signpost — floor)
    ScopeResolveAlias,      // GET  /:resolve-alias?name=NAME  (aliases capability)
    /// The two MINTED-URL routes (core.lumen#Cursor, core.lumen#Sink). A cursor and a sink are
    /// URLs the service mints, so this subject mints them under its reserved `sys/` root, at the
    /// forms the generated catalog declares; the `String` is the token after the root.
    Pull(String),           // GET    /sys/cursors/{cursor}
    Push(String),           // POST   /sys/sinks/{sink}
    Call(String),           // POST   /{opPath}/-/call
    /// A fence was present but its right-hand side is not a known protocol action. The spec is
    /// explicit that this faults 404, NOT 400: the fence split is deterministic, so the request is
    /// well-formed and simply names nothing.
    UnknownAction,
    /// A fence was present and the id to its left is invalid — it contains a bare `-` segment,
    /// which no resource-id segment may be (a literal hyphen-only segment MUST arrive as `%2D`).
    InvalidFencedId,
    Get(String),            // GET /{id}
    Revisions(String),      // GET /{id}:revisions | GET /{id}/revisions
    Put(String),            // PUT /{id}
    Patch(String),          // PATCH /{id}
    Delete(String),         // DELETE /{id}
    Unroutable,
}

/// Which syntactic convention matched — tracked so the prototype can report on each.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Style {
    Restful,       // plain method on scope/resource, no custom verb
    CustomMethod,  // `:verb` suffix
    SubPath,       // `/verb` extra segment (ambiguous — see module docs)
    Fence,         // the 0.2.3 action fence `/-/` — matched on the RAW path
    None,
}

/// The CLOSED, fence-free set of protocol actions that may appear to the right of the fence.
///
/// Closed on purpose: the spec validates the right-hand side against a known set and faults `404`
/// for anything else, which is what keeps the id/action split deterministic. These are exactly the
/// actions that appear right of a fence in the generated OpenAPI paths — `/-/create`, `/-/enumerate`,
/// `/-/export`, `/-/import`, `/{opPath}/-/call`, `/{id}/-/revisions`. Adding a name here without
/// a spec path re-opens the ambiguity the fence exists to close.
const FENCE_ACTIONS: &[&str] = &[
    "create", "enumerate", "export", "import", "call", "revisions",
];

/// Where this subject mints cursors and sinks (core.lumen#Cursor, core.lumen#Sink).
pub const CURSOR_ROOT: &str = "sys/cursors/";
pub const SINK_ROOT: &str = "sys/sinks/";

/// Split a RAW path at the action fence.
///
/// Returns `Some((left_raw, action))` when a fence is present. **Operates on the raw path, before
/// percent-decoding, and takes the LAST `/-/`** — both are normative:
///
/// - *Raw*, because the spec mandates `%2D` for a literal hyphen-only segment inside an id. After
///   decoding, that mandated encoding and a real fence are both `-`, so a CONFORMANT id would be
///   mis-split as a protocol action. Matching raw is what makes the split deterministic.
/// - *Last*, because an id may be slash-bearing, so an earlier `/-/` belongs to whatever is left of
///   it rather than terminating the id.
fn split_fence(raw: &str) -> Option<(&str, &str)> {
    let p = raw.trim_start_matches('/');
    let segs: Vec<&str> = p.split('/').collect();
    // A bare `-` SEGMENT is the fence — not a `-` anywhere in a segment, and not `%2D`.
    let last = segs.iter().rposition(|s| *s == "-")?;
    let left_end: usize = segs[..last].iter().map(|s| s.len() + 1).sum();
    let left = &p[..left_end.saturating_sub(1).min(p.len())];
    let right_start = left_end + 2; // skip "-/"
    let right = p.get(right_start..).unwrap_or("");
    Some((left, right))
}

/// Parse `(method, raw-path, decoded-path)` into a route + the convention that matched.
///
/// The fence is tried FIRST and on the RAW path. Everything after it is the pre-0.2.3 convention
/// prototype, which remains only for the routes the generated paths do not fence.
pub fn parse_raw(method: &str, raw_path: &str, decoded_path: &str) -> (Route, Style) {
    if let Some((left_raw, action)) = split_fence(raw_path) {
        // The right side must be ONE fence-free segment from the closed set.
        if action.is_empty() || action.contains('/') || !FENCE_ACTIONS.contains(&action) {
            return (Route::UnknownAction, Style::Fence);
        }
        // The id left of the fence must not itself contain a bare `-` segment.
        if !left_raw.is_empty() && left_raw.split('/').any(|s| s == "-") {
            return (Route::InvalidFencedId, Style::Fence);
        }
        // Only now decode the id, which is what the fence protected.
        let id = crate::http::pct_decode(left_raw);
        let r = match (method, action, id.is_empty()) {
            ("POST", "create", true) => Route::ScopeCreate,
            ("GET", "enumerate", true) => Route::ScopeEnumerate,
            ("GET", "export", true) => Route::ScopeExport,
            ("POST", "import", true) => Route::ScopeImport,
            ("GET", "enumerate", false) => Route::StreamEnumerate(id),
            ("POST", "call", false) => Route::Call(id),
            ("GET", "revisions", false) => Route::Revisions(id),
            // Right action, wrong method or wrong id-ness (scope action with an id, or a
            // resource action without one). The split still succeeded, so this is not 400.
            _ => Route::UnknownAction,
        };
        return (r, Style::Fence);
    }
    parse(method, decoded_path)
}

/// Parse `(method, decoded-path)` into a route + the convention that matched.
pub fn parse(method: &str, path: &str) -> (Route, Style) {
    let p = path.trim_start_matches('/');

    // 1) The scope root is the discovery SIGNPOST. `GET /` returns a ServiceDescriptor (core.lumen:
    //    "`GET /` returns a ServiceDescriptor, not the scope's resource collection — the scope's
    //    resources are enumerated at `/-/enumerate`"), and it is the mandatory floor alongside `get`
    //    and `/sys/capabilities`. `create`/`enumerate` are fenced (`/-/create`, `/-/enumerate`), so
    //    no write verb lives on the bare root.
    if p.is_empty() {
        return match method {
            "GET" => (Route::ServiceDescriptor, Style::Restful),
            _ => (Route::Unroutable, Style::None),
        };
    }

    // 2) Discovery and the non-core scope actions keep the `:verb` form, because the generated
    //    OpenAPI does not bind them at all — its 9 paths cover the 12 primitives and nothing else.
    //    These are the subject's own surface, so they stay where they are rather than being moved
    //    to a convention the spec never chose for them.
    if !p.contains('/') {
        if let Some(("", verb)) = p.rsplit_once(':') {
            return match (method, verb) {
                ("GET", "resolve-alias") => (Route::ScopeResolveAlias, Style::CustomMethod),
                ("POST", "apply") => (Route::ScopeApply, Style::CustomMethod),
                ("POST", "eval") => (Route::ScopeEval, Style::CustomMethod),
                _ => (Route::Unroutable, Style::None),
            };
        }
        // 3) A plain segment is a RESOURCE ID and nothing else. `/{id}` carries get/put/patch/
        //    delete in the generated paths; no verb is read out of it.
        //
        //    RETIRED HERE: `id:verb` parsing. It was the prototype's recommended convention, and
        //    retiring it is what costs the four `/400` rows — they were produced by this function
        //    rejecting a `:`-bearing id as an unknown verb, which is convention-specific behaviour
        //    the spec never defines. A `:` is now an ordinary id character.
        return parse_plain(method, p);
    }

    // 4) Well-known system resources under the reserved `sys/` root (core.lumen reserves `sys` for
    //    in-band system resources). `GET /sys/capabilities` is the discovery document — a `get` on
    //    a /sys bead — and is the mandatory floor alongside `get` and the `GET /` signpost.
    if method == "GET" && p == "sys/capabilities" {
        return (Route::ScopeCapabilities, Style::Restful);
    }

    // 4a) The minted URLs: a cursor is read with `GET`, a sink written with `POST`. One token
    //    segment after the root, never empty; anything else under these roots is not a route.
    if let Some(tok) = p.strip_prefix(CURSOR_ROOT) {
        if method == "GET" && !tok.is_empty() && !tok.contains('/') {
            return (Route::Pull(tok.to_string()), Style::Restful);
        }
    }
    if let Some(tok) = p.strip_prefix(SINK_ROOT) {
        if method == "POST" && !tok.is_empty() && !tok.contains('/') {
            return (Route::Push(tok.to_string()), Style::Restful);
        }
    }

    // 4b) A WRITE under a reserved root routes to its primitive, slash-bearing or not, so that the
    //    server can REFUSE it with the code Core names (core.lumen#PathString: "WRITES UNDER A
    //    RESERVED ROOT ARE REFUSED BY DEFAULT", `400 invalid-parameter`) rather than answer the
    //    unregistered `bad-request` of an unroutable path. Routing it is not accepting it: the
    //    refusal lives in the server's write handlers (`Server::reserved_root_refusal`), where the
    //    one sanctioned family (`sys/aliases/{name}`, while the scope advertises `aliases`) is
    //    told apart. Other slash-bearing unfenced paths stay unroutable (step 5).
    if matches!(method, "PUT" | "PATCH" | "DELETE") && is_reserved_root(p) {
        return parse_plain(method, p);
    }

    // 5) A slash-bearing path with no fence is not a route: ids may contain `/`, but then the
    //    fence is what terminates them. Without one there is nothing to split on.
    (Route::Unroutable, Style::None)
}

/// The reserved first path segments (core.lumen#PathString): `sys` (in-band system resources) and
/// `bdp` (the protocol's own fixed routes).
pub const RESERVED_ROOTS: &[&str] = &["sys", "bdp"];

/// Does `id` lie under a reserved root — is its FIRST segment `sys` or `bdp`? A leading `/` is
/// ignored, so a request path and a bare resource id answer alike.
pub fn is_reserved_root(id: &str) -> bool {
    let first = id.trim_start_matches('/').split('/').next().unwrap_or("");
    RESERVED_ROOTS.contains(&first)
}

fn parse_plain(method: &str, seg: &str) -> (Route, Style) {
    // The AMBIGUITY this function used to carry is gone: the sub-path convention is retired, so no
    // reserved word steals an id. `/{id}` is an id, full stop — a resource may now legitimately be
    // called `export`, `apply` or `capabilities`, which the prototype's verbs-first resolution
    // made unaddressable.
    match method {
        "GET" => (Route::Get(seg.to_string()), Style::Restful),
        "PUT" => (Route::Put(seg.to_string()), Style::Restful),
        "PATCH" => (Route::Patch(seg.to_string()), Style::Restful),
        "DELETE" => (Route::Delete(seg.to_string()), Style::Restful),
        _ => (Route::Unroutable, Style::None),
    }
}

#[cfg(test)]
mod tests {
    // ---- the action fence ---------------------------------------------------
    //
    // These test the SPLIT RULES directly, which no wire case can: a case can only observe the
    // route that resulted, never which of two readings produced it. The rules are normative and
    // each is independently checkable.

    fn fence(raw: &str) -> Option<(String, String)> {
        super::split_fence(raw).map(|(l, r)| (l.to_string(), r.to_string()))
    }

    #[test]
    fn fence_splits_scope_and_resource_actions() {
        assert_eq!(fence("/-/create"), Some(("".into(), "create".into())));
        assert_eq!(fence("/-/enumerate"), Some(("".into(), "enumerate".into())));
        assert_eq!(fence("/abc/-/revisions"), Some(("abc".into(), "revisions".into())));
    }

    #[test]
    fn fence_permits_a_slash_bearing_id_on_its_left() {
        // An id may contain `/`, which is why the fence is needed to terminate it at all.
        assert_eq!(fence("/sys/aliases/x/-/revisions"), Some(("sys/aliases/x".into(), "revisions".into())));
    }

    #[test]
    fn fence_takes_the_LAST_occurrence() {
        // An earlier `/-/` belongs to whatever is left of it; only the last one terminates the id.
        // (The id it yields here is itself invalid — see the bare-`-` test — but the SPLIT must
        // still be the last fence, or the rule would not be deterministic.)
        assert_eq!(fence("/a/-/b/-/call"), Some(("a/-/b".into(), "call".into())));
    }

    #[test]
    fn a_mandated_percent_2d_is_NOT_a_fence() {
        // THE WHOLE REASON THE RULE IS DEFINED OVER THE RAW PATH. The spec requires a literal
        // hyphen-only segment inside an id to be sent as `%2D`. Matched raw, that is an ordinary
        // id segment; matched after decoding it would be indistinguishable from a fence, and a
        // CONFORMANT client using the mandated encoding would have its id mis-split as an action.
        assert_eq!(fence("/a/%2D/b"), None);
        // ...and with a real fence after it, the encoded segment stays part of the id.
        assert_eq!(fence("/a/%2D/b/-/call"), Some(("a/%2D/b".into(), "call".into())));
    }

    #[test]
    fn a_hyphen_inside_a_segment_is_not_a_fence() {
        // Only a BARE `-` segment fences. `-x`, `x-`, `a-b` are ordinary id characters.
        assert_eq!(fence("/a-b/c"), None);
        assert_eq!(fence("/-x/y"), None);
    }

    #[test]
    fn unknown_action_past_the_fence_is_404_not_400() {
        // The split succeeded, so the request is well-formed and simply names nothing.
        let (r, st) = super::parse_raw("GET", "/-/nonsense", "/-/nonsense");
        assert_eq!(r, Route::UnknownAction, "style was {st:?}");
        // A known action with the wrong method lands the same way.
        assert_eq!(super::parse_raw("DELETE", "/-/enumerate", "/-/enumerate").0, Route::UnknownAction);
        // A scope action given an id, or a resource action without one, likewise.
        assert_eq!(super::parse_raw("POST", "/abc/-/create", "/abc/-/create").0, Route::UnknownAction);
        // `enumerate` with an id is the Stream form (core.lumen#Stream), not an unknown action.
        assert_eq!(
            super::parse_raw("GET", "/abc/-/enumerate", "/abc/-/enumerate").0,
            Route::StreamEnumerate("abc".into())
        );
        assert_eq!(super::parse_raw("POST", "/-/call", "/-/call").0, Route::UnknownAction);
    }

    #[test]
    fn a_bare_hyphen_id_segment_is_refused() {
        // No resource-id segment may be a bare `-`; the literal must arrive as `%2D`.
        assert_eq!(super::parse_raw("POST", "/a/-/b/-/call", "/a/-/b/-/call").0, Route::InvalidFencedId);
    }

    #[test]
    fn the_fence_routes_the_spec_paths() {
        assert_eq!(super::parse_raw("POST", "/-/create", "/-/create").0, Route::ScopeCreate);
        assert_eq!(super::parse_raw("GET", "/-/enumerate", "/-/enumerate").0, Route::ScopeEnumerate);
        // `list` is retired: Core replaced it with `enumerate`, so the old action names nothing.
        assert_eq!(super::parse_raw("GET", "/-/list", "/-/list").0, Route::UnknownAction);
        assert_eq!(super::parse_raw("GET", "/-/export", "/-/export").0, Route::ScopeExport);
        assert_eq!(super::parse_raw("POST", "/-/import", "/-/import").0, Route::ScopeImport);
        assert_eq!(super::parse_raw("POST", "/op/-/call", "/op/-/call").0, Route::Call("op".into()));
        assert_eq!(super::parse_raw("GET", "/x/-/revisions", "/x/-/revisions").0, Route::Revisions("x".into()));
    }

    #[test]
    fn a_write_under_a_reserved_root_routes_so_it_can_be_refused() {
        // Slash-bearing writes under `sys/` and `bdp/` reach their primitive, where the server
        // refuses them `400 invalid-parameter` (core.lumen#PathString).
        assert_eq!(parse("PUT", "/sys/packages/x/m").0, Route::Put("sys/packages/x/m".into()));
        assert_eq!(parse("PATCH", "/sys/aliases/n").0, Route::Patch("sys/aliases/n".into()));
        assert_eq!(parse("DELETE", "/bdp/x").0, Route::Delete("bdp/x".into()));
        // Not a read, and not any other slash-bearing unfenced path: those stay unroutable.
        assert_eq!(parse("GET", "/sys/aliases/n").0, Route::Unroutable);
        assert_eq!(parse("PUT", "/a/b").0, Route::Unroutable);
        assert_eq!(parse("PUT", "/system/x").0, Route::Unroutable);
        assert!(is_reserved_root("sys") && is_reserved_root("/bdp/x") && !is_reserved_root("sysx/y"));
    }

    #[test]
    fn an_unfenced_path_still_routes_restfully() {
        // `/{id}` carries get/put/patch/delete with no fence, so the fallback must stay intact.
        assert_eq!(super::parse_raw("GET", "/abc", "/abc").0, Route::Get("abc".into()));
        assert_eq!(super::parse_raw("DELETE", "/abc", "/abc").0, Route::Delete("abc".into()));
    }

    use super::*;

    #[test]
    fn the_scope_root_is_the_discovery_signpost_on_get_only() {
        // `GET /` returns the ServiceDescriptor (core.lumen#ServiceDescriptor) — the discovery
        // signpost and part of the mandatory floor. `create` and `enumerate` are FENCED
        // (`/-/create`, `/-/enumerate`), so no WRITE verb lives on the bare root; the root used to
        // serve create/list, which is why those rows were green against a path the OpenAPI does not
        // define.
        assert_eq!(parse("GET", "/").0, Route::ServiceDescriptor);
        assert_eq!(parse("POST", "/").0, Route::Unroutable);
        assert_eq!(parse("PUT", "/").0, Route::Unroutable);
        assert_eq!(parse("DELETE", "/").0, Route::Unroutable);
    }

    #[test]
    fn ids_the_old_conventions_stole_are_now_addressable() {
        // RE-DERIVED from `subpath_collides_with_ids_but_custom_method_does_not`, which asserted
        // the collision as a known defect — its own comment read `// wanted Get("export")!`. The
        // prototype documented that its sub-path convention stole ids from the resource namespace
        // and shipped a test pinning it. Retiring the convention RESOLVES it, so the test now
        // asserts the resolution rather than the defect.
        for id in ["export", "apply", "import", "eval", "capabilities", "resolve-alias"] {
            assert_eq!(
                parse("GET", &format!("/{id}")).0,
                Route::Get(id.to_string()),
                "the id {id:?} must be addressable; no reserved word may steal it"
            );
        }
        // A `:` is now an ordinary id character — the `id:verb` form is gone, which is what costs
        // the four `/400` rows that were produced by rejecting it as an unknown verb.
        assert_eq!(parse("GET", "/note-1:revisions").0, Route::Get("note-1:revisions".into()));
    }

    #[test]
    fn discovery_and_the_non_core_actions_keep_the_colon_form() {
        // The generated OpenAPI's 9 paths cover the 12 primitives and nothing else, so it does not
        // bind discovery, `apply`, `eval` or alias resolution at all. Those are the subject's own
        // surface and stay where they were rather than being moved to a convention the spec never
        // chose for them.
        // Discovery moved to the spec's well-known `/sys/capabilities` (a `get` on a /sys bead);
        // the old `/:capabilities` custom-method form is no longer a route.
        // `GET /` is the discovery signpost (ServiceDescriptor); other methods on the bare root
        // are not routes (writes are fenced at `/-/create` etc.).
        assert_eq!(parse("GET", "/").0, Route::ServiceDescriptor);
        assert_eq!(parse("POST", "/").0, Route::Unroutable);
        assert_eq!(parse("GET", "/sys/capabilities").0, Route::ScopeCapabilities);
        assert_eq!(parse("GET", "/:capabilities").0, Route::Unroutable);
        assert_eq!(parse("GET", "/:resolve-alias").0, Route::ScopeResolveAlias);
        assert_eq!(parse("POST", "/:apply").0, Route::ScopeApply);
        assert_eq!(parse("POST", "/:eval").0, Route::ScopeEval);
    }
}
