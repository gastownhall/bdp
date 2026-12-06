#!/usr/bin/env python3
# Round-trip conformance harness for the reverse translator.
#
# Over a Lumen doc L0 that WE generated:  L0 --fwd--> O0 --rev--> L1 --fwd--> O1.
#
#   Invariant #1  O1 is IDENTICAL to O0. The reverse recovered everything
#                 OpenAPI-observable, so re-forwarding is a fixpoint. A failure
#                 is a bug in the forward backend OR the reverse. (Doubles as a
#                 conformance test for the lumen->openapi/jsonschema backend.)
#
#   Invariant #2  L1 is a FIXPOINT of the normal form: rev(fwd(L1)) === L1
#                 exactly (text-identical). L1 is only "very similar" to L0
#                 because forward is lossy — but from L1 on it is stable.
#
# The forward openapi emitter reads the schema bundle from a FIXED path
# (specs/generated/schema/core.schema.json, relative to cwd), so the harness
# re-forwards L1 honestly inside a scratch tree whose bundle is regenerated from
# L1 with lumen-to-jsonschema.py — never the committed bundle.
#
# Usage:  openapi-to-lumen-roundtrip.py [openapi.json ...]
#         default corpus: specs/generated/openapi/core.openapi.json
# Exit 0 iff every invariant holds on every input.
import os, sys, json, subprocess, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
REVERSE = os.path.join(HERE, 'openapi-to-lumen.py')
FWD_OPENAPI = os.path.join(HERE, 'lumen-to-openapi.py')
FWD_JSONSCHEMA = os.path.join(HERE, 'lumen-to-jsonschema.py')

def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f'cmd failed: {" ".join(cmd)}\n{r.stderr}')
    return r

def jdiff(a, b, path='$', out=None, limit=40):
    # record up to `limit` leaf differences between two JSON values
    if out is None:
        out = []
    if len(out) >= limit:
        return out
    if type(a) != type(b):
        out.append(f'{path}: type {type(a).__name__} != {type(b).__name__}')
        return out
    if isinstance(a, dict):
        ak, bk = list(a.keys()), list(b.keys())
        if ak != bk:
            only_a = [k for k in ak if k not in b]
            only_b = [k for k in bk if k not in a]
            if only_a or only_b:
                out.append(f'{path}: keys differ (only-O1={only_a} only-O0={only_b})')
            elif ak != bk:
                out.append(f'{path}: key ORDER differs ({ak} vs {bk})')
        for k in ak:
            if k in b:
                jdiff(a[k], b[k], f'{path}.{k}', out, limit)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append(f'{path}: length {len(a)} != {len(b)}')
        for i in range(min(len(a), len(b))):
            jdiff(a[i], b[i], f'{path}[{i}]', out, limit)
    else:
        if a != b:
            out.append(f'{path}: {a!r} != {b!r}')
    return out

def reverse(openapi_path, out_lumen):
    run(['python3', REVERSE, openapi_path, out_lumen])

def forward(lumen_path, scratch):
    # regenerate the schema bundle from L, then the openapi against THAT bundle
    sdir = os.path.join(scratch, 'specs', 'generated', 'schema')
    os.makedirs(sdir, exist_ok=True)
    schema_out = os.path.join(sdir, 'core.schema.json')
    run(['python3', FWD_JSONSCHEMA, lumen_path, schema_out])
    oapi_out = os.path.join(scratch, 'o.json')
    run(['python3', FWD_OPENAPI, lumen_path, oapi_out], cwd=scratch)
    return json.load(open(oapi_out)), json.load(open(schema_out))

def check(openapi_path):
    name = os.path.basename(openapi_path)
    O0 = json.load(open(openapi_path))
    ok = True
    with tempfile.TemporaryDirectory() as scratch:
        L1 = os.path.join(scratch, 'L1.lumen')
        reverse(openapi_path, L1)
        O1, _schema1 = forward(L1, scratch)

        # --- invariant #1: O1 === O0 ---
        d = jdiff(O1, O0)
        if d:
            ok = False
            print(f'[FAIL] {name}  invariant #1 (O1 != O0): {len(d)} diff(s)')
            for line in d[:40]:
                print('        ' + line)
        else:
            print(f'[ ok ] {name}  invariant #1: O1 === O0 '
                  f'({len(O0.get("paths",{}))} paths, '
                  f'{len(O0.get("components",{}).get("schemas",{}))} schemas)')

        # --- invariant #2: rev(fwd(L1)) === L1 (text-identical) ---
        scratch2 = tempfile.mkdtemp()
        try:
            L2 = os.path.join(scratch2, 'L2.lumen')
            # reverse O1 (== fwd(L1)); compare to L1 text
            reverse(os.path.join(scratch, 'o.json'), L2)
            t1 = open(L1).read()
            t2 = open(L2).read()
            if t1 != t2:
                ok = False
                print(f'[FAIL] {name}  invariant #2 (L1 not a fixpoint): L1 != rev(fwd(L1))')
                _show_text_diff(t1, t2)
            else:
                print(f'[ ok ] {name}  invariant #2: L1 is a fixpoint (rev(fwd(L1)) === L1)')
        finally:
            shutil.rmtree(scratch2, ignore_errors=True)
    return ok

def _show_text_diff(a, b, limit=20):
    import difflib
    la, lb = a.splitlines(), b.splitlines()
    n = 0
    for line in difflib.unified_diff(la, lb, 'L1', 'rev(fwd(L1))', lineterm=''):
        print('        ' + line)
        n += 1
        if n >= limit:
            print('        ...'); break

def main():
    inputs = sys.argv[1:] or [os.path.join(REPO, 'specs/generated/openapi/core.openapi.json')]
    all_ok = True
    for p in inputs:
        all_ok &= check(p)
    print()
    print('ALL INVARIANTS HOLD' if all_ok else 'ROUND-TRIP FAILED')
    sys.exit(0 if all_ok else 1)

if __name__ == '__main__':
    main()
