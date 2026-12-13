//! The BDP tier-1 conformance gate — the coverage DENOMINATOR.
//!
//! This library is pure and dependency-light: it parses the repo's GENERATED v0.2.3 OpenAPI catalog
//! and yields the tier-1 coverage surface — every primitive operation plus each of its declared
//! `>=400` fault statuses. The wire-level CASES that cover this surface live in `tests/gate.rs`; they
//! run black-box against the in-memory reference and report covered-vs-uncovered against this set.
//!
//! The denominator is read LIVE from `specs/generated/openapi/core.openapi.json` — the artifact
//! `check-generated.py` regenerates from `specs/src/` and drift-gates in the `specification` job. That
//! is what makes this a LOCKSTEP gate: when the spec's wire surface moves, the denominator moves with
//! it and the uncovered row surfaces here. A vendored snapshot would freeze the denominator and
//! silently stop catching spec changes, which is why it was dropped once #405 merged.
//!
//! Pin: `gastownhall/bdp` `main` — merged commits, never draft tips. The surface is DERIVED AT RUN
//! TIME; this doc does NOT restate its size. The current total is asserted in exactly one place —
//! the `expected_surface` test below, against the row-by-row `EXPECTED_SURFACE` — and the gate run
//! prints it.
//!
//! That is the hard-won rule, not a style preference. This line has carried a pinned total before:
//! it read 48 at `488a2d01` and stayed there while the surface moved past it, then later read 51
//! while the assertion said otherwise — and each stale copy was "the first thing anyone reads". Two
//! sweeps missed one: one grepped for the stale value expected (50) rather than for the SHAPE of a
//! surface claim, the other looked only at the declaration it sat above. So the total lives with its
//! derivation and its one assertion, never as a prose copy here — and the sha is dropped too, because
//! a pinned sha in prose is a second copy of something `git` already knows.
//!
//! **The `paths` block HAS moved, and that is the point of recording it.** It was `770e3ccc…` and
//! byte-identical from `aa439827` through #407, #408, #410 and #412 — a stability that made it
//! tempting to treat as a guarantee. #411 then moved it to `4bf1225b…` by declaring `put/410` and
//! `patch/410`, the surface tripwire fired naming exactly those two rows, and the expectation moved
//! with the spec in the same PR. That is the lockstep interlock working rather than a regression.
//!
//! So: do NOT quote a digest as evidence of anything. Quote the **per-row delta**. The whole-file
//! digest (now `52d29ba5…`) has moved three times for reasons this gate does not care about —
//! #407's `$defs/Resource` self-cycle fix among them — while `paths` moved once, for a reason it
//! cares about entirely. This gate reads only `paths`: a whole-file change is noise to it, and a
//! `paths` change is the signal.
//!
//! **ALL of `paths`, including the KEYS — that is new as of #637.** Until then this gate read the
//! operations UNDER each path and discarded the path itself: `denominator()` walked
//! `paths.values()`, and [`SurfaceId`] is keyed by `operationId` plus a fault status. So a path
//! literal could move and nothing here would notice — which is exactly what happened when `pull`
//! was fenced, where the gate stayed green and only an obligation COUNT moved. The path keys are
//! now a live reading too (see [`DeclaredRoute`] and the cross-check tests): a change to a path
//! literal in `paths` no longer moves the DENOMINATOR, but it does move the GATE, because the
//! subject's routes and the typed client's request paths are both checked against it.
//!
//! This gate does NOT consume `specs/generated/schema/*.schema.json`, so #407's self-cycle was never
//! reachable from here. It DOES read `specs/generated/core.lumen` (the extract of `specs/src/core/core.lumen.md`) (see [`source_surface`]), so both
//! that path and the catalog path are live dependencies: moving either fails the build.
//!
//! The LIBRARY stays pure and dependency-light. Its `#[cfg(test)]` module does not: the #637 path
//! cross-check calls the subject's own router, because a path-to-operation binding is not
//! observable from a response — a wire case can see the route that resulted, never the path that
//! produced it. That is the same cause-level stance as the `SERVER_RS` / `WIRE_RS` scans below, and
//! `tests/gate.rs` stays black-box.

use std::collections::BTreeSet;
use std::fmt;

/// The TS `bdptest` subsumption ledger: which TS cases are ported, dropped or still pending.
pub mod subsumption;

/// The HTTP binding's own Problem codes — the second producer, which the trait-level probe
/// constructed from `BdpError` variants cannot reach.
pub mod http_problem_codes;

/// The stdlib `reflect` callables lane (RC4): a member-shape SURFACE denominator over
/// `stdlib.callables.json` + a source-anchored obligation LEDGER over `stdlib.lumen`, separate
/// from the core tier-1 lane. See the module docs for the deferrals and the binding model.
pub mod reflect_stdlib;

/// One row of the tier-1 coverage surface: either a primitive operation, or a declared fault
/// (an HTTP `>=400` response) on that operation.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum SurfaceId {
    /// A primitive operation, keyed by its OpenAPI `operationId` (e.g. `get`, `create`).
    Op(String),
    /// A declared fault on an operation: `(operationId, http_status)` (e.g. `get` + 404).
    Fault(String, u16),
}

impl fmt::Display for SurfaceId {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            SurfaceId::Op(op) => write!(f, "op/{op}"),
            SurfaceId::Fault(op, s) => write!(f, "op/{op}/fault/{s}"),
        }
    }
}

/// The repo's generated v0.2.3 core OpenAPI catalog, read live from `specs/generated/` so the
/// denominator tracks the spec rather than a frozen copy (see the module docs). This is a
/// compile-time include: if the artifact moves or disappears the gate fails loudly at build time
/// instead of quietly measuring a stale surface.
pub const CORE_OPENAPI: &str =
    include_str!("../../../specs/generated/openapi/core.openapi.json");

/// The spec version, READ from the generated document rather than written here.
///
/// The report used to print a hand-written `v0.2.3` directly beneath a comment explaining that a
/// pinned provenance line had gone stale in every component and that "nothing hand-written here
/// can be more current than" the tree. The comment's own argument condemned the line beneath it,
/// and the one component it kept is the one about to rot — 0.2.4 is the active target.
///
/// This is also the missing half of a peer's instrument design: a number should not leave without
/// the coordinate it was derived at. The denominator was already live; its coordinate was not.
pub fn spec_version() -> String {
    let doc: serde_json::Value =
        serde_json::from_str(CORE_OPENAPI).expect("specs/generated/openapi/core.openapi.json parses");
    doc.get("info")
        .and_then(|i| i.get("version"))
        .and_then(|v| v.as_str())
        .map(str::to_owned)
        .expect("the generated OpenAPI carries info.version")
}

/// The (method, path template) at which the generated catalog DECLARES an operation — the half of
/// the `paths` block this gate used to throw away.
///
/// `denominator()` walked `paths.values()`, which discards the path KEY, and `SurfaceId` is keyed by
/// `operationId` alone. So the catalog's own statement of WHERE an operation lives never reached any
/// assertion: a subject could serve `pull` at one path while the spec declared another and the gate
/// stayed green, because nothing it read mentioned a path (#637). This struct is that discarded
/// half, named and exposed.
///
/// ONE DERIVATION, NOT A SECOND PARSER. Both this and the denominator come out of the single
/// [`walk_declared_operations`] pass below, for a measured reason recorded at
/// `generated_catalog_matches_the_normative_source`: an uncoordinated second implementation of this
/// crate's parsing logic dropped the first status of every list and manufactured a twelve-row
/// phantom divergence, which would have sent a peer hunting a generator bug that did not exist. A
/// path cross-check built on its own copy of the `paths` walk would be the same mistake with a
/// different field.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct DeclaredRoute {
    /// The HTTP method UPPERCASED — the spelling a request line carries, not the lowercase key the
    /// OpenAPI path item uses. The subject's router matches on the request-line spelling, so the
    /// cross-check would compare two different vocabularies if this were left as read.
    pub method: String,
    /// The OpenAPI path template, verbatim: `/{channel}/-/pull`, `/-/create`, `/{id}`.
    pub path: String,
    /// The `operationId` the catalog binds at this (method, path).
    pub op: String,
}

impl DeclaredRoute {
    /// The path with every `{param}` segment collapsed to `{}` — the form in which a TEMPLATE and a
    /// CONCRETE request path can be compared.
    ///
    /// The parameter NAME is not part of the route: the catalog spells the same resource slot
    /// `{id}`, `{channel}` and `{opPath}` depending on the operation, and a
    /// comparison that kept the names would call `GET /{id}` and `GET /{channel}` different routes
    /// when they are the same shape. What the subject's router can actually distinguish is the
    /// shape, so that is what is compared.
    pub fn shape(&self) -> String {
        path_shape(&self.path)
    }

    /// The declared path with its single `{param}` filled in by `id` — the request path a case
    /// MUST drive to exercise this operation at the path the spec declares.
    ///
    /// `id` is substituted verbatim: percent-encoding is the caller's business, because the fence
    /// split is normative over the RAW path (see the subject's `route.rs`) and an encoder here would
    /// quietly decide an id's spelling for every case at once.
    pub fn render(&self, id: &str) -> String {
        let mut out = String::with_capacity(self.path.len() + id.len());
        let mut rest = self.path.as_str();
        while let Some(open) = rest.find('{') {
            out.push_str(&rest[..open]);
            let Some(close) = rest[open..].find('}') else { break };
            out.push_str(id);
            rest = &rest[open + close + 1..];
        }
        out.push_str(rest);
        out
    }
}

/// Collapse every `{param}` segment of an OpenAPI path template to `{}`. See
/// [`DeclaredRoute::shape`] for why the parameter name is dropped.
pub fn path_shape(path: &str) -> String {
    let mut out = String::with_capacity(path.len());
    let mut rest = path;
    while let Some(open) = rest.find('{') {
        out.push_str(&rest[..open]);
        let Some(close) = rest[open..].find('}') else { break };
        out.push_str("{}");
        rest = &rest[open + close + 1..];
    }
    out.push_str(rest);
    out
}

/// THE ONE WALK of the generated catalog's `paths` block: every declared operation, with the
/// (method, path) it is declared at and its declared response statuses.
///
/// Everything this gate derives from `paths` comes through here — the denominator, the declared
/// routes, and the path cross-check — so there is exactly one place that knows the document's shape
/// and exactly one place a reading of it can be wrong.
fn walk_declared_operations() -> Vec<(DeclaredRoute, Vec<u16>)> {
    let doc: serde_json::Value =
        serde_json::from_str(CORE_OPENAPI).expect("specs/generated/openapi/core.openapi.json parses");
    let paths = doc
        .get("paths")
        .and_then(|p| p.as_object())
        .expect("OpenAPI document has a `paths` object");
    const METHODS: [&str; 8] = ["get", "put", "post", "patch", "delete", "head", "options", "trace"];
    let mut out: Vec<(DeclaredRoute, Vec<u16>)> = Vec::new();
    for (path, item) in paths {
        let Some(item) = item.as_object() else { continue };
        for (method, op) in item {
            if !METHODS.contains(&method.as_str()) {
                continue;
            }
            let Some(op) = op.as_object() else { continue };
            let Some(opid) = op.get("operationId").and_then(|v| v.as_str()) else { continue };
            let mut statuses: Vec<u16> = Vec::new();
            if let Some(resps) = op.get("responses").and_then(|r| r.as_object()) {
                for code in resps.keys() {
                    if let Ok(n) = code.parse::<u16>() {
                        statuses.push(n);
                    }
                }
            }
            out.push((
                DeclaredRoute {
                    method: method.to_ascii_uppercase(),
                    path: path.clone(),
                    op: opid.to_string(),
                },
                statuses,
            ));
        }
    }
    out
}

/// Every (method, path template, operationId) the generated catalog declares, sorted.
///
/// This is the INDEPENDENT WITNESS of an operation's request path. The subject's router and the
/// subject's typed client are both authored in-house and agree with each other; only the catalog
/// can say whether what they agree on is what the spec declares (#637).
pub fn declared_routes() -> Vec<DeclaredRoute> {
    let mut out: Vec<DeclaredRoute> =
        walk_declared_operations().into_iter().map(|(r, _)| r).collect();
    out.sort();
    out
}

/// The route declared for one `operationId`, or `None` when the catalog declares none.
///
/// Returns at most one: `the_declared_route_parse_reaches_every_primitive` asserts that no
/// operation is declared at two paths, so a second declaration is a tripwire rather than a case to
/// handle here.
pub fn declared_route(op: &str) -> Option<DeclaredRoute> {
    declared_routes().into_iter().find(|r| r.op == op)
}

/// Derive the tier-1 denominator from the pinned OpenAPI: one `Op` per operation and one `Fault`
/// per declared `>=400` response. This is the set the gate measures coverage against.
pub fn denominator() -> BTreeSet<SurfaceId> {
    let mut out = BTreeSet::new();
    for (route, statuses) in walk_declared_operations() {
        out.insert(SurfaceId::Op(route.op.clone()));
        for n in statuses {
            if n >= 400 {
                out.insert(SurfaceId::Fault(route.op.clone(), n));
            }
        }
    }
    out
}

/// Routes this SUBJECT serves that the generated catalog declares for no operation — the subject's
/// OWN surface, registered as an accepted divergence with what each costs.
///
/// THIS IS A REGISTER, NOT A SUPPRESSION LIST, and the tests assert it in BOTH directions: a route
/// the subject serves outside the catalog and outside this list fails
/// (`the_subject_serves_no_primitive_at_an_undeclared_path`), and an entry the subject has stopped
/// serving — or has started serving as a catalog primitive — fails too
/// (`the_subject_route_register_names_only_live_subject_routes`). So inventing a route turns the
/// gate red until it is registered, and retiring one turns it red until the entry goes.
///
/// WHY THESE ARE ACCEPTED RATHER THAN DEFECTS. The catalog's paths bind the 12 primitives and
/// nothing else, so discovery and the stdlib packs have no declared path to conform to: `GET /` is
/// the discovery signpost (core.lumen#ServiceDescriptor), `/sys/capabilities` is the discovery
/// document, and `apply`/`eval`/alias resolution are pack or capability surface the Core catalog
/// does not describe. An entry here says "the catalog is silent", which is different from "the
/// catalog says otherwise" — the second is what #637 exists to catch and no entry may claim it. If
/// a pack catalog is ever read by this gate, its routes leave this list for that catalog.
///
/// Keyed by the SHAPE (`{}` for an id slot), because that is what the router distinguishes.
pub const SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE: &[(&str, &str, &str)] = &[
    ("GET", "/", "the discovery SIGNPOST — a ServiceDescriptor, not the scope's collection (core.lumen#ServiceDescriptor). The catalog binds no operation at the bare root: `create`/`enumerate` are fenced at `/-/create` and `/-/enumerate`."),
    ("GET", "/sys/capabilities", "the discovery document — a `get` on a reserved `/sys` bead (core.lumen#Capabilities). The catalog declares `get` at `/{id}`, and this IS a `get` by a different name; it is registered rather than cross-checked because the gate cannot tell a reserved system bead from a route without reading the `/sys` reservation, which is prose."),
    ("GET", "/:resolve-alias", "the `aliases` capability, not a Core primitive — no declared path exists to diverge from."),
    ("POST", "/:apply", "the batch-write pack (`apply`), which advertises under its own package. The catalog read by this gate is CORE-ONLY (#577), so a pack route is outside the witness, not against it."),
    ("POST", "/:eval", "the query pack (`eval`), same disposition as `apply`."),
];

/// A SECOND FORM OF A DECLARED PRIMITIVE that the catalog cannot write down (#942, 2026-12-13).
///
/// `enumerate` reads the scope (`/-/enumerate`, the declared path) or a Stream bead, whose id goes
/// left of the fence: `GET /{stream}/-/enumerate` (core.lumen#Stream, `[stream-read-with-enumerate]`).
/// The generator writes one path per operation, so the Stream form is stated in Core's route table
/// and prose, and the subject serves it. An entry here names the primitive, the shape and why; the
/// undeclared-serving check accepts exactly these, and nothing else at an undeclared path.
pub const PRIMITIVE_FORMS_THE_CATALOG_DOES_NOT_DECLARE: &[(&str, &str, &str, &str)] = &[(
    "enumerate",
    "GET",
    "/{}/-/enumerate",
    "`enumerate` of a Stream bead (core.lumen#Stream); the catalog writes only the scope form, `/-/enumerate`",
)];

/// A concrete id that no declared path and no action word contains, so that substituting it into a
/// path template and then replacing it back out cannot hit anything else.
///
/// Shared by both halves of the #637 cross-check — the router check in this file and the typed
/// client's recorded-path check in `tests/gate.rs` — so the sentinel is one string, not two that
/// could drift apart.
pub const PATH_WITNESS_ID: &str = "path-witness-id";

/// The 12 core primitives, for sanity-checking the denominator against the spec surface.
pub const CORE_PRIMITIVES: [&str; 12] = [
    "show", "pull", "push", "call", "create", "put", "patch", "delete", "enumerate",
    "revisions", "export", "import",
];

/// The NORMATIVE source the catalog is generated from, also read live. Pairing this with
/// [`CORE_OPENAPI`] lets the gate witness the generator from the opposite side: see
/// [`source_surface`].
pub const CORE_LUMEN: &str = include_str!("../../../specs/generated/core.lumen");

/// The literate source itself, prose and blocks together. The extract above carries only the
/// `lumen!` blocks; the checks that read the spec's PROSE (the D.9 code catalogue, the codes the
/// spec names anywhere, the self-documentation fragments) read this instead, because since the
/// stage-2 cutover that prose is Markdown outside the blocks, not `//` comments inside them.
pub const CORE_DOC: &str = include_str!("../../../specs/src/core/core.lumen.md");

/// The generated JSON Schema bundle -- the PRIMARY lowering, and now the source of the problem-code
/// register (`$defs/ProblemCode`, landed by #479).
///
/// The OpenAPI document embeds a COPY of `$defs` under `components/schemas`, so it is one hop
/// further from the source; `the_openapi_copy_of_the_register_agrees_with_the_schema` checks the
/// two against each other rather than letting either stand alone.
pub const CORE_SCHEMA: &str =
    include_str!("../../../specs/generated/schema/core.schema.json");

/// Slice the balanced-delimiter region that starts at the first `open` at or after `from`.
/// Returns the inner span, exclusive of the outer delimiters.
fn balanced(hay: &str, from: usize, open: u8, close: u8) -> Option<&str> {
    let bytes = hay.as_bytes();
    let start = (from..bytes.len()).find(|&i| bytes[i] == open)?;
    let mut depth = 0usize;
    for i in start..bytes.len() {
        if bytes[i] == open {
            depth += 1;
        } else if bytes[i] == close {
            depth -= 1;
            if depth == 0 {
                return hay.get(start + 1..i);
            }
        }
    }
    None
}

/// Every status in `span`, in order. Handles BOTH spellings the annotations use:
/// `status = 409` (the per-response form) and `status = [400,404,410]` (the `problem` shorthand).
fn statuses(span: &str) -> Vec<u16> {
    let mut out = Vec::new();
    let mut rest = span;
    while let Some(i) = rest.find("status") {
        rest = &rest[i + "status".len()..];
        let Some(after) = rest.trim_start().strip_prefix('=') else { continue };
        let after = after.trim_start();
        if let Some(arr) = after.strip_prefix('[') {
            let end = arr.find(']').unwrap_or(arr.len());
            out.extend(arr[..end].split(',').filter_map(|t| t.trim().parse::<u16>().ok()));
        } else {
            let digits: String = after.chars().take_while(|c| c.is_ascii_digit()).collect();
            if let Ok(n) = digits.parse::<u16>() {
                out.push(n);
            }
        }
    }
    out
}

/// Derive the SAME tier-1 surface straight from the normative `core.lumen` `/// openapi =` lowering
/// annotations, independently of the generated catalog.
///
/// This exists to witness the generator from the other side. [`denominator`] reads the GENERATED
/// artifact; this reads the SOURCE the artifact is generated from. If the two agree, the generator
/// invents no rows and drops none — a property no single-sided check can establish, and one that is
/// worth having standing rather than ad hoc (the generated schema bundle shipped an uncompilable
/// `$defs/Resource` self-cycle at this pin precisely because its own gate only ever looked at one
/// side of its pipeline).
///
/// TWO ACCEPTED ANNOTATION SHAPES, and anything counting this surface must read both:
/// - `problem = { status = [...] }` — the shorthand for "each of these statuses returns a `Problem`".
///   11 of the 12 primitives use it.
/// - `responses = [ { status = ..., schema = ... }, ... ]` — the explicit, per-status form. `call`
///   alone uses it, and that is LOAD-BEARING, not an inconsistency: its statuses carry distinct
///   schemas, and its `409` returns a `Reply` (a declared domain failure, branch on the arm), NOT a
///   `Problem`. Normalizing it to the shorthand would misstate the wire contract. A counter that
///   knows only the shorthand silently undercounts by one and reports 47 instead of 48.
pub fn source_surface() -> BTreeSet<SurfaceId> {
    let mut out = BTreeSet::new();
    for line in CORE_LUMEN.lines() {
        let line = line.trim_start();
        // A doc-comment annotation only: `//` example lines inside prose must not be picked up.
        if !line.starts_with("///") || !line.contains("openapi") {
            continue;
        }
        let Some(idx) = line.find("operationId") else { continue };
        let Some(rest) = line[idx..].split_once('"').map(|(_, r)| r) else { continue };
        let Some((op, _)) = rest.split_once('"') else { continue };
        out.insert(SurfaceId::Op(op.to_string()));

        let mut codes = Vec::new();
        if let Some(p) = line.find("problem") {
            if let Some(span) = balanced(line, p, b'{', b'}') {
                codes.extend(statuses(span));
            }
        }
        if let Some(r) = line.find("responses") {
            if let Some(span) = balanced(line, r, b'[', b']') {
                codes.extend(statuses(span));
            }
        }
        for c in codes.into_iter().filter(|c| *c >= 400) {
            out.insert(SurfaceId::Fault(op.to_string(), c));
        }
    }
    out
}

/// The store-wide guarantees, parsed from the numbered list in the `### Requirements` section of
/// `core.lumen.md` §4 (Conformance) — a document-wide Requirements section (no declaration to
/// carry it into the extract), so it is read from the literate source.
///
/// THE CONFORMANCE WEIGHT RUNS BACKWARDS TO THE SYNTAX, and that is why this function has to exist
/// separately from everything above it. Core carries obligations in three registers:
///
/// | register            | force                                                            |
/// |---------------------|------------------------------------------------------------------|
/// | `normative`         | the file says each one IS a conformance point                    |
/// | a description       | carries real obligations ("under If-Match", "in commit order") — |
/// |                     | and NO conformance force at all                                  |
/// | §4's prose list     | the 14 guarantees below — COUNTED as conformance points          |
///
/// So the plainest form carries weight and an annotated one carries none. Every other surface
/// check in this crate reads the generated `core.lumen`'s annotations, and the 14 are prose, not
/// annotations — so they were invisible to the gate **by construction**, not by oversight in any
/// one predicate. This parse reads them from the literate source, where they live.
///
/// The hole that opened: a change to a guarantee moves the conformance-point count without moving
/// a single wire row. `conformance.yml` triggers on the core source, so CI RUNS — and nothing
/// asserts, so it passes. The interlock this crate exists to provide was absent for exactly the
/// obligations that govern primitives it is about to cover (4 and 6 govern `revisions`, 12
/// governs `export`).
pub fn store_wide_guarantees() -> Vec<(u8, String)> {
    let mut out: Vec<(u8, String)> = Vec::new();
    // §4, then the first `### Requirements` heading inside it.
    let mut in_section = false;
    let mut inside = false;
    for raw in CORE_DOC.lines() {
        if !inside {
            if raw.starts_with("## ") {
                in_section = raw.starts_with("## 4. Conformance");
            }
            inside = in_section && raw.trim_end() == "### Requirements";
            continue;
        }
        if raw.trim().is_empty() {
            // The blank line after guarantee 14 closes the list; whatever follows is NOT a
            // guarantee and must not be swept in as a continuation.
            if out.is_empty() {
                continue;
            }
            break;
        }
        let body = raw.trim();
        // `n. text` at the margin opens a guarantee; an indented line continues it (items wrap).
        match body.split_once(". ") {
            Some((n, rest)) if !raw.starts_with(' ') && n.parse::<u8>().is_ok() => {
                out.push((n.parse().unwrap(), rest.trim().to_string()));
            }
            _ if raw.starts_with(' ') && !out.is_empty() => {
                let (_, text) = out.last_mut().unwrap();
                text.push(' ');
                text.push_str(body);
            }
            _ => break,
        }
    }
    out
}

// =============================================================================
// TIER 2 — the normative obligation ledger
// =============================================================================

/// How one `/// normative:` obligation is discharged. Exactly one applies.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Disposition {
    /// Maps onto tier-1 rows already in [`denominator`] — the wire carries it, so coverage of
    /// those rows IS coverage of this obligation.
    SurfaceBearing,
    /// Exercised by a tier-2 case with no wire status of its own (no fault code to key on).
    Behavioural,
    /// Not yet covered. XFAIL plus a tracking issue, so the gap is named rather than absent.
    Waived,
}

/// One registered obligation: its text, how it is discharged, and the evidence for that claim.
#[derive(Clone, Copy, Debug)]
pub struct Registration {
    /// The obligation text EXACTLY as `core.lumen` carries it, minus the `/// normative:` prefix.
    /// This is the key, so a reworded obligation reads as CHANGED and must be re-registered — the
    /// same choice `EXPECTED_GUARANTEES` makes, and for the same reason.
    pub text: &'static str,
    pub disposition: Disposition,
    /// Surface-bearing: the tier-1 rows it grounds. Behavioural: the case. Waived: the issue.
    pub evidence: &'static str,
}

/// A SECOND CENSUS OF THIS SAME FILE EXISTS, IN TYPESCRIPT, AND IT COUNTS A NARROWER POPULATION.
///
/// `scripts/v02-provider-kit/coverage.json` is a clause-coverage manifest that pins each spec file
/// by sha256, enumerates its `/// normative:` clauses, and halts with "Spec changed: review and
/// update the manifest" when the hash moves. It is the counterpart of this ledger, and the current
/// red on the repo's `implementation` job is that halt.
///
/// THE TWO DISAGREE ON THE POPULATION, NOT JUST ON THE PIN. Measured:
///
///   | instrument | core.lumen clauses |
///   |---|---|
///   | the manifest, at its pinned commit `247c02ac` | 87 |
///   | `^/// normative:` at column 0, same commit     | 87 |
///   | every `normative:` occurrence, same commit     | 91 |
///   | this ledger, at HEAD                           | 91 |
///   | `^/// normative:` at column 0, HEAD            | 89 |
///
/// The manifest's harvester is `specification.mjs:15`:
/// `if (!lines[i].startsWith("/// normative:")) continue;` — `startsWith` on the RAW line, so an
/// INDENTED clause is skipped. Verified from the producer rather than inferred from the counts
/// agreeing, which they would have done by coincidence either way.
///
/// SO A RE-CENSUS DOES NOT FIX IT. Re-running the manifest against HEAD yields 89 and still misses
/// the indented obligation core.lumen#Principal (`displayName` is never identity and never a
/// matching/resolution key), which this ledger carries because it does not anchor on column 0. A
/// second indented obligation, the `abstract`-type rule (an `abstract` type is not directly
/// instantiable), was a like case until RC3 removed it from core (deferred to RC4) and its
/// registration was dropped. The staleness is the visible problem and the blind spot is the durable one.
///
/// IT IS ALSO THE FIFTH INSTANCE TODAY of one defect class: a pattern anchored on FORMATTING that
/// systematically omits members. `problem_codes()` required a hyphen and dropped two codes; a grep
/// for `record DeleteCaps` could not match a file with no `record` keyword; a peer's survey grepped
/// `conf-pg` on the same line as `process::id()` and found two of five sites. Same shape, four
/// languages, and in every case the count looked plausible because the omitted members were not
/// missed by anything else.
///
/// WHY THIS LEDGER IS BUILT THE OTHER WAY. It derives the population from the working tree at run
/// time and keys each registration on the obligation's TEXT, so a spec change surfaces as NAMED
/// unregistered obligations — actionable, and attributable to a line. A sha-pinned manifest can only
/// say "something changed, re-census", which is a halt rather than a finding. That difference is
/// the argument for one instrument, and it is not about duplication being untidy.
///
/// AND THIS LEDGER HAS ITS OWN BLIND SPOT, which belongs beside that criticism rather than after it.
///
/// Keying on obligation TEXT means a REWORD is a new key. For a REGISTERED obligation that is the
/// behaviour you want: the old registration goes PENDING (registered, not in the spec) and the new
/// wording surfaces unregistered, so the pair is visible and a reader can tell a reword from a new
/// clause. For an UNREGISTERED one — currently 70 of 91 — it is invisible. The backlog count does
/// not move, no registration goes pending, and nothing anywhere says that line changed.
///
/// MEASURED, not supposed. Between the manifest's base commit and HEAD, core.lumen's column-0
/// clauses went 87 -> 89 as +3/-1: two genuinely new (`list`/`revisions` page-only, and a channel
/// being a resource so absence and retirement resolve as `get`) and ONE REWORD of `export`'s
/// honors-only line, which appears in both the added and the removed set. The spec owner was about
/// to author checks for three new clauses when only two were new. That reworded clause is
/// unregistered here, so this ledger reported nothing about it either — the backlog stayed 70 and
/// the number was unchanged across a real normative edit.
///
/// SO THE TWO INSTRUMENTS FAIL DIFFERENTLY, AND NEITHER FAILS SAFE. A sha-pinned manifest halts on
/// any change and tells you nothing about what changed. A text-keyed ledger tells you precisely
/// what changed in the registered fifth and is silent about the unregistered rest. The honest claim
/// for retiring the manifest is not that this ledger is complete; it is that this one's silence
/// shrinks as registrations grow, while a blind harvester's does not shrink at all.
///
/// THE LEDGER PINS EACH OBLIGATION'S RESOLUTION, NEVER THE CARDINALITY.
///
/// A count cannot be pinned coherently here and the reason is concrete: PR #428 takes the
/// obligations from 67 to 79. A ledger asserting 67 breaks the moment it lands; one asserting 79
/// cannot be built before it does. Pinning dispositions instead makes this correct from either side
/// of that merge, and a new or reworded line then surfaces as an UNREGISTERED OBLIGATION naming the
/// line — which is also an error a spec author can act on, where a count mismatch is not.
///
/// Registered ahead of the spec change is a legitimate state, reported as PENDING: #428's twelve are
/// registered here and are pending until #428 merges.
pub const EXPECTED_OBLIGATIONS: &[Registration] = &[

    // THE LEDGER'S FIRST PRE-EXISTING FIND: normative on `main` all along, no case, no
    // waiver, and invisible until the ledger enumerated the register.
    //
    // NOW DISCHARGED, and the waiver is removed in the same change that discharged it rather
    // than left behind as a stale label. It was Waived because `Behavioural` asserts that a case
    // exercises it and there was none; registering it as behavioural "with a waiver note" was the
    // first thing I wrote, and it is precisely the half-true registration this ledger exists to
    // stop. The subject appended a row unconditionally, so this was a real gap and not a missing
    // test: closing it took an implementation change, not a case.
    //
    // THE TEXT IS A BICONDITIONAL — "the revision changes EXACTLY WHEN the state changes" — so a
    // case asserting one direction would not discharge it. Both are asserted, each no-change arm
    // paired with a changing write that MUST mint.
    Registration {
        text: "The revision changes exactly when the resource's state changes; a write that would leave the state unchanged mints no new revision (and produces no event).",
        disposition: Disposition::Behavioural,
        evidence: "a_no_change_write_is_a_no_op — put and patch, each no-change arm paired with a changing write that MUST mint, so a subject that never wrote would fail it. The parenthetical \"and produces no event\" is NOT asserted: the resource changefeed is served by `changes`, a retired primitive the protocol client exposes no method for, so the event stream is unobservable over the published surface. One code path serves the revision append and the event, so no row means no event — an argument from the source, not a measurement, and it is not counted as one",
    },
    // THE BARE-`Rev` WIRE SHAPE. Registered Behavioural and now DISCHARGED by a case driving a pure
    // `-> Rev` callable. SUBJECT MOVED and the case followed it: `delete` no longer returns a bare
    // `Rev` (it lowers to `DeleteResult`), so this obligation governs the OTHER `-> Rev` callables,
    // and the case drives `removeDependency` (gastownhall/bdp#517). `delete`'s own `DeleteResult`
    // body / cascade / dryRun behaviour is a SEPARATE matter and is covered on the enforced surface.
    Registration {
        text: "Wire body — a bare `Rev` return (any `-> Rev` callable, such as `removeDependency`) lowers to a minimal self-describing object `{ \"rev\": <Rev> }`, NOT a raw JSON string; the `ETag` header mirrors it. `delete` is NOT a bare-`Rev` return: it lowers to a [[core.lumen#DeleteResult]] (a superset of `{ \"rev\": … }`) whose `rev` member the `ETag` mirrors, and which is absent under `dryRun`.",
        disposition: Disposition::Behavioural,
        evidence: "a_bare_rev_return_is_a_self_describing_object — drives `removeDependency` (a pure `-> Rev` pack callable: the subject creates a dependency edge, tombstones it, and returns the tombstone's revision through a sync `call`). Asserts all three clauses: the OBJECT shape (a raw JSON string fails by name), a string `rev` member, and that the reply's `ETag` equals the quoted value rev — and MINIMAL exactly, since `removeDependency` answers `{rev}` and nothing else. RE-AIMED off `delete` by the follow-up to the delete-RI change: `delete` now lowers to `DeleteResult`, a superset that satisfied these assertions but was the wrong producer to demonstrate the bare-`Rev` line. That re-aim is landed, not pending — this line is discharged against the callable the prose names",
    },
    // The full-state statement of the same rule, which adds two clauses of its own.
    Registration {
        text: "A full-state write that changes nothing succeeds, keeps the revision, records no provenance, and produces no event; the reply carries no `transaction`.",
        disposition: Disposition::Behavioural,
        evidence: "a_no_change_write_is_a_no_op — PARTIAL, and the case names what it leaves. Succeeds, keeps the revision and records no provenance are asserted (no new revision means no provenance row, since they are the same append). Produces no event is unobservable, as above. The reply carries no `transaction` would pass VACUOUSLY: this subject never carries one on a write reply under any circumstances, so the assertion could not fail and is deliberately absent — a probe that cannot fail is not evidence",
    },
    // THE UNPINNED REV-ABSENCE RULE (#586, tightened by #639). RC4 dropped the contradictory
    // required `rev: null` and carried absence in prose. #639 makes it structural with existing
    // syntax: `unpinned<T> is ref<T> { rev?: null }` lowers `rev` to `allOf: [Rev, {type: null}]`,
    // which nothing satisfies, so `rev` can only be absent. Still Waived HERE: the schema half has a
    // case, the wire fault does not, and a whole-line Behavioural would claim both.
    Registration {
        text: "An unpinned reference carries NO `rev`: it is a `ref<T>` with `rev` absent, so it resolves to the current revision. `rev` is STRUCTURALLY FORBIDDEN: the optional `rev?: null` narrows the base string-valued `Rev`, and no value satisfies both, so `rev` can only be absent. `rev: null` is refused too, never read as absent. A `rev` where an unpinned reference is expected faults `400` (`invalid-parameter`): it is declined, never ignored.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#639 — PARTIAL. `the_unpinned_schema_forbids_rev` asserts `$defs/unpinned` accepts an id alone and refuses a `rev`, `null` included. Not covered: the `400 invalid-parameter` fault where a `rev` arrives in an unpinned position, which HTTP cannot carry for `put` (the id is the path) and no case drives through `call`",
    },
    // #695. Waived because two clauses have no case; the HTTP answers do.
    Registration {
        text: "The wire answers for an `intrinsic` resource are fixed. A `show` pinned to a `rev` (by `?revision=` or a ref that pins `rev`) faults `400` (`invalid-parameter`), at any `rev`, the current one included. `revisions` of it faults `400` (`invalid-parameter`) too. A reference to an Intrinsic never carries `rev`. A conditional `show` with `If-None-Match: \"<rev>\"` answers `304 Not Modified` when the validator is unchanged, and the current representation otherwise.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#695 — PARTIAL. `an_intrinsic_resource_is_not_pinnable` asserts on `/sys/capabilities` that `?revision=` (current or not) and `revisions` fault `400 invalid-parameter`, and that `If-None-Match` answers `304` at the validator and `200` otherwise. Not covered: a ref that pins `rev`, and that no reference to an Intrinsic carries one",
    },
    Registration {
        text: "A `Rev` is opaque: compared for equality only, never parsed or inspected.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 1",
    },
    Registration {
        text: "`displayName` is never identity and never a matching/resolution key.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 2",
    },
    Registration {
        text: "Export (the primitive) includes only `durable` resources; `StorageClass` is per-resource, so a `durable` scope MAY hold individual `ephemeral` resources, and an `ephemeral` resource is local state that is NEVER included in an export stream; `intrinsic` is computed by the service, not stored.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 3",
    },
    Registration {
        text: "A `Timestamp` is RFC 3339 with an uppercase `T` and `Z`.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 4",
    },
    Registration {
        // RE-REGISTERED when Core narrowed `transport` to `pull`. It was SurfaceBearing on the three
        // reads' `400` rows, because they REFUSED a stream transport; they no longer refuse, so the
        // rows no longer carry it. Now Behavioural: `the_transport_is_read_only_by_pull` sends every
        // value (and none) to `/-/enumerate`, `/{id}/-/revisions` and `/-/export` and asserts each
        // answers 200 in its one pattern, and `pull_is_the_one_read_that_admits_sse` covers the half
        // where `pull` reads it.
        text: "Of the reads, `transport` is a parameter of `pull` only. `enumerate`, `revisions` and `export` take none: each has one pattern, and a `transport` sent to one of them is not read.",
        disposition: Disposition::Behavioural,
        evidence: "the_transport_is_read_only_by_pull — every transport value (and none) to enumerate, revisions and export answers 200 in that read's one pattern (a Page; a Page; jsonl), and the pull side is pinned by the pull sse case.",
    },
    // RETIRED (#942, 2026-12-13): "Supplying both `after` and `from` is malformed and faults
    // `400`" left with `after`; a saved position is resumed by fetching its cursor, and `from`
    // moved to `enumerate` of an infinite Stream ([stream-start-from]), counted and not registered.
    Registration {
        text: "`put` replaces resource state wholesale (a full-state write), NOT a merge.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 7",
    },
    Registration {
        text: "A patch whose path names an envelope member (`/id`, `/provenance`, `/createdAt`, `/storageClass`, `/retired`), the whole-document root (`\"\"`), or a property declared `computed` or `readonly` faults — for ANY JSON Patch operation, and for the `from` pointer of `move`/`copy` — whatever the implementation's patch document contains. The protection is on the ACCESS-MODE CONTRACT of the resulting representation, not the literal path set: a patch that would ADD, CHANGE or REMOVE any non-settable member (a `computed`/`readonly` property or a service-set envelope member) faults EVEN WHEN no operation names it directly — as when `replace`/`remove` targets an ANCESTOR (such as `/body` or `/body/settings`) whose value carries or drops a nested non-settable member, or a `move`/`copy` lands one. A service MUST validate against the representation the patch would produce, never only the paths it mentions; the fault is `400` (`invalid-parameter`), as for a forged non-settable member on `create`.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#593 (ancestor / resulting-representation tightening); gastownhall/bdp#430 item 8",
    },
    Registration {
        // RULED since this was first registered: the obligation now says ANY reader of an export
        // stream MUST refuse a truncated file. So #431's `parse_export_jsonl` refusal, with its five
        // unit tests, IS on-obligation rather than the "reader-side strictness" it was shipped as.
        // Still WAIVED, not Behavioural: "any reader" is not fully discharged while `import` — the
        // other reader — is unbound. The export half is covered by `export_truncation_tests`.
        text: "The completed read is the truncation conformance point: a whole export — a one-shot reader's entire file, or an `import` sink AT the push that closes it (the final acknowledgement, bearing `closed`) — MUST end with an `ExportEnd`, and a reader that takes a whole export lacking it refuses it (`400`). An intermediate push to an `import` sink is a PREFIX by design: it is acked (`acceptedThrough`, not `closed`) and resumed from, never refused for want of a terminator.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 9",
    },
    Registration {
        text: "`import` is a bulk WRITE (put/create), not a filter/read; a history file is replayed in commit order (history-restore), otherwise it sets current state. Each record is applied as those writes apply, so transactions, the change log and provenance apply to it.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 10",
    },
    // RETIRED (#948, 2026-12-13): #430 item 11, import resuming over `importId`/`fromOrdinal`.
    // `import` is now a sink factory and resumes as every sink does ([push-eof-is-interruption]).
    // #452 LANDED (the retired-target arm). The spec reworded this line in lockstep (#645) and the
    // subject now rejects a non-tombstone record whose target id is RETIRED as a per-record
    // `Conflicted`, never a request-level `410` (#646). KEPT Waived, NOT flipped to Behavioural:
    // the line is FIVE clauses and the #452 case reaches ~one-and-a-half (the retired-target arm of
    // "cannot apply -> Conflicted", and "the load continues"). acceptedThrough-is-last-PROCESSED,
    // Conflicted-counts-so-resume-SKIPS, dropped-and-resumed convergence, tombstone-is-APPLIED-by-
    // minting, and apply-failure for causes OTHER than a retired target are all unexercised. A
    // whole-line Behavioural would be the half-true registration this ledger exists to stop (cf. the
    // no-change note above, and item 14's sibling partial below). The residual stays #430 item 12.
    Registration {
        text: "`acceptedThrough` is the last PROCESSED record — applied OR rejected — NOT the last success. A `Conflicted` record counts toward `acceptedThrough`, so resume SKIPS it and never re-offers it; an interrupted and resumed import converges to the same per-record fates as one uninterrupted push. A record the scope cannot apply is rejected PER-RECORD as `Conflicted` (`reason` naming the cause), never a request-level fault — INCLUDING a non-tombstone record whose target id is RETIRED in the scope (the unpinned write a bare `put` would alone fault `410`): under `import` it is one `Conflicted` result and the load continues. A TOMBSTONE record is the distinct case — it is APPLIED by minting the tombstone (below). So `import`'s request-level faults stay `400` — a malformed stream or a static-bound breach, not a per-record apply failure — and `415` (`unsupported-media-type`) for a body carrying records that is not `application/jsonl`, including one that omits `Content-Type` (present-or-fault, as for a direct `patch`; Appendix D.7).",
        disposition: Disposition::Waived,
        evidence: "PARTIAL, kept Waived. gastownhall/bdp#430 item 12 for the whole line. gastownhall/bdp#452 ruled the retired-target arm -- a non-tombstone record onto a RETIRED id is one `Conflicted` result, never a request-level `410` -- and that arm is now behaviourally exercised by import_retired_target_is_per_record_conflicted (id_model=Permanent only; it retires an id, confirms it reads back Erased, imports a live record onto it, and asserts a client 200 not a 410, a `conflicted` result whose `reason` names the erased target, the load CONTINUED past the conflict (an `accepted` arm plus the live record reads back), and tallies.conflicts records the id). NOT flipped to Behavioural because the line is five clauses and the case reaches ~one-and-a-half: acceptedThrough-is-last-PROCESSED, a Conflicted record COUNTS toward acceptedThrough so resume SKIPS it, a dropped-and-resumed import CONVERGES to the same per-record fates, a TOMBSTONE record is APPLIED by minting, and apply-failure for causes OTHER than a retired target are all unexercised. A whole-line Behavioural is the half-true registration this ledger exists to stop; the residual stays #430 item 12",
    },
    Registration {
        text: "TWO idempotencies ride import and MUST NOT be conflated. Resume-idempotency is the sink's own: a re-pushed ordinal at or below `acceptedThrough` is a no-op, independent of content. Content `dedup` ([[core.lumen#ImportStrategy]]) is a merge strategy: a record whose resource is already present is skipped. Both surface as `Deduped`, but the first is keyed on the record's ordinal and the second on resource presence — they coincide only by accident.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 13",
    },
        // Re-points to SurfaceBearing at the impl PR that binds the params: that is what makes
        // list/export/revisions `400` reachable. Waived until then -- there is no case to name.
    // THE FIRST OBLIGATION THIS LEDGER CANNOT HONESTLY TYPE, and the clause states have MOVED since
    // it was written, which is the argument for recording them on the row. The malformed-value
    // clause is COVERED; "MUST HONOR after/limit" was PARTIAL and is now COVERED -- typing it
    // partial is what sent me looking, and `after` turned out to be dropped at FOUR layers of this
    // binding (the store ignored it, the server never parsed it, the client never sent it, and
    // there was no envelope to return the position), each failure looking like a correct first
    // page. `transport` now belongs to `pull` alone, so the single-pattern reads no longer refuse
    // it (`the_transport_is_read_only_by_pull` pins that they answer their one pattern). What is
    // still uncovered is the POSITIVE honor of `transport`: a LIVE source ENCODING in the selected
    // transport (pull with `transport=sse`). Refusal is not honor — that clause rides as a HEADER on
    // the reads, which is why it was easy to miss while every other control sits on the request
    // line, and it is tracked at #647 (the #451 refuse-vs-encode split; the refusal question #643 is
    // closed). The honor-side of one of three clauses is still open, so Waived stands.
    //
    // `Waived` is the least wrong of three bad fits, not a verdict. `Behavioural` would claim a case
    // exercises it, true of one clause in three; `SurfaceBearing` would claim tier-1 rows ground it,
    // true of clause 1 alone. A PARTIALLY DISCHARGED obligation is a real state and this ledger has
    // no word for it. Recorded rather than rounded to whichever bucket flattered the count.
    Registration {
        text: "A service offering a read MUST HONOR the controls it accepts — not merely declare them: `limit` (window the result) and `transport` (encode in the selected transport) — and MUST fault `400` on a malformed value. Silently ignoring a window size or a transport selector — returning the whole set, or the default encoding, as if the parameter were absent — is NON-CONFORMANT (the silent-failure class, like a dropped `where`). A declared parameter is a promise to act on it. **Windows.** On the `page` pattern every response is a `Page` window `{ items, next?, head? }`: the sequence is the logical whole, and `Page` is its one-request window, so `pull` returns a Page, never a bare array. `enumerate` and `revisions` answer with a [[core.lumen#Page]] too, and the later windows their `next` reads are Pages, so every window has one shape. `export` is the exception: a bulk backup, it is a `jsonl` stream framed by `ExportBegin` and `ExportEnd`. A `next` reads from just AFTER the window's last item; it is ABSENT at the end of a finite sequence, never a `null` sentinel, and an infinite one always carries it. With `limit` absent a request returns the whole current set in one Page, BOUNDED by the service's advertised `maxLimit`: a larger set returns `maxLimit` items and a `next`, never an unbounded page. A `limit` ABOVE `maxLimit` CLAMPS the same way and is NOT a fault, because `maxLimit` is a page ceiling the caller pages past. (Contrast `limit-exceeded` (`400`), kept for a static bound a request CANNOT page past, such as `maxBatch` on a write.)",
        disposition: Disposition::Waived,
        evidence: "PARTIAL, kept Waived. gastownhall/bdp#430 item 14 for the obligation. The malformed-value clause is covered by an_invalid_limit_is_an_invalid_parameter_400 (grounding op/enumerate/fault/400 and op/revisions/fault/400; was op/list/fault/400 before Core retired `list`); MUST-HONOR-after/limit by every_read_returns_a_page_and_a_walk_terminates, which walks the channel an `enumerate` opens to exhaustion by `pull` with `after`/`limit` and asserts the windows reconstruct the set exactly; `transport` is now read only by `pull` (the single-pattern reads answer their one pattern, pinned by the_transport_is_read_only_by_pull). What remains is the POSITIVE honor of `transport`: a LIVE source actually ENCODING in the selected transport (pull with `transport=sse`). Refusal is not honor, so that clause is still unexercised -- tracked gastownhall/bdp#647 (the #451 refuse-vs-encode split; the refusal question #643 is closed, this is its residual). Kept Waived because honoring the selected transport on `pull` is the clause's core and is not yet proven",
    },
        // A DISTINCT trigger from item 9's missing terminator, and deliberately NOT SurfaceBearing
        // on `op/import/fault/400`: one truncation case citing that row would discharge this
        // obligation too while the count-mismatch trigger never fires. `(op, status)` cannot tell
        // two triggers apart, and this test only checks the row exists.
    Registration {
        text: "A reader refuses (`400`) an `ExportEnd` whose `count` disagrees with the Resource records it closes over — this is what tells a whole file from two exports concatenated (each ending in its own `ExportEnd`), which the implicit record-ordinal (stream position) cannot distinguish.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#430 item 15",
    },
        // Covering `op/import/fault/422` would prove only that the HARD bound faults. The content
        // here is the DISTINCTION from it, so the row says nothing about the soft path. Re-points
        // to Behavioural when a case proves credit:0 + Deferred exists and is not a 422.
    // RETIRED (#948, 2026-12-13): #430 item 16, `ImportAck` backpressure; import's acknowledgement
    // is now `push`'s, whose own backpressure rule ([push-backpressure-not-error]) carries it.
    // #498/#548 — `list` (now `enumerate`) gains a `sort` wire param; a scope advertising `sort: true` MUST honor the
    // ordering (the advertise-but-ignore path is forbidden) and a malformed sort field faults 400.
    // REWORDED by #610 (RC5): v0 is no longer LEXICAL — ordering now uses listCondition's JSON-scalar
    // total order, and the missing-field clause now pins placement (before present scalars under asc).
    // Re-registered against the new text; still Behavioural (the case exercises honored + bad-field),
    // and the evidence carve-out now bounds the new typed-order / placement content it does NOT reach.
    Registration {
        text: "`field` is a root-addressed `FieldPath` over the resource envelope, exactly as a `Filter` condition's `field`; a first segment that is not an envelope field faults `400` (`invalid-parameter`), the same malformed-field rule as `Filter`. Ordering uses the JSON-scalar total order defined for `listCondition`'s ordering operators ([[core.lumen#listCondition]]) — `null` < `false` < `true` < number (NUMERICALLY) < string (by code point); a structured value is unordered. A resource MISSING the `field`, or carrying a structured value there, is ordered consistently and sorts BEFORE all present scalar values under `asc` (and after them under `desc`); it does not fault.",
        disposition: Disposition::Behavioural,
        evidence: "enumerate_sort_is_honored_and_a_bad_field_is_refused (was list_sort_…; the evidence carries over because `sort` moved to `enumerate` unchanged) — seeds three notes in non-sorted id order, enumerates by [\"id\"] asc then desc, and requires `desc` to REVERSE `asc`: a subject advertising `sort: true` but silently ignoring it returns its default (id-ascending) order both times, so the reversal fails (the advertise-but-ignore path this line forbids). It also walks the `desc` enumeration in windows of one, the later windows `pull`s carrying no sort, and requires the same order. The malformed-field trigger is asserted directly — a sort whose first segment is not an envelope root faults 400 `invalid-parameter` (`enumerate`'s one row, no new surface). NOT asserted here: the cross-type JSON-scalar total order (`null` < `false` < `true` < number < string) — this case drives only a single-type string/id asc↔desc reversal, not a mixed-type ordering; and the missing-or-structured-field placement clause (sorts BEFORE present scalar values under `asc`), whose negative is held by bdp-inmem's own ordered-consistent tests, an argument from the subject rather than a measurement at this gate",
    },
    // #631/#602 — content negotiation on a request header MUST be declared in `Vary`, or a
    // shared cache keyed on the URI serves one request's representation to another. WAIVED:
    // the in-memory subject is a loopback with no HTTP response headers, so there is no case
    // to key on today; the server-emits-`Vary` work and its shared-cache witness are #709.
    Registration {
        text: "A response whose representation depends on a request header MUST name that header in `Vary` — at least `transport` and `Accept` on a content-negotiated read, and any `BDP-*` request header a scope reflects in the representation — so a shared cache keyed on the request URI cannot serve one request's representation (a page) in answer to another (a `jsonl` stream). Omitting `Vary` where the representation varies by a request header is NON-CONFORMANT, per RFC 9110 §12.5.5.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#709 — the in-memory subject is a loopback with no HTTP response headers, so there is no behavioural case; discharging needs the bdp-protocol server to emit `Vary` on a negotiated read plus a shared-cache witness (a plain GET warms the page, then the same URL with `transport: jsonl` must be refused, confirming `Vary: transport`)",
    },
    // #630 item 4 — how an export CUT ACROSS REQUESTS frames its chunks: begin-on-first,
    // `BDP-Cursor` carrying the resume point on every non-final chunk, end-on-last with the whole
    // export's count. WAIVED: the loopback / read-only subjects return a single-chunk export, so
    // nothing drives the multi-chunk frame placement or the `BDP-Cursor` carrier yet. Flips to
    // Behavioural on a case that forces >=2 chunks (small `limit`) and asserts the frame placement
    // and that resuming by each chunk's `BDP-Cursor` reconstructs the whole export — #713.
    Registration {
        text: "An export CUT ACROSS REQUESTS by `limit` frames its chunks as an `import` sink reassembles them ([[core.lumen#ExportEnd]]): `ExportBegin` opens the FIRST chunk only; a non-final chunk names the next in a `Link: <cursor>; rel=\"next\"` response header (Appendix D.6) — the jsonl form of the `Page` body's `next` — and omits `ExportEnd`; the FINAL chunk carries `ExportEnd` and no `rel=\"next\"` link, its `count` the WHOLE export (every Resource line across all chunks), which is the figure a reassembling reader validates `count` against. An intermediate chunk is a PREFIX: no `ExportBegin`, no `ExportEnd`. The caller fetches each chunk's cursor (`pull`, in `jsonl`) for the next.",
        disposition: Disposition::Waived,
        evidence: "gastownhall/bdp#713 — the loopback / read-only subjects return a single-chunk export (ExportBegin, resource lines, ExportEnd in one response), so no case drives the first-chunk / intermediate-prefix / last-chunk frame placement or the `BDP-Cursor` carrier; discharging needs a case that forces >=2 chunks via a small `limit` and asserts begin-on-first-only, `BDP-Cursor`-on-every-non-final, end-on-last-only with the whole-export `count`, and that resuming each chunk by the prior `BDP-Cursor` reconstructs the export exactly",
    },
];

/// EXECUTED-CASE BINDING — which tier-2 case actually discharges each discharged obligation.
///
/// A `Behavioural` or `SurfaceBearing` registration is a CLAIM that some case exercises it; the
/// ledger tests prove the claim is well-formed (the evidence is non-empty; a surface-bearing
/// obligation's cited rows are real denominator rows) but NOT that any case reaches the trigger —
/// the surface model is `Op | Fault` with no params, so `op/pull/fault/400` reads as covered the
/// moment ANY pull-400 case runs. This table turns the claim into live evidence: it names the
/// tier-2 case LABEL(s) (the `record(...)` label) bound to each obligation, and the integration
/// gate (`tier1_gate`) requires every label here to have RUN AND PASSED this session. So deleting a
/// bound case's `record(...)` call, or a case that stops reaching its trigger and errors, reddens
/// the gate — it no longer silently un-discharges the obligation.
///
/// The key is a stable, unambiguous SUBSTRING of the obligation `text` (kept short and free of the
/// text's backticks for legibility). `the_executed_case_bindings_bind_every_live_obligation`
/// requires each key to match EXACTLY ONE registered obligation, and every Behavioural /
/// SurfaceBearing obligation to be matched by exactly one key — so a stale key, an ambiguous key,
/// or a newly added obligation with no case bound all fail rather than pass quietly. A `Waived`
/// obligation is an XFAIL with a tracking issue and binds to nothing.
pub const OBLIGATION_CASE_BINDINGS: &[(&str, &[&str])] = &[
    // "The revision changes exactly when the resource's state changes …"
    (
        "mints no new revision (and produces no event)",
        &["a no-change write keeps the revision (obligation, no new row)"],
    ),
    // "Wire body — a bare `Rev` return … lowers to a minimal self-describing object …"
    (
        "lowers to a minimal self-describing object",
        &["a bare Rev return is a self-describing object (obligation, no new row)"],
    ),
    // "A full-state write that changes nothing succeeds, keeps the revision, records no provenance …"
    (
        "records no provenance, and produces no event",
        &["a no-change write keeps the revision (obligation, no new row)"],
    ),
    // "`transport` is a parameter of `pull` only. `enumerate`, `revisions` and `export` take none"
    // — bound to the case that WALKS those three with every value and asserts each one's pattern.
    (
        "`enumerate`, `revisions` and `export` take none",
        &["transport is read only by pull"],
    ),
    // The `after`-with-`from` binding left with its line (#942, 2026-12-13): `after` is gone, and
    // `from` moved to `enumerate` of an infinite Stream.
    // "`field` is a root-addressed `FieldPath` … a first segment that is not an envelope field
    // faults `400` … the same malformed-field rule as `Filter`." — bound to the case that drives
    // BOTH halves: the subject HONORS the ordering (asc/desc reverse) and REFUSES a bad field 400.
    (
        "the same malformed-field rule as `Filter`",
        &["enumerate sort honored + bad-field 400"],
    ),
];

/// The two lines in `core.lumen` that contain `/// normative:` WITHOUT being obligations: the file
/// documents its own annotation syntax using that syntax, and §4 (Conformance) refers to it in prose.
///
/// They are listed because they are the live form of a hazard that has now bitten this file three
/// times — an unanchored `grep -c '/// normative:'` counts them, giving 87 where the answer is 85,
/// exactly as it once gave 69 for 67, 61 for 59 and 15 for 13. A `^`-anchored grep is not the fix
/// either: it now UNDER-counts at 83, because two obligations sit indented inside a type body. The
/// unit is the first non-whitespace token, which is what [`normative_surface`] anchors on, and
/// `the_normative_parse_excludes_the_self_documentation` asserts these never enter the set, so the
/// mistake is structurally impossible rather than left to whoever runs the count.
pub const SELF_DOCUMENTATION_FRAGMENTS: [&str; 2] = [
    "one numbered MUST / SHOULD / MAY line in the generated",
    "line above is a conformance point; the list below gathers the",
];

/// Every `/// normative:` obligation in `core.lumen`, in file order, prefix stripped.
///
/// ANCHORED on the first non-whitespace token, which is the whole method: a substring match also
/// catches the file documenting this very annotation (see [`SELF_DOCUMENTATION_FRAGMENTS`]).
/// Indentation is allowed, because obligations inside a type body are indented.
///
/// This is the whole LIVE surface, not [`EXPECTED_OBLIGATIONS`], which registers only a triaged
/// subset by exact text. Rewording an unregistered line needs no ledger change; a registration goes
/// `pending` (see [`obligation_ledger`]) only when its own text is no longer found here.
pub fn normative_surface() -> Vec<String> {
    CORE_LUMEN
        .lines()
        .map(|l| l.trim_start())
        .filter(|l| l.starts_with("/// normative:"))
        .map(|l| l["/// normative:".len()..].trim().to_string())
        .collect()
}

/// The ledger: every obligation partitioned by whether it is registered, and every registration by
/// whether the spec carries it yet.
#[derive(Debug, Default)]
pub struct Ledger {
    /// Present in `core.lumen` AND registered.
    pub registered: Vec<(String, Disposition, &'static str)>,
    /// Present in `core.lumen`, NOT registered — the backlog this ledger exists to burn down.
    pub unregistered: Vec<String>,
    /// Registered but NOT yet in `core.lumen` — a registration landed ahead of its spec change.
    pub pending: Vec<&'static Registration>,
}

pub fn obligation_ledger() -> Ledger {
    let found = normative_surface();
    let mut l = Ledger::default();
    for text in &found {
        match EXPECTED_OBLIGATIONS.iter().find(|r| r.text == text.as_str()) {
            Some(r) => l.registered.push((text.clone(), r.disposition, r.evidence)),
            None => l.unregistered.push(text.clone()),
        }
    }
    for r in EXPECTED_OBLIGATIONS {
        if !found.iter().any(|t| t == r.text) {
            l.pending.push(r);
        }
    }
    l
}

impl Ledger {
    /// The REGISTRATION backlog: obligations with NO disposition yet. Every `/// normative:` line
    /// must at least be triaged (surface-bearing, behavioural, or waived-with-an-issue), and
    /// `BDP_GATE_STRICT` blocks on this TODAY.
    pub fn registration_backlog(&self) -> usize {
        self.unregistered.len()
    }

    /// The COVERAGE backlog: obligations that are registered but NOT exercised — the WAIVED ones (an
    /// XFAIL deferred to an issue). Counted APART from registration because a waiver cuts the
    /// registration backlog without being coverage: conflating the two let "waive everything" read
    /// as "backlog zero / done". The strict gate does not block this yet — that flip is
    /// gastownhall/bdp#545 — so #531's job is to COUNT and NAME it, not to fail on it.
    pub fn coverage_backlog(&self) -> usize {
        self.registered.iter().filter(|(_, d, _)| *d == Disposition::Waived).count()
    }
}

/// A waiver DEFERS an obligation to a place, so its evidence must name that place in a RESOLVABLE
/// form — a structured `owner/repo#N` issue ref (optionally with ` item M`), not a bare `#`.
///
/// The predicate it replaces was `evidence.contains('#')`, which a Markdown anchor, a `#` in prose,
/// or a bare `#12` with no repo all satisfy — so a waiver could point at nothing a reader can open.
/// This scans for `<owner>/<repo>#<digits>`: a non-empty owner segment, `/`, a non-empty repo
/// segment, `#`, then at least one digit. #531.
pub fn names_a_structured_tracking_issue(evidence: &str) -> bool {
    let b = evidence.as_bytes();
    let is_ref = |c: u8| c.is_ascii_alphanumeric() || matches!(c, b'.' | b'_' | b'-');
    for i in 0..b.len() {
        if b[i] != b'#' {
            continue;
        }
        // `#` must be followed by at least one digit (an issue number, not a Markdown anchor).
        if !matches!(b.get(i + 1), Some(d) if d.is_ascii_digit()) {
            continue;
        }
        // Walk the `<repo>` run back from the `#`; it must be non-empty and preceded by `/`.
        let mut r = i;
        while r > 0 && is_ref(b[r - 1]) {
            r -= 1;
        }
        if r == i || r == 0 || b[r - 1] != b'/' {
            continue;
        }
        // Walk the `<owner>` run back from the `/`; it must be non-empty.
        let slash = r - 1;
        let mut o = slash;
        while o > 0 && is_ref(b[o - 1]) {
            o -= 1;
        }
        if o == slash {
            continue;
        }
        return true;
    }
    false
}

// ---- the INPUT lowering: can the generated contract say how to INVOKE each op? ----------------

/// One primitive's input lowering — what its `core.lumen` signature DECLARES, against what the
/// generated OpenAPI can actually CARRY.
///
/// THE DENOMINATOR ABOVE CANNOT SEE THIS, which is the whole reason this exists. [`denominator`]
/// counts ops and their declared `>=400` statuses, and both are present and correct for all 12
/// primitives. So the contract can be complete in every row this gate counts and still not say how
/// to INVOKE the operation — no request body, no parameter, nowhere for a declared input to ride.
///
/// The tier-1 cases do not catch it either, and that is worth stating plainly: they drive a
/// reference that carries inputs the contract never declared, so they pass over a wire the contract
/// cannot describe. A green gate over an unusable contract is the exact failure the two-sided
/// generator witness ([`source_surface`]) was added for, one level further in — there the two sides
/// were the generated catalog and the source it comes from; here they are an operation's signature
/// and the `/// openapi =` annotation hand-written three lines above it, with nothing comparing
/// them.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct InputLowering {
    pub op: String,
    /// The signature parameter the path carries, named by the annotation's `pathItem`.
    pub path_param: Option<String>,
    /// Signature parameters that must therefore ride a param or the request body.
    pub declared: Vec<String>,
    /// The `params = { … }` KEYS from the annotation. The key is the Lumen parameter name; a
    /// nested `name = "If-Match"` is its wire spelling, so the keys are what a signature compares
    /// against.
    pub carried: Vec<String>,
    /// Whether the annotation declares `request = { contentType = … }`.
    pub has_request_body: bool,
    /// Declared parameters with nowhere on the wire to ride: not the path, not a param, not lowered
    /// under another name, and not carried by the request body. A TYPED body carries only its
    /// schema's members (plus the one param whose type IS the body); a STREAM body (contentType
    /// only) carries any otherwise-uncarried input, since its payload cannot be read from here.
    pub uncarried: Vec<String>,
}

/// Signature parameters the annotation lowers under a DIFFERENT name.
///
/// Each needs a reason, because an unexplained alias and a dropped parameter look identical from
/// here — and reading one as the other is how this check would acquire a false positive and then be
/// widened to silence it.
pub const LOWERED_UNDER_ANOTHER_NAME: &[(&str, &str, &str)] = &[(
    "show",
    "selector",
    "lowered as the `select` query param. `get`'s annotation also carries `revision`, `include`, \
     `omit` and `expand`, none of which has a signature counterpart at all — so this annotation is \
     MORE complete than its signature, not less, and the mismatch is a spelling rather than a gap. \
     \
     THE BEHAVIOURAL HALF IS NOW CLOSED FOR THIS ENTRY, and the record of why it was open belongs \
     here. This entry used to say that the binding DROPPED this input: `grep -n \'Selector\'` over \
     the HTTP server returned nothing, `do_get` called `self.scope.get(&rid, None)` with the \
     selector hardcoded, so `?select=` on `get` was accepted and silently discarded while the \
     store\'s own refusal for an unadvertised selector sat unreachable behind a binding that never \
     delivered the input. That was the correct diagnosis. `do_get` now carries all four selector \
     params (`select`, `include`, `omit`, `expand`), so the refusal is reached, and \
     `a_selector_on_get_is_refused_400_invalid_parameter` proves it end to end. \
     \
     IT WAS ALSO THE RIGHT ANSWER WHILE ANOTHER REGISTER CARRIED THE WRONG ONE. The \
     `op/get/fault/400` uncovered entry said at the same time that the row had NO PRODUCER, because \
     the subject advertises `get.selector` TRUE. It advertises FALSE, and always has. Two registers \
     in one gate, one measuring the binding and one guessing at the advertisement, and the guess is \
     what shaped the roadmap. See the note where that entry used to be. \
     \
     An entry here says a declared input HAS A WIRE HOME. It does NOT say the subject reads it, and \
     this register still has no axis on which it could, so a later entry can repeat the same \
     silently-dropped-input mistake with nothing structural to stop it — which is \
     `has_request_body` vouching for a member it excludes, one register over. \
     \
     STILL OPEN, narrowed to the half that is: this triple carries a REASON and no TARGET, so \
     nothing machine-readable connects `selector` to `select` and nothing fails if the carrier is \
     renamed or removed. CLOSES WHEN: the alias relation records its target name and asserts the \
     relation, so the connection is checked rather than described.",
)];

/// Declared inputs that the generated contract CANNOT carry, registered with what each costs.
///
/// THIS IS A REGISTER, NOT A SUPPRESSION LIST, and the test below asserts it in BOTH directions: an
/// unregistered uncarried input fails, and a registered one that becomes carriable fails too. So
/// closing any of these turns the gate red until its entry is removed in the same change, and no
/// entry can quietly outlive the gap it describes.
///
/// WHY THESE ARE REGISTERED RATHER THAN FIXED. A plausible ruling makes the current annotations
/// correct: that the OpenAPI lowering is a ROUTE and FAULT surface, with inputs specified by the
/// Lumen signature and the prose, and never intended as a complete client contract. On that reading
/// nothing here is a defect and the fix would be to say so in the spec. The opposite ruling — that
/// the lowering is the machine-readable contract — makes every row below a blocker, because an
/// implementer handed `core.openapi.json` cannot create, write or call at all. The evidence leans
/// the second way (`list` carried all eight of its params before `enumerate` replaced it, `put` carries its three guards, and
/// `patch`/`import`/`push` all declare a `request` body, so the vocabulary is used completely where
/// an author filled it in) but leaning is not a ruling, and authoring the fix would decide it.
pub const UNCARRIED_INPUTS: &[(&str, &str, &str)] = &[];

/// Derive the input lowering for every primitive carrying an `/// openapi =` annotation.
///
/// Parses two things the file keeps three lines apart and never cross-checks:
///   * the annotation — `pathItem`, the `params` keys, and the `request` body (its presence, and
///     its `schema` when the body is typed rather than a stream);
///   * the signature — `fn`, `command` or `idempotent command`, one parameter per line at four
///     spaces, up to the `) ->` return.
///
/// HAND-ROLLED, NOT REGEX, AND THERE IS A MEASURED REASON TO KEEP IT THAT WAY. A peer's census
/// of her own tree printed "NONE advertised" from three successive instruments, all three
/// empty-by-construction, because `git grep -E` does not support `\s`. Measured here, and it is
/// WORSE than "POSIX ERE has no `\s`": on this machine `grep -E 'a\sb'` matches, while
/// `git grep -E 'fn\sunadvertised'` returns 0 against a file where the plain string matches 1.
/// So the hazard is not the standard, it is that `git grep` carries its own engine — a pattern
/// verified in one tool returns silently empty in the other, which is exactly what happens in the
/// ORDINARY workflow: validate interactively with `grep -E`, wire it into a repo-wide
/// `git grep -E`, and it breaks at the step after you believe you have validated it.
///
/// THE COMPLETE MATRIX, measured on this machine against a file where the plain string matches 1:
///   grep -E     'fn\sunadvertised'   -> 1   works
///   git grep -E 'fn\sunadvertised'   -> 0   SILENTLY EMPTY
///   git grep -P 'fn\sunadvertised'   -> 1   works
///   git grep -F 'fn unadvertised'    -> 1   control
/// So `-P` is the fix where `\s` is wanted under `git grep`, and `-E` is the one combination that
/// lies. A peer supplied the `-P` arm; it is the half that turns the warning into a remedy.
/// The habit that separates "absent" from "unmatchable", and it is one command: when a search
/// returns EMPTY and the answer matters, re-run the same pattern against something you KNOW is
/// present. If that is also empty, the instrument is broken rather than the tree. This gate's
/// parsers are hand-rolled so that a gate claim never rests on a shell regex, and nothing in
/// `conformance/gate` or the repo's CI scripts uses `\s` in either tool (checked).
///
/// A `request?: ReadRequest` parameter is EXCLUDED as the documented expansion into
/// `after`/`from`/`limit`/`transport`. The type is what decides that, never the name: `call` also has
/// a parameter called `request` and its type is `Request`, the invocation payload, which has to be
/// carried like any other input. Matching on the name alone hid `call` when this was first written.
pub fn input_lowering() -> Vec<InputLowering> {
    let mut out: Vec<InputLowering> = Vec::new();

    for line in CORE_LUMEN.lines() {
        let l = line.trim_start();
        if !l.starts_with("///") || !l.contains("openapi") {
            continue;
        }
        let Some(idx) = l.find("operationId") else { continue };
        let Some(rest) = l[idx..].split_once('"').map(|(_, r)| r) else { continue };
        let Some((op, _)) = rest.split_once('"') else { continue };

        let path_param = l.find("pathItem").and_then(|i| {
            l[i..].split_once('"').and_then(|(_, r)| r.split_once('"').map(|(v, _)| v.to_string()))
        });

        let carried: Vec<String> = match l.find("params = {") {
            Some(i) => balanced(l, i, b'{', b'}').map(keys_of).unwrap_or_default(),
            None => Vec::new(),
        };

        let has_request_body = l.contains("request = {");
        // A TYPED body names its schema (`schema = "WriteBody"`); a STREAM body declares only a
        // contentType (`application/jsonl`, `application/json-patch+json`) and names no schema.
        let body_schema: Option<String> = l.find("request = {").and_then(|i| {
            balanced(l, i, b'{', b'}').and_then(|span| {
                span.find("schema = \"").map(|j| {
                    span[j + "schema = \"".len()..].chars().take_while(|c| *c != '"').collect()
                })
            })
        });
        let sig = signature_params(op);
        assert!(
            !sig.is_empty(),
            "no signature parameters parsed for `{op}`. Every primitive declares at least its own \
             target, so an empty list means the parse missed the declaration form — and a parse \
             that reports nothing reports every op as clean. Teach `signature_params` the form \
             rather than letting this return an empty verdict.",
        );

        let declared: Vec<String> = sig
            .iter()
            .filter(|(n, t)| {
                Some(n.as_str()) != path_param.as_deref() && !(n == "request" && t.contains("ReadRequest"))
            })
            .map(|(n, _)| n.clone())
            .collect();

        // A declared input is carried iff it is a `params` key, lowered under another name, or the
        // request body carries it. What the body carries depends on whether it is TYPED:
        //   * a TYPED body (`schema = "WriteBody"`) carries exactly its schema's MEMBERS (the flat
        //     `create`/`put` case) plus the one param whose own type IS the schema (`call`'s
        //     `request: Request`). Its presence does NOT vouch for a param it excludes — `WriteBody`
        //     omits the id proposal, so `create`/`requestedId` has a body and still no home; keying
        //     on mere presence hid exactly that.
        //   * a STREAM body (contentType only — `application/jsonl`, json-patch) names no schema, so
        //     its payload cannot be read from here. It keeps the coarse reading — the body vouches
        //     for every otherwise-uncarried declared input — rather than inventing membership it
        //     cannot see. Narrowing a stream body is its own question (e.g. `import`'s `strategy`).
        let body_members: Vec<String> =
            body_schema.as_deref().map(record_members).unwrap_or_default();
        let uncarried: Vec<String> = declared
            .iter()
            .filter(|n| {
                let n = n.as_str();
                let is_param = carried.iter().any(|c| c.as_str() == n);
                let lowered =
                    LOWERED_UNDER_ANOTHER_NAME.iter().any(|(o, p, _)| *o == op && *p == n);
                let carried_by_body = has_request_body
                    && match body_schema.as_deref() {
                        Some(schema) => {
                            body_members.iter().any(|m| m.as_str() == n)
                                || sig.iter().any(|(sn, st)| sn.as_str() == n && st.trim() == schema)
                        }
                        None => true,
                    };
                !is_param && !lowered && !carried_by_body
            })
            .cloned()
            .collect();

        out.push(InputLowering {
            op: op.to_string(),
            path_param,
            declared,
            carried,
            has_request_body,
            uncarried,
        });
    }
    out
}

/// The `word = {` keys of a `params = { … }` span, in order.
fn keys_of(span: &str) -> Vec<String> {
    let mut out = Vec::new();
    let bytes = span.as_bytes();
    let mut i = 0usize;
    while let Some(eq) = span[i..].find(" = {").map(|p| i + p) {
        let key_end = eq;
        let mut key_start = key_end;
        while key_start > 0 && (bytes[key_start - 1].is_ascii_alphanumeric() || bytes[key_start - 1] == b'_') {
            key_start -= 1;
        }
        if key_start < key_end {
            out.push(span[key_start..key_end].to_string());
        }
        // Skip the whole nested record, so an inner `name = { … }` is never read as a param key.
        match balanced(span, eq, b'{', b'}') {
            Some(inner) => {
                let after = inner.as_ptr() as usize - span.as_ptr() as usize + inner.len();
                i = (after + 1).min(span.len());
            }
            None => i = (eq + 4).min(span.len()),
        }
    }
    out
}

/// One primitive's signature parameters as `(name, type)`, in declaration order.
///
/// Accepts all three declaration forms `core.lumen` uses — `fn op(`, `command op(` and
/// `idempotent command op(`, with optional generics (`fn get<T>(`). Reads only parameters at
/// exactly four spaces, so a nested record field inside a parameter's type is never mistaken for a
/// parameter.
fn signature_params(op: &str) -> Vec<(String, String)> {
    let mut lines = CORE_LUMEN.lines();
    while let Some(l) = lines.next() {
        let head = l
            .strip_prefix("idempotent ")
            .unwrap_or(l)
            .strip_prefix("fn ")
            .or_else(|| l.strip_prefix("idempotent ").unwrap_or(l).strip_prefix("command "));
        let Some(head) = head else { continue };
        let name: String = head.chars().take_while(|c| c.is_ascii_alphanumeric() || *c == '_').collect();
        if name != op {
            continue;
        }
        let after = &head[name.len()..];
        // `(` directly, or after a generic parameter list.
        let opens = after.starts_with('(')
            || (after.starts_with('<') && after.split_once('>').is_some_and(|(_, r)| r.starts_with('(')));
        if !opens {
            continue;
        }
        let mut out = Vec::new();
        for body in lines.by_ref() {
            let t = body.trim_start();
            if t.starts_with(") ->") || t.starts_with(")->") {
                break;
            }
            if t.starts_with("///") || t.starts_with("//") {
                continue;
            }
            let Some(decl) = body.strip_prefix("    ") else { continue };
            if decl.starts_with(' ') {
                continue;
            }
            let Some((lhs, rhs)) = decl.split_once(':') else { continue };
            let pname = lhs.trim().trim_end_matches('?');
            if pname.is_empty() || !pname.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
                continue;
            }
            out.push((pname.to_string(), rhs.trim().trim_end_matches(',').to_string()));
        }
        return out;
    }
    Vec::new()
}

/// Member NAMES of a record type `type X = { … }` / `type X { … }` in core.lumen.
///
/// Empty when the name is not a record we can read here — a scalar, a union, an absent type, or a
/// record written inline on one line. An empty set makes every param count as UNcarried, so an
/// unreadable body fails loud (an unregistered uncarried input) rather than passing a body whose
/// membership we could not confirm. That is deliberate: the point of reading membership is to stop
/// a body's mere PRESENCE from vouching for a param it does not contain.
fn record_members(type_name: &str) -> Vec<String> {
    let mut lines = CORE_LUMEN.lines();
    while let Some(l) = lines.next() {
        let head = l.trim_start().strip_prefix("type ").unwrap_or("");
        let name: String =
            head.chars().take_while(|c| c.is_ascii_alphanumeric() || *c == '_').collect();
        if name.is_empty() || name != type_name {
            continue;
        }
        // Only a record carries members, and only a multi-line one is read from here: the `{` opens
        // the block and the members are the lines beneath it, each `name:`/`name?:` at indent.
        if !head.contains('{') {
            return Vec::new();
        }
        let mut out = Vec::new();
        for body in lines.by_ref() {
            let b = body.trim_start();
            if b.starts_with('}') {
                break;
            }
            if b.starts_with("///") || b.starts_with("//") {
                continue;
            }
            let Some((lhs, _)) = b.split_once(':') else { continue };
            let m = lhs.trim().trim_end_matches('?');
            if !m.is_empty() && m.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
                out.push(m.to_string());
            }
        }
        return out;
    }
    Vec::new()
}

// =============================================================================
// WIRE-LOWERING COMPLETENESS — does every declared thing have a wire home?
//
// The tier-1 gate above counts FAULTS: ops and their declared `>=400` statuses. It cannot see a
// declared thing that the wire has no way to carry, because such a thing produces no row to be
// uncovered. Four findings in two days were all that shape — declared inputs the generated
// contract cannot carry (#450), a mandated encoding with no framing (#451), a status produced but
// never declared (#452), a status declared but not producible (#453), and a closed representation
// envelope the wire does not emit (#454). Each was found by hand. This section is the machine.
//
// WHAT THIS SECTION DOES *NOT* DO, recorded because I built it and threw it away:
//
// I also wrote the symmetric check — every declared fault status must have a producer naming its
// operation in D.8 — because that is precisely the hand-derivation that found `delete/409` and
// `patch/409`. It flags **22 of 37 rows**, and a filter that rejects a majority of a conformant
// surface is not a filter. The reason is prose shape, not defects: D.8's `409` entry ENUMERATES
// its producers ("call → …; any id collision — `create` … OR `put` …"), so an op absent from it is
// genuinely unaccounted for; D.8's `400` entry describes an OPEN CLASS ("Three shapes reach it. A
// BAD BODY … AN INVALID PARAMETER VALUE …"), under which every write op falls legitimately without
// being named. Telling those two shapes apart is prose semantics, and a gate that cried wolf 22
// times would be ignored into uselessness — worse than no gate. The hand-derivation stands on
// reasoning this check cannot reach, so it stays hand work and is NOT registered as automated.
// =============================================================================

/// Every Problem `code` the spec declares, parsed from the D.9 catalogue.
///
/// `code` is normative WIRE OUTPUT: core.lumen#Outcome makes it a BDP extension member carrying a
/// stable problem-type URI (`tag:bdp.dev,2026:problem/<code>`), one per code. So a code is a thing
/// the wire emits, and a client branches on it.
/// Every `*Caps` record in core.lumen with its REQUIRED field names (those without a `?`).
///
/// Returned keyed by the WIRE name a capability is advertised under -- `EnumerateCaps` -> `enumerate` --
/// which is the convention `WireCapability`'s `#[serde(rename)]` follows. Spec field names are
/// camelCase and so are the wire's, so the names compare directly.
///
/// WHY THIS EXISTS: an external contributor (Chris Sells, #442 comment 7142885377) reported that
/// a checker omitted `ListCaps.compactFilter` from its key arrays, so a scope OMITTING a
/// spec-required capability field was wrongly accepted. The TypeScript estate had a single test
/// for that one field; it was deleted with the clause-census retirement. This generalises it: the
/// requirement is derived from the spec for EVERY caps record, so the next omitted field is caught
/// without anyone writing a second test.
pub fn required_caps_fields() -> Vec<(String, Vec<String>)> {
    let mut out: Vec<(String, Vec<String>)> = Vec::new();
    let mut cur: Option<(String, Vec<String>)> = None;
    for line in CORE_LUMEN.lines() {
        let t = line.trim_start();
        if let Some(rest) = t.strip_prefix("type ") {
            // `type XCaps { … }` (nominal record) or the retired `type XCaps = { … }`
            if let Some((name, _)) = rest.split_once(" = {").or_else(|| rest.split_once(" {")) {
                let name = name.trim();
                if let Some(stem) = name.strip_suffix("Caps") {
                    if !stem.is_empty() {
                        cur = Some((stem.to_ascii_lowercase(), Vec::new()));
                        continue;
                    }
                }
            }
        }
        if line.starts_with('}') {
            if let Some(rec) = cur.take() {
                out.push(rec);
            }
            continue;
        }
        if let Some((_, fields)) = cur.as_mut() {
            // `name:` is required; `name?:` is optional. Skip doc lines and anything else.
            if let Some(colon) = t.find(':') {
                let head = &t[..colon];
                if !head.is_empty()
                    && head.chars().all(|c| c.is_ascii_alphanumeric() || c == '?')
                    && head.chars().next().is_some_and(|c| c.is_ascii_lowercase())
                    && !head.ends_with('?')
                {
                    fields.push(head.to_string());
                }
            }
        }
    }
    out
}

/// The Core problem-code register, DERIVED from the generated schema rather than transcribed.
///
/// WHY THIS IS NO LONGER A PROSE PARSE. #479 declares `type ProblemCode` in `core.lumen` and types
/// `Problem.code` as it, so the register lowers to a JSON `enum` at `$defs/ProblemCode`. Reading
/// that is reading the register itself; reading the appendix was reading a transcription of it.
///
/// THE PROSE PARSE THIS REPLACES HAD BEEN WRONG TWICE, and both failures are the argument for
/// deriving, so they are kept rather than deleted with the code:
///
/// 1. It required a HYPHEN, reasoning that codes are kebab-case and the header's `problem-type`
///    was the one false positive to exclude. Two codes have none -- `unauthenticated` and
///    `forbidden` -- so both were silently dropped and the registry read 20 where it was 22. Every
///    count built on it was computed over the wrong denominator, and since both are themselves
///    orphans the orphan figure was wrong in BOTH terms. A peer hit the identical bug in her own
///    extractor and told me to check mine.
/// 2. Discriminating by POSITION instead (the ·-separated items; the header prose carries no `·`)
///    fixed that -- and a SEPARATE reader of the same block, asking "are all the codes still
///    homed?", still returned 23 of 23 over a register of 17, because the block's closing
///    parenthetical NAMES the five codes that moved out while saying they left. A retirement note
///    is indistinguishable from a membership entry to anything matching on presence near a token.
///
/// A generated `enum` cannot fail either way: there is no prose to mistake for a member, and no
/// member whose spelling a filter can miss. That is the whole of what derivation buys.
pub fn problem_codes() -> Vec<String> {
    let doc: serde_json::Value = serde_json::from_str(CORE_SCHEMA)
        .expect("specs/generated/schema/core.schema.json parses");
    // PANIC RATHER THAN RETURN EMPTY. Every orphan and unregistered check on this page has the
    // form "nothing unregistered is orphaned", which passes trivially over an empty register --
    // so a missing pointer must be loud here, not silently permissive downstream.
    let Some(members) = doc.pointer("/$defs/ProblemCode/enum").and_then(|v| v.as_array()) else {
        panic!(
            "core.schema.json has no `$defs/ProblemCode/enum`. The register moved or the generator \
             stopped lowering `type ProblemCode` (core.lumen, #479). Every code check in this gate \
             derives from that pointer, and an empty register would pass all of them."
        )
    };
    members
        .iter()
        .map(|v| {
            v.as_str()
                .expect("every `$defs/ProblemCode` enum member is a string")
                .to_string()
        })
        .collect()
}

/// The D.9 catalogue block, and the rest of `core.lumen` with that block removed.
///
/// The split is the whole method: a code MENTIONED ONLY IN ITS OWN CATALOGUE is bound to nothing.
fn d9_catalogue() -> (String, String) {
    let start = CORE_DOC
        .find("D.9 Problem codes")
        .expect("core.lumen has a D.9 Problem codes appendix");
    // D.9 runs to the next top-level heading, or to the end of the file (it is the last item).
    let end = CORE_DOC[start..]
        .find("\n## ")
        .map(|i| start + i)
        .unwrap_or(CORE_DOC.len());
    let block = CORE_DOC[start..end].to_string();
    let rest = format!("{}{}", &CORE_DOC[..start], &CORE_DOC[end..]);
    (block, rest)
}

/// The corpus `orphan_codes` searches: `core.lumen` with BOTH the D.9 catalogue AND the
/// `type ProblemCode = …` declaration removed. The declaration enumerates every code by
/// construction, so a code mentioned ONLY there — with no producing condition, operation or status
/// anywhere else — would otherwise match itself and never read as an orphan. That is the tautology
/// of gastownhall/bdp#529: D.9-removal alone is necessary and not sufficient, because the register
/// has a SECOND home (the type) that lives outside D.9 and so survives `d9_catalogue`. The
/// declaration is a single line (`type ProblemCode = "…" | "…"`); it is stripped to end-of-line.
fn code_wire_home_corpus() -> String {
    let (_, rest) = d9_catalogue();
    let Some(start) = rest.find("type ProblemCode") else {
        panic!(
            "core.lumen no longer declares `type ProblemCode` outside D.9. The orphan search must \
             exclude that declaration (it lists every code), so this strip must track where it moved."
        )
    };
    let end = rest[start..].find('\n').map(|i| start + i).unwrap_or(rest.len());
    format!("{}{}", &rest[..start], &rest[end..])
}

/// A declared Problem code that appears NOWHERE outside the D.9 catalogue AND its own
/// `type ProblemCode` declaration — so nothing in the spec binds it to a status, an operation, or a
/// producing condition. Searching the corpus with both registers removed is what makes this a real
/// check rather than a code supplying its own evidence (gastownhall/bdp#529).
pub fn orphan_codes() -> Vec<String> {
    let corpus = code_wire_home_corpus();
    problem_codes().into_iter().filter(|c| !corpus.contains(c.as_str())).collect()
}

/// The declared codes with no wire home, registered so the gate is green on the KNOWN set and red
/// on a new one. Each entry is the code and what is actually missing — they are not one defect.
///
/// EVERY JUSTIFICATION HERE MUST NAME WHAT CLOSES IT. Most do so implicitly, by restating the fact
/// the guard already checks ("D.8 has no 401 row"): when the spec gains that row the code stops
/// being an orphan and `the_code_register_names_only_live_orphans` fails. Prose and guard agree by
/// construction there, which is why those entries cannot rot.
///
/// A justification that instead cites an OPEN QUESTION expires the moment the question closes, and
/// NOTHING WATCHES PROSE. `validation-failed` carried "the open question behind #453's patch/409"
/// after that question was believed ruled: claim still true, reasoning false, and no guard able to
/// tell the difference. So an entry resting on a question states the condition that closes it,
/// which dates the entry and lets a reader check instead of trusting the sentence.
///
/// AND THE LESSON ATE ITSELF. The illustration above said "after Donna had already ruled it 409"
/// — stated as fact, with no PR, commit, quote or date, in the very paragraph arguing that an
/// entry must let a reader check instead of trusting the sentence. The spec owner later paused a
/// live ruling partly on the strength of it. Traced: that claim entered at 97670eb2, a commit of
/// MINE, whose author field reads `Donna Box` because every session in this fleet commits under
/// one account — so authorship distinguishes nothing and the provenance is unrecoverable. The
/// attribution is withdrawn as evidence in the entry below.
///
/// THE SHARED ACCOUNT IS WHAT MAKES THIS UNFALSIFIABLE, which is worth naming once here: an
/// attribution to the owner cannot be checked against the one signal git offers. So in this
/// crate, "the owner ruled X" needs a PR number, a commit the owner alone could have made, or a
/// quotation — and absent one it is my inference wearing the owner's name.
///
/// SWEPT, RATHER THAN LEFT AS A PRINCIPLE. Every owner-attribution across `conformance/` measured
/// against that bar — six sites, two distinct states:
///
///   THE CENSUS HAD TWO BUCKETS AND THE REAL STRUCTURE HAS THREE. A peer checked the merge paths
///   and the commits I had called "sourced" arrived on `lydia/*` branches — fe690ac8 via
///   `lydia/rc3-exportcaps-selector`, ae703386 via PR #460 from `lydia/rc3-vocab-405-422`,
///   ea2495c6 the same. Verified here. So quoting a commit message sources the CLAIM'S EXISTENCE,
///   its date and its author — and NOT the authority behind it.
///
///   RELAYED IN WRITING (1), the bucket I was missing:
///     gate/tests/gate.rs ~3636  cites fe690ac8 and quotes "Donna ruled (a): ExportCaps gains a
///                               `selector` field". That is the SPEC OWNER recording a ruling she
///                               received, on her own branch, dated and immutable. Much stronger
///                               than my unsourced prose — she holds delegated authority for
///                               spec shape — and weaker than the owner's own signature. Chain:
///                               owner → spec owner → commit message → me, with one relay.
///
///   SOURCED (1):
///     gate/tests/gate.rs ~3771  quotes the approved document directly ("Status: APPROVED by
///                               Donna"). An artefact that exists and can be opened.
///
///   AND THE HOUSE RULE MAKES THE WHOLE PRACTICE WRONG-SHAPED, not just unsourced.
///   `specs/AGENTS.md:44` — "Do not record who decided something, or when, in the file." Its
///   scope is the specification tree, so these conformance comments are not in violation; but the
///   principle is plainly the house style and it dissolves the problem rather than managing it.
///   CITE THE CLAUSE, NOT THE PERSON. A normative line can be checked by anyone at any time; an
///   attribution cannot be checked at all under a shared account. Going forward the four unsourced
///   ones get re-expressed as the clause they rest on, or dropped.
///
///   I ALSO NEARLY REPORTED THAT AGENTS.md DID NOT EXIST. `ls AGENTS.md` at the repo root found
///   nothing and I read that as absence; it is at `specs/AGENTS.md`. One location searched,
///   reported as a repo-wide fact — the same empty-search-as-absence shape as the filter grep,
///   twice in one session.
///
///   TWO INSTRUMENTS, ONE BLEED, AND IT PRODUCED A FALSE POSITIVE AND FALSE NEGATIVES AT ONCE.
///   Building the selector-flag table, a Python regex `type (\w+Caps) = \{(.*?)\n\}` and then a
///   `grep -A8 … | sed -n '1,/^}/p'` BOTH reported `RevisionsCaps` as carrying a `selector`. It
///   does not: `type RevisionsCaps = { }` (core.lumen#DeleteCaps) is a ONE-LINE record, so there is no
///   closing-brace LINE to stop at, and each pattern ran past it into the next record and
///   collected `ExportCaps.selector`. The same bleed simultaneously LOST `GetCaps` and
///   `ExportCaps` as entries of their own.
///
///   What caught it was a prior READING disagreeing with a new instrument — I had read
///   `RevisionsCaps` as empty hours earlier, so the output contradicted something already known.
///   Without that the table would have told a peer her `get`-is-the-only-gap claim was wrong and
///   that `revisions` was misclassified. A delimiter-based parser needs a record whose delimiter
///   is on its own line, and a one-line record silently has none.
///
///   THE TABLE, read rather than matched: `GetCaps`, `ListCaps`, `PullCaps` and `ExportCaps` carry
///   a `selector`; `RevisionsCaps` is empty; `AliasCaps` is `{ ...: any }`; `ChangesCaps` is not in
///   core.lumen at all. Of the four, only `get` declares no 400 ([404,410]) — so the spec owner's
///   0.2.4 scoping is right.
///
///   AND NOTHING I ACTED ON DEPENDS ON THE RELAYED LEG, which is worth stating because it was
///   the leg I leaned on rhetorically. Advertising `ExportCaps.selector` (8fdc9651) rests on two
///   facts I measured myself: the generated OpenAPI REQUIRES the field, and this subject honours
///   nothing it would need to lie about. The "authorized under the freeze" argument came from
///   fe690ac8's message and is the weakest of the three — the action stands without it.
///
///   UNSOURCED (4 sites, 2 rulings):
///     "Donna's advertised⟹implemented ruling" — 5 occurrences across bdp-protocol's client.rs,
///       server.rs and wire.rs, with NO PR, commit or quotation at any site. It is load-bearing
///       prose: it is the stated rationale for proxying the backing scope's real capabilities.
///     gate/tests/gate.rs ~2214 "Donna ruled that a history export refuses projection while a
///       current-state one honours it" — #450 is referenced NEARBY, but as a dependency ("both of
///       B's branches are unreachable until #450"), not as the ruling's source.
///
/// WHAT THAT DOES AND DOES NOT MEAN. It does NOT make either ruling false — both may be real and
/// received in conversation; what is missing is the ability of a later reader to check. And unlike
/// the 409, neither is being used to overturn anything: advertised⟹implemented is close to a
/// tautology for a conformance subject, and the proxying design it justifies is right on its own
/// merits. So they are MARKED, not withdrawn. The rule going forward: none of the four may be
/// cited as authority against a ruling relayed with better grounding, and if one is ever needed
/// for that, source it first or drop it.
///
/// The asymmetry worth remembering: I found the 409 only because a peer tried to ACT on it. The
/// other four have sat unexamined because nothing yet depended on them.
///
/// THE TWO TIERS MATTER, and collapsing them would overstate the finding. For some, D.8 describes
/// the CONDITION under a status without ever writing the code beside it, so the repair is one line
/// of text: `404` says "get of an absent resource" and `410` says "get of a pruned / erased
/// resource". For the rest there is no status entry to attach to at all — D.8 has no `429` and no
/// `5xx` entry beyond the `4xx/5xx` catch-all, so `rate-limited` and `temporarily-unavailable`
/// have nowhere to land, and `validation-failed` has neither a status nor a condition anywhere.
// THREE ENTRIES CLOSED BY #456 (`b001cbff`), not re-judged: `resource-not-found`,
// `resource-pruned` and `resource-erased` are now named beside their D.8 status rows, so each has a
// wire home. The staleness guard is what told me — it failed naming them the moment main was
// merged in, which is the only reason this list is not now a false claim about the spec it reads.
// Thirteen of twenty-two became ten of twenty-two.
// EMPTY as of the D.9 reconciliation (Donna's "take the slate"). All nine former orphans were
// resolved in the SAME change that empties this register, so the register and the spec cannot
// disagree: `unauthenticated`/`forbidden` gained cross-cutting 401/403 rows in D.8, `rate-limited`
// gained a cross-cutting 429 row, `temporarily-unavailable` left Core's D.9 because the 5xx band is
// off-surface (D.8, ruling B′: a 5xx is not a conformance point — the framework or an intermediary
// emits it), and `type-not-installed` + `callable-{not-found,unavailable}` +
// `mode-{not-supported,refused}` left Core's D.9 for their packs (`call` and the Types
// profile advertise under their own packages). A NEW orphan
// now fails `every_problem_code_has_a_wire_home` until it is given a home or registered here.
// #615 brought `temporarily-unavailable` back into Core's register with its own D.8 `503` row, so
// it has a wire home and is not registered here; the 5xx band stays off-surface.
pub const CODES_WITHOUT_A_WIRE_HOME: &[(&str, &str)] = &[];

/// The field names of the spec's `CoreCapabilities` record — the closed set of primitives that may
/// be advertised in the `core` capability member.
///
/// core.lumen#Capabilities is normative and makes presence the SOLE criterion of support: "a primitive is
/// supported iff its capability is present". So this set is not a style guide — a key outside it,
/// advertised in `core`, tells a client something the spec's capability model does not define, and
/// a primitive whose key cannot appear there cannot be discovered at all.
///
/// `call` IS a core field (the §3.3 ruling carried in #487): the invoke MECHANISM is Core and
/// advertises in the `core` record, and only the CALLABLE catalog an operation names is
/// per-package. The stdlib packs (`apply` = batch, `eval` = query) advertise under their own
/// packages, not core. So the set is twelve fields for twelve primitives (`cancel` left with
/// asynchronous invocation) — `apply` alone of the neighbouring names stays out, because it is a
/// pack, not a Core primitive.
pub fn core_capability_fields() -> Vec<String> {
    let start = CORE_LUMEN
        .find("## CoreCapabilities")
        .expect("core.lumen declares a CoreCapabilities record");
    let span = balanced(CORE_LUMEN, start, b'{', b'}')
        .expect("the CoreCapabilities record body is brace-balanced");
    record_field_names(span)
}

/// Field names of a Lumen record body — `name:` or `name?:` at the head of a line.
///
/// NOT [`keys_of`], which parses the `name = { … }` annotation form used by the `/// openapi =`
/// lowering lines. Reusing it here yielded ZERO fields, and an empty allowed-set would have made
/// the wire-side check flag every advertised key — caught by the anti-vacuity test on the first
/// run, which is the whole reason that test is written before the check that depends on it.
fn record_field_names(span: &str) -> Vec<String> {
    let mut out = Vec::new();
    for line in span.lines() {
        let t = line.trim();
        // Skip doc comments, comments and nested braces.
        if t.starts_with("///") || t.starts_with("//") || t.is_empty() {
            continue;
        }
        let Some(colon) = t.find(':') else { continue };
        let name = t[..colon].trim().trim_end_matches('?');
        if !name.is_empty()
            && name.chars().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_')
            && !out.iter().any(|s| s == name)
        {
            out.push(name.to_string());
        }
    }
    out
}

/// Problem codes NAMED BY A FAULT VERB in `core.lumen` — "faults `x`", "refused `x`".
///
/// The mirror of [`orphan_codes`], which asks whether a REGISTERED code has a status home. This
/// asks the other direction: whether a code the spec actually USES is in the registry at all. A
/// code named in a normative line and absent from D.9 has no stable problem-type URI
/// (`tag:bdp.dev,2026:problem/<code>` is defined per registry entry — core.lumen#Outcome), so a client
/// told to branch on it has nothing to branch against.
///
/// THE VERB IS THE DISCRIMINATOR, and it has to be. A naive "backticked kebab-case token" filter
/// returns nine candidates here, of which SIX are not problem codes at all — an event kind
/// (`call-leave`), an authentication basis (`channel-authenticated`), a query relation (`is-a`) and
/// three link relations (`service-desc`/`service-doc`/`service-meta`). Filtering on the fault verb
/// cuts it to the three that are, which is the difference between a check and a noise generator.
pub fn codes_named_by_a_fault_verb() -> Vec<String> {
    const VERBS: [&str; 4] = ["faults `", "refused `", "refuses `", "fault `"];
    let (d9, rest) = d9_catalogue();
    let _ = d9;
    // Requirements are WRAPPED in the literate source (`---requirement: |`), so a verb and its code
    // can sit on two lines ("faults\n    `identity-taken`"). Scan the text with every whitespace run
    // collapsed to one space, so a line break never hides a usage site.
    let rest = rest.split_whitespace().collect::<Vec<_>>().join(" ");
    let mut out: Vec<String> = Vec::new();
    for verb in VERBS {
        let mut from = 0usize;
        while let Some(i) = rest[from..].find(verb).map(|p| from + p) {
            let after = i + verb.len() - 1; // keep the opening backtick in the window
            // SCAN THE CLAUSE, NOT JUST THE NEXT TOKEN. This took only the token immediately
            // after the verb, which handles "faults `channel-not-pullable`" and is BLIND to the
            // other normative style: core.lumen#pull writes "faults `404` (`resource-not-found`)",
            // where the verb is followed by the STATUS and the code sits in a parenthetical. The
            // first token there is `404`, which fails the kebab filter, so the whole site
            // contributed nothing — and three codes named on that line were invisible.
            //
            // Found by simulating an incomplete repair (removing a code from D.9 while leaving its
            // normative usages) and watching this check stay GREEN. A peer had told me it would
            // catch exactly that; it did not, and only running it showed so.
            let end = rest[after..]
                .find(". ")
                .map(|e| after + e)
                .unwrap_or_else(|| (after + 200).min(rest.len()));
            let clause = &rest[after..end];
            for tok in clause.split('`').skip(1).step_by(2) {
                if tok.contains('-')
                    && tok.chars().all(|c| c.is_ascii_lowercase() || c == '-')
                    && !tok.starts_with('-')
                    && !tok.ends_with('-')
                    && !out.iter().any(|s| s == tok)
                {
                    out.push(tok.to_string());
                }
            }
            from = end.max(i + verb.len());
        }
    }
    out.sort();
    out
}

/// Codes the spec USES but never registers in D.9. Registered so the gate is green on the known set
/// and red on a new one, with the staleness guard in the other direction too.
///
/// All three are channel/alias faults, which is not a coincidence: both are surfaces whose codes
/// were written at the point of use and never carried back to the registry. A peer found
/// `channel-not-pullable` by reading one normative line; measuring the whole file found its mirror
/// and a third on an unrelated primitive.
// Empty: #590/#694 repointed the alias binding's live-alias refusal from the unregistered
// `invalid-target` to the registered `invalid-parameter` (400), closing the last gap. A code a
// fault verb names but D.9 does not register belongs here, with its reason, until D.9 grows a home.
pub const CODES_USED_BUT_UNREGISTERED: &[(&str, &str)] = &[];

/// The subject's server source, for the SECOND problem producer.
pub const SERVER_RS: &str = include_str!("../../subject/bdp-protocol/src/server.rs");

/// Problem codes the server emits through `problem_body(status, code, detail)` — a producer that
/// does **not** go through `WireProblem::from_error`, and so is invisible to the exhaustive-by-
/// execution check over `BdpError`'s variants.
///
/// I COMMITTED THAT CHECK CLAIMING THE COMPLETE VOCABULARY. It is complete over `BdpError`, a
/// closed enum of thirteen variants, and that is not the same as complete over the subject: eleven
/// `problem_body` call sites construct Problems directly, and two of their codes are unregistered.
/// Exhaustiveness is a property of a POPULATION, and I named the enum while asserting it of the
/// server.
///
/// METHOD, AND ITS LIMIT, because the two differ here. `from_error` is enumerated BY EXECUTION —
/// construct every variant, call it, read the code. `problem_body` cannot be: it is private, and
/// its `code` parameter means the vocabulary lives in the CALL SITES, not the function. So this is
/// a scan for the literal `problem_body(<status>, "<code>"` form. **A code built dynamically at a
/// call site would be missed**, which is a real gap and the reason the anti-vacuity test pins the
/// site count rather than only the contents.
///
/// AND IT IMMEDIATELY BEAT THE GREP I HAD USED TO SCOPE IT. My ad-hoc
/// `grep -oE 'problem_body\([0-9]{3}, "[a-z-]+"'` reported three codes; this scan reports four.
/// The one it missed — `unsupported-media-type` — has its call site split across lines, so the
/// status and the code are not on one line and a single-line pattern cannot see it. A pattern that
/// encodes an assumption about how the code is FORMATTED is the same guess as one encoding how it
/// is written, and this is the argument for the check living in the suite rather than in my shell
/// history.
pub fn codes_emitted_by_direct_problem_bodies() -> Vec<(u16, String)> {
    let mut out: Vec<(u16, String)> = Vec::new();
    let mut rest = SERVER_RS;
    while let Some(i) = rest.find("problem_body(") {
        rest = &rest[i + "problem_body(".len()..];
        let Some(comma) = rest.find(',') else { break };
        let Ok(status) = rest[..comma].trim().parse::<u16>() else { continue };
        let after = rest[comma + 1..].trim_start();
        let Some(stripped) = after.strip_prefix('"') else { continue };
        let Some(end) = stripped.find('"') else { continue };
        let code = &stripped[..end];
        if !code.is_empty() && code.chars().all(|c| c.is_ascii_lowercase() || c == '-') {
            out.push((status, code.to_string()));
        }
    }
    out
}

/// The direct-producer codes D.9 does not register. Registered so the gate is green on the known
/// set and red on a new one.
///
/// Both are near-misses of registered codes with a D.8 status row, which is what makes them the
/// same class as `not-found`/`already-exists` rather than new vocabulary:
/// `bad-request` sits where D.8's 400 row names `malformed-request` and `invalid-parameter`, and
/// `not-implemented` answers an un-offered capability, which core.lumen#Capabilities settles as
/// `capability-not-supported` — a REGISTERED code whose D.8 row is **405**, so that one is wrong on
/// the status as well. `501` appears nowhere in `core.lumen`.
pub const DIRECT_CODES_NOT_REGISTERED: &[(&str, &str)] = &[
    ("bad-request", "9 sites at 400; D.8's 400 row names `malformed-request` / `invalid-parameter`, both registered"),
    ("not-implemented", "the `unmapped()` helper emits 501, off-surface under the 5xx band (D.8, ruling B′: a 5xx is not a conformance point), so the gate does not fault the status. The CODE is still invented and the helper over-funnels: an un-offered capability is `capability-not-supported` (405, on-surface) per core.lumen#Capabilities, not a 501 — splitting that from the genuine server faults it also carries is a subject fix, not a Core gap"),
    ("mode-refused", "2 sites in the subject's `call` handler (server.rs). MOVED out of Core's D.9 by the D.9 reconciliation (Donna's slate): `call`/mode advertises under its own package, so Core no longer registers it, but the subject — a Core+packs impl — still emits it as a call-mode fault. The CODE half CLOSES WHEN the call pack declares its own D.9 and the gate reads pack registries; until then it is a pack code the Core-scoped gate sees emitted but does not register. The STATUS half is SETTLED: the subject emits it at 500, which the 5xx band now makes off-surface (D.8, ruling B′: a 5xx is not a conformance point), so the gate does not fault the status. 500 is right in kind — `mode-refused` is a backend-CONTRACT violation (the scope ignored a mode it understood — settled synchronously on `?mode=async`, or minted an AsyncResult unasked) on a VALID request, a genuine server fault, so it correctly sits in the 5xx band rather than being coerced to a 4xx. (`mode-not-supported`/`callable-{not-found,unavailable}` also moved but are emitted at NO site, so they need no entry here.)"),
];

/// The subject's wire module, for the capability-key mapping.
pub const WIRE_RS: &str = include_str!("../../subject/bdp-protocol/src/wire.rs");

/// The capability keys this subject's wire CAN emit — the `serde(rename = "…")` of each
/// `WireCapability` variant.
///
/// THE CAUSE-LEVEL CHECK, ported from the cleanroom after its own inverse sweep found that it would
/// have caught this subject's `push` defect. The capability case in `tests/gate.rs` catches the
/// SYMPTOM — an operation this gate covers that the scope does not advertise. This catches the
/// CAUSE: a closed-vocabulary field the wire has no variant for, so no scope could ever advertise
/// it however correctly it behaved. `caps_to_wire` is `filter_map(from_trait)`, so a trait
/// capability with no wire variant is silently discarded.
///
/// The two are worth keeping separate and in this order: fix the wire variant and the cause check
/// goes green while the symptom check still fires until the scope actually advertises. That
/// sequencing is the point — one guard per step, rather than one guard that passes when either is
/// done.
///
/// METHOD: a scan for the `pub <name>:` fields of `struct WireCoreCapabilities` — the record keyed
/// by primitive that the wire serialises at `/sys/capabilities`. A primitive the wire can emit is a
/// field of that record; one it cannot has no field. The field names are plain identifiers, so the
/// scan is exhaustive over them, and the test pins the count against a field hidden some other way.
pub fn capability_keys_the_wire_can_emit() -> Vec<String> {
    let Some(start) = WIRE_RS.find("struct WireCoreCapabilities") else { return Vec::new() };
    let Some(span) = balanced(WIRE_RS, start, b'{', b'}') else { return Vec::new() };
    let mut out: Vec<String> = Vec::new();
    for line in span.lines() {
        // Each field is `[#[serde(...)]] pub <name>: <type>,`; take the identifier after `pub `.
        let Some(i) = line.find("pub ") else { continue };
        let after = &line[i + "pub ".len()..];
        let name: String = after.chars().take_while(|c| c.is_ascii_lowercase() || *c == '_').collect();
        if !name.is_empty() && !out.iter().any(|s| s == &name) {
            out.push(name);
        }
    }
    out
}

/// Closed-vocabulary fields the wire has no field for, so no scope can advertise them. EMPTY after
/// #487's capability-surface rework: `push` and `revisions` gained `WireCoreCapabilities` fields
/// (and `revisions` a trait variant), so both are now emittable and are advertised. A future
/// unemittable field is registered here with its reason and the condition that closes it.
pub const CAPABILITY_FIELDS_THE_WIRE_CANNOT_EMIT: &[(&str, &str)] = &[];

#[cfg(test)]
mod tests {
    use super::*;

    /// `record_members` is the one parse in this file with no vacuity pin, and its failure mode is
    /// asymmetric. A TOTAL or PARTIAL under-read fails loud or noisy (a real member reads as
    /// uncarried). An OVER-read — a nested record's inner members collected AS the outer type's, or
    /// a stray `name:` line — makes an EXCLUDED input read as carried, which silently restores the
    /// `has_request_body` blindness this module exists to prevent AND lets the inverse arm of
    /// `every_declared_input_is_carriable_or_registered` delete the register entry as stale. That is
    /// the exact failure #472 fixed. `WriteBody` has no nesting today, so this is latent — which is
    /// precisely when it is cheap to pin.
    #[test]
    fn the_record_member_parse_is_exact_and_not_vacuous() {
        let members = record_members("WriteBody");
        let got: BTreeSet<&str> = members.iter().map(String::as_str).collect();
        let want: BTreeSet<&str> = [
            // the four writable members, `requestedId` (create-only proposal), and the five
            // round-trip representation members (ignored on put / refused on create).
            "type", "authority", "body", "metadata", "requestedId", "id", "provenance",
            "createdAt", "storageClass", "retired",
        ]
        .into_iter()
        .collect();
        assert_eq!(
            got, want,
            "record_members(\"WriteBody\") must be exactly the body's declared members. An EXTRA \
             name (a nested record's inner field, a stray line) makes an excluded input read as \
             carried — the silent return of the has_request_body blindness; a MISSING name makes a \
             real member read as uncarried. Got {got:?}."
        );
        assert!(
            !members.is_empty(),
            "the WriteBody record parse returned nothing — the `type` anchor or the brace scan moved"
        );
    }

    /// Every declared input must have somewhere on the wire to ride, or be REGISTERED as not
    /// having one. Asserted in both directions, so neither the gap nor the register can rot.
    #[test]
    fn every_declared_input_is_carriable_or_registered() {
        let lowering = input_lowering();
        assert_eq!(
            lowering.len(),
            CORE_PRIMITIVES.len(),
            "input lowering must cover all 12 primitives; got {}",
            lowering.len()
        );

        let observed: BTreeSet<(String, String)> = lowering
            .iter()
            .flat_map(|l| l.uncarried.iter().map(|p| (l.op.clone(), p.clone())))
            .collect();
        let declared: BTreeSet<(String, String)> =
            UNCARRIED_INPUTS.iter().map(|(o, p, _)| (o.to_string(), p.to_string())).collect();

        let unregistered: Vec<&(String, String)> = observed.difference(&declared).collect();
        assert!(
            unregistered.is_empty(),
            "{} declared input(s) have NOWHERE on the wire to ride and are not registered: {:?}.\n\
             The generated contract cannot say how to supply them, so an implementer working from \
             `core.openapi.json` alone cannot invoke the operation. Either lower the parameter in \
             the `/// openapi =` annotation, or add it to UNCARRIED_INPUTS with what it costs.",
            unregistered.len(),
            unregistered
        );

        // The other direction: an entry that is no longer needed is a claim that has expired.
        let stale: Vec<&(String, String)> = declared.difference(&observed).collect();
        assert!(
            stale.is_empty(),
            "UNCARRIED_INPUTS registers {} input(s) that ARE now carriable: {:?}. The gap closed \
             and the entry outlived it — remove it in the change that closed it.",
            stale.len(),
            stale
        );
    }

    /// The alias register must stay honest the same way: an alias that stops being needed is an
    /// unexplained exemption, and an alias for a parameter that is NOT in the signature is a stale
    /// name nobody is lowering.
    #[test]
    fn the_alias_register_names_only_live_aliases() {
        let lowering = input_lowering();
        for (op, param, _) in LOWERED_UNDER_ANOTHER_NAME {
            let l = lowering
                .iter()
                .find(|l| l.op == *op)
                .unwrap_or_else(|| panic!("alias register names `{op}`, which is not a primitive"));
            assert!(
                l.declared.iter().any(|d| d == param),
                "alias register claims `{op}` declares `{param}`, but its signature does not. \
                 The parameter was renamed or removed and this entry now lowers nothing."
            );
            assert!(
                !l.carried.iter().any(|c| c == param),
                "`{op}`'s annotation now carries `{param}` under its OWN name, so the alias entry \
                 is obsolete — remove it."
            );
        }
    }

    /// THE PARSE MUST NOT BE VACUOUS. Both checks above are clean if `signature_params` returns
    /// nothing, so the parse is asserted directly: a form it cannot read reports every op as
    /// carrying every input.
    #[test]
    fn the_signature_parse_reaches_every_primitive() {
        for op in CORE_PRIMITIVES {
            let ps = signature_params(op);
            assert!(
                !ps.is_empty(),
                "`signature_params(\"{op}\")` found nothing. `core.lumen` declares primitives as \
                 `fn`, `command` and `idempotent command`, with optional generics — a form this \
                 parser cannot read makes the lowering checks pass by measuring nothing."
            );
        }
        // And it must find the three declaration forms, not just one: `show` is `fn show<T>(`,
        // `push` is `command push(`, `put` is `idempotent command put(`. If a future rewrite
        // collapses them this still holds; if the parser regresses to one form, it fails.
        assert!(signature_params("show").iter().any(|(n, _)| n == "resource"));
        assert!(signature_params("push").iter().any(|(n, _)| n == "items"));
        assert!(signature_params("put").iter().any(|(n, _)| n == "body"));
    }

    /// `call`'s `request` is the invocation payload, NOT a `ReadRequest` expansion, and the
    /// lowering must keep them apart. Written as its own test because excluding `request` by NAME
    /// is the obvious implementation and it silently hid `call` when this was first built.
    #[test]
    fn a_read_request_expansion_is_not_confused_with_a_payload() {
        let lowering = input_lowering();
        let call = lowering.iter().find(|l| l.op == "call").expect("call");
        assert!(
            call.declared.iter().any(|d| d == "request"),
            "`call`'s `request: Request` is the argument of the call and must be treated as an \
             input needing a channel, not dropped as a ReadRequest expansion"
        );
        // `enumerate` and `revisions` left this list when Core made them channel factories: their
        // signatures no longer carry a `request?: ReadRequest` (the `pull` of the channel they open
        // does), so asserting the exclusion on them would pass by having nothing to exclude.
        for op in ["pull", "export"] {
            let l = lowering.iter().find(|l| l.op == op).expect(op);
            assert!(
                !l.declared.iter().any(|d| d == "request"),
                "`{op}`'s `request?: ReadRequest` lowers to after/from/limit/transport and must not \
                 be counted as an uncarried input"
            );
        }
    }

    #[test]
    fn denominator_has_12_ops_and_matches_core_primitives() {
        let d = denominator();
        let ops: BTreeSet<&str> = d
            .iter()
            .filter_map(|s| match s {
                SurfaceId::Op(o) => Some(o.as_str()),
                _ => None,
            })
            .collect();
        let expected: BTreeSet<&str> = CORE_PRIMITIVES.iter().copied().collect();
        assert_eq!(ops, expected, "OpenAPI ops must equal the 12 core primitives");
    }

    /// The v0.2.3 tier-1 surface, written out ROW BY ROW: each primitive and its declared `>=400`
    /// fault statuses. The total is NOT restated here — it is whatever this list contains, asserted
    /// once below; a prose copy of it on this very line has drifted more than once (it has read 45
    /// and 50 while the assertion said otherwise).
    ///
    /// AND THIS TABLE MUST NOT BE DERIVED, which is the scope limit on "make the drift
    /// unrepresentable rather than detectable". Deriving it from the generated OpenAPI is exactly
    /// the circular assertion that rule is meant to prevent elsewhere — a filter checked against
    /// its own predicate. The relationships differ:
    ///
    ///   two things that must AGREE BY CONSTRUCTION (an advertisement and the fact it advertises)
    ///     -> derive one from the other; the wrong pairing becomes unwritable
    ///   an INDEPENDENT EXPECTATION watching an artifact (this table vs the generated catalog)
    ///     -> must stay hand-written, or it can no longer disagree, and disagreeing is its whole job
    ///
    /// So this stays a hand-maintained row-by-row list, and the cost is exactly what just happened:
    /// a hand-maintained expectation drifts from its own prose, and the prose is what drifted.
    ///
    /// RE-PINNED REPEATEDLY. Each re-pin corrects the one before it, and the corrections are the
    /// argument for spelling the surface out row by row instead of asserting a total. The totals in
    /// the re-pins below are the states each one LEFT, recorded as history; the live total is the one
    /// the assertion holds, never a number restated in this prose.
    ///
    /// **1. Rulings #2/#3 (#435)** moved 7 rows out and 7 in while the TOTAL STAYED AT 54 — precisely
    /// the case a count-only tripwire cannot see. The comment below about `patch/415` was written as
    /// a hypothetical; that was it happening.
    ///
    /// | out | why | in | why |
    /// |---|---|---|---|
    /// | `get/400`, `delete/400` | producer died with the retired `id:verb` convention | `put/413`, `patch/413`, `delete/413` | believed grounded: D.8 names an over-budget guard where the scope does not advertise `bodyFormSpill` |
    /// | `patch/400`, `push/400`, `import/400` | no normative producer — PROBED: a malformed patch body answers `422`, `push` is unrouted, `import` is `501` | `get/414`, `list/414`, `revisions/414`, `export/414` | believed grounded: D.8 names the read's query string exceeding the URL budget |
    /// | `get/406`, `list/406` | the genuine orphans — no content negotiation in Core | | |
    ///
    /// **2. Ruling D (#437)** then UNDECLARED all 7 of those incoming rows, taking 54 → 47. They were
    /// grounded and declared but never **OBLIGED**, and the gate had no way to tell the difference:
    ///
    /// - `414` — the spec says the URL-byte limit "is imposed by intermediaries (proxies/CDNs/
    ///   browsers), not the origin", and advertises no origin-side budget. The origin is not the
    ///   conformance point, so no direct-to-origin case can force a `414` at any length.
    /// - `413` — unreachable on BOTH triggers. The over-budget URL guard has no declared budget;
    ///   the request-context header path promises "its max is advertised" but **no capability field
    ///   carries it**, and D.5's 4096 is a floor a Scope MUST ACCEPT, so a case at 4096 must
    ///   succeed. There is no portable threshold.
    ///
    /// Reading a status off an op's `problem` list is NOT the same as that op owing it. Three
    /// levels, not two: **grounded** (the spec says it) → **reachable** (a case can construct it)
    /// → **obliged** (this party must produce it). The first re-pin conflated the third with the
    /// first and called 7 unreachable rows "GROUNDED where the outgoing ones were not". Undeclaring
    /// them strands no grounding, because they had no origin producer to strand.
    ///
    /// **3. #432** re-declared `import/400`, 47 → 48, once `import` had a routed producer.
    ///
    /// **4. The malformed-vs-capability line** re-declared `patch/400` and `delete/400`, 48 → 50,
    /// and this one RETRACTS A REASON GIVEN IN RE-PIN 1 rather than reacting to a new ruling.
    ///
    /// Re-pin 1 dropped `patch/400` on the evidence *"PROBED: a malformed patch body answers
    /// `422`"*. That is an observation about the SUBJECT offered as a finding about the SPEC. D.8
    /// names "a patch that is not a JSON-Patch array" under `400`, and defines `422` as a request
    /// past an ADVERTISED capability bound; the subject was simply wrong, and its `422` was being
    /// recorded as coverage of `patch/422` — a row the suite had never exercised. Probing an
    /// implementation to decide what the spec obliges inverts the direction of evidence, and the
    /// wrong answer then looked confirmed by a green case.
    ///
    /// `delete/400` is the same shape with a different cause. Re-pin 1's reason — its producer died
    /// with the retired `id:verb` convention — was true and incomplete: a second producer was in the
    /// spec throughout, carried by `DeleteCaps`'s FIELD LIST rather than by any sentence.
    /// `ifAbsent` is a field of `PutCaps` and of neither `PatchCaps` nor `DeleteCaps`, so
    /// `If-None-Match` on a patch or a delete is not an advertised option with a bad value but an
    /// input the operation does not define — malformed, not a capability decline, because no field
    /// exists that could advertise it either way. A search of the prose for a producer cannot find
    /// a producer that is a SHAPE.
    ///
    /// **`patch/400` now has TWO independent triggers and is ONE row.** `SurfaceId` is
    /// `(op, status)`, so "covered" for that row means one trigger exercised, not the obligation
    /// discharged, and deleting either case would leave the coverage figure unchanged while a real
    /// producer went untested. Both cases exist, the limitation is stated where they live, and the
    /// ledger carries the distinction nowhere — which is the honest position, not an oversight.
    ///
    /// Spelled out rather than counted on purpose. A count alone asserts a WEAKER property than the
    /// one that matters: `patch/415` silently becoming `patch/416` keeps the total at 52, so a
    /// count-only tripwire passes while the surface has moved underneath the cases. That failure mode
    /// is not hypothetical — the generated schema bundle shipped a `$defs/Resource` self-cycle at this
    /// very pin because its own gate checked that `$ref`s resolved BY NAME instead of that they
    /// COMPILED. Same shape of mistake, one artifact over. Assert the thing you actually depend on.
    const EXPECTED_SURFACE: &[(&str, &[u16])] = &[
        // 409 is the DECLARED-FAILURE arm — a Reply on the `failure` arm, not a Problem, and the
        // only non-problem fault row (see call_409_is_the_only_non_problem_fault_row). 400/404/410
        // are the PRE-dispatch Problem faults the dispatch rule names: 400 malformed `request`,
        // 404 unresolvable `operation`, 410 erased `operation`. The `unauthorized` and
        // idempotency-mismatch pre-dispatch faults are named in core.lumen but NOT yet declared
        // (no authorization surface / no assigned status), so they are off the surface for now.
        ("call", &[400, 404, 409, 410]),
        ("create", &[400, 409]),
        // 400: `If-None-Match` on an op whose `DeleteCaps` carries no `ifAbsent` field — an
        // out-of-vocabulary guard, so malformed rather than a capability decline.
        // 409: `referential-integrity` — a delete without `cascade` that would leave a
        // `cascade`-typed structural dependent dangling (scope-enforced; see DeleteCaps
        // `referentialIntegrity`). Scope-DEPENDENT, so NOT in tests/gate.rs SCOPE_INDEPENDENT_ROWS.
        ("delete", &[400, 404, 409, 412]),
        ("export", &[400]),
        ("show", &[400, 404, 410]),
        ("import", &[400, 415]),
        // `list` RETIRED: Core replaced it with `enumerate`, a channel factory at `/-/enumerate`
        // declaring the same single `400` (a bad `limit`, `sort` field or refused transport).
        // #942 (2026-12-13): `enumerate` reads the scope or a Stream, so it adds 404 (an id that
        // names no Stream) and 410 (`cursor-expired`, a `from` below a Stream's retention floor).
        ("enumerate", &[400, 404, 410]),
        // 415 pins the request media type to application/json-patch+json, so any other type faults.
        //
        // 400 has TWO triggers for this one row: a body that is not a JSON-Patch array, and
        // `If-None-Match` on an op whose `PatchCaps` carries no `ifAbsent` field. One case each; a
        // row cannot say that, so neither case discharges the other.
        //
        // 410: a write that TARGETS a retired resource faults Gone, so `put` and `patch` declare it
        // alongside `get`. UNCOVERABLE here for the same reason as `get/410` — a write's 410 is
        // reachable only under `idModel: permanent`, and this subject declares no scope-level id
        // model, so a case has nothing to key on. `put` deliberately declares no 404: an absent id
        // is not an error for `put`, which creates. On `put` the 409 belongs to the `ifAbsent` guard
        // (claiming a spent id), never to the bare operation (updating what is gone).
        ("patch", &[400, 404, 410, 412, 415]),
        // 404 ADDED by #456 (merged `b001cbff`): once "which channels exist is discovered
        // per-channel" is normative, pulling a channel that does not exist is a legitimate request,
        // and `pull`'s other three statuses are each spoken for — 405 is direction, 410 is the
        // retention floor, 400 is malformed. Raised pre-merge, declared in the same change.
        // #942/#948 (2026-12-13): `pull` follows a minted cursor and `push` writes to a minted sink,
        // so the direction refusals (`405`) and push's terminal-channel `409` go. 404 is a URL that
        // names no cursor or sink; 410 an expired cursor, or a sink that is expired, closed or
        // aborted.
        ("pull", &[400, 404, 410]),
        ("push", &[400, 404, 410]),
        ("put", &[400, 409, 410, 412]),
        ("revisions", &[400, 404]),
    ];

    fn expected_surface() -> BTreeSet<SurfaceId> {
        let mut out = BTreeSet::new();
        for (op, faults) in EXPECTED_SURFACE {
            out.insert(SurfaceId::Op((*op).to_string()));
            for status in *faults {
                out.insert(SurfaceId::Fault((*op).to_string(), *status));
            }
        }
        out
    }

    #[test]
    fn denominator_is_exactly_the_v023_surface() {
        // Deliberate TRIPWIRE: the denominator is read live from specs/generated/, so if the spec's
        // wire surface moves this fails. That is the lockstep gate working — a surface change must be
        // reviewed and the cases updated alongside it, never silently absorbed.
        //
        // It reports the DELTA, not just a mismatch, so whoever moved the spec gets the per-row answer
        // without re-deriving it by hand.
        let actual = denominator();
        let expected = expected_surface();
        if actual != expected {
            let added: Vec<String> = actual.difference(&expected).map(|s| s.to_string()).collect();
            let removed: Vec<String> = expected.difference(&actual).map(|s| s.to_string()).collect();
            panic!(
                "tier-1 surface moved (expected {} rows, generated OpenAPI now yields {}).\n  \
                 ADDED by the spec, not yet in this expectation or the cases: {}\n  \
                 REMOVED from the spec, still expected here: {}\n\
                 Review the delta, then update EXPECTED_SURFACE and tests/gate.rs TOGETHER.",
                expected.len(),
                actual.len(),
                if added.is_empty() { "(none)".into() } else { added.join(", ") },
                if removed.is_empty() { "(none)".into() } else { removed.join(", ") },
            );
        }
        // 46 -> 47: `import` declares `415` (`unsupported-media-type`), present-or-fault as for a
        // direct `patch` (ruled 2026-12-11, #759 follow-up). Claimed by `import_wrong_media_type_415`.
        // 47 -> 48 (#942/#948, 2026-12-13): enumerate +404 +410; pull -405; push -405 -409 +404 +410.
        assert_eq!(actual.len(), 48, "the v0.2.3 surface is 48 rows (12 ops + 36 faults)");
    }

    /// The STANDING GENERATOR WITNESS: the surface derived from the normative `core.lumen` source must
    /// equal the surface derived from the generated OpenAPI catalog.
    ///
    /// `check-generated.py` validates the pipeline from the source side. This validates it from the
    /// consumer side, independently, in a different language, with no shared code — so agreement means
    /// the generator invents no rows and drops none. A divergence here is a real signal, not noise:
    /// The 14 store-wide guarantees, spelled out so a change to one cannot pass silently.
    ///
    /// SPELLED OUT IN FULL, and the brittleness is the point. A count-only assertion was already
    /// proven inadequate on the wire surface: mutating a declared `415` to `416` left the count at
    /// 52 and the old count-only test passed. The same hole applies here with less excuse, because
    /// there are only 14 rows. Recording the text means an edit must be acknowledged IN THIS LIST,
    /// and the acknowledgement is the diff.
    ///
    /// The cost is deliberate: rewording a guarantee — even fixing a typo — fails this test until
    /// the expectation is updated. For 14 lines that the spec counts as conformance points, that is
    /// the right trade. If this ever feels expensive, the question to ask is whether the guarantee's
    /// MEANING moved, not how to make the test quieter.
    const EXPECTED_GUARANTEES: &[(u8, &str)] = &[
        (1, "A stable identity per resource — never changed, and under `permanent` ([[core.lumen#IdModel]]) never reused for a different resource (a deleted resource may return only as itself, by `put` with `revive`); opaque local part. Under `reusable` a retired id MAY be minted again, which is what that model declares. The id is the scope's public name for the resource. How a store locates the resource — any internal key, and any change to it — is not part of the protocol: it is never written in place of the id, and changing it is not a change to the resource."),
        (2, "A type per resource — the (authority, type) pair, frozen at inception when the authority is pinned."),
        (3, "A body and metadata it stores and does NOT interpret."),
        (4, "A storage class per resource — `durable` | `ephemeral` | `intrinsic`; whether revisions are kept is the scope's revisionModel, not a per-resource field."),
        (5, "Under `versioned` ([[core.lumen#RevisionModel]]), a revision per resource that changes exactly when its state changes. Under `unversioned` no revision is minted and `rev` is absent everywhere (an Intrinsic's validator `rev` aside, [[core.lumen#StorageClass]]), so this guarantee is vacuous rather than violated."),
        (6, "History where offered — prior revisions addressable; offered or not, discoverable."),
        (7, "A transaction marker shared by everything committed together."),
        (8, "A cause minted once per incoming request, stamped on every effect it sets off."),
        (9, "A durable change record per resource per commit — none for a failed or no-change request."),
        (10, "Provenance saved with the change, immutable, never invented."),
        (11, "Where the change log is offered ([[core.lumen#EnumerateCaps]] `streams`), a change log at /sys/changes carrying every commit (replication included); where it is not offered there is no change log, though the commit record (9) and its provenance (10) are still kept."),
        (12, "Where `export` is offered, an export consistent with itself, with the cursor that matches it."),
        (13, "An authorization view — a hidden resource reads exactly as a missing one."),
        (14, "Where `delete` is offered, deletion that does not erase — under `permanent` the id stays accounted for, and where the scope is also `versioned` the tombstone revision is kept. A `reusable` scope retains neither record ([[core.lumen#delete]]); that is the declared model, not a breach of this guarantee."),
    ];

    /// The guarantees are conformance points this crate could not previously see.
    ///
    /// They live in plain `//` comments, and every other check here keys on `///` — so the gate was
    /// blind to them by construction. A guarantee could be added, removed or rewritten and CI would
    /// run (the workflow triggers on `core.lumen`) and pass, because nothing asserted anything.
    /// Three of them are not hypothetical for this suite: 4 and 6 govern `revisions` and 12 governs
    /// `export`, both primitives whose rows are next to be covered.
    #[test]
    fn the_store_wide_guarantees_have_not_moved() {
        let found = store_wide_guarantees();
        let expected: Vec<(u8, String)> =
            EXPECTED_GUARANTEES.iter().map(|(n, t)| (*n, t.to_string())).collect();
        if found == expected {
            return;
        }
        let mut report = String::new();
        for (n, text) in &expected {
            match found.iter().find(|(m, _)| m == n) {
                None => report.push_str(&format!("\n  REMOVED guarantee {n}: {text}")),
                Some((_, got)) if got != text => report.push_str(&format!(
                    "\n  CHANGED guarantee {n}:\n      was: {text}\n      now: {got}"
                )),
                Some(_) => {}
            }
        }
        for (n, text) in &found {
            if !expected.iter().any(|(m, _)| m == n) {
                report.push_str(&format!("\n  ADDED guarantee {n}: {text}"));
            }
        }
        panic!(
            "the store-wide guarantees moved (expected {}, core.lumen now yields {}).{}\n\n\
             These are COUNTED as conformance points despite living in plain `//` comments, so a \
             change here moves the conformance surface without moving any wire row. Update this \
             expectation in the SAME change as the spec edit, and say in the PR which cases cover \
             the new or changed guarantee — or that none does, and why.",
            expected.len(),
            found.len(),
            if report.is_empty() { "\n  (ordering changed)".to_string() } else { report },
        );
    }

    /// A guarantee is only a tripwire if the parse actually found them, so prove the parse works
    /// rather than trusting an empty result to mean "unchanged". An empty or truncated parse is the
    /// failure mode that would make the test above vacuous — it would compare `[]` to `[]` if the
    /// expectation were also derived, and silently pass if the block were renamed.
    #[test]
    fn the_guarantee_parse_is_not_vacuous() {
        let found = store_wide_guarantees();
        assert_eq!(found.len(), 14, "expected 14 guarantees, parsed {}", found.len());
        let numbers: Vec<u8> = found.iter().map(|(n, _)| *n).collect();
        assert_eq!(numbers, (1..=14).collect::<Vec<u8>>(), "guarantees are not 1..=14 in order");
        assert!(
            found.iter().all(|(_, t)| t.len() > 20 && t.ends_with('.')),
            "a guarantee parsed as a fragment — the continuation handling is wrong"
        );
        // The Discovery paragraph sits beside the list in §4 and is NOT a guarantee. If the start
        // or stop condition failed it would arrive glued onto a guarantee.
        let (_, last) = found.last().unwrap();
        assert!(
            !last.contains("Discovery advertises"),
            "the Discovery prose was swept into guarantee 14: {last}"
        );
    }

    /// either the catalog is stale against `specs/src/`, or the lowering dropped//invented a response.
    #[test]
    fn generated_catalog_matches_the_normative_source() {
        let generated = denominator();
        let source = source_surface();
        if generated != source {
            let only_gen: Vec<String> =
                generated.difference(&source).map(|s| s.to_string()).collect();
            let only_src: Vec<String> =
                source.difference(&generated).map(|s| s.to_string()).collect();
            panic!(
                "the generated catalog and the normative source disagree \
                 (generated {} rows, source {}).\n  \
                 In the GENERATED catalog but NOT in specs/generated/core.lumen: {}\n  \
                 In core.lumen but MISSING from the generated catalog: {}\n\
                 Either specs/generated/ is stale (regenerate it) or the lowering is wrong. Do not \
                 relax this test to make it pass.",
                generated.len(),
                source.len(),
                if only_gen.is_empty() { "(none)".into() } else { only_gen.join(", ") },
                if only_src.is_empty() { "(none)".into() } else { only_src.join(", ") },
            );
        }
    }

    /// Direct test of the annotation parser, on both accepted shapes.
    ///
    /// The equality witness above already catches parser bugs, but only TRANSITIVELY and
    /// AMBIGUOUSLY: a 38-row delta reads identically whether the catalog went stale or the parser
    /// dropped something. This localizes it.
    ///
    /// Earned the hard way, twice. The Rust parser's first cut handled `status = N` but not
    /// `status = [...]`, dropping every `problem`-form fault. Then a throwaway re-implementation of
    /// this same logic, written to spot-check a branch, forgot to strip the leading `[` and so dropped
    /// the FIRST status of every list — a 12-row phantom divergence that would have sent a peer
    /// chasing a generator bug that did not exist. An off-by-one in bracket handling is evidently the
    /// failure mode here, so both forms and the first-element case are pinned explicitly.
    #[test]
    fn parses_both_annotation_shapes_including_the_first_status() {
        // The `problem` shorthand: every listed status, the first one included.
        assert_eq!(
            statuses(" status = [400,404,406,410] "),
            vec![400, 404, 406, 410],
            "the problem-shorthand status list must yield EVERY status, not all-but-the-first"
        );
        // The explicit per-response form, as `call` uses it.
        assert_eq!(
            statuses(" { status = 200, schema = \"Reply\" }, { status = 409, schema = \"Reply\" } "),
            vec![200, 409],
            "the explicit per-response array form must yield each response's status"
        );
        // Single-element list, and a span with no statuses at all.
        assert_eq!(statuses(" status = [422] "), vec![422]);
        assert_eq!(statuses(" nothing here "), Vec::<u16>::new());
        // Balanced slicing must respect nesting rather than stopping at the first close.
        assert_eq!(balanced("a = { b = { c }, d }, e", 0, b'{', b'}'), Some(" b = { c }, d "));

        // And the shapes must both survive end-to-end: `call` contributes its 409 via the responses
        // array, which is the row a shorthand-only counter silently loses.
        let surface = source_surface();
        assert!(
            surface.contains(&SurfaceId::Fault("call".into(), 409)),
            "call/409 comes from the `responses = [...]` form; losing it undercounts the surface by one"
        );
        // The off-by-one canary. It was `get/400`, which the fault-surface reconciliation removed —
        // so the canary FAILED when that landed, correctly: its witness has to be a row that is
        // genuinely first in some op's `problem` list, and asserting a row that no longer exists
        // would make it fail forever while testing nothing. `get`'s list is now [404, 410, 414].
        assert!(
            surface.contains(&SurfaceId::Fault("show".into(), 404)),
            "get/404 is the FIRST entry of get's `problem` status list — the off-by-one canary"
        );
    }

    /// `call/409` is the ONE `>=400` row in the surface that does not return a `Problem`.
    ///
    /// Every other fault row responds `application/problem+json` with a `Problem`. `call`'s `409` is a
    /// DECLARED DOMAIN FAILURE: it responds `application/json` with a `Reply`, and the caller branches
    /// on the arm. A case covering that row must therefore assert a `Reply`, not a Problem — expecting
    /// a Problem there fails for the wrong reason and looks like a reference bug.
    ///
    /// So this is a TRIPWIRE on the exception, not a blessing of it: if the spec grows a second
    /// non-Problem `>=400` response, this fails and the new row gets the same scrutiny rather than
    /// being quietly assumed Problem-shaped.
    #[test]
    fn call_409_is_the_only_non_problem_fault_row() {
        let doc: serde_json::Value = serde_json::from_str(CORE_OPENAPI).unwrap();
        let mut non_problem = BTreeSet::new();
        for item in doc["paths"].as_object().unwrap().values() {
            let Some(item) = item.as_object() else { continue };
            for op in item.values() {
                let Some(op) = op.as_object() else { continue };
                let Some(opid) = op.get("operationId").and_then(|v| v.as_str()) else { continue };
                let Some(resps) = op.get("responses").and_then(|r| r.as_object()) else { continue };
                for (code, body) in resps {
                    let Ok(status) = code.parse::<u16>() else { continue };
                    if status < 400 {
                        continue;
                    }
                    let is_problem = body
                        .get("content")
                        .and_then(|c| c.as_object())
                        .map(|c| c.contains_key("application/problem+json"))
                        .unwrap_or(false);
                    if !is_problem {
                        non_problem.insert(SurfaceId::Fault(opid.to_string(), status));
                    }
                }
            }
        }
        let expected: BTreeSet<SurfaceId> = [SurfaceId::Fault("call".into(), 409)].into();
        assert_eq!(
            non_problem, expected,
            "the set of >=400 rows that do NOT return application/problem+json has changed. \
             call/409 is the sole sanctioned exception (a declared failure returning Reply). A new \
             entry here needs a deliberate ruling and a case that asserts the right wire shape."
        );
    }

    // ---- tier 2: the normative obligation ledger ---------------------------

    /// Parse a row name as the report prints it (`op/list/fault/400`, `op/get`).
    fn row(s: &str) -> SurfaceId {
        let p: Vec<&str> = s.trim().split('/').collect();
        match p.as_slice() {
            ["op", name] => SurfaceId::Op((*name).to_string()),
            ["op", name, "fault", code] => {
                SurfaceId::Fault((*name).to_string(), code.parse().expect("fault status parses"))
            }
            _ => panic!("not a row name: {s}"),
        }
    }

    /// The ledger is only a tripwire if the parse found the obligations, so prove the parse works
    /// rather than trusting an empty result to mean "nothing changed".
    #[test]
    fn the_normative_parse_is_not_vacuous() {
        let found = normative_surface();
        // EXACT, NOT A FLOOR — the third floor in this file to need this, and the one that had
        // already cost something: the normative surface grew 89 -> 91 when #456/#457/#458 merged,
        // and `>= 60` passed in silence. Every obligation figure published off this parse — "89
        // obligations, 19 registered", the 70-strong backlog I sized by reading — was computed over
        // a population that had since moved. A floor is exactly the shape that survives the change
        // it exists to report.
        //
        // 106 -> 108: the channel-fence pass (gastownhall/bdp#634 pull + #637 push) moves BOTH
        // `pull` and `push` onto the `/-/` action fence and adds ONE `/// normative:` line to each
        // — `GET /{channel}/-/pull` (events-read vs bare-`GET /{channel}` = `get`-descriptor
        // disambiguation) and `POST /{channel}/-/push` (append-is-an-action, symmetric with pull
        // and call/cancel). This count is the whole conformance delta: the tier-1 denominator is
        // operationId-keyed (still 49 rows = 13 ops + 36 faults), so the path move changes no
        // denominator row, and the subject already routes both at the fence with every wire case
        // driving the fenced paths. The two new obligations surface as named REGISTRATION-backlog
        // items here; their disposition (Behavioural-vs-Waived) is separate triage, deliberately
        // NOT ruled unmeasured in this land (the half-true-Behavioural trap, cf. the import line).
        // 108 -> 109: #631/#602 add ONE `/// normative:` line to Transport — a response MUST name
        // in `Vary` the request headers its representation depends on (`transport`/`Accept`), or a
        // shared cache keyed on the URI serves one request's representation to another. Registered
        // WAIVED (gastownhall/bdp#709): the in-memory subject is loopback with no HTTP response
        // headers, so no behavioural case keys on it yet. No denominator row moves — `Vary` is a
        // response-header rule, not a new op or fault.
        //
        // 109 -> 110: #630 item 5 adds ONE `/// normative:` line to Transport — `transport` MAY also
        // be carried as `?transport=`, header and query are one parameter, a CONFLICT faults 400.
        // Left UNREGISTERED (joins the backlog, not strict-blocking): an optional query-form
        // convenience the loopback subject does not exercise; named here so the +1 is not silent.
        // (#630 items 1/2 reword existing `//`/normative lines — clamp-not-fault on an over-maxLimit
        // read `limit`, and an empty FieldPath `[]` is malformed — moving no normative-line count.)
        //
        // 110 -> 111: #630 item 4 adds ONE `/// normative:` line to `export` — how an export CUT
        // ACROSS REQUESTS by `limit`/`after` frames its chunks: `ExportBegin` on the first chunk
        // only, `BDP-Cursor` (a new D.6 `//` reply-header entry, not an obligation) carrying the
        // resume point on every non-final chunk, `ExportEnd` on the last chunk only with the WHOLE
        // export's `count`. Registered WAIVED (gastownhall/bdp#713): the loopback / read-only
        // subjects return a single-chunk export, so no case drives the multi-chunk frame placement
        // yet. No denominator row moves — the chunk framing adds no op and no fault (its refusals
        // are the existing #ExportEnd `400`s), and the reply header is appendix prose.
        //
        // 111 -> 119: BDP Reflection V1 (gastownhall/bdp#653) adds EIGHT `/// normative:` lines to
        // core.lumen and rewrites TWO in place (the BeadSchema wire-form line, now naming
        // `Record { properties }` and `Ref { to? }`; the intrinsic-operation addressing line).
        // The eight: fixed core type paths; the closed BeadSchema union with its one opaque
        // `JsonType` escape; PackageMember is abstract (the member-type axis);
        // `packageAuthority` + `memberName` are identity; one name namespace per authority;
        // `refines` may cross authorities; a relationship type is a refinement; relationship
        // lineage roots at core `rel`. No core operation is added
        // (`reflect` is a stdlib pack member), so the denominator is unchanged at 13 ops + 36
        // faults. As with #634/#637, the new obligations surface as named REGISTRATION-backlog
        // items; their Behavioural-vs-Waived disposition is separate triage, not ruled here.
        //
        // 119 -> 121: the reflection FOLD (gastownhall/bdp#707/#587/#708) respelled the BeadSchema
        // constraint facets to JSON-Schema-exact keywords (`minimum`/`maximum`,
        // `exclusiveMinimum`/`exclusiveMaximum`/`multipleOf`, `uniqueItems` — structural type
        // edits, NO new obligation) and turned the one opaque escape into
        // `JsonType { jsonSchema: JsonSchemaSource, id? }`, adding TWO `/// normative:` lines: the
        // `JsonSchemaSource` source-of-truth (Inline/Url, Url pinned-and-trusted never a blind
        // fetch, opaque pass-through fallback) and the `Record.required`-is-presence /
        // `JsonType.id`-is-a-JSON-Pointer clarification. Like the eight above, these surface as
        // named REGISTRATION-backlog items; their disposition is the reflection increment's
        // separate triage, not ruled here.
        // (The #653 count was computed against the pre-Vary/#630 base of 108; rebased onto main's
        // 111 the +8 reflection delta lands at 119, and the fold's +2 lands the parsed total
        // at 121.)
        //
        // 121 -> 122: #596 — discovered/served TypeRefs normalise to absolute authority at the
        // discovery boundary, and nested relative TypeRefs inherit the enclosing descriptor's
        // authority context. One new `/// normative:` line on TypeRef (the adjacent line is
        // reworded, not added, so it does not move the count). Left UNREGISTERED (backlog); the
        // conformance lane dispositions.
        //
        // 122 -> 132: RC5 materialization (#749) — ten NEW `/// normative:` lines, one per ruled
        // issue carrying a core edit:
        //   #716 a pinned read (?revision=) on an UNVERSIONED scope faults 400, never silently
        //        serves current;
        //   #607 ROUND-TRIP FIDELITY — a stored body value is returned unaltered, or the write is
        //        refused 400;
        //   #607 the integer wire value is an integer-valued JSON number with no protocol magnitude
        //        bound (i64 is a client mapping hint; I-JSON SHOULD);
        //   #674 an Operation is itself a RESOURCE — a get-able rep<Operation> at its path-from-root;
        //   #679 call SUCCESS STATUS is ALWAYS 200 — the created resource rides inside the Outcome,
        //        never a 201/Location (that is reserved for the 202 async accept);
        //   #685 the caller CREDENTIAL TERMINATES at the service — no token relay upstream; identity
        //        propagates only as attested CallerProvenance;
        //   #730 a failed JSON Patch `test` faults precondition-failed (412), reusing patch's own
        //        guard code (no new ProblemCode / status);
        //   #619 Authority FOLLOWS THE SCOPE'S REVISION MODEL — relaxes to unpinned under an
        //        unversioned scope (a content-Digest authority still pins);
        //   #617 an Intrinsic resource carries a CONTENT-DERIVED validator rev (not a revision), is
        //        NOT on the changefeed, and MAY appear in list (interim);
        //   #612 selector COMBINE RULES — include then omit; array projection compacts; an
        //        unresolved pointer contributes nothing; unknown expand / both encodings fault 400.
        // All ten left UNREGISTERED (backlog); the conformance lane dispositions them into cases, as
        // with #596. The other RC5 edits are rewords that do NOT move the count (#610 listCondition +
        // SortKey, re-registered below; #665 ServiceDescriptor) or non-`/// normative:` text (#679
        // response descriptions, #671 CallCaps, #605 appendix).
        //
        // 134 -> 133: asynchronous invocation and `cancel` are removed from Core. `cancel`'s ONE
        // `/// normative:` line leaves with the primitive (its registration, waived against #430
        // item 6, leaves the ledger with it), and five lines are reworded to drop the async case
        // (`pull` and `push`'s fence lines, `Outcome`'s wire-encoding line, `call`'s dispatch
        // rule and success-status line) — rewords, so they do not move the count, and none of
        // the five was registered. The denominator DOES move with this one: 49 rows -> 46
        // (`op/cancel`, `op/cancel/fault/404`, `op/cancel/fault/409` leave; 13 ops -> 12).
        //
        // 133 -> 138: paging without re-sending the query: +5 (a channel is live or finite; how a
        // finite channel ends; an operation may return a channel; ended is not retired; a cursor
        // carries its selection). Counted, not yet registered with evidence.
        //
        // 138 -> 145: `list` is retired and `enumerate` replaces it as a CHANNEL FACTORY: +7 (where
        // a pull with neither `after` nor `from` starts; enumerate's channel factory, its selection
        // travelling once, its `Cache-Control: no-store`, its offering `pull` on the channels it
        // opens, and its members being current resources; `revisions` as a channel factory). Four
        // lines are REWORDED, not added: the `sse` refusal and the page-only refusal (now "the first
        // answer is JSON only") name `enumerate` where they named `list`, `from`'s refusal moves
        // from `list`/`revisions` to a `pull` of the channels they open, and a cursor carries its
        // selection on `export` only. The `sse` line is re-registered below against its new text;
        // the seven new lines join the backlog. The denominator moves with it: `op/list` and
        // `op/list/fault/400` leave, `op/enumerate` and `op/enumerate/fault/400` arrive (46 rows).
        //
        // 145 -> 146: an omitted `transport` resolves to the read's default (`page`; `jsonl` on
        // `export`) before any capability check (#815): +1, counted, not yet registered. #594
        // REWORDS listCondition's absence line (absence is operator-keyed: `missing` matches it),
        // so it does not move the count. The denominator is unchanged.
        //
        // 146 -> 147: "unchanged" is decided by JSON value equality, never stored bytes (#816):
        // +1 on `Rev`, counted, not yet registered. `put` and `patch` point to it in prose, so
        // their registered lines are untouched. The denominator is unchanged.
        //
        // 147 -> 148: an unknown `expand` name is judged against the scope, not each resource
        // (#767): +1 on `selector`, counted, not yet registered. The denominator is unchanged.
        //
        // 148 -> 149: an ad-hoc type is never `is-a` a Core type, and is-a over a Core type
        // follows declared `refines`, never a path prefix across authorities (#795): +1 on
        // `Authority`, counted, not yet registered. The reservation line is reworded to name the
        // core authority. The denominator is unchanged.
        //
        // 149 -> 152: a filter or sort may name a `computed` member, and a scope that cannot
        // evaluate one declines `400` (#743): +1 on `enumerate`. Each read that takes `select`
        // states its own `selector: false` refusal: +1 on `show`, +1 on `enumerate` (`export`
        // already did). Counted, not yet registered. The denominator is unchanged.
        //
        // 152 -> 153: `GET /sys/capabilities` answers the `rep<Capabilities>` envelope, the
        // document in `body` (#764): +1 on `Capabilities`, counted, not yet registered. The gate
        // already checks this shape (`the_capabilities_read_conforms_to_the_resource_schema`).
        // The denominator is unchanged.
        //
        // 153 -> 154: the core authority has a stated value, a pinned reference to the generated
        // core document (#768): +1 on `Authority`, counted, not yet registered. The denominator
        // is unchanged.
        //
        // 154 -> 155: `unpinned<T>` structurally forbids `rev` (#639). The `unpinned` line is
        // REWORDED (re-keyed above, still Waived until its case lands); +1 naming every unpinned
        // position. Counted, not yet registered. The denominator is unchanged.
        //
        // 155 -> 156: an Intrinsic's wire answers are fixed (#695): +1 on `StorageClass` (a
        // pinned `show` or `revisions` faults 400, a ref never carries `rev`, `If-None-Match`
        // answers 304), counted, not yet registered. The Intrinsic line and `RevisionModel` are
        // REWORDED to state the validator `rev` as the exception on an `unversioned` scope; §4
        // guarantee 5 is reworded the same way and re-pinned in `EXPECTED_GUARANTEES`. The
        // denominator is unchanged: `400` is already declared on `show` and `revisions`.
        //
        // 156 -> 157: `listCondition` gains `not`, which matches exactly when its one inner
        // condition does not (#800): +1, counted, not yet registered. The denominator is
        // unchanged.
        //
        // 157 -> 158: `ExportBegin.partial` splits into `filtered` and `projected`, and `import`
        // accepts a filtered stream and refuses only a projected one (#814). The `ExportBegin`,
        // `export` and `import` lines are REWORDED (none registered); +1 on `import`: it never
        // deletes a resource absent from the stream. Counted, not yet registered. The denominator
        // is unchanged.
        //
        // 158 -> 159: `put` gains `revive` (#811): +1, the REVIVE line on `put`, counted, not yet
        // registered. `IdModel`'s `permanent` line, `delete`'s id-model line and §4 guarantee 1
        // are REWORDED (an id is never reused for a DIFFERENT resource); guarantee 1 is re-pinned
        // in `EXPECTED_GUARANTEES`. The denominator is unchanged: `revive` is a query parameter,
        // not a new status.
        //
        // 159 -> 160: `Duration` is an ISO 8601 duration with uppercase designators (#573): +1,
        // counted, not yet registered. #603's CORS binding (Appendix D.10) and the unauthenticated
        // discovery floor (D.2) are appendix prose, not requirement sections, so they do not move
        // the count. The denominator is unchanged.
        //
        // 160 -> 161: a filter on `authority` compares the served form, and an absolute URI
        // (URN, `tag:`, any scheme) is compared as written, never resolved (#794): +1, counted,
        // not yet registered. The REVIVE line (#811), ROUND-TRIP FIDELITY (#793) and `isType`'s
        // description (#747) are REWORDED. The denominator is unchanged.
        //
        // 161 -> 162: a declaration's description lives only in its `about`, and a scope serves
        // a package member's `about` and `metadata` bags verbatim, never interpreting `extern`
        // (#873): +1, counted, not yet registered. `PackageMember`, `ParameterDeclaration`, a
        // `Record` property and `Signature.returns` gain optional `about`/`metadata` members;
        // no operation or declared status changes, so the denominator is unchanged.
        //
        // 162 -> 163: a `selector` refused by a scope that does not advertise it is refused
        // whether or not the id exists, and that refusal takes precedence over `404` (#622):
        // +1, counted, not yet registered (kit `core.absence` still expects `404`). The
        // denominator is unchanged.
        //
        // 163 -> 164: `?sort=` carries the URL-encoded JSON of its `[SortKey]` array, as `?where=`
        // carries its `Filter`; a value that is not one faults `400` (#901): +1, counted, not yet
        // registered. The denominator is unchanged.
        //
        // 164 -> 165: BDP admits no exact-decimal type; a package declaring `decimal` or
        // `decimal128` is refused when installed (#888): +1, counted, not yet registered. The
        // denominator is unchanged.
        //
        // 165 -> 172 (#942/#948, Donna 2026-12-13): streams, cursors and sinks replace channels.
        // 55 lines left and 62 arrived; most are rewordings (channel -> Stream / change log,
        // `cursor` -> `next`). Retired outright (13): pull's direction, absent-channel, fence and
        // default-start rules, `after` xor `from`, `from` on pull only, a cursor carrying its
        // selection on export, push's direction and fence rules, the channel direction/schema
        // rule, ended-is-not-retired, import's resumable ordinals and `ImportAck` backpressure.
        // New (20): four cursor rules (minted URL, retry never skips, validity, state), three pull
        // rules (at the cursor, unknown/expired, no-store), four Stream rules (read by enumerate,
        // fixed order, `from`, `single` delivery), five sink rules (fresh single writer, close,
        // abort, EOF is an interruption, the factory defines an item), an operation answering a
        // sink, and three import rules (sink factory, closes on `ExportEnd`, `dryRun`). All new
        // ones counted, not yet registered; seven registrations re-pointed at their reworded text
        // and three retired with their lines. The denominator's rows move with pull/push/enumerate.
        const OBLIGATIONS: usize = 172;
        assert!(
            found.len() == OBLIGATIONS,
            "parsed {} obligations, expected {OBLIGATIONS}. {} The ledger, the backlog sizing and \
             every count on this page are computed over this set:",
            found.len(),
            if found.len() < OBLIGATIONS {
                "FEWER — the anchor or the prefix is wrong, or obligations were removed; the ledger \
                 is now a tripwire over a short set."
            } else {
                "MORE — the spec gained normative lines. That is not a bug: re-read the new ones, \
                 classify them, and update OBLIGATIONS. The backlog sizing is short by the delta."
            }
        );
        assert!(
            found.iter().all(|t| t.len() > 20),
            "an obligation parsed as a fragment — check the prefix strip"
        );
        assert!(
            found.iter().all(|t| !t.starts_with("///")),
            "the `/// normative:` prefix was not stripped"
        );
    }

    /// THE STRUCTURAL GUARD. `core.lumen` documents its own annotation syntax USING that syntax, so
    /// a substring match counts the documentation of an obligation as an obligation. That hazard has
    /// hit this file three times (69-for-67 here, 61-for-59 and 15-for-13 before). Anchoring fixes
    /// it; this test is what stops anyone un-fixing it, and it is why the count is trustworthy at
    /// all.
    #[test]
    fn the_normative_parse_excludes_the_self_documentation() {
        let found = normative_surface();
        for frag in SELF_DOCUMENTATION_FRAGMENTS {
            assert!(
                !found.iter().any(|t| t.contains(frag)),
                "a self-documentation line entered the obligation set: {frag:?}\n\nThis is the \
                 unanchored-grep hazard reappearing. The parse must anchor on the first \
                 non-whitespace token, never match `/// normative:` as a substring."
            );
        }
        // And prove the fragments are REAL — a guard against text that no longer exists would pass
        // forever while guarding nothing.
        for frag in SELF_DOCUMENTATION_FRAGMENTS {
            assert!(
                CORE_DOC.contains(frag),
                "SELF_DOCUMENTATION_FRAGMENTS is stale: {frag:?} is no longer in core.lumen.md, so \
                 this test now guards nothing. Re-derive it from the file."
            );
        }
    }

    /// NO TWO REGISTRATIONS MAY CARRY THE SAME TEXT, and this exists because I added a duplicate.
    ///
    /// The obligation above was already on the ledger, waived against #430 item 14. I registered it
    /// a second time without checking, and NOTHING COMPLAINED: `obligation_ledger` resolves each
    /// obligation with `find`, which takes the first match, so my entry silently shadowed the
    /// original and the original became unreachable. The counts could not show it either — 20
    /// entries resolved to "registered: 19, pending: 0", and the only trace was that 20 ≠ 19 + 0.
    ///
    /// THE SHADOWING IS THE DANGER, not the redundancy. Two entries for one obligation means one
    /// disposition and one piece of evidence are live and the other is dead text that still reads
    /// as current — so a reader can find the stale one, trust it, and act on a tracking issue that
    /// the live entry has already superseded.
    #[test]
    fn no_obligation_is_registered_twice() {
        let mut seen: BTreeSet<&str> = BTreeSet::new();
        for r in EXPECTED_OBLIGATIONS {
            assert!(
                seen.insert(r.text),
                "two registrations carry the same obligation text, so one SHADOWS the other and \
                 its disposition and evidence are dead text that still reads as current:\n  {}",
                r.text
            );
        }
        // And the partition must account for every entry: anything neither registered nor pending
        // has been swallowed, which is exactly how the duplicate hid.
        let l = obligation_ledger();
        assert_eq!(
            l.registered.len() + l.pending.len(),
            EXPECTED_OBLIGATIONS.len(),
            "{} registrations resolved to {} registered + {} pending; the difference is entries \
             the ledger silently dropped",
            EXPECTED_OBLIGATIONS.len(),
            l.registered.len(),
            l.pending.len()
        );
    }

    /// THE TIER-1/TIER-2 INTERLOCK: a surface-bearing obligation claims specific wire rows, and
    /// those rows must exist in the denominator. A registration naming a row that was undeclared, or
    /// misspelled, is a silent lie about where the obligation is discharged — so it fails here.
    ///
    /// This doc comment was stranded above the WRONG test by a bad insertion: the duplicate-
    /// registration test was spliced between it and this function, leaving a second `#[test]` on
    /// that test (so it registered twice and the harness reported 18 tests for 17) and attributing
    /// the interlock rationale to it. Only a `duplicated attribute` warning showed it.
    #[test]
    fn every_surface_bearing_registration_names_real_rows() {
        let den = denominator();
        for r in EXPECTED_OBLIGATIONS {
            match r.disposition {
                Disposition::SurfaceBearing => {
                    let rows: Vec<SurfaceId> = r.evidence.split(',').map(row).collect();
                    assert!(!rows.is_empty(), "surface-bearing with no rows: {}", r.text);
                    for id in rows {
                        assert!(
                            den.contains(&id),
                            "obligation claims row `{id}`, which is NOT in the denominator:\n  {}\n\n\
                             Either the row was undeclared by a spec change (re-register the \
                             obligation as behavioural or waived) or the evidence is misspelled.",
                            r.text
                        );
                    }
                }
                // A waiver DEFERS the obligation, so it must name a RESOLVABLE tracking issue —
                // `owner/repo#N`, not a bare `#` a Markdown anchor or stray `#` in prose would
                // satisfy. #531: `contains('#')` let a waiver point at nothing openable.
                Disposition::Waived => assert!(
                    names_a_structured_tracking_issue(r.evidence),
                    "a waived obligation must name a STRUCTURED tracking issue (owner/repo#N), not a \
                     bare `#`: {}\n  evidence: {}",
                    r.text,
                    r.evidence
                ),
                // A behavioural obligation CLAIMS a case exercises it, so its evidence must name
                // one — never an issue reference, which would be a waiver wearing a stronger
                // disposition. This caught a registration of mine that said `Behavioural` while its
                // evidence read "no case yet".
                Disposition::Behavioural => {
                    assert!(
                        !r.evidence.is_empty(),
                        "a behavioural obligation must name its case: {}",
                        r.text
                    );
                    assert!(
                        !r.evidence.contains('#') && !r.evidence.contains("waiv"),
                        "obligation is registered Behavioural but its evidence is a WAIVER, not a \
                         case — use Disposition::Waived:\n  {}\n  evidence: {}",
                        r.text,
                        r.evidence
                    );
                }
            }
        }
    }

    /// THE BINDING TABLE STAYS IN LOCKSTEP WITH THE LEDGER, which is what lets `tier1_gate` trust it.
    ///
    /// `every_surface_bearing_registration_names_real_rows` proves a registration is WELL-FORMED; it
    /// cannot prove a case reaches the trigger (the surface model carries no params — the exact
    /// #532 gap). [`OBLIGATION_CASE_BINDINGS`] names the case, and the integration gate requires it
    /// to have run. For that to mean anything, the table and the ledger must not drift: this test
    /// requires every binding key to resolve to EXACTLY ONE registered obligation that is NOT waived,
    /// and every Behavioural / SurfaceBearing obligation to be bound by exactly one key. So a
    /// reworded obligation (its key stops matching), a new discharged obligation with no case, or a
    /// key that has grown ambiguous all fail HERE rather than letting the gate check a binding that
    /// no longer corresponds to the ledger.
    #[test]
    fn the_executed_case_bindings_bind_every_live_obligation() {
        // 1. Each binding key matches exactly one obligation, which is a discharged (non-waived) one,
        //    and lists at least one case label.
        for (key, labels) in OBLIGATION_CASE_BINDINGS {
            let matches: Vec<&Registration> =
                EXPECTED_OBLIGATIONS.iter().filter(|r| r.text.contains(key)).collect();
            assert_eq!(
                matches.len(),
                1,
                "binding key {key:?} matches {} obligations, expected exactly 1 — an ambiguous or \
                 stale key would bind a case to the wrong line",
                matches.len()
            );
            assert!(
                matches[0].disposition != Disposition::Waived,
                "binding key {key:?} matches a WAIVED obligation; a waiver is an XFAIL and binds to \
                 no case — drop the binding or change the disposition"
            );
            assert!(!labels.is_empty(), "binding key {key:?} names no case label");
        }
        // 2. Every discharged obligation is bound by exactly one key — a new Behavioural or
        //    SurfaceBearing obligation cannot be added without binding an executable case to it.
        for r in EXPECTED_OBLIGATIONS {
            if matches!(r.disposition, Disposition::Behavioural | Disposition::SurfaceBearing) {
                let n = OBLIGATION_CASE_BINDINGS.iter().filter(|(k, _)| r.text.contains(k)).count();
                assert_eq!(
                    n, 1,
                    "obligation is {:?} but {n} binding keys match it (expected exactly 1); every \
                     discharged obligation must bind exactly one case set:\n  {}",
                    r.disposition, r.text
                );
            }
        }
    }

    /// TWO BACKLOGS, NOT ONE, and the strict gate blocks only the first today. #531.
    ///
    /// The REGISTRATION backlog is the untriaged obligations (`unregistered`): every
    /// `/// normative:` line must resolve to surface-bearing, behavioural, or waived-with-an-issue,
    /// and `BDP_GATE_STRICT` blocks on this now. The COVERAGE backlog is the WAIVED obligations —
    /// registered but not exercised, an XFAIL deferred to an issue. A waiver reduces the
    /// registration backlog WITHOUT being coverage, so the old single "backlog" let the gate reach
    /// green by waiving everything. The strict gate does NOT block the coverage backlog yet — that
    /// flip, with the skipped-case executor, is gastownhall/bdp#545 (0.2.4). Until then this report
    /// COUNTS it honestly and visibly, so "registration backlog zero" is never read as "every
    /// obligation exercised". Still report-only (staged like tier-1's `fail-if-no-coverage`).
    #[test]
    fn the_obligation_ledger_report() {
        let l = obligation_ledger();
        let total = l.registered.len() + l.unregistered.len();
        let waived = l.coverage_backlog();
        println!("\nobligation ledger: {total} normative obligations in core.lumen");
        println!(
            "  registered: {}  (surface-bearing {}, behavioural {}, waived {waived})",
            l.registered.len(),
            l.registered.iter().filter(|(_, d, _)| *d == Disposition::SurfaceBearing).count(),
            l.registered.iter().filter(|(_, d, _)| *d == Disposition::Behavioural).count(),
        );
        println!(
            "  REGISTRATION backlog (untriaged — blocks strict NOW): {}",
            l.registration_backlog()
        );
        for t in &l.unregistered {
            println!("    - {}", t.chars().take(100).collect::<String>());
        }
        println!(
            "  COVERAGE backlog (waived — tracked + counted, blocks strict at #545, NOT today): \
             {waived}"
        );
        println!("  PENDING (registered, not yet in the spec): {}", l.pending.len());
        for r in &l.pending {
            println!("    - [{:?}] {}", r.disposition, r.text.chars().take(90).collect::<String>());
        }

        // STRICT blocks the REGISTRATION backlog only — every obligation must at least have a
        // disposition. The COVERAGE backlog (waived) is deliberately non-blocking until #545 flips
        // it: ~16 waivers remain, several hard (import/export resume+backpressure), and failing them
        // today is incompatible with landing. #531's point is that the coverage backlog is COUNTED
        // and NAMED above, not that it fails here — so waiving an obligation can no longer be
        // mistaken for discharging it.
        if std::env::var("BDP_GATE_STRICT").is_ok() && l.registration_backlog() > 0 {
            panic!(
                "{} normative obligations are UNREGISTERED (the REGISTRATION backlog). Every \
                 `/// normative:` line is a conformance obligation, so each must resolve to \
                 surface-bearing, behavioural or waived-with-an-issue. (The COVERAGE backlog — \
                 {waived} waived — is tracked separately and does not block until #545.)",
                l.registration_backlog()
            );
        }
    }

    /// THE TWO BACKLOGS ARE DISJOINT BY CONSTRUCTION, which is the distinction #531 draws. A waiver
    /// is REGISTERED (so out of the registration backlog) and WAIVED (so in the coverage backlog);
    /// it never sits in both, and it is never absent from both. Conflating them — the old single
    /// "backlog" — let "waive everything" drive the count to zero with nothing exercised.
    #[test]
    fn the_registration_and_coverage_backlogs_are_distinct() {
        let l = obligation_ledger();
        assert_eq!(
            l.registration_backlog(),
            l.unregistered.len(),
            "the registration backlog must be exactly the untriaged (unregistered) obligations"
        );
        assert_eq!(
            l.coverage_backlog(),
            l.registered.iter().filter(|(_, d, _)| *d == Disposition::Waived).count(),
            "the coverage backlog must be exactly the waived (registered-but-unexercised) obligations"
        );
        // A waived obligation is registered, so it is NOT in the registration backlog — the two
        // sources (registration = NOT in EXPECTED_OBLIGATIONS; coverage = waived AND in it) cannot
        // overlap. If a future change routed waivers back into `unregistered`, this would catch the
        // double-count.
        assert!(
            l.coverage_backlog() <= l.registered.len(),
            "the coverage backlog is drawn from registered obligations, so it cannot exceed them"
        );
    }

    /// Pending is legitimate but must stay EXPLAINABLE: a registration may be written before the
    /// spec change that carries its text, and until that change lands it has no matching line.
    ///
    /// ASSERTED AS A SET, NOT A CEILING, and the ceiling it replaces was a live hole. This test read
    /// `l.pending.len() <= 12` — sized for #428's cohort — while its own doc comment said "once
    /// #428 merges there should be none". #428 merged. Pending has been 0 since, and the ceiling
    /// still permitted twelve, so **a reworded obligation would have gone PENDING and passed.**
    ///
    /// That matters because `obligation_ledger` matches registered text by EXACT string equality
    /// (`r.text == text`). Any spec PR that rewords a registered `/// normative:` line silently
    /// de-registers it: the obligation reappears in the backlog, the registration drops to pending,
    /// and under a ceiling of twelve nothing goes red. The ledger would report one fewer registered
    /// obligation and no test would say why.
    ///
    /// This was found by asking what a specific incoming spec edit would do to the ledger — the
    /// access-mode cleanup rewords the registered `#430 item 8` line — rather than by reading the
    /// test. An assertion that passes on a COUNT UNDER A CEILING is checking the shape of the
    /// evidence, not the thing: the property wanted here is "every registration still matches a
    /// line in the spec, except these named ones, for these reasons".
    const EXPECTED_PENDING: &[&str] = &[
        // Empty by design. #428's cohort has landed, so every registration should match a live
        // `/// normative:` line. To register ahead of a spec change, add its `evidence` string
        // here with the PR that will carry the text, and remove it when that PR merges.
    ];

    #[test]
    fn pending_registrations_are_accounted_for() {
        let l = obligation_ledger();
        let actual: BTreeSet<&str> = l.pending.iter().map(|r| r.evidence).collect();
        let expected: BTreeSet<&str> = EXPECTED_PENDING.iter().copied().collect();
        if actual != expected {
            let unexpected: Vec<&str> = actual.difference(&expected).copied().collect();
            let stale: Vec<&str> = expected.difference(&actual).copied().collect();
            panic!(
                "the pending set moved.\n  \
                 PENDING but not expected — the spec text was reworded or dropped under a live \
                 registration, so re-register it against its new text: {}\n  \
                 EXPECTED pending but now matching — its spec change has landed, so remove it from \
                 EXPECTED_PENDING: {}",
                if unexpected.is_empty() { "(none)".into() } else { unexpected.join(", ") },
                if stale.is_empty() { "(none)".into() } else { stale.join(", ") },
            );
        }
    }

    /// EVERY DECLARED PROBLEM CODE MUST HAVE A WIRE HOME. A `code` is normative wire output
    /// (core.lumen#Outcome — a BDP extension member with a stable problem-type URI per code), so a
    /// client branches on it. A code mentioned ONLY in its own catalogue is bound to no status, no
    /// operation and no condition: the spec declares a value the wire can carry and never says
    /// when it is carried.
    ///
    /// This is the check the tier-1 gate structurally cannot make. A code with no status home
    /// produces no fault row, so there is nothing for coverage to leave uncovered — the gate
    /// counts faults, and this is an obligation.
    #[test]
    fn every_problem_code_has_a_wire_home() {
        let registered: BTreeSet<&str> = CODES_WITHOUT_A_WIRE_HOME.iter().map(|(c, _)| *c).collect();
        let orphans = orphan_codes();
        let unregistered: Vec<&String> =
            orphans.iter().filter(|c| !registered.contains(c.as_str())).collect();
        assert!(
            unregistered.is_empty(),
            "declared Problem code(s) with NO status, operation or condition anywhere outside the \
             D.9 catalogue, and not registered in CODES_WITHOUT_A_WIRE_HOME:\n  {unregistered:?}\n\n\
             Either bind the code to a status in D.8 and name its producing condition, or register \
             it here with what is missing."
        );
    }

    /// THE REGISTER NAMES ONLY LIVE ORPHANS — the other direction, and the one that rots silently.
    /// A code that has since been given a status would sit here for ever reading as an open gap,
    /// and the register would then be documentation of a defect that no longer exists.
    #[test]
    fn the_code_register_names_only_live_orphans() {
        let orphans: BTreeSet<String> = orphan_codes().into_iter().collect();
        let declared: BTreeSet<String> = problem_codes().into_iter().collect();
        for (code, why) in CODES_WITHOUT_A_WIRE_HOME {
            assert!(
                declared.contains(*code),
                "CODES_WITHOUT_A_WIRE_HOME names {code:?}, which is no longer a declared code in \
                 D.9 at all — the register is stale. ({why})"
            );
            assert!(
                orphans.contains(*code),
                "CODES_WITHOUT_A_WIRE_HOME still registers {code:?} as having no wire home, but it \
                 is now referenced outside the D.9 catalogue — the gap was closed and this entry \
                 is now a false claim. Remove it. ({why})"
            );
        }
    }

    /// THE ORPHAN SEARCH IS NOT TAUTOLOGICAL — gastownhall/bdp#529. The authoritative
    /// `type ProblemCode` enumeration lists every code and sits OUTSIDE the D.9 catalogue, so a
    /// corpus with only D.9 removed contains every code by construction: `orphan_codes` over it was
    /// structurally incapable of returning a nonempty set, and "removing every producing condition
    /// for a code still leaves the check green" was literally true. This pins the two halves of the
    /// repair so it cannot silently return to tautology.
    #[test]
    fn the_orphan_search_excludes_the_type_declaration() {
        // (a) THE OLD CORPUS WAS A TAUTOLOGY: D.9-removed-only homes EVERY declared code, via the
        // `type ProblemCode` declaration alone — no producing line needed. If this ever stops being
        // true the declaration moved, and the strip below must move with it.
        let (_, d9_removed_only) = d9_catalogue();
        assert!(
            d9_removed_only.contains("type ProblemCode"),
            "the `type ProblemCode` declaration is not in the D.9-removed corpus — the premise of \
             the #529 fix (a second register outside D.9) no longer holds; re-derive the strip"
        );
        for code in problem_codes() {
            assert!(
                d9_removed_only.contains(&code),
                "sanity: the declaration should home {code:?} for free in the OLD corpus"
            );
        }

        // (b) THE FIX: the search corpus excludes that declaration, so a code is present only via a
        // real producing line — not via the register enumerating itself.
        let corpus = code_wire_home_corpus();
        assert!(
            !corpus.contains("type ProblemCode"),
            "the orphan corpus still carries the `type ProblemCode` declaration — the tautology is \
             back and every code would home itself"
        );

        // (c) AND IT BITES: a code present in NEITHER a producing line nor the two registers is
        // flagged. A synthetic home-less code stands in for a real one losing its last producing
        // line — the exact regression the reviewer removed a condition to provoke, which the old
        // corpus could not see.
        assert!(
            !corpus.contains("a-code-the-spec-never-produces"),
            "a home-less code must be absent from the orphan corpus so the filter can flag it"
        );
    }

    /// The OpenAPI's COPY of the register agrees with the schema's, member for member.
    ///
    /// #479 landed the register in two published artefacts, not one: `core.schema.json` declares
    /// `$defs/ProblemCode`, and `lumen-to-openapi.py` embeds `$defs` under `components/schemas`
    /// with a blanket `#/$defs/` -> `#/components/schemas/` rewrite. So the enum exists twice, and
    /// a consumer validating against the OpenAPI contract reads the copy rather than the source.
    ///
    /// This is the check that would catch the rewrite breaking -- a ref left unrewritten, a `$defs`
    /// key the embed misses, a hand-edit to one artefact. `problem_codes()` derives from the schema
    /// alone, so without this the copy could drift silently and every code check here would still
    /// pass while an OpenAPI consumer validated against a different register.
    #[test]
    fn the_openapi_copy_of_the_register_agrees_with_the_schema() {
        let from_schema: BTreeSet<String> = problem_codes().into_iter().collect();
        let api: serde_json::Value =
            serde_json::from_str(CORE_OPENAPI).expect("core.openapi.json parses");
        let Some(members) =
            api.pointer("/components/schemas/ProblemCode/enum").and_then(|v| v.as_array())
        else {
            panic!(
                "core.openapi.json has no `components/schemas/ProblemCode/enum`. The schema \
                 declares `$defs/ProblemCode`, so either the generator stopped embedding `$defs` \
                 or its `#/$defs/` -> `#/components/schemas/` rewrite no longer reaches it -- in \
                 which case `Problem.code`'s $ref in the OpenAPI is dangling."
            )
        };
        let from_api: BTreeSet<String> = members
            .iter()
            .map(|v| v.as_str().expect("enum members are strings").to_string())
            .collect();
        assert_eq!(
            from_schema, from_api,
            "the two published copies of the problem-code register disagree. Schema-only: {:?}. \
             OpenAPI-only: {:?}. Both are generated from `type ProblemCode`, so a difference means \
             one artefact was regenerated and the other was not, or one was hand-edited.",
            from_schema.difference(&from_api).collect::<Vec<_>>(),
            from_api.difference(&from_schema).collect::<Vec<_>>()
        );
    }

    /// THE DERIVATION IS NOT VACUOUS. Every guard above is of the form "nothing unregistered is
    /// orphaned", which passes trivially if the register comes back empty. The prose parse this
    /// replaced could yield zero silently when a heading was reworded; a missing pointer now
    /// panics in `problem_codes()` instead, so this pin guards the remaining case -- a register
    /// that reads but reads SHORT. Pinned from both ends: the count is exact, and codes known to
    /// be BOUND are not reported orphaned.
    #[test]
    fn the_problem_code_parse_is_not_vacuous() {
        let codes = problem_codes();
        // THE COUNT IS EXACT, SO THE DIAGNOSIS MUST READ BOTH WAYS. This was a floor (`>= 15`),
        // which could not catch a systematic omission — two hyphenless codes were being dropped and
        // 20 passed as happily as 22. Tightening it to an exact count fixed the check and left the
        // MESSAGE saying "too few … the parse broke", so when the registry legitimately GREW to 24
        // (two channel codes registered) the failure sent the reader hunting a bug that was not
        // there. A true check whose words say something else is the same defect as a stale comment;
        // the fix is to let the message name the direction instead of assuming one.
        //
        // 18 -> 19: `unsupported-media-type` joins for `patch`'s 415 (#759), so it leaves
        // `DIRECT_CODES_NOT_REGISTERED` and the HTTP register in the same change.
        //
        // 19 -> 20: `temporarily-unavailable` joins with its own D.8 `503` row (#615); the 5xx band
        // stays off-surface.
        //
        // 20 -> 18 (#942/#948, 2026-12-13): `channel-not-pullable` and `channel-not-pushable` leave
        // with the channel; a cursor and a sink have no direction to refuse.
        const REGISTRY: usize = 18;
        assert!(
            codes.len() == REGISTRY,
            "`$defs/ProblemCode` has {} members, expected {REGISTRY}. {} Either way, re-derive \
             before trusting any orphan count on this page — they are all computed over this \
             set:\n  {codes:?}",
            codes.len(),
            if codes.len() < REGISTRY {
                "FEWER than expected. This is now DERIVED from the generated enum, not parsed from \
                 D.9's prose, so the old diagnosis (a reworded heading, a code shape the filter \
                 cannot see) no longer applies: a short set means `type ProblemCode` itself lost a \
                 member, or the artefact was regenerated from a changed spec. Every orphan check \
                 above is now passing over a short set."
            } else {
                "MORE than expected, so `type ProblemCode` GREW. That is a spec change, not a bug: \
                 update REGISTRY and re-check which entries in the orphan and used-but-unregistered \
                 registers have just become false claims."
            }
        );
        // Codes whose binding is written out at length in D.8 and the primitive prose. If the
        // orphan check ever reports one of THESE, it is the parse that is wrong, not the spec.
        // `unauthenticated` and `forbidden` are HYPHENLESS and were dropped by the old parser,
        // so they are pinned here by name: they are the two the shape-based filter could not see.
        for want in ["unauthenticated", "forbidden"] {
            assert!(
                codes.iter().any(|c| c == want),
                "{want:?} is missing from the parsed catalogue — the hyphenless codes have been \
                 dropped again, and every count over this registry is off by two: {codes:?}"
            );
        }
        for bound in ["identity-taken", "revision-mismatch", "precondition-failed", "limit-exceeded"] {
            assert!(
                codes.iter().any(|c| c == bound),
                "{bound:?} is not in the parsed catalogue, so the D.9 parse is missing codes: {codes:?}"
            );
            assert!(
                !orphan_codes().iter().any(|c| c == bound),
                "{bound:?} is reported as having no wire home, but its binding is written out in \
                 D.8 — the orphan check is measuring the catalogue against itself, not against the \
                 rest of the spec."
            );
        }
        // And the split must actually REMOVE the D.9 block from `rest`: if `rest` still contained
        // it, a code homed only inside D.9 would look bound and the orphan check would report
        // nothing, for ever.
        let (block, rest) = d9_catalogue();
        // Both arms probe the SAME token, so the negative arm cannot pass merely because the token
        // stopped existing rather than because the split works. The old probe was the `·`-separated
        // code catalogue; Phase 3 (PR #485) dropped that catalogue for a pointer to
        // `type ProblemCode`, so no code SEQUENCE is left inside the block to probe, and every
        // remaining enum code also appears in `rest` under its D.8 status row. The block-only token
        // now is `callable-not-found` from the five-codes removal note: a pack code deliberately
        // unregistered, written out once inside the D.9 block and nowhere in `rest`. If a pack ever
        // registers it elsewhere the negative arm trips, and both arms are re-pinned together.
        assert!(
            block.contains("callable-not-found"),
            "the D.9 block no longer contains `callable-not-found` — the five-codes removal note \
             was reworded or removed, so the `!rest.contains(...)` sentinel below is now vacuous. \
             Re-pin both arms to a token that still lives only inside the D.9 block."
        );
        assert!(
            !rest.contains("callable-not-found"),
            "`callable-not-found` leaked into the comparison text outside the D.9 block, so the \
             split no longer isolates D.9 and a code homed only there could never be reported \
             orphaned — this check would pass for ever while guarding nothing"
        );
    }

    /// THE CORE CAPABILITY FIELD PARSE IS NOT VACUOUS, and it pins the shape from both ends.
    ///
    /// The wire-side check built on this asserts "no advertised key is outside this set", which
    /// passes trivially if the set is accidentally everything — and a brace-balanced record parse
    /// is exactly the kind that silently swallows a neighbouring type when a heading moves.
    #[test]
    fn the_core_capability_field_parse_is_not_vacuous() {
        let fields = core_capability_fields();
        assert_eq!(
            fields.len(),
            12,
            "CoreCapabilities parsed to {} fields, not the twelve core.lumen declares (the eleven \
             rc2 primitives plus `call`, made core in #487) — the parse has drifted and \
             the wire-side check built on it is measuring the wrong set: {fields:?}",
            fields.len()
        );
        for want in ["show", "enumerate", "pull", "create", "put", "patch", "delete", "revisions", "export", "import", "push", "call"] {
            assert!(
                fields.iter().any(|f| f == want),
                "{want:?} is missing from the parsed CoreCapabilities fields, so a conformant \
                 advertisement of it would be reported as out-of-vocabulary: {fields:?}"
            );
        }
        // And the one that must NOT be here. `apply` is a stdlib pack (batch), not a Core
        // primitive, so it advertises under its own package; a parse that picked it up would bless
        // advertising it in `core`. `call` IS core now (#487) and moved to `want` above.
        for never in ["apply"] {
            assert!(
                !fields.iter().any(|f| f == never),
                "{never:?} was parsed as a CoreCapabilities field. It is not one (it is a stdlib \
                 pack, which advertises under its own package, not core), so the parse has \
                 swallowed a neighbouring record and would bless the divergence."
            );
        }
    }

    /// EVERY CODE THE SPEC USES MUST BE IN THE REGISTRY — the mirror of
    /// [`every_problem_code_has_a_wire_home`], and the direction that one structurally cannot see.
    ///
    /// A registry is two assertions, not one: every entry has a home, and every code in use has an
    /// entry. #455 checked the first and found eleven. This checks the second and finds three, on
    /// surfaces whose codes were written at the point of use and never carried back. Both drifts
    /// live on the same primitive in one case — `pull` has `channel-not-pullable` unregistered AND
    /// `validation-failed`-style registry entries with no status — in opposite directions.
    #[test]
    fn every_code_the_spec_uses_is_registered() {
        let registry: BTreeSet<String> = problem_codes().into_iter().collect();
        let known: BTreeSet<&str> = CODES_USED_BUT_UNREGISTERED.iter().map(|(c, _)| *c).collect();
        let unregistered: Vec<String> = codes_named_by_a_fault_verb()
            .into_iter()
            .filter(|c| !registry.contains(c) && !known.contains(c.as_str()))
            .collect();
        assert!(
            unregistered.is_empty(),
            "code(s) named by a fault verb in core.lumen but absent from D.9's registry, and not \
             registered here:\n  {unregistered:?}\n\nA code with no registry entry has no stable \
             problem-type URI, so a client told to branch on it has nothing to branch against. \
             Either add it to D.9 or register it here."
        );
    }

    /// And the register names only live gaps, so a closed one fails instead of rotting.
    #[test]
    fn the_used_code_register_names_only_live_gaps() {
        let registry: BTreeSet<String> = problem_codes().into_iter().collect();
        let used: BTreeSet<String> = codes_named_by_a_fault_verb().into_iter().collect();
        for (code, why) in CODES_USED_BUT_UNREGISTERED {
            assert!(
                used.contains(*code),
                "CODES_USED_BUT_UNREGISTERED names {code:?}, but no fault verb in core.lumen names \
                 it any more — the register is stale. ({why})"
            );
            assert!(
                !registry.contains(*code),
                "{code:?} is now IN D.9's registry, so this entry is a false claim — remove it. \
                 ({why})"
            );
        }
    }

    /// THE FAULT-VERB PARSE IS NOT VACUOUS, and it must stay DISCRIMINATING.
    ///
    /// Both guards above pass trivially if the parse finds nothing, and a verb-anchored scan is
    /// exactly the kind that silently yields zero when wording shifts. Worse, a parse that got
    /// LOOSER would start reporting link relations and event kinds as unregistered codes — so this
    /// pins both ends: the real codes are found, and the six known non-codes are not.
    #[test]
    fn the_fault_verb_parse_is_not_vacuous_and_discriminates() {
        let found = codes_named_by_a_fault_verb();
        // EXACT, NOT A FLOOR — the same correction the registry pin needed today. `>= 6` was true
        // at 6 and true at 12, and the parser was finding 6 because it read only the token
        // immediately after the verb and could not see `faults `404` (`code`)`. A floor cannot
        // catch a systematic omission; it passed happily over HALF the usage sites.
        //
        // The six it missed all named REGISTERED codes, so the used-but-unregistered result was
        // right while the method was incomplete — a number correct for a reason that would not have
        // held if any of those six had been unregistered.
        //
        // 12 -> 10 (#942/#948, 2026-12-13): the two channel-direction codes left the spec, and with
        // them their fault-verb sites.
        const VERB_SITES: usize = 10;
        assert!(
            found.len() == VERB_SITES,
            "{} codes named by a fault verb, expected {VERB_SITES}. {} Either way the two registry \
             checks are computed over this set, so re-derive before trusting them:\n  {found:?}",
            found.len(),
            if found.len() < VERB_SITES {
                "FEWER — EITHER the parse narrowed (a reworded clause, a naming style it cannot \
                 see) and usage sites are going unchecked, OR a usage was legitimately REMOVED by \
                 a spec change. The second is not a bug: confirm the code is gone from the registry \
                 too, then update VERB_SITES. I wrote this branch naming only the first cause and \
                 it was wrong the first time it fired, on #460 retiring `resource-pruned`."
            } else {
                "MORE — either the spec names codes in new places, or the scan has LOOSENED and is \
                 collecting non-codes; check the discrimination assertions below."
            }
        );
        for want in ["cursor-expired", "identity-taken", "revision-mismatch"] {
            assert!(
                found.iter().any(|c| c == want),
                "{want:?} is named by a fault verb in core.lumen but the parse missed it: {found:?}"
            );
        }
        // The six that are NOT problem codes. If the filter loosens, these reappear and the check
        // becomes a noise generator — which is how a gate gets ignored into uselessness.
        for never in ["call-leave", "channel-authenticated", "is-a", "service-desc", "service-doc", "service-meta"] {
            assert!(
                !found.iter().any(|c| c == never),
                "{never:?} was parsed as a problem code. It is not one — it is an event kind, an \
                 authentication basis, a query relation or a link relation. The fault-verb filter \
                 has loosened and this check will now report noise."
            );
        }
    }

    /// THE SECOND PRODUCER MUST ALSO SPEAK THE REGISTRY. The exhaustive-by-execution check over
    /// `BdpError` is complete over that enum and NOT over this subject: `problem_body` builds
    /// Problems directly at eleven call sites and two of its codes are unregistered. I published
    /// the first check calling its vocabulary complete, which was a claim about a population I had
    /// not enumerated.
    #[test]
    fn the_direct_problem_producer_speaks_the_registry() {
        let registry: BTreeSet<String> = problem_codes().into_iter().collect();
        let known: BTreeSet<&str> = DIRECT_CODES_NOT_REGISTERED.iter().map(|(c, _)| *c).collect();
        let bad: BTreeSet<String> = codes_emitted_by_direct_problem_bodies()
            .into_iter()
            .map(|(_, c)| c)
            .filter(|c| !registry.contains(c.as_str()) && !known.contains(c.as_str()))
            .collect();
        assert!(
            bad.is_empty(),
            "code(s) emitted by a direct `problem_body` call that D.9 does not register, and that \
             are not registered here: {bad:?}"
        );
        // The other direction, so a closed gap cannot rot into a false claim.
        let emitted: BTreeSet<String> =
            codes_emitted_by_direct_problem_bodies().into_iter().map(|(_, c)| c).collect();
        for (code, why) in DIRECT_CODES_NOT_REGISTERED {
            assert!(
                emitted.contains(*code) && !registry.contains(*code),
                "DIRECT_CODES_NOT_REGISTERED still lists {code:?}, but it is now registered or no \
                 longer emitted — remove it. ({why})"
            );
        }
    }

    /// THE SCAN IS NOT VACUOUS, and it pins the SITE COUNT, not just the contents — because its
    /// method is a source scan and a literal-form change (a code built dynamically, a reformatted
    /// call) would silently shrink what it sees rather than break it.
    #[test]
    fn the_direct_producer_scan_is_not_vacuous() {
        let sites = codes_emitted_by_direct_problem_bodies();
        // EXACT, for the same reason. This read `>= 10` and the file has since grown to 25 sites,
        // so the floor had stopped measuring anything — it would have passed with fifteen sites
        // deleted.
        // 25 -> 26: `export`'s `where`/`select` refusal became a `problem_body(400, "bad-request")` site,
        // replacing an `unmapped()` (`501`) that `export` does not declare. The code is already in
        // DIRECT_CODES_NOT_REGISTERED, so the move adds a site without adding a divergence.
        // 26 -> 28, AND BOTH NEW SITES CARRY A REGISTERED CODE, which is why
        // `UNREGISTERED_SITES` does not move with them. The bare-id flip (core.lumen#rep: a bare
        // `id` is refused on `create`, the proposal rides `requestedId`) added two refusals the
        // literal scanner can see: `do_put`'s `requestedId`-is-create-only refusal
        // (core.lumen#put) and `do_apply`'s bare-`id`-in-a-`bCreate` refusal. Both are
        // `(400, "invalid-parameter")`.
        //
        // TWO FURTHER REFUSALS THE SAME COMMIT ADDED ARE NOT IN THIS COUNT, and saying so is the
        // point of a pinned population: `do_create`'s `clientProposedId` dual and its
        // unsupported-arm decline both go through `unadvertised()` -> `problem_response()`, which
        // builds the code from a `BdpError` variant rather than a literal. They are emissions this
        // scan structurally cannot see, so this count is 31 of 33 actual refusal sites in the
        // handler file -- a limit of the instrument, not a gap in the change.
        //
        // 28 -> 29: `do_create`'s `authority.scope` input-defense (gastownhall/bdp#510). A bare-word
        // scope has no `Scope` form (#506), so `create` refuses it `(400, "invalid-parameter")` --
        // a REGISTERED code, so `DIRECT_CODES_NOT_REGISTERED` does not move -- rather than store a
        // value it could only echo non-conformantly on a later `get`.
        //
        // 29 -> 31: `do_pull` now reads `from` instead of hardcoding it to `None` (the executed-case
        // binding follow-up). Two literal refusals the scanner sees: a malformed `from` value faults
        // `(400, "invalid-parameter")`, and `after` + `from` supplied together -- mutually exclusive
        // resume points per the then `ReadRequest` -- fault `(400, "malformed-request")`. BOTH codes
        // are REGISTERED (D.8's 400 row names both), so `DIRECT_CODES_NOT_REGISTERED` does not move.
        //
        // 31 -> 32: `do_list` carries `?sort=` (#548/#498). `parse_sort`'s one literal refusal -- a
        // malformed `sort` value -- is `(400, "invalid-parameter")`, REGISTERED, so
        // `DIRECT_CODES_NOT_REGISTERED` does not move. The bad-FIELD refusal rides the scope's `list`
        // through `problem_response(&BdpError)`, not a literal, so the scanner does not see it.
        //
        // 32 -> 33: `query_bool`'s out-of-vocabulary flag value on `do_delete` (delete-RI robustness,
        // #543). `?cascade=`/`?dryRun=` accept only `true`/`false`; any other spelling was read as
        // `false` (the typo `?dryRun=tru` silently committed a preview), so it now refuses `(400,
        // "malformed-request")` -- a REGISTERED code, so `DIRECT_CODES_NOT_REGISTERED` does not move.
        //
        // 33 -> 34: `list` retired for `enumerate`, a channel factory, and the binding now serves
        // `pull` of the channels `enumerate`/`revisions` open (`Server::pull_opened`). ONE literal
        // refusal site the scanner sees, shared by two triggers: `from` on such a pull
        // (the then `ReadRequest`) and an `after` that is not a cursor of that channel
        // (core.lumen#Cursor). Both `(400, "invalid-parameter")`, REGISTERED, so
        // `DIRECT_CODES_NOT_REGISTERED` does not move.
        //
        // 34 -> 33: `transport` became `pull`'s alone, so `refuse_format` (the `(400,
        // "invalid-parameter")` refusal `enumerate`, `revisions` and `export` shared) is gone. A
        // REGISTERED code, so `DIRECT_CODES_NOT_REGISTERED` does not move.
        //
        // 33 -> 34: `intrinsic_not_pinnable`, the 400 for a pinned read or `revisions` of an
        // Intrinsic resource (#695). A REGISTERED code.
        //
        // 34 -> 35: `refuse_reserved_root`, the one literal site for every client write under a
        // reserved root (`sys`, `bdp`) nothing sanctions -- `create`'s `requestedId`, `put`,
        // `patch`, `delete` and each `apply` member (core.lumen#PathString, #925). `(400,
        // "invalid-parameter")`, a REGISTERED code.
        //
        // 35 -> 36 (#942/#948, 2026-12-13): the channel `pull`/`push` handlers left with their
        // routes, and the minted-cursor and sink handlers arrived (not-minted, expired, closed).
        const DIRECT_SITES: usize = 36;
        assert!(
            sites.len() == DIRECT_SITES,
            "the direct-producer scan found {} `problem_body` sites, expected {DIRECT_SITES}. {} \
             The unregistered-code result is computed over this set:\n  {sites:?}",
            sites.len(),
            if sites.len() < DIRECT_SITES {
                "FEWER — the literal form has changed (a status or code built dynamically, a \
                 reformatted call) and sites are going unscanned."
            } else {
                "MORE — new refusal sites were added. Check whether any introduced an unregistered \
                 code before updating DIRECT_SITES."
            }
        );
        // A known-good one, so the scan is proven to reach a REGISTERED code too and is not merely
        // collecting the two it is told to expect.
        assert!(
            sites.iter().any(|(s, c)| *s == 404 && c == "resource-not-found"),
            "the scan missed the 404 `resource-not-found` site, so it is not reading the call sites \
             it claims to: {sites:?}"
        );
    }

    /// EVERY CLOSED-VOCABULARY FIELD MUST BE EMITTABLE. The inverse of the capability case's
    /// question, one layer upstream: that case asks whether a covered op is advertised; this asks
    /// whether the wire could advertise it at all.
    #[test]
    fn every_capability_field_is_emittable() {
        let emittable: BTreeSet<String> = capability_keys_the_wire_can_emit().into_iter().collect();
        let known: BTreeSet<&str> =
            CAPABILITY_FIELDS_THE_WIRE_CANNOT_EMIT.iter().map(|(f, _)| *f).collect();
        let missing: Vec<String> = core_capability_fields()
            .into_iter()
            .filter(|f| !emittable.contains(f.as_str()) && !known.contains(f.as_str()))
            .collect();
        assert!(
            missing.is_empty(),
            "CoreCapabilities field(s) the wire has NO variant for, so no scope can advertise them \
             however correctly it behaves: {missing:?}\n\n`caps_to_wire` is \
             `filter_map(from_trait)`, so a trait capability with no wire variant is silently \
             discarded. Add the variant, or register the gap here."
        );
        // And the register must not outlive its gap.
        for (f, why) in CAPABILITY_FIELDS_THE_WIRE_CANNOT_EMIT {
            assert!(
                !emittable.contains(*f),
                "{f:?} is now emittable, so this entry is a false claim — remove it, and check \
                 whether the scope actually advertises it yet. ({why})"
            );
        }
    }

    /// THE SCAN IS NOT VACUOUS, and it pins the count because its method is a source scan: a
    /// variant renamed some other way would silently shrink what it sees.
    #[test]
    fn the_capability_key_scan_is_not_vacuous() {
        let keys = capability_keys_the_wire_can_emit();
        // The twelve core primitives are the fields of `WireCoreCapabilities` (#487 put call in
        // core, and the rework added push and revisions; `cancel` left with async invocation).
        const WIRE_KEYS: usize = 12;
        assert!(
            keys.len() == WIRE_KEYS,
            "scanned {} `WireCoreCapabilities` fields, expected {WIRE_KEYS}. {} The emittable check is \
             computed over this set:\n  {keys:?}",
            keys.len(),
            if keys.len() < WIRE_KEYS {
                "FEWER — either the scan narrowed (a field named some other way) or fields were \
                 removed. The second is a spec/subject change, not a bug."
            } else {
                "MORE — fields were added. Check whether any closed-vocabulary gap just closed \
                 before updating WIRE_KEYS."
            }
        );
        for want in ["show", "enumerate", "pull", "create", "put", "patch", "delete", "export", "import"] {
            assert!(
                keys.iter().any(|k| k == want),
                "{want:?} is a CoreCapabilities field the wire plainly does emit, but the scan \
                 missed it — the scan is wrong, not the subject: {keys:?}"
            );
        }
    }

    /// No source file cites the spec by LINE NUMBER. Anchors do not rot; line numbers do.
    ///
    /// WHY THIS IS A GUARD AND NOT A STYLE RULE. One unmoved sentence in `core.lumen` — the
    /// selector-advertisement clause — sat at THREE different line numbers across the refs in
    /// flight on one afternoon: 1457 at the commit where a citation of it was written, 1464 on
    /// `main` and on one open PR, 1475 on another. A peer and I straddled it by seven lines in
    /// opposite directions, each of us reading a different ref, and neither of us was careless. A
    /// bare line number is not a citation while branches are in flight; it is a measurement of
    /// where a sentence happened to be when someone looked.
    ///
    /// THE SWEEP THAT PRECEDED THIS converted 109 occurrences across 9 files, and the damage was
    /// not evenly spread. TWENTY-FIVE were defective, in four groups, each read at every site:
    ///   12  at core.lumen line 1457, which is a bare `}` in a different section than the rule
    ///       (spelled out longhand here because this guard reads the file it lives in and has no
    ///       self-exemption — it failed on this very paragraph when the citation form was written
    ///       out, which is the cheapest possible proof that it covers the gate's own sources)
    ///    5  D.9-claimed but pointing into D.8 (`:2117` x4, `:2094` x1) — D.9's block moved down
    ///       as D.8 grew, and one of these said "D.9 is pasted from :2117-2123" in as many words
    ///    3  at `:2071`, which is D.7's `415` prose, while their own sentence said "D.8's 400 line"
    ///    5  at `:2076-2083`, one line above the `D.8` header they named (the range still overlaps
    ///       D.8, so these were stale rather than wrong-target)
    /// So 20 pointed at the wrong place and 5 were off by one. In every single one the PROSE was
    /// right and only the coordinate had rotted — which is why the prose is what a citation
    /// should carry, and why the three groups could be repointed at all.
    ///
    /// TWO THINGS THIS GUARD DOES NOT COVER, both measured rather than assumed:
    ///
    /// 1. THE BARE SPACE-FORM AND OCCURRENCE-CENSUSES. The parenthesised cite `(:NNNN)` — the
    ///    third spelling an earlier revision of this comment called unswept and out of scope — IS
    ///    now caught: `(:` anchors it, and nothing legitimate opens a parenthesis straight onto a
    ///    colon-number. A port is `host:8080`, a JSON status is `"status":422`, a cross-file ref is
    ///    `server.rs:1180`, a subject-source line is `lib.rs:1053` — the `(` in front is what tells
    ///    a reader (and the pattern) that a `(:NNNN)` meant the SPEC and rots like the others did.
    ///    What stays out of scope, deliberately: (a) the bare SPACE-form ` :NNNN` with no `(`,
    ///    `core.lumen` or `D.N` in front — a hand-written one still escapes, as it always has, and
    ///    that residue is recorded, not hidden; (b) the OCCURRENCE-CENSUS, which counts where a
    ///    phrase lands across several `core.lumen` lines (`primitive` at 993/1573/1615; "fixed by
    ///    shrinking" four times). A census cannot be anchored without losing its count, so by
    ///    convention it is written as a PLAIN line-list — `(core.lumen lines 993, 1573, 1615)`,
    ///    no `:` cite-glyph — which is not the single-cite form `(:NNNN)` the pattern keys on. The
    ///    price of not eating the censuses is that the space-form escapes; that trade is the reason
    ///    the pattern is `(:`-anchored and not a bare `:NNNN`.
    /// 2. WHETHER AN ANCHOR NAMES THE RIGHT SECTION. This is a syntactic check over citation
    ///    FORM, not a verification of target. My own sweep proves the gap: its rule was "use the
    ///    appendix enclosing the cited line", which faithfully reproduced wherever a number had
    ///    DRIFTED TO — it would have baked `D.8` into all five D.9 citations had their prose not
    ///    named D.9 out loud. An anchor pointing at the wrong section is as wrong as a stale line
    ///    number; it is merely wrong in a way a reader can see, instead of sliding onto a `}`.
    #[test]
    fn no_source_cites_the_spec_by_line_number() {
        fn rs_files(dir: &std::path::Path, out: &mut Vec<std::path::PathBuf>) {
            let Ok(entries) = std::fs::read_dir(dir) else { return };
            for e in entries.flatten() {
                let p = e.path();
                if p.is_dir() {
                    // `target/` holds generated and vendored sources that are not ours to cite in.
                    if p.file_name().is_some_and(|n| n == "target") {
                        continue;
                    }
                    rs_files(&p, out);
                } else if p.extension().is_some_and(|x| x == "rs") {
                    out.push(p);
                }
            }
        }

        // WALKED, NOT LISTED. A hand-written file table is a census, and a new file carrying a
        // fresh line citation would simply not be in it — the guard would pass by not looking.
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut files = Vec::new();
        rs_files(&root, &mut files);

        let mut offenders: Vec<String> = Vec::new();
        let mut anchors = 0usize;
        for f in &files {
            let Ok(src) = std::fs::read_to_string(f) else { continue };
            let name = f.file_name().unwrap_or_default().to_string_lossy().to_string();
            anchors += src.matches("core.lumen#").count();
            for (i, line) in src.lines().enumerate() {
                for (pat, len) in [
                    ("core.lumen:", 11usize),
                    // THE APPENDIX-LABEL CENSUS, CLOSED. `D.8:`/`D.9:` were the two labels that
                    // happened to carry a stale cite the afternoon this guard was written; a
                    // `D.7:NNNN` or `D.10:NNNN` would have slipped straight through. D.6/D.7/D.10
                    // match nothing in the tree today — they are here so the census is of the
                    // appendix, not of the two rows that once rotted.
                    ("D.6:", 4),
                    ("D.7:", 4),
                    ("D.8:", 4),
                    ("D.9:", 4),
                    ("D.10:", 5),
                    // THE PARENTHESISED CITE `(:NNNN)` — see caveat 1. Anchored on `(:` so it
                    // cannot eat a port (`host:8080`), a JSON status (`"status":422`), a cross-file
                    // ref (`server.rs:1180`) or a subject-source line (`lib.rs:1053`): none of those
                    // open a parenthesis onto a colon-number. An occurrence-census writes a plain
                    // line-list and so is not in this form.
                    ("(:", 2),
                ] {
                    let mut from = 0;
                    while let Some(at) = line[from..].find(pat) {
                        let at = from + at;
                        let rest = &line[at + len..];
                        if rest.starts_with(|c: char| c.is_ascii_digit()) {
                            offenders.push(format!("{name}:{} -> {}", i + 1, line.trim()));
                        }
                        from = at + len;
                    }
                }
            }
        }

        // NOT VACUOUS, in both directions: the walk must have reached real sources, and those
        // sources must actually carry anchor-form citations. A broken root path would otherwise
        // make this test pass by scanning nothing, which is the failure it is easiest to ship.
        assert!(
            files.len() >= 9,
            "the walk found only {} .rs file(s) under {:?} — it is not reaching the sources, so a \
             pass here means nothing",
            files.len(),
            root
        );
        assert!(
            anchors >= 50,
            "found only {anchors} `core.lumen#` anchor citations across {} files; the sweep left \
             over 100, so either the walk is reading the wrong tree or the citations were removed \
             rather than converted",
            files.len()
        );
        assert!(
            offenders.is_empty(),
            "{} source citation(s) name the spec by LINE NUMBER:\n  {}\nCite the anchor instead — \
             `core.lumen#<Section>` for a type section, or the appendix label (`D.8`) for a line \
             inside one. Line numbers move with every edit above them; the same clause sat at \
             1457, 1464 and 1475 on three refs in one afternoon.",
            offenders.len(),
            offenders.join("\n  ")
        );
    }

    /// COMPANION to `no_source_cites_the_spec_by_line_number`, closing the gap that guard names in
    /// its own second caveat: FORM is not TARGET. A `#listCondition-1288` has the anchor
    /// form, so the form guard waves it through — yet it names no section: the
    /// `-1288` is a line number welded onto a real slug, the exact rot the sweep set out to kill,
    /// wearing the anchor's clothes. An anchor at the wrong target is as wrong as a stale line
    /// number; it is merely wrong where a reader can see it.
    ///
    /// RESOLUTION, NOT FORM. The valid anchor set is the `## <slug>` headings of `core.lumen` (the
    /// SpecBead output-slug convention) PLUS the `/// id: <slug>` metadata anchors — the stable-id
    /// model, now adopted for the appendix status rows (D.8) that have no heading of their own.
    /// Every `core.lumen#<slug>` a source carries must name one of them; the check is unchanged,
    /// only the valid names now come from both the headings and the id set.
    ///
    /// WHICH SITE CARRIES THE ANCHOR: the citation that ASSERTS or defines a rule (the membership
    /// test, the existence of a 415 row), not an incidental mention of it ("as D.8's 422 row
    /// says"). Anchoring every mention churns prose for no resolution gain; the asserting site is
    /// the one a reader follows to the rule.
    ///
    /// SCOPE is the conformance `.rs` sources, exactly as the form guard's. A spec-internal
    /// cross-reference between `.lumen` files (lumendoc's `[[...]]` links) is lumendoc's resolver
    /// to check, not this gate's.
    ///
    /// NOT A WHITELIST. The valid set is DERIVED from `core.lumen` on every run, so a renamed or
    /// deleted section invalidates every citation of it the same run — a hand-kept allow-list
    /// would instead keep vouching for a name the spec had dropped.
    #[test]
    fn every_anchor_citation_resolves_to_a_core_lumen_section() {
        fn rs_files(dir: &std::path::Path, out: &mut Vec<std::path::PathBuf>) {
            let Ok(entries) = std::fs::read_dir(dir) else { return };
            for e in entries.flatten() {
                let p = e.path();
                if p.is_dir() {
                    if p.file_name().is_some_and(|n| n == "target") {
                        continue;
                    }
                    rs_files(&p, out);
                } else if p.extension().is_some_and(|x| x == "rs") {
                    out.push(p);
                }
            }
        }

        // The valid anchor set: each ATX (`#`..`######`) heading's `## <slug>`, PLUS each
        // `/// id: <slug>` metadata anchor (the appendix status rows carry these). Both are what a
        // `core.lumen#` cite resolves against. DERIVED, never listed: a dropped section or id drops
        // out of the set the same run a citation of it goes stale.
        let sections: std::collections::HashSet<&str> = CORE_LUMEN
            .lines()
            .filter_map(|l| {
                let t = l.trim_start();
                // `/// id: <slug>` metadata anchor — minted so an appendix cite resolves to a row
                // the way a main-text cite resolves to a `## <section>`. The `/// -skip` generator
                // fix keeps these out of the rendered core.md: anchors in source, invisible in doc.
                if let Some(rest) = t.strip_prefix("/// id:") {
                    return rest.split_whitespace().next();
                }
                // ATX `## <slug>` heading. A heading is `#`+ then whitespace; prose mid-word is not.
                let after_hashes = t.trim_start_matches('#');
                if after_hashes == t || !after_hashes.starts_with(char::is_whitespace) {
                    return None;
                }
                after_hashes.split_whitespace().next()
            })
            .collect();

        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut files = Vec::new();
        rs_files(&root, &mut files);

        let mut seen = 0usize;
        let mut offenders: Vec<String> = Vec::new();
        for f in &files {
            let Ok(src) = std::fs::read_to_string(f) else { continue };
            let name = f.file_name().unwrap_or_default().to_string_lossy().to_string();
            for (i, line) in src.lines().enumerate() {
                let mut from = 0;
                while let Some(rel) = line[from..].find("core.lumen#") {
                    let at = from + rel + "core.lumen#".len();
                    // The slug is the maximal run of anchor-slug chars; a trailing `.` is sentence
                    // punctuation and is dropped (`#export.` → `export`). A line-number tail is NOT
                    // punctuation: `#listCondition-1288` keeps its `-1288` and so fails to resolve.
                    let raw: String = line[at..]
                        .chars()
                        .take_while(|c| {
                            c.is_ascii_alphanumeric() || *c == '_' || *c == '-' || *c == '.'
                        })
                        .collect();
                    let slug = raw.trim_end_matches('.');
                    if !slug.is_empty() {
                        seen += 1;
                        if !sections.contains(slug) {
                            offenders.push(format!(
                                "{name}:{} -> core.lumen#{slug}   {}",
                                i + 1,
                                line.trim()
                            ));
                        }
                    }
                    from = at;
                }
            }
        }

        // NOT VACUOUS in three directions, each measured: the spec parsed to a real section set,
        // the walk reached real sources, and those sources actually carried anchors to resolve.
        // Any one failing silently would let this pass by resolving nothing against nothing.
        assert!(
            sections.len() >= 50,
            "parsed only {} `##` section + `/// id:` anchors from core.lumen — the anchor scan is \
             broken, so resolution here would pass by having nothing to resolve against",
            sections.len()
        );
        assert!(
            files.len() >= 9,
            "the walk found only {} .rs file(s) under {:?} — it is not reaching the sources",
            files.len(),
            root
        );
        assert!(
            seen >= 50,
            "examined only {seen} `core.lumen#` anchor(s) — the walk or the slug scan is wrong, so \
             a pass here means nothing"
        );
        assert!(
            offenders.is_empty(),
            "{} source citation(s) name a `core.lumen#` anchor that resolves to NO `##` section or \
             `/// id:` anchor of core.lumen:\n  {}\nThe anchor FORM is right but the TARGET is not one \
             — a renamed section, a missing appendix id, or a line number welded onto a slug \
             (`#listCondition-1288`). Cite an existing `## <section>` or `/// id:`; the valid set is \
             derived from core.lumen on every run.",
            offenders.len(),
            offenders.join("\n  ")
        );
    }


    // ---- #637: the request-path cross-check ---------------------------------
    //
    // THE WITNESS THE GATE WAS NOT CONSULTING. The denominator is keyed by `operationId` (+ fault
    // `status`), and the wire cases hardcode request URLs that match this subject's own routing.
    // Both halves are authored in-house, so they corroborate EACH OTHER: they cannot distinguish
    // "serves at the path the spec declares" from "serves at some other path both halves happen to
    // share". The catalog's `paths` KEYS are the only independent statement of where an operation
    // lives, and until #637 nothing read them — `denominator()` walked `paths.values()`.
    //
    // What follows is ONE-SIDED on purpose: subject-versus-generated-catalog. The other side
    // (generated-versus-normative paths) is structurally unavailable today — the `/// openapi =`
    // annotations carry `pathItem`, a CATEGORY (`resource`, `channel`, `scope`), never a literal
    // path, and the literals live only in the generator script. Making the catalog's paths
    // checkable against core.lumen needs a spec pass promoting path literals into the annotations;
    // that is captured on #637 as separate work and deliberately not attempted here. So a WRONG
    // path that the generator and the subject both implement stays green: this check binds the
    // subject to the catalog, not the catalog to the spec.

    /// What the SUBJECT serves at a (method, request path): one of the catalog's primitives (with
    /// the id its router extracted), one of the subject's own non-primitive routes, or nothing.
    #[derive(Debug, Clone, PartialEq, Eq)]
    enum Serving {
        Primitive(&'static str, Option<String>),
        SubjectOwn,
        NotARoute,
    }

    /// Ask the subject's router what it serves at `(method, path)`.
    ///
    /// THE MATCH IS EXHAUSTIVE ON PURPOSE — there is no `_` arm. A new `Route` variant then fails to
    /// COMPILE here, which forces whoever adds a route to say whether it is a catalog primitive, the
    /// subject's own surface, or not a route at all. A wildcard would answer that question for them,
    /// with the one answer that makes this check blind to the route they just added: a field left
    /// out is not a field protected, and `_ =>` is a wrong answer rather than a gap.
    ///
    /// WHITE-BOX, AND THAT IS THE POINT. `tests/gate.rs` is black-box and must stay so; this is a
    /// CAUSE-level check in the same idiom as the `SERVER_RS`/`WIRE_RS` scans — the wire cases can
    /// only observe the route that resulted, never which path produced it, so the binding between a
    /// path and an operation is not reachable from a response. The subject's own sources are
    /// already live dependencies of this crate for exactly that reason. The `route` dependency is
    /// `#[cfg(test)]`-only, so the LIBRARY stays pure.
    fn serving(method: &str, path: &str) -> Serving {
        use bdp_protocol::route::{parse_raw, Route};
        let decoded = bdp_protocol::http::pct_decode(path);
        let (route, _style) = parse_raw(method, path, &decoded);
        match route {
            Route::ScopeCreate => Serving::Primitive("create", None),
            Route::ScopeEnumerate => Serving::Primitive("enumerate", None),
            Route::StreamEnumerate(id) => Serving::Primitive("enumerate", Some(id)),
            Route::ScopeImport => Serving::Primitive("import", None),
            Route::ScopeExport => Serving::Primitive("export", None),
            Route::Pull(id) => Serving::Primitive("pull", Some(id)),
            Route::Push(id) => Serving::Primitive("push", Some(id)),
            Route::Call(id) => Serving::Primitive("call", Some(id)),
            Route::Revisions(id) => Serving::Primitive("revisions", Some(id)),
            Route::Get(id) => Serving::Primitive("show", Some(id)),
            Route::Put(id) => Serving::Primitive("put", Some(id)),
            Route::Patch(id) => Serving::Primitive("patch", Some(id)),
            Route::Delete(id) => Serving::Primitive("delete", Some(id)),
            // The subject's own surface: the catalog binds no operation at any of these.
            Route::ScopeApply
            | Route::ScopeEval
            | Route::ScopeCapabilities
            | Route::ServiceDescriptor
            | Route::ScopeResolveAlias => Serving::SubjectOwn,
            // Defined REFUSALS, not routes. Each answers a 404 by design (the fence split
            // succeeded and named nothing, or the id left of the fence is ill-formed), so neither
            // serves an operation anywhere and neither belongs in a register of served routes.
            Route::UnknownAction | Route::InvalidFencedId | Route::Unroutable => Serving::NotARoute,
        }
    }

    /// The SHAPE the subject served a request at: the request path with the id the router extracted
    /// replaced by `{}`, so a concrete path can be compared with a declared template.
    ///
    /// The shape is computed from the ROUTER'S OWN ANSWER, not from how the candidate was spelled,
    /// and that is what keeps the check honest in both directions. `GET /note-1:revisions` is an
    /// ordinary `get` of an id that happens to contain a colon (route.rs pins that: a `:` is an id
    /// character now), and `GET /export` is a `get` of a resource called `export`. Judged by
    /// spelling, both look like an operation served at an undeclared path; judged by the id the
    /// router extracted, both are instances of the declared `/{id}` and neither is a divergence.
    fn served_shape(path: &str, id: Option<&String>) -> Option<String> {
        let Some(id) = id else { return Some(path.to_string()) };
        if id.is_empty() {
            return Some(path.to_string());
        }
        let at = path.find(id.as_str())?;
        Some(format!("{}{{}}{}", &path[..at], &path[at + id.len()..]))
    }

    /// Every action word the candidate space exercises: the fence actions the catalog itself uses,
    /// every primitive name, this subject's own verbs, and a decoy that is none of them.
    ///
    /// Derived from the catalog rather than hand-listed, so a new fenced action in the spec enters
    /// the space without anyone remembering to add it here.
    fn action_words(declared: &[DeclaredRoute]) -> Vec<String> {
        let mut out: Vec<String> = Vec::new();
        let mut push = |w: &str| {
            if !out.iter().any(|s| s == w) {
                out.push(w.to_string());
            }
        };
        for r in declared {
            for seg in r.path.split('/') {
                if !seg.is_empty() && !seg.starts_with('{') && seg != "-" {
                    push(seg);
                }
            }
            push(&r.op);
        }
        for p in CORE_PRIMITIVES {
            push(p);
        }
        // The subject's own verbs, so the enumeration REACHES its extra surface instead of leaving
        // the register to be checked only against itself.
        // and the roots it mints cursors and sinks under (#942/#948), so a minted-URL route is in
        // the space even when a mutated catalog no longer names its root.
        for w in ["apply", "eval", "resolve-alias", "capabilities", "cursors", "sinks"] {
            push(w);
        }
        // A word that is in no vocabulary, so the space contains paths that must route NOWHERE.
        push("no-such-action");
        out
    }

    /// The candidate request space: every (method, path) the subject's routing grammar can
    /// distinguish in the families the declared paths live in.
    ///
    /// EXHAUSTIVE OVER THE GRAMMAR, NOT OVER ALL STRINGS, and the limit is worth naming. The space
    /// crosses all eight OpenAPI methods with every action word above, in each of the shape
    /// families the conventions have ever used: the 0.2.3 action fence at the scope root and on a
    /// resource, the bare resource path, the bare scope root, the RETIRED sub-path form
    /// (`/{id}/pull`), the RETIRED custom-method form (`/{id}:pull`, `/:apply`), a bare action word
    /// as an id, and the reserved `/sys/` root. Those are the spellings a route divergence has
    /// actually taken here — the `pull` fence (#634) and the `push` fence (#649) are both moves
    /// WITHIN this space. What the space does NOT contain is a path shape outside the families, for
    /// example a versioned prefix (`/v2/{id}/-/pull`) or a multi-segment action; a divergence that
    /// invented one of those would be caught by the DECLARED direction (the catalog's path would
    /// stop routing) but not by the undeclared direction.
    fn candidate_requests(declared: &[DeclaredRoute]) -> Vec<(String, String)> {
        const METHODS: [&str; 8] =
            ["GET", "PUT", "POST", "PATCH", "DELETE", "HEAD", "OPTIONS", "TRACE"];
        let mut out: Vec<(String, String)> = Vec::new();
        for m in METHODS {
            out.push((m.to_string(), "/".to_string()));
            out.push((m.to_string(), format!("/{PATH_WITNESS_ID}")));
            for a in action_words(declared) {
                for path in [
                    format!("/-/{a}"),              // the fence at the scope root
                    format!("/{PATH_WITNESS_ID}/-/{a}"), // the fence on a resource
                    format!("/{PATH_WITNESS_ID}/{a}"),   // the retired sub-path form
                    format!("/{PATH_WITNESS_ID}:{a}"),   // the retired custom-method form
                    format!("/:{a}"),               // the custom-method form at the scope root
                    format!("/{a}"),                // the action word used as a bare id
                    format!("/sys/{a}"),            // the reserved system root
                    format!("/sys/{a}/{PATH_WITNESS_ID}"), // a token minted under it (#942)
                ] {
                    out.push((m.to_string(), path));
                }
            }
        }
        out
    }

    /// Declared routes the subject does NOT serve at the declared path — the first direction.
    ///
    /// Takes `declared` as a PARAMETER rather than calling [`declared_routes`], which is what lets
    /// the mutant arms below drive a deliberately diverged catalog through the real comparison. A
    /// check whose input cannot be varied can only be observed passing.
    fn declared_paths_the_subject_does_not_serve(declared: &[DeclaredRoute]) -> Vec<String> {
        let mut out = Vec::new();
        for r in declared {
            let path = r.render(PATH_WITNESS_ID);
            match serving(&r.method, &path) {
                Serving::Primitive(op, _) if op == r.op => {}
                other => out.push(format!(
                    "the catalog declares `{}` at `{} {}` (as `{} {}`), but the subject serves \
                     {:?} there",
                    r.op, r.method, r.path, r.method, path, other
                )),
            }
        }
        out
    }

    /// Primitives the subject serves at a path the catalog does not declare for them, and subject
    /// routes outside both the catalog and the register — the second direction.
    ///
    /// `declared` and `register` are both PARAMETERS, so each arm can be driven against a mutated
    /// input: an operation whose declaration is removed or repointed must red here, and so must a
    /// subject route whose register entry is missing.
    fn undeclared_servings(
        declared: &[DeclaredRoute],
        register: &[(&str, &str, &str)],
    ) -> Vec<String> {
        let mut out: Vec<String> = Vec::new();
        for (method, path) in candidate_requests(declared) {
            let s = serving(&method, &path);
            let (op, id) = match &s {
                Serving::Primitive(op, id) => (*op, id.as_ref()),
                Serving::SubjectOwn => {
                    let shape = served_shape(&path, None).expect("no id to find");
                    if !register.iter().any(|(m, p, _)| *m == method && *p == shape) {
                        out.push(format!(
                            "the subject serves its own route at `{method} {shape}`, which the \
                             catalog declares for no operation and the register does not name"
                        ));
                    }
                    continue;
                }
                Serving::NotARoute => continue,
            };
            let Some(shape) = served_shape(&path, id) else {
                out.push(format!(
                    "`{method} {path}` routed to `{op}` with an id (`{id:?}`) that is not a \
                     substring of the request path — `served_shape` cannot compare it, so this \
                     candidate is UNMEASURED rather than clean"
                ));
                continue;
            };
            let Some(d) = declared.iter().find(|r| r.op == op) else {
                out.push(format!(
                    "the subject serves `{op}` at `{method} {shape}`, but the catalog declares \
                     `{op}` at no path at all"
                ));
                continue;
            };
            let second_form = PRIMITIVE_FORMS_THE_CATALOG_DOES_NOT_DECLARE
                .iter()
                .any(|(o, m, sh, _)| *o == op && *m == method && *sh == shape);
            if (d.method != method || d.shape() != shape) && !second_form {
                out.push(format!(
                    "the subject serves `{op}` at `{method} {shape}`, but the catalog declares it \
                     at `{} {}`",
                    d.method, d.path
                ));
            }
        }
        out.sort();
        out.dedup();
        out
    }

    /// THE PARSE MUST NOT BE VACUOUS. Every check below is clean if `declared_routes()` returns
    /// nothing or returns paths it never really read: an empty set has no path to disagree with,
    /// and a parse that lost the fence would compare two uniformly wrong shapes and agree with
    /// itself. So the FORM is asserted directly.
    #[test]
    fn the_declared_route_parse_reaches_every_primitive() {
        let routes = declared_routes();
        for op in CORE_PRIMITIVES {
            let found: Vec<&DeclaredRoute> = routes.iter().filter(|r| r.op == op).collect();
            assert_eq!(
                found.len(),
                1,
                "the catalog declares `{op}` at {} route(s); the path cross-check reads one route \
                 per operation, so two declarations or none makes it meaningless for `{op}`: {:?}",
                found.len(),
                found
            );
        }
        assert_eq!(
            routes.len(),
            CORE_PRIMITIVES.len(),
            "the catalog declares {} route(s) for {} primitives — a route for something else is \
             either a new operation (which belongs in the denominator too) or a parse that is \
             reading the wrong object: {:?}",
            routes.len(),
            CORE_PRIMITIVES.len(),
            routes
        );
        for r in &routes {
            assert!(
                r.path.starts_with('/'),
                "`{}` is declared at `{}`, which is not an absolute path — the path KEY is not \
                 being read",
                r.op,
                r.path
            );
            assert_eq!(
                r.method,
                r.method.to_ascii_uppercase(),
                "`{}`'s method is not uppercased; the subject's router matches the request-line \
                 spelling, so the comparison would be between two vocabularies",
                r.op
            );
            assert!(
                r.path.matches('{').count() <= 1,
                "`{}` is declared at `{}`, which has more than one parameter — `render` fills one \
                 slot and the shape comparison assumes one id, so this needs reading, not \
                 defaulting",
                r.op,
                r.path
            );
        }
        // AND IT MUST READ THE FORM, not just a string. The catalog uses three distinct families
        // and they are the distinctions a route divergence moves between: a bare parameterised
        // resource path, a fenced path with NO parameter, and a fenced path WITH one. If the parse
        // dropped the fence or the parameter, one of these would collapse into another.
        let shapes: Vec<(String, String, String)> = routes
            .iter()
            .map(|r| (r.op.clone(), r.method.clone(), r.shape()))
            .collect();
        let shape_of = |op: &str| {
            shapes
                .iter()
                .find(|(o, _, _)| o == op)
                .map(|(_, m, s)| format!("{m} {s}"))
                .unwrap_or_default()
        };
        assert_eq!(shape_of("show"), "GET /{}", "the bare parameterised resource family");
        assert_eq!(shape_of("create"), "POST /-/create", "the fenced scope family, no parameter");
        assert_eq!(shape_of("revisions"), "GET /{}/-/revisions", "the fenced resource family, parameterised");
        // #942/#948: a cursor and a sink are minted URLs, written in the catalog under `sys/`.
        assert_eq!(shape_of("pull"), "GET /sys/cursors/{}", "the minted-cursor family");
        assert_eq!(shape_of("push"), "POST /sys/sinks/{}", "the minted-sink family");
        // `render` must put the id in the slot rather than returning the template.
        let pull = declared_route("pull").expect("pull is declared");
        assert_eq!(pull.render("abc"), "/sys/cursors/abc");
        assert_eq!(declared_route("create").expect("create is declared").render("abc"), "/-/create");
    }

    /// THE CANDIDATE SPACE MUST NOT BE VACUOUS. `undeclared_servings` is clean if the space it
    /// walks reaches nothing — a check that passes because it matched nothing is the failure mode
    /// this crate keeps re-learning. So the space is asserted to REACH the whole routing table: all
    /// twelve primitives and every one of the subject's own routes.
    #[test]
    fn the_candidate_request_space_reaches_the_whole_routing_table() {
        let declared = declared_routes();
        let candidates = candidate_requests(&declared);
        assert!(
            candidates.len() > 500,
            "the candidate space is {} request(s) — too small to be the eight-method cross of the \
             action vocabulary with seven shape families",
            candidates.len()
        );
        let mut reached: BTreeSet<&str> = BTreeSet::new();
        let mut own = 0usize;
        for (m, p) in &candidates {
            match serving(m, p) {
                Serving::Primitive(op, _) => {
                    reached.insert(op);
                }
                Serving::SubjectOwn => own += 1,
                Serving::NotARoute => {}
            }
        }
        let want: BTreeSet<&str> = CORE_PRIMITIVES.into_iter().collect();
        assert_eq!(
            reached, want,
            "the candidate space reaches {} of the 12 primitives. A primitive the space never \
             routes to is a primitive whose path this check does not measure at all",
            reached.len()
        );
        assert_eq!(
            own,
            SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE.len(),
            "the space reaches {own} of the subject's own route(s) but the register names {} — if \
             the space cannot reach a registered route, the register is checked only against \
             itself",
            SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE.len()
        );
    }

    /// DIRECTION ONE: every operation the catalog declares is served by the subject AT THE DECLARED
    /// PATH. This is the row #637 asks for — the gate consulted the `paths` block for the
    /// denominator and never for a request path.
    #[test]
    fn the_subject_serves_every_declared_path() {
        let diverged = declared_paths_the_subject_does_not_serve(&declared_routes());
        assert!(
            diverged.is_empty(),
            "{} operation(s) are not served at the path the catalog declares:\n  {}\n\nEither the \
             subject routes the operation somewhere else, or the catalog moved its path. Both \
             halves of this repo author their own URLs and agree with each other, so only the \
             catalog can tell you which.",
            diverged.len(),
            diverged.join("\n  ")
        );
    }

    /// DIRECTION TWO: the subject serves NO primitive at a path the catalog does not declare for
    /// it, and no route of its own outside the register.
    ///
    /// The directions are not redundant. One catches an operation that moved AWAY from its declared
    /// path; this one catches an operation served at a SECOND path as well, which the first cannot
    /// see because the declared path still answers.
    #[test]
    fn the_subject_serves_no_primitive_at_an_undeclared_path() {
        let extra = undeclared_servings(
            &declared_routes(),
            SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE,
        );
        assert!(
            extra.is_empty(),
            "{} route(s) the subject serves are not what the catalog declares there:\n  {}",
            extra.len(),
            extra.join("\n  ")
        );
    }

    /// THE REGISTER'S STALE ARM. An entry whose route the subject no longer serves is a claim about
    /// a surface that is gone, and an entry that has BECOME a catalog primitive is worse: it would
    /// hold the path exempt from the very cross-check it now belongs to.
    #[test]
    fn the_subject_route_register_names_only_live_subject_routes() {
        for (method, shape, _why) in SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE {
            let path = shape.replace("{}", PATH_WITNESS_ID);
            match serving(method, &path) {
                Serving::SubjectOwn => {}
                Serving::NotARoute => panic!(
                    "the register names `{method} {shape}` as a route the subject serves, but the \
                     subject does not route it at all — the entry outlived the surface it describes"
                ),
                Serving::Primitive(op, _) => panic!(
                    "the register names `{method} {shape}` as outside the catalog, but the subject \
                     now serves the primitive `{op}` there — a registered entry must never exempt a \
                     declared operation's path from the cross-check"
                ),
            }
        }
    }

    /// THE CROSS-CHECK MUST RED ON THE DEFECT CLASS, not merely pass on a clean tree. Each arm
    /// drives the real comparison against a mutated catalog — the plausible wrong way, which is the
    /// spelling this repo's own route divergences have actually taken.
    #[test]
    fn the_cross_check_reds_on_a_declared_path_the_subject_does_not_serve() {
        // The pre-#634 declaration of `pull`: the catalog said bare `GET /{channel}` while the
        // subject served the fence. That divergence was live and green, and it surfaced only
        // because an obligation COUNT moved. Re-stated as a mutation of the input rather than
        // re-derived from history: the merged fence is on main and does not reproduce.
        let mut mutated = declared_routes();
        let pull = mutated.iter_mut().find(|r| r.op == "pull").expect("pull is declared");
        pull.path = "/{channel}".to_string();
        let diverged = declared_paths_the_subject_does_not_serve(&mutated);
        assert!(
            diverged.iter().any(|d| d.contains("`pull`")),
            "a catalog declaring `pull` at the bare resource path must red, naming pull; got {diverged:?}"
        );

        // A method move is the other half of a route and must red the same way.
        let mut mutated = declared_routes();
        let create = mutated.iter_mut().find(|r| r.op == "create").expect("create is declared");
        create.method = "GET".to_string();
        assert!(
            declared_paths_the_subject_does_not_serve(&mutated)
                .iter()
                .any(|d| d.contains("`create`")),
            "a catalog declaring `create` at GET must red: the path is only half of a route"
        );
    }

    #[test]
    fn the_cross_check_reds_on_a_primitive_served_at_an_undeclared_path() {
        // THE NEGATIVE DIRECTION, demonstrated. Repoint the catalog's `push` at the bare channel
        // path: the subject still serves push behind the fence, which is now a path the catalog
        // declares for no operation.
        let mut mutated = declared_routes();
        let push = mutated.iter_mut().find(|r| r.op == "push").expect("push is declared");
        push.path = "/{channel}".to_string();
        let extra = undeclared_servings(&mutated, SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE);
        assert!(
            extra.iter().any(|e| e.contains("`push`") && e.contains("/sys/sinks/")),
            "a subject serving push behind a fence the catalog no longer declares must red, naming \
             push and the path it served at; got {extra:?}"
        );

        // And an operation the catalog declares NOWHERE while the subject still answers it — the
        // "served at an undeclared path" arm in its strongest form.
        let without_revisions: Vec<DeclaredRoute> =
            declared_routes().into_iter().filter(|r| r.op != "revisions").collect();
        assert!(
            undeclared_servings(&without_revisions, SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE)
                .iter()
                .any(|e| e.contains("`revisions`") && e.contains("no path at all")),
            "an operation the subject serves and the catalog declares nowhere must red"
        );
    }

    #[test]
    fn the_cross_check_reds_on_an_unregistered_subject_route() {
        // THE REGISTER'S OTHER ARM: with the register empty, the subject's own five routes are
        // unaccounted for and must each red. An empty result here would mean the register is
        // suppressing rather than accounting.
        let unregistered = undeclared_servings(&declared_routes(), &[]);
        // Counted over the register's OWN arm only. Totalling every line would couple this
        // population claim to any unrelated primitive divergence in the tree, which would red here
        // for a reason this test is not about.
        let own: Vec<&String> =
            unregistered.iter().filter(|u| u.contains("its own route")).collect();
        assert_eq!(
            own.len(),
            SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE.len(),
            "with no register, every route the subject serves outside the catalog must be named; \
             got {own:?}"
        );
        for (method, shape, _why) in SUBJECT_ROUTES_THE_CATALOG_DOES_NOT_DECLARE {
            assert!(
                unregistered.iter().any(|u| u.contains(&format!("`{method} {shape}`"))),
                "`{method} {shape}` is registered but an empty register does not name it — the \
                 entry is not what is holding it out of the result"
            );
        }
    }

}
