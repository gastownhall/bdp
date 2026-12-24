#!/usr/bin/env python3
# Emit the per-bundle JSON Schema 2020-12 set: core + one bundle per pack.
#
# Runs lumen-to-jsonschema.py on each source (core.lumen + the packages, extracted from
# specs/src/packages/*/*.lumen.md via pack_sources), then rewrites cross-bundle $refs: a
# type that references a def owned by ANOTHER bundle gets a bundle-qualified ref
# (`<owner>.schema.json#/$defs/Name`); same-bundle refs stay `#/$defs/Name`. This gives
# the v0.2 core + per-pack schema partition without changing the single-file generator.
import json, re, subprocess, sys, os, glob, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from pack_sources import pack_sources
GEN = os.path.join(ROOT, "scripts", "lumen-to-jsonschema.py")
OUT = os.path.join(ROOT, "specs", "generated", "schema")
ID_BASE = "https://github.com/gastownhall/bdp/specs/generated/schema"

sources = [("core", os.path.join(ROOT, "specs/generated/core.lumen"))]
sources += pack_sources()

os.makedirs(OUT, exist_ok=True)
# A private directory per run: fixed names in the shared temp directory let two runs in different
# worktrees read each other's intermediate bundles as `--base`. Removed on every path, failure included.
with tempfile.TemporaryDirectory(prefix="bdp-bundles-") as WORK:
    bundles = {}
    for name, src in sources:
        tmp = os.path.join(WORK, f"bdp-bundle-{name}.json")
        # earlier bundles (core first) are the bases a refinement here may build on (#757)
        bases = [x for n in bundles for x in ('--base', os.path.join(WORK, f"bdp-bundle-{n}.json"))]
        # core's templated generics (`extern.jsonschema.name`) and their aliases reach the packages,
        # so a package's `Page<X>` names its schema as core's would
        gsrc = [] if name == "core" else ['--generic-source', sources[0][1]]
        # Replay historical rel<T> refinements without changing the published schemas.
        args = [sys.executable, GEN, src, tmp, '--legacy-inherit-rest'] + bases + gsrc
        r = subprocess.run(args, capture_output=True, text=True)
        first = (r.stdout.strip().splitlines() or [r.stderr.strip()])[0]
        print(f"{name:9} {first}")
        bundles[name] = json.load(open(tmp, encoding='utf-8'))

# global def name -> owning bundle (first declarer wins; core is listed first)
owner = {}
for name, b in bundles.items():
    for k in b.get("$defs", {}):
        owner.setdefault(k, name)

dangling = {}
for name, b in bundles.items():
    local = set(b.get("$defs", {}))
    miss = set()

    def repl(m):
        t = m.group(1)
        if t in local:
            return f'#/$defs/{t}'
        if t in owner:
            return f'{owner[t]}.schema.json#/$defs/{t}'
        miss.add(t)
        return m.group(0)

    txt = re.sub(r'(?:[a-z0-9-]+\.schema\.json)?#/\$defs/([A-Za-z_]\w*)', repl,
                 json.dumps(b, ensure_ascii=False))
    out_b = json.loads(txt)
    out_b["$id"] = f"{ID_BASE}/{name}.schema.json"
    open(os.path.join(OUT, f"{name}.schema.json"), "w", encoding="utf-8").write(
        json.dumps(out_b, indent=2, ensure_ascii=False) + "\n")
    if miss:
        dangling[name] = sorted(miss)
    print(f"  -> {name}.schema.json  ({len(local)} defs)")

print("bundles:", ", ".join(f"{n}({len(b.get('$defs', {}))})" for n, b in bundles.items()))
if dangling:
    print("DANGLING (ref to no bundle):", dangling)
else:
    print("all cross-bundle refs resolve")
