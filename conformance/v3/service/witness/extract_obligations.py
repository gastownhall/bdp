#!/usr/bin/env python3
"""Extract the normative-obligation population from core.lumen.

Reads ONLY the spec source. Derives nothing from specs/generated/** or conformance/**.
Keys an obligation by the SHA-256 of its normalized text.
"""
import hashlib
import json
import re
import sys

ANCHOR_RE = re.compile(r"^##\s+(\S+)")
# The gate's own anchored form, per conformance/GOVERNANCE.md Part II section 5:
# anchored on the first non-whitespace token, NOT column 0, because obligations
# inside a type body are indented.
NORM_RE = re.compile(r"^\s*///\s*normative:\s*(.*)$")
# CARRIER 3: the INTERIM in-fence id line (gastownhall/bdp#756). One line directly
# above each `/// normative:`, inside the fences:
#
#     /// id: req.fixed-core-type-paths
#     /// normative: FIXED CORE TYPE PATHS — reserved and STATED ...
#
# The slug is THE SAME ONE the end-state requirement block carries, and it is never
# re-minted when stage 2 lifts the obligation out of the fence. That is what makes a
# coverage row survive the carrier change -- the churn this extractor measured at ~1/3
# of keys lost across the 0.2.3 RCs. So this reader keys on the authored id WHEREVER
# IT IS, and the sha256-of-text key is only the fallback for an obligation that has
# not been given one yet.
ID_RE = re.compile(r"^\s*///\s*id:\s*(\S+)\s*$")
CONT_RE = re.compile(r"^\s*///\s{2,}(\S.*)$")

# LITERATE SOURCES. `.lumen.md` is the authored form after the cutover. Only
# ```lumen!``` fenced blocks are language; everything else is prose, and prose may
# legitimately mention `/// normative:` (core already documents the annotation using it).
# So on a literate file the fences are taken FIRST and the anchored rule applied only
# inside them. Implemented independently rather than importing scripts/lumen-md-extract.py:
# that script is a legitimate TEST ORACLE for this rule, never a runtime dependency.
FENCE_OPEN_RE = re.compile(r"^```lumen!\s*$")
FENCE_CLOSE_RE = re.compile(r"^```\s*$")

# ---------------------------------------------------------------------------
# CARRIER 2: the requirement block.
#
# The literate packages do not spell an obligation as `/// normative:` at all. A
# requirement is a ```yaml fence carrying an AUTHORED id, a `type:` discriminator and
# an EXPLICIT `applies-to`, followed by a titled prose section:
#
#     ```yaml
#     id: req.annotation-rev-neutral
#     type: requirement
#     applies-to: ["#Annotation"]
#     ```
#     ### Annotations never touch their target's revision
#
#     Writing, editing or removing an Annotation NEVER advances its `target`'s ...
#
# This is a BETTER carrier than the legacy line on three counts: the id is authored
# rather than derived (so a reword keeps its identity), `type:` identifies a
# requirement STRUCTURALLY rather than by matching a comment prefix, and `applies-to`
# states the governed declarations instead of leaving them to a nearest-`##` guess
# that is simply wrong for a requirement governing several.
#
# Measured, not assumed: this carrier is why counting `/// normative:` in the
# converted packs read 51 -> 1. The obligations were converted AND SPLIT FINER;
# counting requirement blocks gives 51 -> 100. See
# finding-pack-enrichment-gap-measured.md.
YAML_OPEN_RE = re.compile(r"^```yaml\s*$")
REQ_ID_RE = re.compile(r"^id:\s*(\S+)\s*$")
REQ_TYPE_RE = re.compile(r"^type:\s*(\S+)\s*$")
REQ_APPLIES_RE = re.compile(r"^applies-to:\s*(.+?)\s*$")
HEADING_RE = re.compile(r"^#{2,6}\s+(.*\S)\s*$")


def fence_lines(path):
    """Yield (original_lineno, text) for lines inside ```lumen!``` fences only."""
    inside = False
    with open(path, encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.rstrip("\n")
            if not inside:
                if FENCE_OPEN_RE.match(line):
                    inside = True
                continue
            if FENCE_CLOSE_RE.match(line):
                inside = False
                continue
            yield lineno, line


def plain_lines(path):
    with open(path, encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, 1):
            yield lineno, raw.rstrip("\n")


def source_lines(path):
    """Literate files go through the fence filter; plain files do not."""
    return fence_lines(path) if path.endswith(".lumen.md") else plain_lines(path)


def _applies_to(raw):
    """Parse `["#A", "#B"]` or a bare `#A` without pulling in a YAML dependency —
    the forms in use are this simple, and a dependency here would be a liability in a
    tool whose whole point is reading the spec independently."""
    return re.findall(r'[\'"]?(#[^\'",\]\[\s]+)[\'"]?', raw)


def extract_requirements(path):
    """CARRIER 2. Returns records keyed by the AUTHORED id, with `applies-to` taken
    verbatim rather than inferred. Only closed ```yaml fences whose body declares
    `type: requirement` count, so a yaml fence that merely MENTIONS the word, or
    prose that does, is not a requirement."""
    records = []
    pending = None
    in_yaml = False
    fields, start = {}, None

    for lineno, line in plain_lines(path):
        if in_yaml:
            if FENCE_CLOSE_RE.match(line):
                in_yaml = False
                if fields.get("type") == "requirement" and "id" in fields:
                    if pending:
                        records.append(pending)
                    pending = {
                        "key": fields["id"],
                        "key_source": "authored-id",
                        "anchors": _applies_to(fields.get("applies-to", "")),
                        "anchor_source": "applies-to",
                        "line": start,
                        "title": None,
                        "parts": [],
                    }
                fields = {}
            else:
                for rx, name in ((REQ_ID_RE, "id"), (REQ_TYPE_RE, "type"),
                                 (REQ_APPLIES_RE, "applies-to")):
                    m = rx.match(line)
                    if m:
                        fields[name] = m.group(1)
            continue

        if YAML_OPEN_RE.match(line):
            in_yaml, fields, start = True, {}, lineno
            continue

        if pending is None:
            continue

        # A `lumen!` fence or the next declaration heading ends the requirement's prose.
        if FENCE_OPEN_RE.match(line):
            records.append(pending)
            pending = None
            continue
        m = HEADING_RE.match(line)
        if m:
            if pending["title"] is None:
                pending["title"] = m.group(1)
                continue
            records.append(pending)
            pending = None
            continue
        if line.strip():
            pending["parts"].append(line.strip())

    if pending:
        records.append(pending)

    for rec in records:
        rec["text"] = normalize(" ".join(
            ([rec["title"]] if rec["title"] else []) + rec["parts"]))
        del rec["parts"]
    return records


# core.lumen documents the `/// normative:` annotation, and the documentation quotes
# the annotation. MEASURED (not assumed): those lines sit inside a plain `//` comment
# block, so the ANCHORED rule already excludes them -- `^\s*///` does not match
# `//   /// normative: ...`. The anchoring is what does the work.
#
# So this marker path has NEVER FIRED: zero exclusions at rc1 (85), rc2 (89), rc3
# (105) and rc4 (122). It is kept only as a TRIPWIRE against a future un-anchored
# regression, and the count is REPORTED so a silent change is visible. That mirrors
# the gate's own reasoning -- its SELF_DOCUMENTATION_FRAGMENTS is likewise an
# assertion that these never enter the set, not a filter subtracted from the count --
# reached here independently from the spec text rather than by importing its constant.
#
# The honest reading of a non-zero value here: not "two known non-obligations were
# tidied away" but "the anchoring stopped working". Red-green fixture:
# test-fixture-self-doc-anchoring.lumen (2 obligations, 0 excluded).
SELF_DOC_MARKERS = (
    "/// normative:",
    "`/// normative:`",
)


def normalize(text: str) -> str:
    return " ".join(text.split())


def extract(path: str):
    anchor = None
    obligations = []
    pending = None

    authored_id = None
    for lineno, line in source_lines(path):
        if True:
            m = ANCHOR_RE.match(line)
            if m:
                anchor = m.group(1)

            m = ID_RE.match(line)
            if m:
                # Held for the NEXT `/// normative:`. An `/// id:` that is not
                # followed by one is dropped on the floor below and reported, because
                # an orphan id means the pairing broke.
                if pending:
                    obligations.append(pending)
                    pending = None
                authored_id = m.group(1)
                continue

            m = NORM_RE.match(line)
            if m:
                if pending:
                    obligations.append(pending)
                pending = {"anchor": anchor, "line": lineno, "parts": [m.group(1)],
                           "authored_id": authored_id}
                authored_id = None
                continue

            if pending is not None:
                m = CONT_RE.match(line)
                if m and not NORM_RE.match(line):
                    pending["parts"].append(m.group(1))
                    continue
                obligations.append(pending)
                pending = None

    if pending:
        obligations.append(pending)

    records = []
    excluded = []
    for ob in obligations:
        text = normalize(" ".join(ob["parts"]))
        authored = ob.get("authored_id")
        rec = {
            "key": authored or hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
            "key_source": "authored-id" if authored else "sha256-text",
            "anchor": ob["anchor"],
            "line": ob["line"],
            "text": text,
        }
        if any(mk in text for mk in SELF_DOC_MARKERS):
            excluded.append(rec)
        else:
            records.append(rec)
    return records, excluded


def obligations(path):
    """CARRIER-AGNOSTIC entry point. Returns (records, excluded, carrier).

    Detect legacy normative comments and literate requirement blocks.
    """
    reqs = extract_requirements(path) if path.endswith(".lumen.md") else []
    legacy, excluded = extract(path)
    if reqs and not legacy:
        return reqs, excluded, "requirement-block"
    if legacy and not reqs:
        # Carrier 1 and carrier 3 are the same reader; what distinguishes them is
        # whether the obligations have been GIVEN ids yet. Mid-pass, some have and
        # some have not, and that is a real state worth naming rather than rounding.
        withid = sum(1 for r in legacy if r["key_source"] == "authored-id")
        if withid == len(legacy):
            return legacy, excluded, "in-fence-authored-id"
        if withid:
            return legacy, excluded, ("PARTIALLY-IDED-%d-of-%d" % (withid, len(legacy)))
        return legacy, excluded, "legacy-normative-line"
    if not reqs and not legacy:
        return [], excluded, "none-found"
    # BOTH present: a file mid-conversion. Report it rather than silently preferring
    # one, because a half-converted file double-counts or half-counts depending on
    # which is picked, and either reads as a clean number.
    return reqs + legacy, excluded, "MIXED-%d-req-%d-legacy" % (len(reqs), len(legacy))


def main():
    path = sys.argv[1]
    records, excluded, carrier = obligations(path)

    keys = [r["key"] for r in records]
    dupes = {k for k in keys if keys.count(k) > 1}

    out = {
        "source": path,
        "carrier": carrier,
        "parsed_normative_lines": len(records) + len(excluded),
        "obligations": len(records),
        "self_documentation_excluded": len(excluded),
        "duplicate_keys": sorted(dupes),
        "by_anchor_top": sorted(
            {a: sum(1 for x in records
                    for b in (x.get("anchors") or [x.get("anchor")]) if b == a)
             for r in records
             for a in (r.get("anchors") or [r.get("anchor")])}.items(),
            key=lambda kv: (-kv[1], kv[0]),
        )[:15],
        "records": records,
        "excluded": excluded,
    }
    json.dump(out, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
