//! The HTTP binding's OWN Problem codes — the producer the trait-level probe cannot see.
//!
//! `every_emittable_problem_code_is_registered` (in `tests/gate.rs`) builds its code set by
//! constructing every `BdpError` variant and reading `WireProblem::from_error`. That is a real
//! guard and it works. It is also blind to half the problem.
//!
//! THERE ARE TWO PRODUCERS OF PROBLEM CODES IN THIS SUBJECT. The trait layer turns a `BdpError`
//! into a Problem; the HTTP binding writes Problems DIRECTLY, via `problem_body(status, code,
//! detail)`, for faults that never become a `BdpError` at all -- an unroutable path, a malformed
//! envelope, a refused query parameter. 26 such call sites exist in `server.rs`, and NONE of them
//! passes through `from_error`, so none is reachable by that probe.
//!
//! The effect is the shape that is hardest to notice: a guard whose coverage reads as complete
//! because it is exact, vacuity-checked and green, while the population it measures is the smaller
//! of two. Fourteen of the 26 sites emit a code absent from D.9's registry, and the gate has been
//! green through every one of them. `bad-request` alone accounts for 12 -- a spelling that appears
//! nowhere in `core.lumen`. It was 16 and 14 until the write-model ruling classified the two
//! write-body parse sites; the counts here are the measured breakdown, not a target.
//!
//! WHAT THIS GUARD CANNOT SEE: FITNESS. It asks "is this code REGISTERED?" and never "is this the
//! RIGHT code for this condition?" Those are different questions and only the first is mechanical.
//! Demonstrated in this very tree: the four `unadvertised()` sites emit `limit-exceeded`, which IS
//! in D.9, so this guard passes them in silence -- and they are the sites that
//! carry three covered denominator rows. A registry guard over a mapping is structurally incapable
//! of catching a call site that picked the wrong registered code; a peer proved the same hole in
//! her own variant-to-(status,code) tripwire, which is green and correctly green while four of her
//! call sites choose the wrong variant. Any future guard keyed on the mapping inherits this hole.
//!
//! WHY A SOURCE PARSE RATHER THAN A PROBE. These sites are reached by malformed or unroutable
//! requests, so exercising all 26 over the wire would mean 26 new cases, several of them for paths
//! the router rejects before any op is chosen. The parse reads the producer instead, and the
//! population count below is what keeps the parse honest: a call site written in a form the parser
//! cannot read changes the COUNT, so it fails rather than going silently uncounted. That is the
//! repair for a parser whose defect would otherwise be an undercount -- pin the population, not
//! just the findings.

/// The five codes #473 moved OUT of Core's D.9, to packs that do not exist yet.
///
/// A NEGATIVE LIST, not a mirror, and that is why it needs nothing from the packs: a Core binding
/// must never emit one of these, which holds whether or not a pack ever registers them. So this
/// check is live today while the positive direction -- "is this code registered in the pack that
/// owns it?" -- waits on appendices that wait on a ruling.
///
/// THEY ARE REGISTERED NOWHERE AT PRESENT. Every occurrence of all five in `specs/` is the removal
/// notice in Core's D.9 or its generated rendering; there is no call pack and no Types pack in the
/// tree to have received them, and the four packs that DO exist (issue, memory, ops, stdlib) carry
/// no code register. So they are declared in no register and bound to no status row.
///
/// WHY A MEMBERSHIP CHECK ALONE CANNOT SEE THIS: the removal notice NAMES all five while saying
/// they have moved out, so a grep asking "are these still homed?" returns yes over five codes that
/// are homed nowhere. A check that cannot return no does not merely fail to inform -- it conceals,
/// and this is the concealed thing. The register is parsed from the enumeration lines for exactly
/// that reason (`problem_codes()`), which is why `mode-refused` showed up as unregistered at all.
pub const PACK_CODES: &[(&str, &str)] = &[
    ("callable-not-found", "call pack"),
    ("callable-unavailable", "call pack"),
    ("mode-not-supported", "call pack"),
    ("mode-refused", "call pack"),
    ("type-not-installed", "Types pack"),
];

/// The HTTP binding's source, read at compile time so the parse cannot drift from the binary.
pub const HTTP_BINDING: &str = include_str!("../../subject/bdp-protocol/src/server.rs");

/// Every `problem_body(<status>, "<code>", ...)` call in the HTTP binding, as `(status, code)`.
///
/// Parses the CALL, not the line: the status and code may sit on separate lines, and five of the
/// real sites do. A line-anchored pattern would miss exactly those and report a tidy undercount.
pub fn http_layer_problem_sites() -> Vec<(u16, String)> {
    // COMMENT LINES ARE STRIPPED FIRST, because the file being scanned documents the very helper
    // this marker names. `server.rs` already carries one such mention -- a doc comment reading
    // "the first version of this helper passed `problem_body(400, code, ..)`" -- so the raw file
    // holds 28 occurrences of the marker against 26 calls: that mention plus the definition.
    //
    // THE CURRENT MENTION IS REJECTED ANYWAY, and only by luck of phrasing. The parse below is
    // positionally anchored -- three digits, then `,`, then `"` immediately, each step matching or
    // giving up -- so `problem_body(400, code, ..)` dies at the quote because `code` is unquoted.
    // A doc example written with a real quoted code, `problem_body(400, "invalid-parameter", ..)`,
    // would be ACCEPTED, inflate the count by one, and the natural repair would be to bump `SITES`
    // to 27 -- which is accepting a count of PROSE as a count of emissions.
    //
    // A peer hit the same class and fixed it by building her marker at runtime so it could not be
    // spelled in the file. That fits HER geometry, where the scanner lives inside the file it
    // scans. It does nothing here: the mention is in the SUBJECT, which this gate does not own and
    // which is right to document its own helpers. Stripping comments is the fix for this shape.
    //
    // Multi-line calls survive the strip: the status and code may sit on separate lines, but a
    // comment never appears in the middle of a call, so dropping whole comment lines and rejoining
    // keeps every real site intact.
    let source: String = HTTP_BINDING
        .lines()
        .filter(|l| !l.trim_start().starts_with("//"))
        .collect::<Vec<_>>()
        .join("\n");
    let s = source.as_str();
    let needle = "problem_body(";
    let mut out = Vec::new();
    let mut i = 0usize;
    while let Some(p) = s[i..].find(needle) {
        let at = i + p;
        i = at + needle.len();
        // The DEFINITION is not a call site. Matching it would read the first string literal in
        // the function body (`retry: "never"`) as a code -- which is precisely what the first
        // version of this census did, inventing a code that does not exist.
        if s[..at].ends_with("fn ") {
            continue;
        }
        let t = s[i..].trim_start();
        let digits: String = t.chars().take_while(char::is_ascii_digit).collect();
        if digits.len() != 3 {
            continue;
        }
        let rest = t[digits.len()..].trim_start();
        let Some(rest) = rest.strip_prefix(',') else { continue };
        let Some(rest) = rest.trim_start().strip_prefix('"') else { continue };
        let code: String = rest.chars().take_while(|&c| c != '"').collect();
        if code.is_empty() || !code.chars().all(|c| c.is_ascii_lowercase() || c == '-') {
            continue;
        }
        let Ok(status) = digits.parse::<u16>() else { continue };
        out.push((status, code));
    }
    out
}

/// Codes the HTTP binding emits that D.9 does not register, with the repair each one needs.
///
/// Registered so the gate is green on the KNOWN set and red on a new one -- the same contract as
/// `CODES_USED_BUT_UNREGISTERED` on the spec side. Every entry is a defect with an owner, not an
/// exemption.
pub const HTTP_CODES_WITHOUT_A_REGISTER_ENTRY: &[(&str, &str)] = &[
    (
        "bad-request",
        "11 sites, all 400 (was 12; `import`'s wrong media type moved to `415` `unsupported-media-type` \
         by the 2026-12-11 ruling. Was 14 before that; the write-model ruling, #468 @18ac8796, classified the two \
         write-body parse sites in `do_create`/`do_put` -- an undefined envelope member is \
         `invalid-parameter`, a body outside the vocabulary is `malformed-request`). Appears nowhere in core.lumen and in no D.9 register; D.8's 400 row \
         resolves to `malformed-request` OR `invalid-parameter`, and which one each site takes is \
         a per-site read of that row: in an operation's vocabulary and advertised false is a \
         statable decline (`invalid-parameter`), outside its vocabulary is malformed. \
         CLOSES WHEN: each of the remaining 11 sites is classified under D.8 and this entry's count reaches 0.",
    ),
    (
        "not-implemented",
        "1 site by SPELLING (`unmapped`), 29 call sites, FOUR distinct conditions. The single \
         spelling is what hid them: counting codes found one gap, and counting CONDITIONS found \
         four, each needing a different answer. Classified by the arm that reaches it, not by the \
         detail string. \
         (a) 14 sites -- `Ok(res) if res.not_implemented`, i.e. the scope does not support the \
         primitive. core.lumen#Capabilities is normative that this is refused `capability-not-supported`, \
         which D.8's 405 row (core.lumen#d8-405) binds to 405, naming `patch where a Scope offers no patch` explicitly. \
         This subject emits that code NOWHERE. A conformance gap with a known answer. \
         (b) 4 sites -- an ADVERTISED-FALSE option, which is a different thing entirely: list \
         `where` (core.lumen#listCondition), pull `transport=jsonl` (core.lumen#PullCaps) and `transport=sse` (core.lumen#PullCaps), async `call` mode \
         (core.lumen#CallCaps). The capability EXISTS in the op's record and this scope advertises it false \
         (`PullCaps { sse: false, jsonl: false, .. }`), so D.8's 400 row (core.lumen#d8-400) makes it a decline the \
         op can STATE: `400 invalid-parameter`. Same reasoning the spec owner ruled for \
         `ExportCaps.selector` and extended to get/list/pull. The binding has this INVERTED -- an \
         out-of-vocabulary `transport` token already answers 400 while these in-vocabulary ones \
         answer 501, so the harsher undeclared status goes to the gentler cases. NOTE: list \
         `where` is entangled with the 0.2.4 filter-model question (per-op `PullCaps.filter` vs \
         scope-wide `ListCaps.conditions` vs `ExportCaps` having no filter field at all), so its \
         code cannot be settled before that model is. \
         RULED 2026-11-27 (#460 `ae703386`), and the 400-vs-405 half is CLOSED: \
         `capability-not-supported` (405) is scoped to an un-offered PRIMITIVE; an advertised-false \
         option on an OFFERED primitive is 400 `invalid-parameter`. The axis is fixability -- \
         primitive absent, the caller cannot fix the request; option declined, the caller omits it. \
         `or feature` was removed from the 405 row and :2158 aligned to `primitive`, so the scope \
         is now uniform across :993/:1573/:1615/:2088/:2158 (checked tolerant of line breaks: \
         :1573 wraps `un-offered` and `primitive` onto separate lines, and a line-anchored grep \
         misses it). Verified prose-only: :688, :1532 and :1626 untouched, and the gate is green on \
         `ae703386` + main at 28+2 passed, so REGISTRY 23 / VERB_SITES 11 stand. \
         SO THE FOUR `unmapped()` SITES ARE SETTLED AT 400 -- pull `sse`, pull `jsonl`, async \
         `call` mode, and list `where` once its filter model lands. \
         WHAT IS STILL OPEN IS THE 400-vs-422 HALF, which that ruling did not engage: \
         #460 makes visible without creating. The scope of `capability-not-supported` is stated \
         three ways: `un-offered PRIMITIVE` (core.lumen lines 993, 1573, 1615), `un-offered CAPABILITY` (core.lumen#d8-405), \
         and, in #460's rewritten 405 row, `any un-offered primitive or FEATURE (an un-offered \
         capability is declined here, never 501)`. An advertised-false `selector` or `sse` is a \
         capability FIELD, so the broader two readings reach it -- at 405. D.8's 400 line \
         (core.lumen#d8-400) reaches the same cell at 400 `invalid-parameter`, and that is what the spec \
         owner ruled for `ExportCaps.selector`. Both lines are normative and they disagree on the \
         STATUS. \
         THE SCOPING THAT HONOURS BOTH RATIONALES, offered as a reading and not a ruling: the 405 \
         rationale is that the caller CANNOT fix the request -- the operation is not available \
         here, which is what 405 means. The 400 rationale is the owner's own words, that `the \
         capability is advertised, so a client reads it and omits select rather than being \
         refused` -- i.e. the caller CAN fix the request. So the line falls on FIXABILITY: \
         primitive absent -> 405; an option declined on a primitive that IS offered -> 400. #460's \
         `or feature` cuts across that, and #460 merges FIRST. \
         THIS BLOCKS NOTHING HERE and is not ours to rule, but it does gate the five-part \
         `select` -> `invalid-parameter` change: if `feature` carries, that change is 405, not 400. \
         AND (b) IS 8 SITES, NOT 4, ACROSS TWO CODES -- found because a peer confessed that her \
         census of this class had been scoped to where MY instances lived, which is exactly what \
         mine was. I keyed the census on `unmapped(` call sites, so it could only ever find \
         advertised-false cases that already answered 501. A second helper answers the SAME \
         condition differently: `unadvertised()` returns 422 `limit-exceeded` for \
         `clientProposedId: false` (core.lumen#CreateCaps), `ifMatch: false` on put (core.lumen#PutCaps), `ifAbsent: false` \
         (core.lumen#PutCaps) and `ifMatch: false` on patch (core.lumen#PatchCaps). So this subject answers advertised-false \
         with 501 at four sites and 422 at four others, depending only on which helper the path \
         reaches -- an inconsistency invisible to any census keyed on a code. \
         THE 422 SITES LOOK WRONG TOO, and this is the consequential part. #460 adds an explicit \
         test to D.8's 422 row (core.lumen#d8-422-membership): `MEMBERSHIP TEST: a fault belongs at 422 IFF shrinking the request \
         fixes it; a well-formed body that is simply unusable is 400, not 422`. Dropping an \
         `If-Match` header is not SHRINKING anything, and `ifMatch: false` is an off switch rather \
         than a bound -- so these fail the IFF. Main already carried the weaker form of the same \
         test (`fixed by shrinking the request`), so the defect pre-dates #460; #460 only makes it \
         undeniable. \
         AND IT REACHES THE HEADLINE NUMBER, which is why it is recorded here rather than left in \
         a message. `op/create/fault/422` (claimed at tests/gate.rs:3279), `op/put/fault/422` and \
         `op/patch/fault/422` (both at :3314) are claimed SOLELY by \
         `the_capability_duals_are_refused_422`, via the advertised-false path, asserting \
         `(422, limit-exceeded)`. That case's own prose says 422 `says the guard is not offered \
         here` -- i.e. it is keyed on precisely the condition the membership test excludes. If \
         advertised-false is not 422, those three rows lose their only coverage and the grid is \
         45/51, not 48/51. \
         NOT TREATED AS SETTLED, AND THE CLAUSE THAT KEEPS IT OPEN IS NAMED: core.lumen#ServiceLinks -- \
         `Each limit record is the advertise side of a dual: the matching limit-exceeded (422) is \
         the enforce side`. `PutCaps.ifMatch` lives in a limit record, so 1626 reaches it, and \
         `unadvertised()` (server.rs:1180-1192) cites that clause verbatim as its grounds. Against \
         it stand :688 and :1532, both normative, defining `limit-exceeded` as `the hard rejection \
         of a request that exceeds a static capability bound (e.g. maxBatch), fixed by shrinking \
         the request` -- which an `If-Match` header does not. And D.8's 405 row (core.lumen#d8-405) reaches the same cell a \
         third way, at 405, by calling it an `un-offered capability`. THREE clauses, three \
         statuses, one cell. \
         THE TWO REFERENCE IMPLEMENTATIONS ARE IN DOCUMENTED CONTRADICTION ON IT, which is better \
         evidence than either tree alone: this subject's `unadvertised()` doc concludes 422 and \
         says so citing core.lumen#ServiceLinks, while the cleanroom's `wire.rs:764` defines `limit-exceeded` as \
         `past its advertised bounds ... DISTINCT from capability-not-supported (not advertised)` \
         and routes the same condition there. Both read real spec text; they diverge because 1626 \
         and 688/1532 disagree. The peer's sites are condemned by her OWN crate's contract and so \
         need no ruling; these are not, and folding them together would borrow a verdict the \
         evidence here does not support. \
         WORTH PRESERVING WHATEVER IS RULED: `unadvertised()`'s doc also draws the in-vs-out of \
         vocabulary line correctly and separately -- `If-None-Match` on patch is 400 because \
         `ifAbsent` is not a field of `PatchCaps` at all. That half matches D.8 and is \
         not in question; only in-vocabulary-advertised-false is. \
         So it is a question with a measured consequence, not a defect to fix here -- but it is the \
         one item in this register that can move the published coverage figure, and the figure \
         should not be quoted as settled while it is open. \
         (c) 10 sites -- a `None` arm on `res.value`, which sits AFTER the `not_implemented` guard \
         in the same match and is therefore reachable ONLY when `not_implemented == false`. The \
         scope has just claimed it implements the primitive and returned no value. Answering \
         `not-implemented` asserts the opposite of the flag that got us here, about a primitive \
         the advertisement says is offered -- the advertised-implies-implemented breach, \
         manufactured by the protocol layer rather than the backend. The detail strings are honest \
         (`list returned no value`) while the code contradicts them, which is why reading the file \
         never caught it: a true sentence beside a false one. FOUND BY A PEER in her own tree, \
         after I told her hers was the correct one; she checked BECAUSE the compliment flattered \
         her. D.9's register has no code for `the scope broke its own contract`, and \
         `temporarily-unavailable` is wrong because it tells a client to retry something that is \
         not transient. REACHABILITY IS NOT PROMISED: no case constructs such a scope and the \
         in-memory backends may never do it, so these may be arms with no path to them -- and an \
         unreachable arm holds a false answer with no statistical tell. `Server` wraps any \
         `impl BdpScope`, so reachability is not ours to guarantee either way. \
         (d) 1 site -- `Route::ScopeEval`, a route this binding does not bind at all. \
         Plausibly the one place 501 is right, and the only one left needing the per-op \
         vs protocol-wide ruling. \
         NOT FIXED: the core wire is frozen at 0.2.3-rc1 and (a)+(b)+(c) are 28 paths of live \
         response. CLOSES WHEN: post-freeze, (a) answers 405 `capability-not-supported`, (b) \
         answers 400 `invalid-parameter` (after the filter model for list `where`), (c) gets a \
         code that does not exist yet, and (d) is ruled.",
    ),
    (
        "mode-refused",
        "2 sites in the subject's `call` handler (`server.rs`), both at 500. MOVED out of Core's D.9 \
         by the D.9 reconciliation (#473): `call`/mode advertises under its own package, so Core no \
         longer registers it, but this Core+packs subject still emits it as a call-mode fault. \
         DISTINCT from `not-implemented` (b)'s async-`call` site, which is the scope not OFFERING \
         the async mode (an advertised-false decline); `mode-refused` is the scope UNDERSTANDING the \
         mode on a VALID request and declining to honour it — a backend-CONTRACT violation, so \
         `503`/retry would reproduce it, not recover. Its 500 STATUS is OFF-SURFACE (ruling B′, #473: \
         the 5xx band is not a conformance point — framework or intermediary may emit it), so the \
         gate does not fault the status; what remains open is the CODE half. \
         CLOSES WHEN: the call pack declares its own D.9 and the gate reads pack registries. \
         (Mirrors `DIRECT_CODES_NOT_REGISTERED`'s `mode-refused` entry in `lib.rs`; this register \
         is the HTTP-layer witness of the same gap.)",
    ),
];

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeSet;

    /// THE POPULATION IS PINNED, which is what makes a source parse trustworthy.
    ///
    /// The parse's failure mode is an UNDERCOUNT -- a call written in a shape it cannot read simply
    /// does not appear, and every check below would then pass over a short set. An exact count
    /// turns that silence into a failure. The message names both directions, because a site
    /// legitimately added or removed is a normal change and not a parser bug.
    #[test]
    fn the_http_binding_parse_is_not_vacuous() {
        let sites = http_layer_problem_sites();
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
        // a REGISTERED code, so `UNREGISTERED_SITES` does not move -- rather than store a value it
        // could only echo non-conformantly on a later `get`.
        //
        // 29 -> 31: `do_pull` now reads `from` instead of hardcoding it to `None` (the executed-case
        // binding follow-up). Two literal refusals the scanner sees: a malformed `from` value faults
        // `(400, "invalid-parameter")`, and `after` + `from` supplied together -- mutually exclusive
        // resume points per the then `ReadRequest` -- fault `(400, "malformed-request")`. BOTH codes
        // are REGISTERED (D.8's 400 row names both), so `UNREGISTERED_SITES` does not move.
        //
        // 31 -> 32: `do_list` now carries `?sort=` (#548/#498 sort param). `parse_sort` structurally
        // validates the value and the scanner sees ONE literal refusal: a malformed `sort` (not a JSON
        // array of sort keys, a bad `direction`, a non-string field segment) faults
        // `(400, "invalid-parameter")`. The bad-FIELD refusal (a first segment outside the nine roots)
        // is NOT a literal here -- it rides the scope's `list` via `problem_response(&BdpError)`, the
        // same instrument blind spot named above. The one visible code is REGISTERED, so
        // `UNREGISTERED_SITES` does not move.
        //
        // 32 -> 33: `query_bool`'s out-of-vocabulary flag value on `do_delete` (delete-RI robustness,
        // #543). `?cascade=`/`?dryRun=` accept only `true`/`false`; any other spelling (the typo `tru`)
        // was read as `false` and silently committed a preview, so it now refuses `(400,
        // "malformed-request")` -- a REGISTERED code, so `UNREGISTERED_SITES` does not move.
        //
        // 33 -> 34: `list` retired for `enumerate`, a channel factory, and the binding now serves
        // `pull` of the channels `enumerate`/`revisions` open (`Server::pull_opened`). ONE literal
        // refusal site the scanner sees, shared by two triggers: `from` on such a pull
        // (the then `ReadRequest`) and an `after` that is not a cursor of that channel
        // (core.lumen#Cursor). Both `(400, "invalid-parameter")`, REGISTERED, so
        // `UNREGISTERED_SITES` does not move.
        //
        // 34 -> 33: `transport` became `pull`'s alone, so `refuse_format` (the `(400,
        // "invalid-parameter")` refusal `enumerate`, `revisions` and `export` shared) is gone. A
        // REGISTERED code, so `UNREGISTERED_SITES` does not move.
        //
        // 33 -> 34: `intrinsic_not_pinnable`, the 400 for a pinned read or `revisions` of an
        // Intrinsic resource (#695). A REGISTERED code.
        //
        // 34 -> 35: `refuse_reserved_root`, the one literal site for every client write under a
        // reserved root (`sys`, `bdp`) nothing sanctions -- `create`'s `requestedId`, `put`,
        // `patch`, `delete` and each `apply` member (core.lumen#PathString, #925). `(400,
        // "invalid-parameter")`, a REGISTERED code.
        //
        // 35 -> 36 (#942/#948, 2026-12-13): the cursor and sink handlers replaced the channel ones.
        // #946 drops two export refusals, adds history from refusal.
        const SITES: usize = 35;
        assert!(
            sites.len() == SITES,
            "parsed {} `problem_body` call sites in the HTTP binding, expected {SITES}. {} Every \
             count on this page is computed over this set:\n  {sites:?}",
            sites.len(),
            if sites.len() < SITES {
                "FEWER — EITHER a site was removed (a normal change: update SITES), OR a site is \
                 written in a form this parser cannot read and is going UNCHECKED. Rule the second \
                 out first: an undercount here is silent everywhere else."
            } else {
                "MORE — sites were added. Classify each new code before updating SITES. AND RULE \
                 OUT A DOC EXAMPLE FIRST: a comment in the binding that spells a complete call \
                 with a quoted code parses as a site, and bumping SITES to absorb it accepts a \
                 count of prose as a count of emissions. Comment lines are stripped before the \
                 scan, so this should be impossible -- if the count rose by one and no call was \
                 added, suspect the strip before the pin."
            }
        );
        // DISCRIMINATING, not merely non-empty: a parser that returned a fixed stub, or that read
        // the wrong token, would still satisfy a count. These two are known to be present and are
        // of different shapes -- one registered, one not.
        let codes: BTreeSet<&str> = sites.iter().map(|(_, c)| c.as_str()).collect();
        for expect in ["malformed-request", "bad-request"] {
            assert!(
                codes.contains(expect),
                "`{expect}` is not among the parsed codes, so the parse is reading something other \
                 than the code argument: {codes:?}"
            );
        }
    }

    /// No code the HTTP binding emits belongs to a pack, unless it is a registered known gap.
    ///
    /// THE HOLE THIS CLOSES, named by a peer who found the mirror of it in her own tree: nothing
    /// here was watching the pack dimension, and the call pack's four codes are exactly what a
    /// `call` route reaches for. `mode-refused` is already emitted at two sites and is exempt only
    /// because it carries a register entry above; a SIXTH pack code arriving in a new refusal would
    /// have passed in silence.
    ///
    /// NOT THE SAME CHECK as `every_http_layer_code_is_registered`. That one asks whether a code is
    /// in SOME register and would be satisfied the moment a pack registry existed and was read.
    /// This one asks whether a CORE path is emitting a code Core does not own, which stays wrong
    /// even after the packs register them -- the code gaining a home does not give this binding the
    /// right to emit it.
    #[test]
    fn no_core_path_emits_a_pack_code_unregistered() {
        let exempt: BTreeSet<&str> =
            HTTP_CODES_WITHOUT_A_REGISTER_ENTRY.iter().map(|(c, _)| *c).collect();
        let packs: BTreeSet<&str> = PACK_CODES.iter().map(|(c, _)| *c).collect();
        let offenders: BTreeSet<(u16, String)> = http_layer_problem_sites()
            .into_iter()
            .filter(|(_, c)| packs.contains(c.as_str()) && !exempt.contains(c.as_str()))
            .collect();
        assert!(
            offenders.is_empty(),
            "the HTTP binding emits pack-owned code(s) with no register entry: {offenders:?}. \
             #473 moved these out of Core's D.9, so a Core path emitting one is claiming a \
             vocabulary it does not own -- and they are registered NOWHERE today, so a client has \
             no stable problem-type URI to branch on. Either emit Core's own spelling for the \
             condition, or register it above with the repair it needs."
        );
        // DISCRIMINATING: the filter must actually be capable of selecting something, or this
        // passes because the predicate is dead rather than because the binding is clean. One pack
        // code IS emitted here (`mode-refused`, two sites) and is caught by the exemption -- so the
        // pack side of the predicate is exercised on real data every run.
        let emitted_packs: BTreeSet<String> = http_layer_problem_sites()
            .into_iter()
            .map(|(_, c)| c)
            .filter(|c| packs.contains(c.as_str()))
            .collect();
        assert!(
            !emitted_packs.is_empty(),
            "no pack code is emitted at all, so the pack half of the filter above never ran. If \
             `mode-refused` was legitimately re-coded, drop its register entry in the same change \
             and replace this arm with the reason the predicate is now dead."
        );
    }

    /// The guard itself: no code reaches the wire from the HTTP layer without a register entry.
    #[test]
    fn every_http_layer_code_is_registered() {
        let registry: BTreeSet<String> = crate::problem_codes().into_iter().collect();
        let known: BTreeSet<&str> =
            HTTP_CODES_WITHOUT_A_REGISTER_ENTRY.iter().map(|(c, _)| *c).collect();
        let unregistered: BTreeSet<String> = http_layer_problem_sites()
            .into_iter()
            .map(|(_, c)| c)
            .filter(|c| !registry.contains(c) && !known.contains(c.as_str()))
            .collect();
        assert!(
            unregistered.is_empty(),
            "the HTTP binding emits code(s) absent from D.9 and unregistered here: \
             {unregistered:?}. A code outside D.9 has no stable problem-type URI, so a client told \
             to branch on it has nothing to branch against. Either classify it under D.8 and emit \
             the registered spelling, or register it here with the repair it needs."
        );
    }

    /// BOTH DIRECTIONS. An entry that has been fixed, or whose code D.9 has since adopted, is a
    /// false claim about this subject and must go in the change that fixed it -- otherwise the
    /// register slowly becomes a list of things that used to be wrong, which reads exactly like a
    /// list of things that are.
    #[test]
    fn the_http_register_names_only_live_gaps() {
        let registry: BTreeSet<String> = crate::problem_codes().into_iter().collect();
        let emitted: BTreeSet<String> =
            http_layer_problem_sites().into_iter().map(|(_, c)| c).collect();
        let stale: Vec<&str> = HTTP_CODES_WITHOUT_A_REGISTER_ENTRY
            .iter()
            .map(|(c, _)| *c)
            .filter(|c| registry.contains(*c) || !emitted.contains(&c.to_string()))
            .collect();
        assert!(
            stale.is_empty(),
            "these entries are no longer live gaps — either D.9 now registers the code, or the \
             binding no longer emits it — so each is a false claim: {stale:?}. Remove them in the \
             change that closed them."
        );
    }

    /// The count of UNREGISTERED sites, pinned exactly so progress is visible and regression fails.
    /// A floor (`<= 14`) would pass while a 13th `bad-request` was added.
    #[test]
    fn the_unregistered_site_count_is_pinned() {
        let registry: BTreeSet<String> = crate::problem_codes().into_iter().collect();
        let n = http_layer_problem_sites()
            .iter()
            .filter(|(_, c)| !registry.contains(c))
            .count();
        //
        // 16 -> 15: `ProblemCode` gained `unsupported-media-type` and D.8's 415 row names it
        // (#759), so the binding's one 415 site now emits a registered code and its register
        // entry is gone.
        //
        // 15 -> 14: `import`'s wrong media type now answers `415` `unsupported-media-type` (ruled
        // 2026-12-11) instead of `400` `bad-request`, so one `bad-request` site is gone.
        //
        // 14 -> 12 (#942/#948, 2026-12-13): the channel `push` handler's two `bad-request` sites
        // left with it; the sink handler answers `malformed-request`/`invalid-parameter`.
        // Two unregistered export refusals retired with that primitive.
        const UNREGISTERED_SITES: usize = 10;
        assert!(
            n == UNREGISTERED_SITES,
            "{n} HTTP-layer sites emit an unregistered code, expected {UNREGISTERED_SITES}. {}",
            if n < UNREGISTERED_SITES {
                "FEWER — sites were repaired. Lower the constant in the same change, and drop any \
                 register entry that has reached zero sites."
            } else {
                "MORE — a new site emits an unregistered code. Classify it under D.8 before \
                 raising this."
            }
        );
    }
}
