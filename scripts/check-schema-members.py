#!/usr/bin/env python3
"""Every member a record declares in the source must appear in its generated JSON Schema.

WHY THIS EXISTS. Every other generated-artifact check compares the generator with itself: the
drift check regenerates and compares with what is committed, and the compile check proves the
schemas are valid JSON Schema. Neither asks whether a schema says what its SOURCE says. Two
defects lived in that gap:

- `lumen-to-jsonschema.py` read `...ChangeEnvelope,` as the bare open marker. From the
  generator's first cut (2026-11-23) until #790, six core event schemas omitted every envelope
  member. RC4 shipped them that way.
- An access modifier missing from the generator's list made it drop the field silently (see the
  MODIFIERS comment in lumen-to-jsonschema.py).

Both left schemas that compiled, matched the committed copy, and were wrong.

WHAT IT CHECKS. For each record declared in `specs/generated/core.lumen` and
`specs/generated/packages/*.lumen` that has a schema bundle:

- `type X = { … }`, `type X { … }` and `type X is A, B { … }` (not `type X is union { … }`);
- each member, including those brought in by a `...Name` spread, is a property of X's schema
  (properties reached through `allOf` and `$ref` count);
- a record's bases (its `is` list) count as its members too, whether the schema inlines them or
  reaches them through `allOf`/`$ref`;
- no generated JSON file carries the generator's `UNLOWERED` marker;
- a plain member (`m: T`, no `?`, no default) is required;
- an optional member (`m?: T`) is not required;
- a non-settable member (`computed` / `readonly`) is not required (#718).

A member with a default (`m: T = v`) is checked for presence only.

This reads the plain-Lumen source with its own small parser, deliberately NOT the generator's:
a check that reuses the generator's parser inherits its blind spots.

OUT OF SCOPE (said, so a clean run is not read as more than it is): union options written inline
(`tag { … }`), operation parameters (covered by the OpenAPI/callable generators), and asbuilt,
which has no schema bundle.

Exit status 1 on any mismatch.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
GEN = ROOT / 'specs' / 'generated'
SCHEMA_DIR = GEN / 'schema'
MODIFIERS = {'computed', 'readonly', 'initOnly', 'serviceManaged', 'unique', 'acyclic', 'abstract'}
NON_SETTABLE = {'computed', 'readonly'}
REL_MODIFIERS = {'unique', 'acyclic', 'symmetric', 'reflexive'}
BASES = {}  # record name -> the nominal bases its `is` list names
DECL = re.compile(r'^(?:abstract\s+)?type\s+([A-Za-z_]\w*)\b(?:<[^>]*>)?\s*(=\s*\{|\{|is\s+(?!union\b)[^{=|"]*\{)')


def code_lines(path):
    """The source's lines with `///` metadata, `//` comments and `## ` headings removed."""
    for line in path.read_text().split('\n'):
        s = line.strip()
        if s.startswith('//') or line.startswith('## '):
            continue
        yield re.sub(r'\s+//.*$', '', line)


def records(path):
    """{name: brace body} for every record declaration in one plain-Lumen source."""
    lines = list(code_lines(path))
    out = {}
    i = 0
    while i < len(lines):
        m = DECL.match(lines[i].strip())
        if not m:
            i += 1
            continue
        text = '\n'.join(lines[i:])
        start = len(lines[i]) - len(lines[i].lstrip()) + m.end(2) - 1  # the record's `{`
        depth, j = 0, start
        while j < len(text):
            c = text[j]
            if c in '{[(':
                depth += 1
            elif c in '}])':
                depth -= 1
                if depth == 0:
                    break
            elif c == '"':
                j = text.index('"', j + 1)
            j += 1
        out[m.group(1)] = text[start + 1:j]
        if m.group(2).startswith('is'):
            listed = re.findall(r'[A-Za-z_]\w*(?:<[^>]*>)?', m.group(2)[2:-1])
            BASES[m.group(1)] = [re.sub(r'<.*>', '', b) for b in listed if b not in REL_MODIFIERS]
        i += text[:j].count('\n') + 1
    return out


def split_top(body):
    """Split a record body at top-level commas and newlines."""
    parts, depth, cur, k = [], 0, '', 0
    while k < len(body):
        c = body[k]
        if c == '"':
            e = body.index('"', k + 1)
            cur += body[k:e + 1]
            k = e + 1
            continue
        if c in '{[(<':
            depth += 1
        elif c in '}])>' and not (c == '>' and k and body[k - 1] == '-'):
            depth -= 1
        if depth == 0 and c in ',\n':
            parts.append(cur)
            cur = ''
        else:
            cur += c
        k += 1
    parts.append(cur)
    return [p.strip() for p in parts if p.strip()]


def members(name, recs, seen=()):
    """[(member, optional, has_default)] for record `name`: its bases' members (its `is` list),
    then its own, with spreads expanded in place. A base may be declared in another source
    (`is Bead` names core's), so `recs` spans every source."""
    out = []
    for base in BASES.get(name, []):
        if base in recs and base not in seen:
            for mem in members(base, recs, seen + (name,)):
                if mem[0] not in {m[0] for m in out}:
                    out.append(mem)
    for part in split_top(recs[name]):
        sm = re.match(r'^\.\.\.([A-Za-z_]\w*)$', part)
        if sm:
            target = sm.group(1)
            if target in seen or target not in recs:
                raise SystemExit(f'check-schema-members: cannot expand `...{target}` in {name}')
            out += members(target, recs, seen + (name,))
            continue
        if part.startswith('...'):
            continue  # the open marker `...` or `...: T`
        toks = part.split()
        mods = set()
        while toks and toks[0] in MODIFIERS:
            mods.add(toks.pop(0))
        fm = re.match(r'^([A-Za-z_]\w*)(\?)?\s*:(.*)$', ' '.join(toks), re.S)
        if not fm:
            raise SystemExit(f'check-schema-members: cannot read member `{part}` of {name}')
        typ = fm.group(3)
        has_default = bool(re.search(r'(?<![=!<>])=(?![=>])', re.sub(r'"[^"]*"', '""', typ)))
        # a NON-SETTABLE member (`computed` / `readonly`) is never required (#718): the service
        # sets it, and core refuses it on create, so the schema must not insist on it
        out.append((fm.group(1), bool(fm.group(2)) or bool(mods & NON_SETTABLE), has_default))
    return out


def load_bundles():
    return {p.name: json.loads(p.read_text()) for p in SCHEMA_DIR.glob('*.schema.json')}


def resolve(ref, bundle_name, bundles):
    file, _, frag = ref.partition('#')
    bname = file or bundle_name
    node = bundles[bname]
    for key in frag.strip('/').split('/'):
        node = node[key]
    return node, bname


def effective(schema, bundle_name, bundles, depth=0):
    """(properties, required) a schema guarantees, through allOf and $ref."""
    if depth > 20:
        return set(), set()
    props, req = set(schema.get('properties', {})), set(schema.get('required', []))
    subs = list(schema.get('allOf', []))
    if '$ref' in schema:
        subs.append({'$ref': schema['$ref']})
    for sub in subs:
        if '$ref' in sub:
            sub, bn = resolve(sub['$ref'], bundle_name, bundles)
        else:
            bn = bundle_name
        p, r = effective(sub, bn, bundles, depth + 1)
        props |= p
        req |= r
    return props, req


def unlowered():
    """Every generated JSON file that still carries the generator's UNLOWERED marker."""
    return [f'{p.relative_to(ROOT)}: {p.read_text().count("UNLOWERED")} UNLOWERED declaration(s)'
            for p in sorted(GEN.rglob('*.json')) if 'UNLOWERED' in p.read_text()]


def main():
    bundles = load_bundles()
    sources = [GEN / 'core.lumen'] + sorted((GEN / 'packages').glob('*.lumen'))
    every = {}
    for src in sources:
        if f'{src.stem}.schema.json' in bundles:
            for k, v in records(src).items():
                every.setdefault(k, v)
    problems, checked, skipped = unlowered(), 0, []
    for src in sources:
        bundle = f'{src.stem}.schema.json'
        if bundle not in bundles:
            skipped.append(src.name)
            continue
        recs = {**every, **records(src)}
        own = records(src)
        defs = bundles[bundle].get('$defs', {})
        for name in own:
            if name not in defs:
                problems.append(f'{src.name}: record {name} has no $defs entry in {bundle}')
                continue
            props, req = effective(defs[name], bundle, bundles)
            for mem, optional, has_default in members(name, recs):
                checked += 1
                where = f'{src.name} {name}.{mem}'
                if mem not in props:
                    problems.append(f'{where}: declared in the source, missing from the schema')
                elif optional and mem in req:
                    problems.append(f'{where}: optional (`?`, or computed/readonly) in the source, '
                                    f'required in the schema')
                elif not optional and not has_default and mem not in req:
                    problems.append(f'{where}: required in the source, optional in the schema')
    if problems:
        print(f'check-schema-members: {len(problems)} mismatch(es) between source and schema:')
        for p in problems:
            print(f'  {p}')
        return 1
    print(f'Source and schema agree: {checked} members of the records in '
          f'{len(sources) - len(skipped)} sources (skipped, no schema bundle: '
          f'{", ".join(skipped) or "none"}).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
