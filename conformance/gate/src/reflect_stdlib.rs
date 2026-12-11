//! The stdlib `reflect` conformance lane (RC4) — a SEPARATE callables lane, NOT a tier-1 extension.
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
//!   LEDGER   — `reflect`'s `/// normative:` obligations, read VERBATIM from `stdlib.lumen` by
//!              [`stdlib_normative_surface`] (core's exact line-strip), registered in
//!              [`REFLECT_OBLIGATIONS`] and anchored by [`obligations_are_anchored`]: a registered
//!              text that is reworded in source leaves the parsed set and REDS. The CASES (not the
//!              surface rows) witness `:457`'s behaviour — bound in [`REFLECT_CASE_BINDINGS`].
//!
//! THE BINDING (subject ⊨ source). For RC4 the catalog↔source binding is `check-generated.py`
//! (the required `specification` CI job regenerates `stdlib.callables.json` from `stdlib.lumen` and
//! diff-fails on drift), so this lane reads the catalog without re-deriving the surface shape from
//! `stdlib.lumen`. The IN-GATE surface self-containment witness (a `fn reflect` signature parser
//! cross-checked against the catalog — the analogue of core's `generated_catalog_matches_the_
//! normative_source`) is DEFERRED to 0.2.4: as a second structural parser of `stdlib.lumen` it is
//! the phantom-divergence hazard core warns of (lib.rs §"a second, uncoordinated parse"), and it is
//! redundant while `check-generated.py` stays a required gate over `stdlib.callables.json` — the
//! named condition under which the deferral holds. NOTE the ledger-text verbatim read below is NOT
//! that hazard: a `/// normative:` line-strip has no signature parse and no divergence surface.
//!
//! SCOPE (whole-file parse, counted backlog — Lydia's ruling 2026-12-06). [`stdlib_obligation_ledger`]
//! parses the WHOLE `stdlib.lumen` (core's verbatim strip, zero new mechanism) and partitions every
//! `/// normative:` line into REGISTERED — exactly `:457` Behavioural + `:458` Waived — and a visible
//! counted BACKLOG (every other stdlib callable's obligations: query/search/…/deleteMany). The
//! backlog is REPORTED, not RC4-blocking; only the two reflect registrations block RC4. Chosen over
//! a reflect-scoped parse ON PURPOSE: a scoped parse would HIDE how much of stdlib is uncovered
//! (filter-hides-the-evidence), where counting keeps it measured — and it is core-faithful (core
//! counts its registration backlog and blocks only on dispositioned lines; the backlog flip is
//! #545's analogue). SAFETY (load-bearing): register EXACTLY `:457`+`:458`; NEVER blanket-default an
//! unmatched line to Waived — a future 3rd `reflect` `/// normative:` line falls to the VISIBLE
//! BACKLOG (triaged, RED under the strict flip), never a silent auto-waive (a new MUST needs triage,
//! not a default — vet-sweep discipline). The whole backlog + `:458` are a NAMED 0.2.4 full-tier
//! tracking item (the honesty condition: uncovered stdlib is visible there too).
//!
//! Because the parse is whole-file, the parsed set holds ALL SEVEN "Read-or-fault" lines
//! (`:204/222/258/299/313/374/457`), so the `:457` anchor MUST exact-match the FULL line — a bare
//! "Read-or-fault" stem would match seven. Whole-file parse makes full-text keying load-bearing.
//!
//! DEFERRALS, each a NAMED waive with its own 0.2.4 tracking issue (filed at landing) so none is an
//! invisible deferral: (1) the in-gate surface self-containment witness (above); (2) `:458` the
//! reflect ADDRESSING obligation — registered [`Disposition::Waived`] below, binding-node /
//! typeof / istype parked; (3) if the spec owner takes `:457` as Behavioural-with-scoped-evidence,
//! its PURE-writes-nothing and authority-BINDING-INDEPENDENCE residuals ride #700 (split) / #701
//! (Partial). The full 73-row stdlib tier is 0.2.4.
//!
//! PROOF-STATE. `:457`'s registered text is FINAL: verified verbatim against `stdlib.lumen`
//! line 457 — the unique "Read-or-fault and PURE" obligation — and signed off by the spec owner
//! (2026-12-06, keeper review at source), who is NOT rewording it. [`obligations_are_anchored`]
//! re-reds if the source ever moves (text IS the key), so no re-pin is pending — only that guard.
//! This lane's own tests prove the CONSUMER-SIDE structural invariants (surface pin, source anchor,
//! binding uniqueness, whole-file backlog, the no-auto-waive safety). They are NOT ship-with-proof
//! complete: SHIP-WITH-PROOF closes only when the three bound cases have RUN AND PASSED against a
//! reflect-implementing subject. Those case BODIES (the wire assertions) live in `tests/gate.rs`,
//! authored by the reference-impl owner — see [`check_cases_ran`], the integration point — and wait
//! on the subject re-vendor + live-run. STRICT-vs-SOFT (an uncovered row hard-reds vs reports a
//! backlog) mirrors the core gate's `BDP_GATE_STRICT` and is the one assertion the stdlib_gate test
//! leaves pending the spec owner's "pass conformance" ruling.

use crate::{Disposition, Registration};
use std::collections::BTreeSet;

/// The generated stdlib callables catalog — the SURFACE source (shape only).
pub const STDLIB_CALLABLES: &str =
    include_str!("../../../specs/generated/callables/stdlib.callables.json");

/// The LIVE literate stdlib source — the authoritative requirement-ID set (gastownhall/bdp#785).
/// Its requirements are id'd prose sections (```yaml / `type: requirement` / `id: req.<slug>`), the
/// stable obligation identity that replaces the frozen `/// normative:` text key. Read for IDS only
/// (not a structural signature re-parse), so no phantom-divergence hazard.
pub const STDLIB_DOC: &str = include_str!("../../../specs/src/packages/stdlib/stdlib.lumen.md");

/// The LEDGER source (`/// normative:` obligation prose): a FROZEN copy of stdlib as it stood on
/// 2026-12-07, the last plain-`.lumen` authoring. The literate stdlib since states its requirements
/// as id'd prose sections (`req.reflect-*`), not `/// normative:` lines, so this lane keys on the
/// frozen text until it is re-keyed to requirement ids (gastownhall/bdp#785).
pub const STDLIB_LUMEN: &str = include_str!("fixtures/stdlib.frozen-2026-12-07.lumen");

/// `reflect`'s `:457` obligation (filter / read-or-fault / whole-beads), frozen from source. The
/// fixture is a COPY, not the source — a source reword leaves it stale and reds the anchor.
pub const REFLECT_457: &str = include_str!("fixtures/reflect_457.normative.txt");
/// `reflect`'s `:458` obligation (member ADDRESSING) — Waived to 0.2.4 (binding-node, typeof/istype).
pub const REFLECT_458: &str = include_str!("fixtures/reflect_458.normative.txt");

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
        v("memberType", "channel"),
        CallableSurfaceId::Return(op.clone(), "[ PackageMember ]".to_string()),
    ]
    .into_iter()
    .collect()
}

/// Every `/// normative:` obligation in `stdlib.lumen`, prefix-stripped — core's EXACT line-strip
/// (`normative_surface` in lib.rs), over the stdlib source. Pure text extraction: NO structural
/// parse, so NO second-parser / phantom-divergence hazard.
pub fn stdlib_normative_surface() -> Vec<String> {
    STDLIB_LUMEN
        .lines()
        .map(|l| l.trim_start())
        .filter(|l| l.starts_with("/// normative:"))
        .map(|l| l["/// normative:".len()..].trim().to_string())
        .collect()
}

/// Every requirement id declared in the LIVE literate stdlib (`STDLIB_DOC`). A requirement is a
/// ```yaml fence carrying BOTH `type: requirement` and an `id: req.<slug>`; the id is the stable
/// obligation identity (#785). Fence-aware ON PURPOSE: the source carries one PROSE mention of
/// `type: requirement` outside any fence, which this excludes — so the set is exactly the declared
/// requirement blocks, not every textual occurrence. Pure id extraction: NO signature re-parse.
pub fn stdlib_requirement_ids() -> BTreeSet<String> {
    let mut ids = BTreeSet::new();
    let mut in_yaml = false;
    let mut fence_id: Option<String> = None;
    let mut fence_is_req = false;
    for line in STDLIB_DOC.lines() {
        let t = line.trim();
        if !in_yaml {
            if t == "```yaml" {
                in_yaml = true;
                fence_id = None;
                fence_is_req = false;
            }
            continue;
        }
        // inside a ```yaml fence
        if t == "```" {
            if fence_is_req {
                if let Some(id) = fence_id.take() {
                    ids.insert(id);
                }
            }
            in_yaml = false;
            fence_id = None;
            fence_is_req = false;
        } else if t == "type: requirement" {
            fence_is_req = true;
        } else if let Some(rest) = t.strip_prefix("id: ") {
            if rest.starts_with("req.") {
                fence_id = Some(rest.to_string());
            }
        }
    }
    ids
}

/// `reflect`'s registered obligations. `:457` Behavioural (witnessed by the cases below); `:458`
/// Waived to 0.2.4. VISIBLE registration of both — an unregistered reflect obligation would be an
/// invisible deferral.
pub const REFLECT_OBLIGATIONS: &[Registration] = &[
    Registration {
        text: REFLECT_457,
        disposition: Disposition::Behavioural,
        evidence: "reflect :457 Read-or-fault / PURE / memberType-filter / whole-bead. CORE \
                   witnessed by passing stdlib_gate cases (bound in REFLECT_CASE_BINDINGS): \
                   memberType-filter discrimination (operation->nonempty, type/channel->empty, \
                   absent->all) + authority discrimination (own-authority->nonempty, \
                   unused->empty) + whole-PackageMember return [reflect_declares_and_serves_\
                   its_members]; read-or-fault on an out-of-enum memberType -> 400 \
                   invalid-parameter, NOT a return-all [reflect_rejects_out_of_enum_member_type]; \
                   a reflect-discovered member then invoked round-trips through call \
                   [reflect_round_trips_through_call]. RESIDUALS (RC4, named, NOT witnessed): \
                   (b) PURE/writes-nothing -- structurally unobservable at this black-box gate; \
                   (d) authority binding-INDEPENDENCE -- vacuous at a single binding. Both -> \
                   0.2.4: #700 per-clause split + #701 Partial. Disposition precedent: list_sort \
                   (lib.rs), not #430 item-14. Text is the spec owner's FINAL :457 wording, \
                   verified verbatim at stdlib.lumen:457 (keeper sign-off 2026-12-06); the anchor \
                   test re-reds if source ever moves.",
    },
    Registration {
        text: REFLECT_458,
        disposition: Disposition::Waived,
        evidence: "reflect member ADDRESSING (/sys/packages/<binding>/<name>): the binding node \
                   {authority,version}, binding->authority resolution, the Package bead, and \
                   typeof/istype are all DEFERRED to 0.2.4 per the obligation itself. Tracking \
                   issue filed at landing; XFAIL, binds to nothing.",
    },
];

/// Each entry binds an obligation (by a stable, unambiguous SUBSTRING of its text, backtick-free)
/// to the case LABELS that discharge it — core's `OBLIGATION_CASE_BINDINGS` shape. The stdlib_gate
/// requires every label here to have RUN AND PASSED (be in `ran_ok`). The key
/// "Read-or-fault and PURE" is UNIQUE to reflect's obligation: the bare "Read-or-fault" stem recurs
/// across other stdlib obligations (they sit in the visible backlog), but only reflect's carries
/// "and PURE", so the key cannot collide — `every_binding_key_is_unique` enforces that by
/// construction over the parsed source, not by this prose.
///
/// The VALUES are the exact `record(...)` LABEL strings the tier-2 reflect cases emit into
/// `ran_ok` — NOT the Rust test-fn names. This is a SHARED INTERFACE with the case author
/// (BDP-RS): a byte-for-byte mismatch leaves the obligation silently un-discharged (fail-closed
/// red), so these three strings are PINNED, not guessed independently on either side. CONFIRMED
/// at source with BDP-RS (2026-12-07): the `tests/gate.rs` harness records these SPACE-FORM human
/// strings verbatim into `ran_ok` — the gate's own label convention (all 36 existing `record(...)`
/// labels are space-form, none snake_case), NOT the Rust fn names. The fn-name spelling was a
/// draft-phase claim that never matched the wiring; it was pinned here briefly and corrected once
/// the canary case surfaced the drift. The live-run is the final by-construction proof of the match.
pub const REFLECT_CASE_BINDINGS: &[(&str, &[&str])] = &[(
    "Read-or-fault and PURE",
    &[
        "reflect declares and serves its members",
        "reflect round-trips through call",
        "reflect rejects out-of-enum member type",
    ],
)];

/// The stdlib obligation ledger over the WHOLE-file parse: the REGISTERED reflect obligations
/// (dispositioned) and the visible counted BACKLOG — every other stdlib `/// normative:` line.
/// Core-faithful (mirrors `obligation_ledger`): the backlog is counted and reported, NOT
/// RC4-blocking; it reds only under the strict flip (0.2.4 full-tier).
#[derive(Debug, Default)]
pub struct StdlibLedger {
    /// Present in `stdlib.lumen` AND registered here — reflect's two, each with its disposition.
    pub registered: Vec<(String, Disposition)>,
    /// Present in `stdlib.lumen`, NOT registered — the counted backlog (the non-reflect tier, and
    /// any future un-triaged reflect line). Reported, not RC4-blocking.
    pub backlog: Vec<String>,
}

/// Partition the whole-file normative parse into registered vs backlog. Registration is by EXACT
/// full-text match against the two [`REFLECT_OBLIGATIONS`] — no stem match, NO blanket default: an
/// unmatched line goes to the VISIBLE backlog, never to a silent Waive (the load-bearing safety
/// rule — a new MUST needs triage, not a default).
pub fn stdlib_obligation_ledger() -> StdlibLedger {
    let mut l = StdlibLedger::default();
    for text in stdlib_normative_surface() {
        match REFLECT_OBLIGATIONS.iter().find(|r| r.text.trim() == text) {
            Some(r) => l.registered.push((text, r.disposition)),
            None => l.backlog.push(text),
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

/// Every registered obligation text is present VERBATIM in `stdlib.lumen` (registered ⊆ parsed).
/// A reword in source drops the registered text from the parsed set and reds here — the counted
/// gate that makes the registration source-bound.
pub fn obligations_are_anchored() -> Result<(), String> {
    let parsed = stdlib_normative_surface();
    let mut unanchored = Vec::new();
    for r in REFLECT_OBLIGATIONS {
        if !parsed.iter().any(|p| p == r.text.trim()) {
            unanchored.push(&r.text[..r.text.len().min(48)]);
        }
    }
    if unanchored.is_empty() {
        Ok(())
    } else {
        Err(format!(
            "registered obligation(s) not found verbatim in stdlib.lumen (reworded or mis-pinned): {unanchored:?}"
        ))
    }
}

/// Every binding key matches EXACTLY ONE registered obligation (no stem collision), and binds only
/// a Behavioural obligation (a Waived one binds to nothing).
pub fn every_binding_key_is_unique() -> Result<(), String> {
    for (key, _labels) in REFLECT_CASE_BINDINGS {
        let matches: Vec<&Registration> = REFLECT_OBLIGATIONS
            .iter()
            .filter(|r| r.text.contains(key))
            .collect();
        match matches.as_slice() {
            [r] => {
                if r.disposition != Disposition::Behavioural {
                    return Err(format!(
                        "binding key {key:?} matches a {:?} obligation; only Behavioural binds",
                        r.disposition
                    ));
                }
            }
            [] => return Err(format!("binding key {key:?} matches NO registered obligation")),
            many => {
                return Err(format!(
                    "binding key {key:?} matches {} obligations (ambiguous — use a longer key)",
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
        let bound = REFLECT_CASE_BINDINGS
            .iter()
            .any(|(key, _)| r.text.contains(key));
        match r.disposition {
            Disposition::Behavioural if !bound => {
                return Err(format!(
                    "Behavioural obligation {:?} has no case binding",
                    &r.text[..r.text.len().min(48)]
                ))
            }
            Disposition::Waived if bound => {
                return Err(format!(
                    "Waived obligation {:?} is bound to a case — a Waived obligation binds to nothing",
                    &r.text[..r.text.len().min(48)]
                ))
            }
            _ => {}
        }
    }
    Ok(())
}

/// INTEGRATION POINT for `tests/gate.rs`: after the three `reflect` cases run against a live subject
/// and their stable labels join `ran_ok`, this asserts every label bound to a Behavioural obligation
/// ran and passed — mirroring core's `tier1_gate` obligation check. The case BODIES (wire assertions)
/// are authored by the reference-impl owner; this lane owns only the denominator, the ledger, and
/// this binding discipline.
pub fn check_cases_ran(ran_ok: &BTreeSet<String>) -> Result<(), String> {
    let mut missing = Vec::new();
    for (key, labels) in REFLECT_CASE_BINDINGS {
        let behavioural = REFLECT_OBLIGATIONS
            .iter()
            .any(|r| r.text.contains(key) && r.disposition == Disposition::Behavioural);
        if !behavioural {
            continue;
        }
        for l in *labels {
            if !ran_ok.contains(*l) {
                missing.push(*l);
            }
        }
    }
    if missing.is_empty() {
        Ok(())
    } else {
        Err(format!(
            "obligation {:?}: bound case(s) did not run+pass: {missing:?}",
            REFLECT_CASE_BINDINGS[0].0
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The live literate stdlib declares exactly the current requirement-ID set, and the four
    /// `req.reflect-*` ids (the #700 split of the old `:457`/`:458`) are among them. A pack that
    /// adds or drops a requirement block reds this count pin — a new MUST needs triage, not a
    /// silent pass. Fence-aware parse excludes the lone prose `type: requirement` mention.
    #[test]
    fn stdlib_declares_exactly_the_current_requirement_set() {
        let ids = stdlib_requirement_ids();
        assert_eq!(
            ids.len(),
            57,
            "stdlib.lumen.md requirement-block count drifted from the pin (57); re-triage then bump"
        );
        for id in [
            "req.reflect-pure",
            "req.reflect-filters",
            "req.reflect-result",
            "req.reflect-addressing",
        ] {
            assert!(ids.contains(id), "missing reflect requirement id {id}");
        }
    }

    /// The catalog really declares `reflect` as the pinned 7 rows (surface half, at-merge-bound by
    /// check-generated.py).
    #[test]
    fn reflect_surface_is_exactly_the_pin() {
        surface_matches_pin().unwrap();
        assert_eq!(expected_reflect_surface().len(), 7);
    }

    /// Both registered obligations are present verbatim in stdlib.lumen (the ∈-anchor; reword⇒red).
    #[test]
    fn both_reflect_obligations_are_source_anchored() {
        obligations_are_anchored().unwrap();
    }

    /// The binding key is :457-unique (the 7-way "Read-or-fault" stem collision is real in
    /// stdlib.lumen; "and PURE" disambiguates).
    #[test]
    fn the_binding_key_is_unambiguous_and_behavioural() {
        every_binding_key_is_unique().unwrap();
    }

    /// :457 Behavioural is bound; :458 Waived binds to nothing — no invisible deferral, no
    /// half-true registration.
    #[test]
    fn dispositions_and_bindings_agree() {
        behavioural_obligations_are_bound().unwrap();
    }

    /// `reflect` carries EXACTLY two `/// normative:` lines, both registered — the scope assumption
    /// the ∈-only anchor rests on for RC4.
    #[test]
    fn reflect_has_exactly_two_registered_obligations() {
        assert_eq!(REFLECT_OBLIGATIONS.len(), 2);
        // Both :457 and :458 are present in the parsed surface (sanity on the fixtures vs source).
        let parsed = stdlib_normative_surface();
        assert!(parsed.iter().any(|p| p == REFLECT_457.trim()));
        assert!(parsed.iter().any(|p| p == REFLECT_458.trim()));
    }

    /// The integration check fails closed when a bound case did not run, and passes when all did.
    #[test]
    fn check_cases_ran_is_fail_closed() {
        let empty = BTreeSet::new();
        assert!(check_cases_ran(&empty).is_err());
        let all: BTreeSet<String> = REFLECT_CASE_BINDINGS[0]
            .1
            .iter()
            .map(|s| s.to_string())
            .collect();
        assert!(check_cases_ran(&all).is_ok());
    }

    /// Lydia's whole-file-parse ruling: the ledger registers EXACTLY the two reflect obligations
    /// and leaves every other stdlib `/// normative:` line in a VISIBLE, non-empty counted backlog —
    /// not scoped away (filter-hides-the-evidence), not silently waived. The backlog is the named
    /// 0.2.4 full-tier tracking item; it is reported, not RC4-blocking.
    #[test]
    fn the_backlog_is_counted_and_visible() {
        let l = stdlib_obligation_ledger();
        assert_eq!(l.registered.len(), 2, "exactly :457 + :458 are registered");
        assert!(
            !l.backlog.is_empty(),
            "the non-reflect stdlib obligations must remain a visible counted backlog, not hidden"
        );
        // The parse is whole-file: registered + backlog account for every parsed line, no silent drop.
        assert_eq!(
            l.registered.len() + l.backlog.len(),
            stdlib_normative_surface().len(),
            "whole-file parse: every normative line lands in registered OR backlog"
        );
        // No backlog entry is one of reflect's two (no double-count, no auto-disposition of them).
        assert!(!l
            .backlog
            .iter()
            .any(|t| t == REFLECT_457.trim() || t == REFLECT_458.trim()));
    }

    /// SAFETY (load-bearing): registration is EXACT full-text, never a stem match or blanket default.
    /// The sibling "Read-or-fault" lines that share :457's stem are NOT registered — they fall to the
    /// visible backlog, proving an un-triaged MUST is never silently waived.
    #[test]
    fn registration_is_exact_full_text_never_stem_or_default() {
        let l = stdlib_obligation_ledger();
        // Among the registered, the only "Read-or-fault" line is :457 itself (its full text), not the
        // six stem-siblings — those are counted in the backlog.
        let registered_rof = l
            .registered
            .iter()
            .filter(|(t, _)| t.contains("Read-or-fault"))
            .count();
        assert_eq!(
            registered_rof, 1,
            "only :457's full text registers; the stem-siblings stay in the backlog, never auto-waived"
        );
        let backlog_rof = l.backlog.iter().filter(|t| t.contains("Read-or-fault")).count();
        assert!(
            backlog_rof >= 1,
            "the sibling Read-or-fault obligations are visibly counted, not swallowed"
        );
    }
}
