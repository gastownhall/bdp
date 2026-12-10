#!/usr/bin/env python3
# Round-trip conformance harness for ASBUILT (the beads v0 bridge surface) as
# induced, literate Lumen — the sibling of openapi-to-lumen-roundtrip.py.
#
# WHY A SIBLING, NOT THE CORE HARNESS.
# The core harness (openapi-to-lumen-roundtrip.py) starts from an OpenAPI doc WE
# generated (core.openapi.json) and checks O1===O0 through the matched generic
# pair openapi-to-lumen.py <-> lumen-to-openapi.py. Asbuilt is different on two
# axes:
#
#   (1) Asbuilt's source OpenAPI is FOREIGN — the hand-written beads v0 spec
#       (docs/.../vendor/openapi.v0.json), not emitted by our forward. So there is
#       no L0, and a byte-identical re-forward of the *foreign* spec is not
#       expected (that residue is the measured gap: 95/101 lower-back, residual =
#       A5-map x4 + A8-nullable x2 — both tracked Lumen model gaps, not bugs;
#       see v0-bridge-check.py / v0-schema-diff.py).
#
#   (2) Asbuilt's ops are induced as `fn ...` carrying a RICH `/// openapi` binding
#       (operationPath/kind/method/path/params/codeStatus). The generic
#       lumen-to-openapi.py reads only core `## op` + a core-keyed ROUTES table, so
#       it cannot re-forward foreign ops. The ops dimension therefore round-trips
#       at the induction/extract/binding-metadata level (op-set verbatim +
#       byte-stable), NOT through a generic forward-OpenAPI fixpoint.
#
# WHAT IS A CLEAN, HONEST FIXPOINT FOR ASBUILT.
# The induced Lumen `v0.lumen` IS a generated artifact, and its TYPES lower to a
# JSON Schema 2020-12 bundle via the same canonical emitter the core harness uses
# (lumen-to-jsonschema.py). An OpenAPI document embeds exactly those schemas under
# components.schemas (the only rewrite is #/$defs/ -> #/components/schemas/). So
# the "OpenAPI/JSON Schema" projection of asbuilt's types is that bundle, and from
# the induced Lumen onward the matched generic pair is a true fixpoint:
#
#   L (asbuilt types) --lower--> O0 --reverse--> L1 --lower--> O1
#
#   Invariant #1  O1 === O0 byte-identical (the JSON Schema component bundle).
#   Invariant #2  rev(fwd(L1)) === L1 text-identical (L1 is a normal-form fixpoint).
#
# AND it must hold THROUGH THE LITERATE PROJECTION. Asbuilt's source of truth is
# the literate `.lumen.md`; the plain `.lumen` is extract(`.lumen.md`). So the
# harness starts from the `.lumen.md`, extracts, and runs the fixpoint on the
# extract — proving the invariant survives the md -> extract -> lower path.
#
# Usage:  asbuilt-roundtrip.py [in.lumen.md] [committed.lumen]
#   defaults: the v0/asbuilt bridge source + its committed derived .lumen.
# Exit 0 iff every invariant holds.
import os, sys, json, subprocess, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
REVERSE = os.path.join(HERE, 'openapi-to-lumen.py')          # OpenAPI/JSON Schema -> Lumen
FWD_JSONSCHEMA = os.path.join(HERE, 'lumen-to-jsonschema.py')  # Lumen types -> JSON Schema
MD_EXTRACT = os.path.join(HERE, 'lumen-md-extract.py')        # .lumen.md -> .lumen

DEFAULT_MD = os.path.join(
    REPO, 'docs/reverse-translator/bridge/generated-v0/v0.lumen.md')
DEFAULT_LUMEN = os.path.join(
    REPO, 'docs/reverse-translator/bridge/generated-v0/v0.lumen')


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f'cmd failed: {" ".join(cmd)}\n{r.stderr}')
    return r


def lower_types(lumen_path, out_json):
    # Lumen type decls -> JSON Schema 2020-12 bundle {$schema,$id,$defs}. Ops are
    # skipped by the emitter (lower-back fidelity instrument of the v0 bridge).
    run(['python3', FWD_JSONSCHEMA, lumen_path, out_json])
    return json.load(open(out_json))


def as_openapi_components(bundle):
    # The OpenAPI projection of the types: embed $defs under components.schemas,
    # rewriting the only ref prefix the forward uses.
    defs = json.dumps(bundle.get('$defs', {})).replace(
        '#/$defs/', '#/components/schemas/')
    return {
        'openapi': '3.1.1',
        'info': {'title': 'asbuilt types', 'version': '0.0.0'},
        'paths': {},
        'components': {'schemas': json.loads(defs)},
    }


def defs_text(bundle):
    # canonical text of just the component schemas (the dimension that round-trips)
    return json.dumps(bundle.get('$defs', {}), indent=2, ensure_ascii=False)


def count_ops(lumen_text):
    import re
    return len(re.findall(r'^(?:fn|command|idempotent command|source)\b',
                          lumen_text, re.MULTILINE))


def check(md_path, committed_lumen):
    name = os.path.basename(md_path)
    ok = True
    with tempfile.TemporaryDirectory() as scratch:
        # --- invariant #0: literate pass-through (md -> extract is byte-stable) ---
        L = os.path.join(scratch, 'extracted.lumen')
        run(['python3', MD_EXTRACT, '--attrs', md_path, L])
        if committed_lumen and os.path.exists(committed_lumen):
            if open(L).read() != open(committed_lumen).read():
                ok = False
                print(f'[FAIL] {name}  invariant #0: extract(.lumen.md) != committed .lumen')
            else:
                print(f'[ ok ] {name}  invariant #0: extract(.lumen.md) === committed .lumen '
                      '(literate projection is byte-stable)')
        L_text = open(L).read()
        nops = count_ops(L_text)

        # --- forward-lower the induced types: O0 = fwd(L) -------------------------
        B0 = lower_types(L, os.path.join(scratch, 'B0.json'))
        O0 = as_openapi_components(B0)
        o0_path = os.path.join(scratch, 'O0.json')
        open(o0_path, 'w').write(json.dumps(O0, indent=2, ensure_ascii=False) + '\n')

        # --- reverse: L1 = rev(O0) ------------------------------------------------
        L1 = os.path.join(scratch, 'L1.lumen')
        run(['python3', REVERSE, o0_path, L1])

        # --- invariant #1: O1 === O0 (JSON Schema component bundle, byte-identical)
        B1 = lower_types(L1, os.path.join(scratch, 'B1.json'))
        if defs_text(B1) != defs_text(B0):
            ok = False
            print(f'[FAIL] {name}  invariant #1: O1 != O0 (component schemas differ)')
            _show_text_diff(defs_text(B0), defs_text(B1), 'O0.components', 'O1.components')
        else:
            print(f'[ ok ] {name}  invariant #1: O1 === O0 '
                  f'({len(B0.get("$defs", {}))} component schemas, byte-identical)')

        # --- invariant #2: rev(fwd(L1)) === L1 (text-identical) -------------------
        O1 = as_openapi_components(B1)
        o1_path = os.path.join(scratch, 'O1.json')
        open(o1_path, 'w').write(json.dumps(O1, indent=2, ensure_ascii=False) + '\n')
        L2 = os.path.join(scratch, 'L2.lumen')
        run(['python3', REVERSE, o1_path, L2])
        if open(L1).read() != open(L2).read():
            ok = False
            print(f'[FAIL] {name}  invariant #2: L1 is not a fixpoint (rev(fwd(L1)) != L1)')
            _show_text_diff(open(L1).read(), open(L2).read(), 'L1', 'rev(fwd(L1))')
        else:
            print(f'[ ok ] {name}  invariant #2: L1 is a fixpoint (rev(fwd(L1)) === L1)')

        # --- ops dimension (reported, not a generic forward-OpenAPI fixpoint) -----
        print(f'[info] {name}  ops: {nops} fn declarations; the HTTP binding '
              '(path/method/params/codeStatus/kind) is carried verbatim in the '
              '/// openapi metadata. See v0-bridge-check.py for op-set==46 and the '
              '95/101 lower-back vs the foreign spec.')
    return ok


def _show_text_diff(a, b, na, nb, limit=24):
    import difflib
    n = 0
    for line in difflib.unified_diff(a.splitlines(), b.splitlines(), na, nb, lineterm=''):
        print('        ' + line)
        n += 1
        if n >= limit:
            print('        ...'); break


def main():
    args = sys.argv[1:]
    md = args[0] if len(args) > 0 else DEFAULT_MD
    committed = args[1] if len(args) > 1 else (
        DEFAULT_LUMEN if md == DEFAULT_MD else None)
    ok = check(md, committed)
    print()
    print('ALL ASBUILT INVARIANTS HOLD' if ok else 'ASBUILT ROUND-TRIP FAILED')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
