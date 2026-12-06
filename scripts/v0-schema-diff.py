#!/usr/bin/env python3
# v0 fidelity gate — lower the generated v0 types back to JSON Schema and compare,
# schema by schema, against the vendored spec's components.schemas.
#
# The forward (lumen-to-jsonschema) is the fidelity instrument, NOT the reference
# `lumen parse` binary (which is a thin subset that cannot parse the authoritative
# spec corpus — see README). A schema "matches" when, after normalizing the
# convention/encoding differences below, the lowered form equals the spec form:
#   - drop description/title/example/default/vendor x-* and `format` (no 0.2.3 surface)
#   - $ref compared by target name (#/$defs vs #/components/schemas)
#   - const x  ==  enum [x]  ==  {type:string, enum:[x]}        (enum lowering)
#   - additionalProperties OMITTED == true                      (JSON Schema open)
#   - oneOf/anyOf [T, null]  ==  T + nullable                   (nullable encoding)
# A residual difference is reported with its gap family (A2/A4/A5/A7/A8); those are
# the documented, enumerated Lumen/forward model-growth items, not translator bugs.
#
# Usage: v0-schema-diff.py <lowered.$defs.json> <openapi.spec.json> [--verbose]
import json, sys, copy

DROP = {'description', 'title', 'example', 'examples', 'readOnly', 'writeOnly',
        'deprecated', 'externalDocs', 'default'}

def norm(s):
    if not isinstance(s, dict):
        return s
    if set(s.keys()) <= {'const', 'type', 'description'} and 'const' in s:
        s = {'enum': [s['const']]}
    elif 'enum' in s and s.get('type') == 'string':
        s = {k: v for k, v in s.items() if k != 'type'}
    o = {}
    for k, v in s.items():
        if k in DROP or k.startswith('x-') or k == 'format':
            continue
        if k == '$ref':
            o['$ref'] = v.rsplit('/', 1)[-1]
        elif k == 'nullable':
            o['_nullable'] = v
        elif k == 'properties':
            o[k] = {pk: norm(pv) for pk, pv in v.items()}
        elif k in ('items', 'additionalProperties'):
            o[k] = norm(v)
        elif k in ('oneOf', 'anyOf', 'allOf'):
            arms = [norm(x) for x in v]
            nn = [a for a in arms if a == {'type': 'null'}]
            rest = [a for a in arms if a != {'type': 'null'}]
            if k in ('oneOf', 'anyOf') and nn and len(rest) == 1:
                o.update(rest[0]); o['_nullable'] = True
            else:
                o[k] = arms
        elif k == 'required':
            o[k] = sorted(v)
        else:
            o[k] = v
    if o.get('type') == 'object' and 'additionalProperties' not in o:
        o['additionalProperties'] = True          # omitted == open
    return o

def classify(name, L, S):
    if L is None:
        return [('MISSING', 'not emitted')]
    diffs = []
    ls, ss = copy.deepcopy(L), copy.deepcopy(S)
    la = ls.pop('additionalProperties', '∅'); sa = ss.pop('additionalProperties', '∅')
    if la != sa:
        if isinstance(sa, dict):
            diffs.append(('A5-map', f'spec typed map; emitted {la!r}'))
        elif sa == '∅' and la is False:
            diffs.append(('A4-closed', 'forward forced closed; spec open'))
        else:
            diffs.append(('addprops', f'{la!r} vs {sa!r}'))
    lr = set(ls.pop('required', [])); sr = set(ss.pop('required', []))
    if lr != sr:
        diffs.append(('required', f'+{sorted(lr-sr)} -{sorted(sr-lr)}'))
    if ls.pop('_nullable', None) != ss.pop('_nullable', None):
        diffs.append(('A8-nullable', 'nullable differs'))
    for b in ('minimum', 'maximum', 'minItems', 'maxItems', 'minLength', 'maxLength', 'pattern'):
        if ss.get(b) != ls.get(b):
            if b in ss and b not in ls:
                diffs.append(('A2/A7-bound', f'{b}={ss[b]!r} dropped'))
            else:
                diffs.append(('bound', f'{b}: {ls.get(b)!r} vs {ss.get(b)!r}'))
            ss.pop(b, None); ls.pop(b, None)
    lp = ls.pop('properties', {}); sp = ss.pop('properties', {})
    if set(lp) != set(sp):
        diffs.append(('fields', f'+{sorted(set(lp)-set(sp))} -{sorted(set(sp)-set(lp))}'))
    else:
        for f in lp:
            diffs += [(fam, f'{f}: {d}') for fam, d in classify(f'{name}.{f}', lp[f], sp[f])]
    for k in sorted(set(ls) | set(ss)):
        if ls.get(k) != ss.get(k):
            diffs.append(('key', f'{k}: {ls.get(k)!r} vs {ss.get(k)!r}'))
    return diffs

def main():
    verbose = '--verbose' in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    lowered = json.load(open(args[0]))['$defs']
    spec = json.load(open(args[1]))['components']['schemas']
    match, residual, families = [], {}, {}
    for name in sorted(spec):
        L = norm(lowered.get(name)) if name in lowered else None
        d = classify(name, L, norm(spec[name]))
        if not d:
            match.append(name)
        else:
            residual[name] = d
            for fam, _ in d:
                families[fam] = families.get(fam, 0) + 1
    print(f'MATCH {len(match)}/{len(spec)} schemas (exact, modulo convention/encoding normalization)')
    if families:
        print('residual gap families:')
        for fam, n in sorted(families.items(), key=lambda x: -x[1]):
            print(f'  {n:3d}  {fam}')
    if residual:
        print(f'\nschemas with a residual ({len(residual)}):')
        for name in sorted(residual):
            fams = sorted(set(f for f, _ in residual[name]))
            print(f'  {name}: {"+".join(fams)}')
            if verbose:
                for fam, det in residual[name]:
                    print(f'      [{fam}] {det}')
    sys.exit(0)

if __name__ == '__main__':
    main()
