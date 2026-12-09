#!/usr/bin/env python3
"""Generate specs/generated/referential-integrity.json — the lowered form of the
`/// referential-integrity:` disposition declared on relationship (rel<F,T>) types.

WHY THIS FILE EXISTS. Referential integrity is a DECLARED DISPOSITION (core.lumen#rel):
a relationship type carries `/// referential-integrity: cascade | dangle` (default
`dangle`), inherited down the single-`is` chain. The disposition is authoring metadata —
it does NOT lower to the JSON Schema (rel types emit UNLOWERED there). But a conformance
subject (and any implementation) must be able to read which stored types are `cascade`
to enforce delete's restrict/reap behaviour. This file is that lowering: a flat
`kind-path -> disposition` map a subject can `include_str!` and look up directly as
`index[rep.type]`, with no schema parse and no prefix logic.

THE KEY is the wire `rep.type` PathString (core.lumen#rep, core.lumen#PathString): a
kebab-cased, slash-delimited KIND-PATH, one segment per single-`is` refinement, with the
`rel`/`Bead` markers, the graph modifiers (unique/acyclic/symmetric/reflexive) and the
type parameters contributing NO segment (core.lumen#rel). Pack identity rides
`rep.authority`, never the path — so e.g. `Blocks` is
`dependency/ready-affecting/hard-blocking/blocks`, the exact spelling core.lumen#rel uses
as its canonical `dependency/ready-affecting/*` capability-query example.

The map covers every rel type (abstract and concrete) with its EFFECTIVE disposition
(declared, or inherited from the nearest ancestor that declares one, else `dangle`).
Abstract types are never a stored `rep.type`, so a direct-lookup subject only ever hits
the concrete leaves; they are emitted anyway for completeness and so a prefix-aware
consumer can see the declaration points.

Regenerate with:
    python3 scripts/lumen-to-referential-integrity.py . specs/generated/referential-integrity.json
check-generated.py runs this and fails if the committed output drifts from the source.
"""
import glob
import json
import os
import re
import sys

# Graph/uniqueness modifiers and the kind markers contribute no path segment and are not
# the nominal `is` parent.
MODIFIERS = {"unique", "acyclic", "symmetric", "reflexive", "abstract"}


def kebab(name: str) -> str:
    """PascalCase/camelCase type name -> kebab segment: HardBlocking -> hard-blocking."""
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


def parse_sources(root: str) -> dict:
    """Collect every `type X is ...` declaration across core + packs.

    Returns {name: {parent, has_rel_marker, disp}}. `parent` is the single nominal `is`
    parent (core.lumen#rel: exactly one is allowed); `None` for a root. `disp` is the
    `/// referential-integrity:` value declared directly on the type, else `None`.
    """
    decls: dict = {}
    # Packages are sourced from specs/src/packages/*/*.lumen.md (extracted to .lumen by
    # pack_sources); the generated-provenance banner is a `//` comment the scan ignores,
    # so the disposition index is byte-identical across the cutover. The old
    # specs/src/packs/ tree is retained but no longer a generation source.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    from pack_sources import pack_sources
    files = sorted(glob.glob(os.path.join(root, "specs/src/core/*.lumen"))) \
        + [src for _name, src in pack_sources()]
    for path in files:
        pending_disp = None
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                s = line.strip()
                m = re.match(r"///\s*referential-integrity:\s*(cascade|dangle)\b", s)
                if m:
                    pending_disp = m.group(1)
                    continue
                dm = re.match(r"(?:abstract\s+)?type\s+([A-Za-z_]\w*)\s+is\s+(.*)", s)
                if dm:
                    name, clause = dm.group(1), dm.group(2)
                    clause = clause.split("{")[0]  # drop the trailing body
                    has_rel = bool(re.search(r"\brel\s*<", clause))
                    clause_wo_rel = re.sub(r"\brel\s*<[^>]*>", "", clause)
                    toks = [
                        t
                        for t in re.split(r"[,\s]+", clause_wo_rel)
                        if t and t not in MODIFIERS
                    ]
                    decls[name] = {
                        "parent": toks[0] if toks else None,
                        "has_rel": has_rel,
                        "disp": pending_disp,
                    }
                    pending_disp = None
                    continue
                # a real content line (not blank, not a comment) drops a dangling attribute
                if s and not s.startswith("//"):
                    pending_disp = None
    return decls


def is_rel(name: str, decls: dict, memo: dict) -> bool:
    """A type is a relationship iff its `is` chain reaches a `rel<...>` marker."""
    if name in memo:
        return memo[name]
    d = decls.get(name)
    if d is None:
        return False
    memo[name] = False  # cycle guard; the `is` graph is a tree so this never traps a real answer
    res = d["has_rel"] or (d["parent"] is not None and is_rel(d["parent"], decls, memo))
    memo[name] = res
    return res


def kind_path(name: str, decls: dict) -> str:
    segs, seen, cur = [], set(), name
    while cur is not None and cur in decls and cur not in seen:
        seen.add(cur)
        segs.append(kebab(cur))
        cur = decls[cur]["parent"]
    return "/".join(reversed(segs))


def disposition(name: str, decls: dict) -> str:
    seen, cur = set(), name
    while cur is not None and cur in decls and cur not in seen:
        seen.add(cur)
        if decls[cur]["disp"] is not None:
            return decls[cur]["disp"]
        cur = decls[cur]["parent"]
    return "dangle"


def main() -> None:
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    out = (
        sys.argv[2]
        if len(sys.argv) > 2
        else os.path.join(root, "specs/generated/referential-integrity.json")
    )
    decls = parse_sources(root)
    memo: dict = {}
    # Build the index with two fail-fast guards. The flat-path model (one disposition per
    # kind-path, Donna's 0.2.3 ruling) assumes global path uniqueness across packs; and
    # drift-equality alone cannot catch a SILENTLY-LOST attribute (if the generator drops a
    # type, the committed file drops it too and the diff stays empty). So fail loudly here.
    index: dict = {}
    for name in decls:
        if not is_rel(name, decls, memo):
            continue
        path = kind_path(name, decls)
        disp = disposition(name, decls)
        if path in index:
            raise SystemExit(
                f"referential-integrity: kind-path {path!r} is produced by two rel types"
                + (
                    f" with DIFFERENT dispositions ({index[path]} vs {disp})"
                    if index[path] != disp
                    else ""
                )
                + ". The flat-path index requires one type per path; disambiguate the "
                "declarations or key the index by (authority, kind-path)."
            )
        index[path] = disp
    # Every DIRECTLY-declared `/// referential-integrity:` attribute must have landed on an
    # emitted rel type. If it attached to a non-relationship type or a declaration the parser
    # could not resolve (e.g. a generic `type X<T> is ...`, whose name the decl regex misses),
    # the attribute would vanish and the resource silently default to `dangle`.
    for name, d in decls.items():
        if d["disp"] is None:
            continue
        if not is_rel(name, decls, memo) or kind_path(name, decls) not in index:
            raise SystemExit(
                f"referential-integrity: the `/// referential-integrity: {d['disp']}` attribute "
                f"on `{name}` did not lower to an index entry — it attached to a non-relationship "
                f"type or a declaration the parser could not resolve (e.g. a generic "
                f"`type {name}<...>`). The attribute would be silently lost; fix the declaration "
                f"or the generator before relying on it."
            )
    index = dict(sorted(index.items()))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=2)
        fh.write("\n")
    cascade = sum(1 for v in index.values() if v == "cascade")
    print(f"wrote {out}: {len(index)} rel types ({cascade} cascade, {len(index) - cascade} dangle)")


if __name__ == "__main__":
    main()
