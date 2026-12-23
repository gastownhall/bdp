//! The stdlib `reflect` conformance lane (RC4) — a SEPARATE callables lane, NOT a tier-1 extension.
//!
//! RC6 replaces this operation with Protocol discovery. Keep the RC4 compatibility
//! lane on the last pre-removal source and catalog at 7b0c7c07. Its results
//! do not qualify RC6. Test current Stdlib membership separately below.
//!
//! WHY SEPARATE. `reflect` is a stdlib CALLABLE that rides core `call` with NO new wire (stdlib.lumen
//! §3.6). It has no HTTP status of its own, so it is invisible to the tier-1 (op,status) denominator
//! and to the core obligation ledger (which reads `core.lumen`). Folding it into tier-1 would break
//! core/pack separation and the core-revision-stamp's pack-invariance (Lydia, 2026-12-06). So this
//! lane mirrors core's TWO axes over stdlib sources instead:
//!
//!   SURFACE  — [`callable_denominator`] derives a member-shape row set from the generated
//!              `stdlib.callables.json`, pinned by [`expected_reflect_surface`] (7 rows). This is
//!              the analogue of core `denominator()`; a catalog drift reds [`surface_matches_pin`].
//!   LEDGER   — `reflect`'s obligations, keyed by their stable REQUIREMENT IDs in the pre-RC6 literate
//!              stdlib (`reflect-*`), registered in [`REFLECT_OBLIGATIONS`] and anchored by
//!              [`obligations_are_anchored`]: a registered id that is renamed or removed in source
//!              leaves the parsed id-set and REDS. The CASES (not the surface rows) witness the
//!              Behavioural obligations — bound by id in [`REFLECT_CASE_BINDINGS`].
//!
//! ID-KEYED, NOT TEXT-KEYED (gastownhall/bdp#785). The literate stdlib
//! (`specs/src/packages/stdlib/stdlib.lumen.md`) states requirements as id'd prose sections
//! (one `[id] Title` heading per requirement under a `Requirements` heading), NOT `/// normative:` lines. The id is the
//! obligation's identity; a prose REWORD under a stable id is a diff-to-review, NOT a new obligation
//! (the #756 ruling). The id↔prose placement in the source is not uniform (reflect puts the fence
//! before its heading, other sections after), so this lane keys on the id — never on prose position —
//! and the human `label` on each registration is authored HERE, not parsed. This replaced the frozen
//! `/// normative:` text key and the 2026-12-07 fixture, both now deleted.
//!
//! The compatibility fixtures preserve both inputs together. RC6 generation and
//! descriptor validation run separately in scripts/set1.
//!
//! SCOPE (whole-file id parse, counted backlog — Lydia's ruling 2026-12-06, now in id-space).
//! [`stdlib_obligation_ledger`] parses the WHOLE pre-RC6 stdlib for its requirement ids
//! ([`stdlib_requirement_ids`]) and partitions every id into REGISTERED — exactly the four
//! `reflect-*` — and a visible counted BACKLOG (every other stdlib requirement: query/search/
//! …/deleteMany). The backlog is REPORTED, not RC4-blocking; only the reflect registrations block
//! RC4. Chosen over a reflect-scoped parse ON PURPOSE: a scoped parse would HIDE how much of stdlib
//! is uncovered (filter-hides-the-evidence), where counting keeps it measured. SAFETY (load-bearing):
//! register EXACTLY the four reflect ids; NEVER blanket-default an unmatched id to Waived — a future
//! stdlib requirement id falls to the VISIBLE BACKLOG (triaged, RED under the strict flip), never a
//! silent auto-waive (a new MUST needs triage, not a default — vet-sweep discipline). The whole
//! backlog is a NAMED 0.2.4 full-tier tracking item (the honesty condition: uncovered stdlib is
//! visible there too).
//!
//! THE #700 SPLIT. The old `:457` (Behavioural, Read-or-fault / filters / whole-beads / PURE) and
//! `:458` (member ADDRESSING, Waived) were split by gastownhall/bdp#700 into four live requirements,
//! re-dispositioned here per the OWNER'S OWN recorded intent (the prior `:457` evidence named #700 as
//! the mechanism and PURE/writes-nothing as the unobservable residual to Waive):
//!   - `reflect-filters`   → Behavioural — memberType→isType and authority→packageAuthority
//!                                lowering, witnessed (discrimination + out-of-enum→400 fault).
//!   - `reflect-result`    → Behavioural — whole PackageMember beads, witnessed (return shape +
//!                                a discovered member round-tripping through `call`).
//!   - `reflect-pure`      → Waived — PURE / writes-nothing is structurally unobservable at this
//!                                black-box gate (old `:457` residual (b)). The "reads or faults"
//!                                behaviour sharing its prose is observable only as the filter-domain
//!                                check, dispositioned under `reflect-filters`. 0.2.4 may upgrade
//!                                via a writes-nothing probe (#701 Partial).
//!   - `reflect-addressing`→ Waived — = old `:458`; the binding node {authority,version},
//!                                binding→authority resolution, the Package bead, and typeof/istype
//!                                are DEFERRED to 0.2.4 per the obligation itself.
//! The one FRESH micro-judgment (vs the owner's recorded intent) is that read-or-fault's observable
//! witness binds to `reflect-filters` rather than `reflect-pure`; surfaced for the gate/spec
//! owner at PR review.
//!
//! THE CASE LABELS are the exact `record(...)` LABEL strings the tier-2 reflect cases emit into
//! `ran_ok` — NOT the Rust test-fn names. This is a SHARED INTERFACE with the case author (BDP-RS):
//! a byte-for-byte mismatch leaves the obligation silently un-discharged (fail-closed red), so the
//! strings are PINNED, not guessed independently on either side. CONFIRMED at source with BDP-RS
//! (2026-12-07): the `tests/gate.rs` harness records these SPACE-FORM human strings verbatim into
//! `ran_ok` (the gate's own label convention), NOT the Rust fn names. The live-run is the final
//! by-construction proof of the match.
//!
//! PROOF-STATE. This lane's own tests prove the CONSUMER-SIDE structural invariants (surface pin,
//! source id-anchor, binding uniqueness, whole-file backlog, the no-auto-waive safety). They are NOT
//! ship-with-proof complete: SHIP-WITH-PROOF closes only when the bound cases have RUN AND PASSED
//! against a reflect-implementing subject. Those case BODIES (the wire assertions) live in
//! `tests/gate.rs`, authored by the reference-impl owner — see [`check_cases_ran`], the integration
//! point — and wait on the subject re-vendor + live-run. STRICT-vs-SOFT (an uncovered row hard-reds
//! vs reports a backlog) mirrors the core gate's `BDP_GATE_STRICT`.

use crate::Disposition;
use std::collections::BTreeSet;

/// The generated stdlib callables catalog — the SURFACE source (shape only).
pub const STDLIB_CALLABLES: &str =
    include_str!("../tests/fixtures/pre-rc6/stdlib.callables.json");

/// The pre-RC6 literate stdlib source — the authoritative requirement-ID set (gastownhall/bdp#785).
/// Its requirements are id'd Markdown sections (one `[id] Title` heading each under `Requirements`), the
/// stable obligation identity that replaced the frozen `/// normative:` text key. Read for IDS only
/// (not a structural signature re-parse), so no phantom-divergence hazard.
pub const STDLIB_DOC: &str = include_str!("../tests/fixtures/pre-rc6/stdlib.lumen.md");

/// The row key for the stdlib callables lane — member-shape, NOT (op,status). A callable rides core
/// `call` and has no wire status, so its surface is the catalog's declared member shape.
#[derive(Clone, PartialEq, Eq, PartialOrd, Ord, Debug)]
pub enum CallableSurfaceId {
    /// The callable is served and exercised at all.
    Callable(String),
    /// A declared parameter: (op, name, required).
    Param(String, String, bool),
    /// One value of a closed enum-typed parameter domain: (op, name, value).
    ParamValue(String, String, String),
    /// The declared return type: (op, type).
    Return(String, String),
}

/// Split a `"a" | "b" | "c"` enum type STRING (as the catalog carries it) into its member literals;
/// `None` if not a closed enum. Parsing the CATALOG string is at-merge-bound by `check-generated.py`,
/// so it is NOT the deferred source-re-derivation hazard.
fn enum_domain(ty: &str) -> Option<Vec<String>> {
    if !ty.contains('|') {
        return None;
    }
    let vals: Vec<String> = ty
        .split('|')
        .map(|s| s.trim().trim_matches('"').to_string())
        .filter(|s| !s.is_empty())
        .collect();
    (vals.len() >= 2).then_some(vals)
}

/// Derive the member-shape rows from `stdlib.callables.json`, optionally filtered to one op. The
/// callables analogue of core `denominator()` / `walk_declared_operations()`.
pub fn callable_denominator(only_op: Option<&str>) -> BTreeSet<CallableSurfaceId> {
    let catalog: serde_json::Value =
        serde_json::from_str(STDLIB_CALLABLES).expect("stdlib.callables.json parses");
    let mut out = BTreeSet::new();
    let callables = catalog["callables"].as_array().expect("callables array");
    for c in callables {
        let op = c["operation"].as_str().expect("operation").to_string();
        if let Some(f) = only_op {
            if op != f {
                continue;
            }
        }
        out.insert(CallableSurfaceId::Callable(op.clone()));
        if let Some(params) = c["parameters"].as_array() {
            for p in params {
                let name = p["name"].as_str().expect("param name").to_string();
                let required = p["required"].as_bool().unwrap_or(false);
                out.insert(CallableSurfaceId::Param(op.clone(), name.clone(), required));
                if let Some(ty) = p["type"].as_str() {
                    if let Some(domain) = enum_domain(ty) {
                        for v in domain {
                            out.insert(CallableSurfaceId::ParamValue(op.clone(), name.clone(), v));
                        }
                    }
                }
            }
        }
        if let Some(ret) = c["returns"].as_str() {
            out.insert(CallableSurfaceId::Return(op.clone(), ret.to_string()));
        }
    }
    out
}

/// The PINNED `reflect` surface — 7 rows. Independent of the catalog parse so a catalog drift that
/// changed `reflect`'s shape reds [`surface_matches_pin`] (the analogue of core's
/// `denominator_is_exactly_the_v023_surface` tripwire).
pub fn expected_reflect_surface() -> BTreeSet<CallableSurfaceId> {
    let op = "reflect".to_string();
    let p = |n: &str| CallableSurfaceId::Param(op.clone(), n.to_string(), false);
    let v = |n: &str, val: &str| {
        CallableSurfaceId::ParamValue(op.clone(), n.to_string(), val.to_string())
    };
    [
        CallableSurfaceId::Callable(op.clone()),
        p("authority"),
        p("memberType"),
        v("memberType", "type"),
        v("memberType", "operation"),
        CallableSurfaceId::Return(op.clone(), "[ PackageMember ]".to_string()),
    ]
    .into_iter()
    .collect()
}

/// Every requirement id declared in the pre-RC6 literate stdlib (`STDLIB_DOC`). A requirement is a
/// heading `[id] Title` one level below a `Requirements` heading (Donna 2026-12-10: requirements
/// live on the Markdown side, one heading each, the id in brackets); the id is the stable
/// obligation identity (#785). Fence-aware ON PURPOSE: a heading-shaped line inside a code fence is
/// not a heading. A `Requirements` section ends at the next heading at its own level or above.
/// Pure id extraction: NO signature re-parse.
pub fn stdlib_requirement_ids() -> BTreeSet<String> {
    requirement_ids(STDLIB_DOC)
}

fn requirement_ids(doc: &str) -> BTreeSet<String> {
    let mut ids = BTreeSet::new();
    let mut in_fence = false;
    let mut req_level: Option<usize> = None;
    for line in doc.lines() {
        // A fence may be indented (a list item's code block), so match it trimmed.
        if line.trim_start().starts_with("```") {
            in_fence = !in_fence;
            continue;
        }
        if in_fence {
            continue;
        }
        let level = line.chars().take_while(|c| *c == '#').count();
        if level == 0 || level > 6 || !line[level..].starts_with(' ') {
            continue;
        }
        let text = line[level..].trim();
        if text == "Requirements" {
            req_level = Some(level);
            continue;
        }
        match req_level {
            Some(r) if level == r + 1 => {
                if let Some(rest) = text.strip_prefix('[') {
                    if let Some((id, _title)) = rest.split_once(']') {
                        ids.insert(id.to_string());
                    }
                }
            }
            Some(r) if level <= r => req_level = None,
            _ => {}
        }
    }
    ids
}

/// A reflect obligation, keyed by its stable requirement id in the pre-RC6 literate stdlib (#785).
/// `label` is a human-readable one-line gloss authored HERE — NOT a parsed prose span (the source's
/// fence↔prose placement is not uniform, so the id, not position, is the identity). `disposition`
/// and `evidence` carry the same meaning as core's `Registration`.
pub struct ReflectRegistration {
    /// The stable `<slug>` id; must be present in [`stdlib_requirement_ids`] (anchor).
    pub id: &'static str,
    /// One-line human gloss of the obligation (documentation; not the key, not source-pinned).
    pub label: &'static str,
    /// SurfaceBearing / Behavioural / Waived — as core's `Disposition`.
    pub disposition: Disposition,
    /// The witness (Behavioural) or the issue/reason (Waived).
    pub evidence: &'static str,
}

/// `reflect`'s registered obligations — the four `reflect-*` of the #700 split, each with its
/// disposition. VISIBLE registration of all four: an unregistered reflect obligation would be an
/// invisible deferral. Dispositions trace to the prior `:457`/`:458` evidence (see the #700 SPLIT
/// note in the module header).
pub const REFLECT_OBLIGATIONS: &[ReflectRegistration] = &[
    ReflectRegistration {
        id: "reflect-filters",
        label: "memberType and authority filters lower to isType / packageAuthority",
        disposition: Disposition::Behavioural,
        evidence: "reflect-filters — witnessed by passing stdlib_gate cases (bound in \
                   REFLECT_CASE_BINDINGS): memberType-filter discrimination (operation->nonempty, \
                   type->empty, absent->all) + authority discrimination (own-authority->\
                   nonempty, unused->empty) [reflect declares and serves its members]; and \
                   read-or-fault on an out-of-enum memberType -> 400 invalid-parameter, NOT a \
                   return-all [reflect rejects out-of-enum member type] — the observable \
                   filter-domain check that the shared 'reads or faults' prose names. Disposition \
                   precedent: list_sort (lib.rs), not #430 item-14.",
    },
    ReflectRegistration {
        id: "reflect-result",
        label: "Results are whole PackageMember beads",
        disposition: Disposition::Behavioural,
        evidence: "reflect-result — witnessed: the whole-PackageMember return shape [reflect \
                   declares and serves its members], and a reflect-discovered member then invoked \
                   round-trips through core `call` [reflect round-trips through call]. The `select?` \
                   projection rides the generic enumerate path and is not re-asserted here.",
    },
    ReflectRegistration {
        id: "reflect-pure",
        label: "reflect only reads and is PURE (writes nothing)",
        disposition: Disposition::Waived,
        evidence: "reflect-pure — PURE / writes-nothing is structurally UNOBSERVABLE at this \
                   black-box gate (the old :457 residual (b), isolated as its own clause by \
                   gastownhall/bdp#700). The 'reads or faults' behaviour sharing this requirement's \
                   prose is observable only as the filter-domain check, which is dispositioned \
                   Behavioural under reflect-filters. 0.2.4: a writes-nothing probe (#701 \
                   Partial) could upgrade this to Behavioural. Binds to nothing.",
    },
    ReflectRegistration {
        id: "reflect-addressing",
        label: "member addressing /sys/packages/<binding>/<name>; binding node + typeof/istype",
        disposition: Disposition::Waived,
        evidence: "reflect-addressing (= the old :458) — the binding node {authority,version}, \
                   binding->authority resolution, the Package bead, and the typeof/istype reflect \
                   verbs are all DEFERRED to 0.2.4 per the obligation itself (experimental/package.\
                   lumen). Tracking issue filed at landing; XFAIL, binds to nothing.",
    },
];

/// Each entry binds a Behavioural obligation (by its stable `<slug>` id) to the case LABELS that
/// discharge it — core's `OBLIGATION_CASE_BINDINGS` shape, now id-keyed (no stem-collision risk).
/// A label may witness more than one obligation. The VALUES are the exact `record(...)` LABEL
/// strings the tier-2 reflect cases emit into `ran_ok` — a SHARED INTERFACE with the case author
/// (BDP-RS); a byte mismatch leaves the obligation silently un-discharged (fail-closed red), so
/// these strings are PINNED. Only Behavioural ids appear here; the two Waived ids bind to nothing.
pub const REFLECT_CASE_BINDINGS: &[(&str, &[&str])] = &[
    (
        "reflect-filters",
        &[
            "reflect declares and serves its members",
            "reflect rejects out-of-enum member type",
        ],
    ),
    (
        "reflect-result",
        &[
            "reflect declares and serves its members",
            "reflect round-trips through call",
        ],
    ),
];

/// The stdlib obligation ledger over the WHOLE-file id parse: the REGISTERED reflect obligations
/// (dispositioned) and the visible counted BACKLOG — every other stdlib requirement id. Core-faithful
/// (mirrors `obligation_ledger`): the backlog is counted and reported, NOT RC4-blocking; it reds only
/// under the strict flip (0.2.4 full-tier).
#[derive(Debug, Default)]
pub struct StdlibLedger {
    /// Declared in the pre-RC6 stdlib AND registered here — reflect's four, each with its disposition.
    pub registered: Vec<(String, Disposition)>,
    /// Declared in the pre-RC6 stdlib, NOT registered — the counted backlog (every non-reflect stdlib
    /// requirement, and any future un-triaged reflect id). Reported, not RC4-blocking.
    pub backlog: Vec<String>,
}

/// Partition the whole-file requirement-id parse into registered vs backlog. Registration is by EXACT
/// id match against the four [`REFLECT_OBLIGATIONS`] — NO blanket default: an unregistered id goes to
/// the VISIBLE backlog, never to a silent Waive (the load-bearing safety rule — a new MUST needs
/// triage, not a default).
pub fn stdlib_obligation_ledger() -> StdlibLedger {
    let mut l = StdlibLedger::default();
    for id in stdlib_requirement_ids() {
        match REFLECT_OBLIGATIONS.iter().find(|r| r.id == id) {
            Some(r) => l.registered.push((id, r.disposition)),
            None => l.backlog.push(id),
        }
    }
    l
}

// ---- consumer-side checks (pure: no subject needed) -------------------------------------------

/// The catalog-derived `reflect` surface equals the pin (catalog drift reds).
pub fn surface_matches_pin() -> Result<(), String> {
    let derived = callable_denominator(Some("reflect"));
    let pinned = expected_reflect_surface();
    if derived == pinned {
        Ok(())
    } else {
        let extra: Vec<_> = derived.difference(&pinned).collect();
        let missing: Vec<_> = pinned.difference(&derived).collect();
        Err(format!(
            "reflect surface drifted from the pin: catalog-only={extra:?} pin-only={missing:?}"
        ))
    }
}

/// Every registered obligation id is DECLARED in the pre-RC6 stdlib (registered ⊆ parsed id-set). A
/// reflect requirement renamed or removed in source drops its id from the parsed set and reds here —
/// the counted gate that makes the registration source-bound.
pub fn obligations_are_anchored() -> Result<(), String> {
    let ids = stdlib_requirement_ids();
    let unanchored: Vec<&str> = REFLECT_OBLIGATIONS
        .iter()
        .map(|r| r.id)
        .filter(|id| !ids.contains(*id))
        .collect();
    if unanchored.is_empty() {
        Ok(())
    } else {
        Err(format!(
            "registered reflect obligation id(s) not declared in stdlib.lumen.md (renamed/removed): {unanchored:?}"
        ))
    }
}

/// Every binding id matches EXACTLY ONE registered obligation, and that obligation is Behavioural
/// (a Waived one binds to nothing).
pub fn every_binding_key_is_unique() -> Result<(), String> {
    for (id, _labels) in REFLECT_CASE_BINDINGS {
        let matches: Vec<&ReflectRegistration> =
            REFLECT_OBLIGATIONS.iter().filter(|r| r.id == *id).collect();
        match matches.as_slice() {
            [r] => {
                if r.disposition != Disposition::Behavioural {
                    return Err(format!(
                        "binding id {id:?} matches a {:?} obligation; only Behavioural binds",
                        r.disposition
                    ));
                }
            }
            [] => return Err(format!("binding id {id:?} matches NO registered obligation")),
            many => {
                return Err(format!(
                    "binding id {id:?} matches {} obligations (duplicate registration)",
                    many.len()
                ))
            }
        }
    }
    Ok(())
}

/// Every Behavioural obligation has at least one binding entry (none is Behavioural-but-unbound),
/// and no Waived obligation is bound.
pub fn behavioural_obligations_are_bound() -> Result<(), String> {
    for r in REFLECT_OBLIGATIONS {
        let bound = REFLECT_CASE_BINDINGS.iter().any(|(id, _)| *id == r.id);
        match r.disposition {
            Disposition::Behavioural if !bound => {
                return Err(format!("Behavioural obligation {:?} has no case binding", r.id))
            }
            Disposition::Waived if bound => {
                return Err(format!(
                    "Waived obligation {:?} is bound to a case — a Waived obligation binds to nothing",
                    r.id
                ))
            }
            _ => {}
        }
    }
    Ok(())
}

/// INTEGRATION POINT for `tests/gate.rs`: after the `reflect` cases run against a live subject and
/// their stable labels join `ran_ok`, this asserts every label bound to a Behavioural obligation ran
/// and passed — mirroring core's `tier1_gate` obligation check. The case BODIES (wire assertions) are
/// authored by the reference-impl owner; this lane owns only the denominator, the ledger, and this
/// binding discipline.
pub fn check_cases_ran(ran_ok: &BTreeSet<String>) -> Result<(), String> {
    let mut missing: Vec<(&str, &str)> = Vec::new();
    for (id, labels) in REFLECT_CASE_BINDINGS {
        let behavioural = REFLECT_OBLIGATIONS
            .iter()
            .any(|r| r.id == *id && r.disposition == Disposition::Behavioural);
        if !behavioural {
            continue;
        }
        for l in *labels {
            if !ran_ok.contains(*l) {
                missing.push((id, l));
            }
        }
    }
    if missing.is_empty() {
        Ok(())
    } else {
        Err(format!(
            "bound case(s) did not run+pass (obligation_id, label): {missing:?}"
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn stdlib_retains_only_portable_reads() {
        let current = include_str!("../../../specs/src/packages/stdlib/stdlib.lumen.md");
        let ids = requirement_ids(current);
        // Current read requirements outside the frozen surface.
        let scoped: BTreeSet<String> = [
            "group-count-membership",
            "group-count-result",

            "graph-result-bounds",
            "graph-selection",
            "graph-visible-neighborhood",
            "query-delivery",
            "query-dynamic",
            "query-order",
            "queryexpr-conditions",
            "stdlib-addressed-scope",
            "stdlib-binding",
            "stdlib-faults",
            "stdlib-field-cost",
            "subgraph-membership",
        ]
        .into_iter()
        .map(String::from)
        .collect();
        let legacy = stdlib_requirement_ids();
        assert_eq!(ids.difference(&legacy).cloned().collect::<BTreeSet<_>>(), scoped);
        // RC7 excludes the 12 annotation and 3 KV requirements.
        let retained = BTreeSet::from([
            "count-predicate",
            "graph-breadth-first",
            "graph-depth-bound",
            "query-checked-on-call",
            "query-combinators",
            "query-malformed",
            "query-result",
            "query-safe",
            "queryexpr-wire-encoding",
            "search-modes",
            "search-not-paged",
            "search-score-scope",
        ]);
        assert_eq!(ids.intersection(&legacy).map(String::as_str).collect::<BTreeSet<_>>(), retained);
        assert!(REFLECT_OBLIGATIONS.iter().all(|r| !ids.contains(r.id)));
        let catalog: serde_json::Value = serde_json::from_str(include_str!(
            "../../../specs/generated/callables/stdlib.callables.json"
        ))
        .unwrap();
        let mut paths: Vec<_> = catalog["callables"]
            .as_array()
            .unwrap()
            .iter()
            .map(|item| item["path"].as_str().unwrap())
            .collect();
        paths.sort_unstable();
        assert_eq!(paths, ["stdlib/count", "stdlib/graph", "stdlib/query", "stdlib/search"]);
    }

    /// The pre-RC6 literate stdlib declares exactly the current requirement-ID set, and the four
    /// `reflect-*` ids (the #700 split of the old `:457`/`:458`) are among them. A pack that
    /// adds or drops a requirement reds this count pin — a new MUST needs triage, not a
    /// silent pass. Fence-aware: a heading-shaped line inside a code fence is not counted.
    #[test]
    fn stdlib_declares_exactly_the_current_requirement_set() {
        let ids = stdlib_requirement_ids();
        assert_eq!(
            ids.len(),
            // Stdlib deferred six batch rules and retired three showMany rules.
            45,
            "stdlib.lumen.md requirement-block count drifted from the pin (45); re-triage then bump"
        );
        for id in [
            "reflect-pure",
            "reflect-filters",
            "reflect-result",
            "reflect-addressing",
        ] {
            assert!(ids.contains(id), "missing reflect requirement id {id}");
        }
    }

    /// The catalog really declares `reflect` as the pinned 7 rows (surface half, at-merge-bound by
    /// check-generated.py).
    #[test]
    fn reflect_surface_is_exactly_the_pin() {
        surface_matches_pin().unwrap();
        assert_eq!(expected_reflect_surface().len(), 6);
    }

    /// All four registered obligation ids are declared in the pre-RC6 stdlib (the id-anchor; rename or
    /// removal ⇒ red).
    #[test]
    fn all_reflect_obligation_ids_are_source_anchored() {
        obligations_are_anchored().unwrap();
    }

    /// Each binding id matches exactly one registered obligation and it is Behavioural.
    #[test]
    fn every_binding_id_matches_one_behavioural_obligation() {
        every_binding_key_is_unique().unwrap();
    }

    /// The two Behavioural obligations are bound; the two Waived bind to nothing — no invisible
    /// deferral, no half-true registration.
    #[test]
    fn dispositions_and_bindings_agree() {
        behavioural_obligations_are_bound().unwrap();
    }

    /// `reflect` carries EXACTLY the four #700-split requirements — 2 Behavioural + 2 Waived — all
    /// declared in the live source.
    #[test]
    fn reflect_has_exactly_four_registered_obligations() {
        assert_eq!(REFLECT_OBLIGATIONS.len(), 4);
        let behavioural = REFLECT_OBLIGATIONS
            .iter()
            .filter(|r| r.disposition == Disposition::Behavioural)
            .count();
        let waived = REFLECT_OBLIGATIONS
            .iter()
            .filter(|r| r.disposition == Disposition::Waived)
            .count();
        assert_eq!((behavioural, waived), (2, 2), "expected 2 Behavioural + 2 Waived");
        let ids = stdlib_requirement_ids();
        for r in REFLECT_OBLIGATIONS {
            assert!(ids.contains(r.id), "registered id {} not in source", r.id);
        }
    }

    /// The integration check fails closed when a bound case did not run, and passes when all did.
    #[test]
    fn check_cases_ran_is_fail_closed() {
        let empty = BTreeSet::new();
        assert!(check_cases_ran(&empty).is_err());
        let all: BTreeSet<String> = REFLECT_CASE_BINDINGS
            .iter()
            .flat_map(|(_, labels)| labels.iter().map(|s| s.to_string()))
            .collect();
        assert!(check_cases_ran(&all).is_ok());
    }

    /// Lydia's whole-file-parse ruling, in id-space: the ledger registers EXACTLY the four reflect
    /// obligations and leaves every other stdlib requirement id in a VISIBLE, non-empty counted
    /// backlog — not scoped away (filter-hides-the-evidence), not silently waived. The backlog is the
    /// named 0.2.4 full-tier tracking item; it is reported, not RC4-blocking.
    #[test]
    fn the_backlog_is_counted_and_visible() {
        let l = stdlib_obligation_ledger();
        assert_eq!(l.registered.len(), 4, "exactly the four reflect-* are registered");
        assert!(
            !l.backlog.is_empty(),
            "the non-reflect stdlib requirements must remain a visible counted backlog, not hidden"
        );
        // The parse is whole-file: registered + backlog account for every requirement id, no drop.
        assert_eq!(
            l.registered.len() + l.backlog.len(),
            stdlib_requirement_ids().len(),
            "whole-file parse: every requirement id lands in registered OR backlog"
        );
        // No backlog entry is one of reflect's four (no double-count, no auto-disposition of them).
        let reflect_ids: BTreeSet<&str> = REFLECT_OBLIGATIONS.iter().map(|r| r.id).collect();
        assert!(!l.backlog.iter().any(|t| reflect_ids.contains(t.as_str())));
    }

    /// SAFETY (load-bearing): registration is by EXACT id, never a blanket default. A known
    /// non-reflect requirement (`query-safe`) sits in the visible backlog — proving an
    /// un-triaged MUST is never silently waived — and the registered set is EXACTLY the four
    /// reflect ids.
    #[test]
    fn registration_is_by_exact_id_never_default() {
        let l = stdlib_obligation_ledger();
        assert!(
            l.backlog.iter().any(|t| t == "query-safe"),
            "a known non-reflect requirement must be visibly counted in the backlog, never auto-waived"
        );
        let registered_ids: BTreeSet<&str> = l.registered.iter().map(|(t, _)| t.as_str()).collect();
        let expected: BTreeSet<&str> = REFLECT_OBLIGATIONS.iter().map(|r| r.id).collect();
        assert_eq!(registered_ids, expected, "registered set is exactly the four reflect ids");
    }
}
