"""Per-obligation coverage for one run.

Three rules this ledger holds itself to, each a guard against a way a coverage
number lies:

1. **It FAULTS ON ZERO.** A population of zero obligations is never reported as clean
   coverage. "Cannot see the source" and "the source has nothing to cover" produce the
   same comforting number, and the first is a defect. (This is not hypothetical: the
   current gate reads its stdlib ledger from a retired frozen twin via `include_str!`,
   so edits to the live source never reach it.)

2. **COVERED IS NOT DISCHARGED.** `covered` means a case exercised the obligation. It
   does not mean the obligation holds in general, and the ledger never says "passed".

   **And a FAILURE IS NEVER OUTVOTED.** An obligation with ANY failing bound claim in
   this run is `failing`, whatever else passed on it: a sibling claim, or the SAME claim
   on another scope profile. It used to read `covered` in exactly that case, because a
   failing claim was simply skipped and one passing claim was enough. The run had
   exercised the rule and seen the subject break it, and the ledger reported the
   exercise and dropped the break. `blocked` (the catalog cannot be satisfied) and
   `n/a` (not exercised) are not verdicts on the subject, so they neither cover nor
   fail.

3. **A BINDING MUST RESOLVE UNIQUELY.** A claim names an obligation by its declaration
   anchor plus a distinctive text fragment, and the ledger fails if that matches zero
   obligations (the obligation was reworded or removed) or more than one (the fragment
   is not distinctive). Binding by key hash would be unreadable AND would silently
   unbind on every reword.

Reasons an obligation can be unreachable:

    no-population      Core declares the MECHANISM; an extension supplies the
                       population. Nothing to trigger it on a core-only subject.
    out-of-scope       The op is not in v1 at all.
    transport-shaped   Reachable only over a transport this subject does not serve.
    profile-shaped     Reachable only under a scope profile this subject is not.
"""
import json
import os
import re
import tempfile
import subprocess
import sys

REASONS = ("no-population", "out-of-scope", "transport-shaped", "profile-shaped")

HERE = os.path.dirname(os.path.abspath(__file__))
V3 = os.path.dirname(HERE)
# The extractor is V3's own, reading the spec SOURCE. The independence fence binds
# `subject/` -- which reads no spec artifact at all. The witness side is MEANT to read
# the spec: that is what makes it an oracle rather than a mirror.
EXTRACTOR = os.path.join(os.path.dirname(__file__), "extract_obligations.py")


class LedgerError(RuntimeError):
    pass


# The core source moved: #751 cut the authoritative file over to the LITERATE
# `core.lumen.md`. At this pin the literate file does not exist yet, so the plain
# `.lumen` is correct HERE -- but a re-pin past the cutover would make this path wrong,
# and the honest thing is to resolve it rather than assume it. Which file was read is
# part of the coordinate, exactly as the commit is, so it is stamped in the output
# instead of being implicit.
SOURCES = ("specs/src/core/core.lumen.md", "specs/src/core/core.lumen")


def heading_population(src):
    """#940 authors the id in a level-six heading inside Requirements."""
    records = {}
    inside = fenced = False
    current = None
    for line_no, line in enumerate(src.splitlines(), 1):
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            if re.match(r"\s*---requirement:", line):
                raise LedgerError(f"in-fence requirement at {line_no}")
            continue
        if re.match(r"^#{1,5} ", line):
            if inside and not current:
                raise LedgerError(f"empty Requirements before {line_no}")
            inside = line.strip() == "##### Requirements"
            current = None
        elif inside and line.startswith("###### "):
            match = re.fullmatch(r"###### \[([a-z0-9.-]+)\] (.+)", line)
            if not match or match[1] in records:
                raise LedgerError(f"missing or repeated requirement id at {line_no}")
            current = match[1]
            records[current] = dict(key=current, anchor=current, line=line_no,
                                    key_source="authored-id", text=match[2])
        elif inside and line.strip():
            if not current or re.match(r"^[-*+] ", line):
                raise LedgerError(f"unidentified requirement at {line_no}")
            records[current]["text"] += " " + line.strip()
    if fenced or (inside and not current) or not records:
        raise LedgerError("incomplete or empty Requirements source")
    return {"carrier": "requirements-heading", "records": list(records.values())}


def population(pin):
    """Obligations at the pin, via V3's own carrier-detecting extractor."""
    src, source_path = None, None
    for candidate in SOURCES:
        got = subprocess.run(
            ["git", "-C", pin["repo"], "show",
             "%s:%s" % (pin["commit"], candidate)], capture_output=True)
        if got.returncode == 0:
            src, source_path = got.stdout, candidate
            break
    if src is None:
        raise LedgerError(
            "no core source at %s: tried %s. The authoritative file moved in the #751 "
            "literate cutover; a pin on either side of it resolves to a DIFFERENT "
            "path, and guessing one would silently measure the wrong file."
            % (pin["commit"][:8], ", ".join(SOURCES)))
    if source_path.endswith(".md") and b"##### Requirements" in src:
        data = heading_population(src.decode())
    else:
        with tempfile.NamedTemporaryFile(suffix=os.path.basename(source_path)) as tmp:
            tmp.write(src)
            tmp.flush()
            out = subprocess.run([sys.executable, EXTRACTOR, tmp.name],
                                 capture_output=True, text=True, check=True)
        data = json.loads(out.stdout)
    data["source_path"] = source_path

    if not data["records"]:
        # Rule 1.
        raise LedgerError(
            "ZERO obligations parsed from core.lumen at %s (carrier=%s). Refusing to "
            "report coverage: an empty population and an unreadable source give the "
            "same number, and one of them is a defect."
            % (pin["commit"][:8], data["carrier"]))
    return data


class Ledger:
    def __init__(self, pin):
        self.pin = pin
        self.data = population(pin)
        self.records = self.data["records"]
        self.cover = {}        # obligation key -> [claim, ...]
        self.failing = {}      # obligation key -> [failing claim, ...]
        self.unreachable = {}  # obligation key -> reason
        self.unobligated = []  # (claim, disposition, why)
        self.unused_bindings = []
        self.errors = []

    # -- binding -----------------------------------------------------------

    def _resolve(self, anchor, fragment):
        hits = [r for r in self.records
                if r.get("anchor") == anchor and fragment in r["text"]]
        if len(hits) == 1:
            return hits[0]
        raise LedgerError(
            "binding (%s, %r) matched %d obligations at %s -- %s"
            % (anchor, fragment[:40], len(hits), self.pin["commit"][:8],
               "reworded or removed" if not hits else "fragment is not distinctive"))

    def covers(self, claim, anchor, fragment):
        try:
            rec = self._resolve(anchor, fragment)
        except LedgerError as e:
            self.errors.append(str(e))
            return
        self.cover.setdefault(rec["key"], []).append(claim)

    def fails(self, claim, anchor, fragment):
        """A bound claim that FAILED. Resolved exactly as `covers` is, so a failing
        claim's binding is checked for the same staleness and ambiguity."""
        try:
            rec = self._resolve(anchor, fragment)
        except LedgerError as e:
            self.errors.append(str(e))
            return
        self.failing.setdefault(rec["key"], []).append(claim)

    def mark_unreachable(self, anchor, fragment, reason):
        assert reason in REASONS, reason
        try:
            rec = self._resolve(anchor, fragment)
        except LedgerError as e:
            self.errors.append(str(e))
            return
        self.unreachable[rec["key"]] = reason

    def asserted_without_obligation(self, claim, disposition, why):
        """A claim the witness ENFORCES that no `/// normative:` obligation covers,
        classified by WHAT KIND OF QUESTION it raises.

        This is the direction a coverage report normally cannot see, and it is three
        situations rather than one:

          obligate                   the spec states the rule as `description` prose
                                     only. The surface never saying it is the defect.
          annotation-already-covers  the requirement IS carried, by a
                                     generated-artefact annotation rather than a
                                     `///` line -- so it raises the POPULATION
                                     question, not a gap.
          genuinely-non-normative    the suite's own tightening; the spec is right not
                                     to obligate it.

        The classification says what kind of question each item is. WHICH WAY IT GOES
        IS THE SPEC OWNER'S, and `obligate` names a candidate, never a verdict.
        """
        self.unobligated.append((claim, disposition, why))

    # -- output ------------------------------------------------------------

    def report(self):
        if self.errors:
            raise LedgerError("unresolved bindings:\n  " + "\n  ".join(self.errors))
        rows = []
        for rec in self.records:
            key = rec["key"]
            if key in self.failing:
                # FIRST: a failure outranks coverage AND an `unreachable` reason. A
                # claim that reached the obligation and failed has also shown the
                # reason wrong.
                state, detail = "failing", {"failed": self.failing[key],
                                            "passed": self.cover.get(key, [])}
            elif key in self.cover:
                state, detail = "covered", self.cover[key]
            elif key in self.unreachable:
                state, detail = "unreachable", self.unreachable[key]
            else:
                state, detail = "uncovered", None
            rows.append({"key": key, "anchor": rec.get("anchor"),
                         "key_source": rec.get("key_source", "sha256-text"),
                         "state": state, "detail": detail,
                         "text": rec["text"][:160]})
        counts = {s: sum(1 for r in rows if r["state"] == s)
                  for s in ("covered", "failing", "uncovered", "unreachable")}
        return {
            "pin": self.pin["commit"],
            "tag": self.pin["tag"],
            "carrier": self.data["carrier"],
            "source_path": self.data.get("source_path"),
            "obligations": len(rows),
            "counts": counts,
            # The denominator is NOT a settled quantity. `obligations` counts
            # `/// normative:` lines at this pin, and what COUNTS as an obligation is
            # itself under decision (gastownhall/bdp#756): whether an
            # annotation-borne wire requirement earns a ledger row, and whether the
            # `description`-only behaviours below become requirements. So the
            # population is stamped with its scope and its pending question rather
            # than quoted as a bare number.
            "population_basis": {
                "counts": "authored level-six ids in Core Requirements blocks only",
                "carrier": self.data["carrier"],
            } if self.data["carrier"] == "requirements-heading" else {
                "counts": "`/// normative:` lines (anchored) at this pin",
                "carrier": self.data["carrier"],
                "may_shift": "gastownhall/bdp#756 is population-defining, not only "
                             "carrier-syntax: the `obligate` items below would ENTER "
                             "this population, and annotation-borne wire requirements "
                             "may too",
            },
            "unused_bindings": list(self.unused_bindings),
            "asserted_without_obligation_distinct": len(
                {w for _, _, w in self.unobligated}),
            "asserted_without_obligation": [
                {"claim": c, "disposition": d, "why": w}
                for c, d, w in self.unobligated],
            "rows": rows,
        }

    def render(self):
        r = self.report()
        c = r["counts"]
        out = [
            "",
            "obligation ledger — %s %s (carrier: %s)" % (r["tag"], r["pin"][:8], r["carrier"]),
            # The FILE is part of the coordinate, not an assumption: #751 moved the
            # authoritative core source, so two pins can disagree on the path itself.
            "  source        %s" % r.get("source_path"),
            "  population    %d obligations" % r["obligations"],
            "  covered       %d   (a case EXERCISED it — not 'discharged')" % c["covered"],
            "  failing       %d   (exercised, and a bound claim FAILED — never outvoted)"
            % c["failing"],
            "  unreachable   %d   (stated, with a reason)" % c["unreachable"],
            "  uncovered     %d" % c["uncovered"],
        ]
        out += ["",
                "  the denominator is NOT settled: %s" % r["population_basis"]["counts"],
                "  and #756 is population-DEFINING, so it may shift."]

        # THE UNIT IS THE LINE, AND SOME LINES BUNDLE MANY RULES. `## Provenance` is one
        # `/// normative:` line carrying at least six independent requirements -- not
        # copied forward, `committedAt` server-supplied, a no-change request records
        # none, one request minting several revisions records each, MUST NOT invent a
        # principal, a caller cannot supply `basis`. Exercising ONE of them marks the
        # row `covered`.
        #
        # So a bundled obligation carried by a single claim is the WEAKEST kind of
        # covered, and the count cannot see the difference. Reported as a distribution
        # rather than folded into the headline, because the fix is not arithmetic: it is
        # either more claims per bundled line or a finer population, which is #756's
        # question and not mine to settle.
        thin = [row for row in r["rows"]
                if row["state"] == "covered" and len(row["detail"] or ()) == 1
                and len(row["text"]) > 150]
        if thin:
            out += ["",
                    "  %d covered row(s) are LONG obligations carried by a SINGLE claim"
                    % len(thin),
                    "  — the weakest kind of covered, since one `/// normative:` line",
                    "  can carry several independent rules and exercising one marks the",
                    "  whole row. Not folded into the count: the unit is the LINE."]
            for row in thin[:6]:
                out.append("    - %s: %s…" % (row["anchor"], row["text"][:66].strip()))
        failing = [row for row in r["rows"] if row["state"] == "failing"]
        if failing:
            out += ["", "  %d FAILING row(s) — each names its failed claim(s); a passing "
                        "sibling does not clear it:" % len(failing)]
            for row in failing:
                out.append("    - %s: %s…" % (row["anchor"], row["text"][:60].strip()))
                for claim in row["detail"]["failed"][:3]:
                    out.append("        failed: %s" % claim[:110])
        if r["unused_bindings"]:
            out += ["",
                    "  %d BINDINGS MATCHED NO CLAIM — a stale needle (an"
                    % len(r["unused_bindings"]),
                    "  obligation silently stopped being covered), a case never",
                    "  written, or a REDUNDANT needle shadowed by a broader one that",
                    "  matches the same claim first — all three of which it has caught:"]
            for n in r["unused_bindings"]:
                out.append("    - %s" % n)
        items = r["asserted_without_obligation"]
        if items:
            # STATE THE UNIT. Running three scope profiles means one rule is asserted
            # three times, so a bare claim count triples the apparent number of open
            # questions. The DISTINCT RULE is the unit that matters to whoever rules
            # on them; the claim count is kept beside it, not instead of it.
            distinct = len({i["why"] for i in items})
            out += ["",
                    "  %d DISTINCT RULES are asserted with NO obligation in this "
                    "population (%d claims," % (distinct, len(items)),
                    "  since each runs once per scope profile), triaged by what KIND of",
                    "  question each raises. For `obligate` the classification is mine and",
                    "  the verdict is the spec owner's; a `ruled-` row ALREADY HAS that",
                    "  verdict and is absent only because its text has not landed yet:"]
            by = {}
            for item in items:
                by.setdefault(item["disposition"], {})[item["why"]] = None
            for disp in sorted(by):
                n = len(by[disp])
                out.append("    %s (%d distinct rule%s)" % (disp, n, "" if n == 1 else "s"))
                for why in by[disp]:
                    out.append("      - %s" % why)
        return "\n".join(out)


def self_test(pin_):
    """RULE 3, EXERCISED RATHER THAN ASSERTED.

    This ledger's docstring promises that a binding faults when its fragment matches
    ZERO obligations (reworded or removed) or MORE THAN ONE (not distinctive). The
    zero branch had fired for real; the multi-match branch never had, and an
    unexercised failure path is a promise, not a property -- the same gap as a claim
    only a stranger can fail.

    It matters now because gastownhall/bdp#700 will SPLIT compound obligations one id
    per rule, which is precisely the event that turns a once-unique fragment ambiguous.
    A silent miscount there would corrupt the number in the direction nobody checks:
    upward.
    """
    out, L = [], Ledger(pin_)
    L.covers("probe", "Provenance", "a fragment that is not in the text at all")
    out.append(("zero-match faults", bool(L.errors)))

    L2 = Ledger(pin_)
    by_anchor = {}
    for rec in L2.records:
        by_anchor.setdefault(rec.get("anchor"), []).append(rec["text"])
    shared = next(((a, "the") for a, t in by_anchor.items()
                   if sum(1 for x in t if "the" in x) > 1), None)
    if shared:
        L2.covers("probe", shared[0], shared[1])
        out.append(("multi-match faults", bool(L2.errors)))
        try:
            L2.report()
            out.append(("report() refuses a number built on a bad binding", False))
        except LedgerError:
            out.append(("report() refuses a number built on a bad binding", True))

    # A FAILURE IS NEVER OUTVOTED. Bind one passing and one failing claim to the same
    # obligation: the row must read `failing`, the count must move, and `covered` must
    # not. Red-green: before `fails()` existed this shape read `covered`.
    L3 = Ledger(pin_)
    rec = next(r for r in L3.records if r.get("anchor"))
    fragment = rec["text"]
    L3.covers("probe-pass", rec["anchor"], fragment)
    L3.fails("probe-fail", rec["anchor"], fragment)
    rep3 = L3.report()
    row = next(x for x in rep3["rows"] if x["key"] == rec["key"])
    out.append(("a failing claim is not outvoted by a passing one",
                row["state"] == "failing" and rep3["counts"]["failing"] == 1
                and rep3["counts"]["covered"] == 0))
    return out
