#!/usr/bin/env python3
# v0 bridge conformance check — the done-criteria of the OpenAPI->Lumen v0 bridge,
# wired as one gate beside openapi-to-lumen-roundtrip.py. Regenerates from the
# vendored spec and asserts:
#   1. byte-stable golden        — regeneration == committed v0.lumen.md
#   2. derivation invariant      — extract(v0.lumen.md) == committed v0.lumen (no drift)
#   3. operation set == 46       — every spec operationId, none missing/renamed
#   4. lower-back fidelity        — >= EXPECT_MATCH of 101 schemas match the spec, and
#                                   the only residual families are the tracked A5/A8 gaps
# Exit nonzero on any regression. Run from the repo root.
import subprocess, sys, os, json, tempfile, importlib.util

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCR = os.path.join(ROOT, 'scripts')
BR = os.path.join(ROOT, 'docs/reverse-translator/bridge')
VENDOR = os.path.join(BR, 'vendor/openapi.v0.json')
GEN = os.path.join(BR, 'generated-v0')
MD = os.path.join(GEN, 'v0.lumen.md')
LUM = os.path.join(GEN, 'v0.lumen')
EXPECT_MATCH = 95
ALLOWED_FAMILIES = {'A5-map', 'A8-nullable'}

def load(mod, fname):
    s = importlib.util.spec_from_file_location(mod, os.path.join(SCR, fname))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

def run(*a):
    return subprocess.run([sys.executable, *a], capture_output=True, text=True)

def main():
    v0v = load('v0v', 'openapi-to-lumen-v0.py')
    mdx = load('mdx', 'lumen-md-extract.py')
    diff = load('diff', 'v0-schema-diff.py')
    doc = json.load(open(VENDOR))
    ok = True

    # 1. byte-stable golden
    units, _ = v0v.build_units(doc)
    regen = v0v.render_md(units)
    committed_md = open(MD).read()
    if regen == committed_md:
        print('[ ok ] 1. byte-stable: regeneration == committed v0.lumen.md')
    else:
        print('[FAIL] 1. v0.lumen.md drifted from a fresh regeneration'); ok = False

    # 2. derivation invariant (no drift)
    derived = mdx.extract(committed_md, os.path.basename(MD), attrs=True)
    committed_lum = open(LUM).read()
    if derived == committed_lum:
        print('[ ok ] 2. invariant: v0.lumen == extract(v0.lumen.md)')
    else:
        print('[FAIL] 2. v0.lumen != extract(v0.lumen.md) — regenerate'); ok = False

    # 3. operation set == 46
    v0x = load('v0x', 'v0_extract.py')
    ops = sorted(o['operationId'] for o in v0x.extract(doc)['operations'])
    spec_ops = sorted({op.get('operationId')
                       for _, it in doc.get('paths', {}).items() if isinstance(it, dict)
                       for m, op in it.items() if isinstance(op, dict) and op.get('operationId')})
    if ops == spec_ops and len(ops) == 46:
        print(f'[ ok ] 3. operation set == 46 (verbatim)')
    else:
        print(f'[FAIL] 3. operation set {len(ops)} != spec {len(spec_ops)}'); ok = False

    # 4. lower-back fidelity
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as tf:
        low = tf.name
    r = run(os.path.join(SCR, 'lumen-to-jsonschema.py'), LUM, low)
    if 'unlowered' in r.stderr and 'skipped' in r.stderr and ' 0 unlowered' not in r.stderr:
        print(f'[FAIL] 4. forward reported unlowered forms: {r.stderr.strip()}'); ok = False
    lowered = json.load(open(low))['$defs']
    spec = doc['components']['schemas']
    match, families = 0, {}
    for name in sorted(spec):
        L = diff.norm(lowered.get(name)) if name in lowered else None
        d = diff.classify(name, L, diff.norm(spec[name]))
        if not d:
            match += 1
        else:
            for fam, _ in d:
                families[fam] = families.get(fam, 0) + 1
    os.unlink(low)
    bad = set(families) - ALLOWED_FAMILIES
    if match >= EXPECT_MATCH and not bad:
        print(f'[ ok ] 4. lower-back: {match}/{len(spec)} match; residual only {sorted(families)}')
    else:
        print(f'[FAIL] 4. lower-back {match}/{len(spec)} (expect >= {EXPECT_MATCH}); '
              f'unexpected families {sorted(bad)}'); ok = False

    print('\n' + ('ALL v0 BRIDGE CHECKS PASS' if ok else 'v0 BRIDGE CHECKS FAILED'))
    sys.exit(0 if ok else 1)

if __name__ == '__main__':
    main()
