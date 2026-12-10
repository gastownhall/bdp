#!/usr/bin/env python3
# OpenAPI 3.x -> Lumen v0 BRIDGE form (consumer: donnabox/bdp-rs bridge, brief 06).
#
# ONE induction (scripts/v0_extract.py — a syntax-free semantic model) rendered to
# the PRIMORDIAL LITERATE form `v0.lumen.md`:  a plain-markdown document (heading +
# prose per type/operation) with the Lumen declarations carried in ```lumen!```
# fenced code blocks.  The declaration language inside the fences is CURRENT 0.2.3
# Lumen (the same declarations the team reads today) — the only new thing is the
# markdown envelope, so no unmerged literate-syntax branch is needed.
#
# `v0.lumen.md` is the SOURCE OF TRUTH / human edit surface.  The plain `v0.lumen`
# (for the bridge / team consumers) is a DERIVED build artifact:
#       v0.lumen  ==  extract(the lumen! fences of v0.lumen.md)
# produced by scripts/lumen-md-extract.py (a cfront-style docblock extractor, no
# grammar).  That makes the `extract(v0.lumen.md) ≡ v0.lumen` invariant true BY
# CONSTRUCTION; a drift check asserts the committed pair agrees.
#
# Two properties, both by construction:
#   1. extract(fences) is exactly the 0.2.3 declarations (invariant above).
#   2. PROSE carries the field-level descriptions that 0.2.3 attributes cannot
#      (gap-report A3), as markdown bullets around each declaration — so the
#      literate .lumen.md is strictly RICHER than the derived .lumen.
#
# Shape (consumer brief 06): one type per component schema (spec names); one `fn`
# per operationId (verbatim) in the v0 namespace (op path v0/<operationId>); params
# = path+query+header (components.parameters $refs resolved) + request-body members;
# success = the 200 schema; failure = the union of ONLY the op's 409 x-bd-codes; the
# HTTP binding (method, path, per-param location+wire-name, code->status map) as
# `/// openapi` metadata.  Callables are emitted `fn` + a method-derived `kind` in
# metadata (the reference parser does not yet parse `command`; see README).
#
# Usage:
#   openapi-to-lumen-v0.py <openapi.json> [out.lumen.md]   # render the SOURCE md
import re, sys, os, json, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))

def _load(mod, fname):
    spec = importlib.util.spec_from_file_location(mod, os.path.join(HERE, fname))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

o2l = _load('o2l', 'openapi-to-lumen.py')     # verified type inverter + helpers
v0x = _load('v0x', 'v0_extract.py')            # OpenAPI -> op/type model
las = _load('las', 'lumen_attr_style.py')      # house-style attribute lines (donnabox/lumen#47)

IDENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
FENCE = 'lumen!'                                # the fenced-block info-string

def pascal(s):
    return ''.join(w[:1].upper() + w[1:] for w in re.split(r'[_\-]', s) if w)

def ident(name):
    if IDENT.match(name):
        return name
    rid = re.sub(r'[^A-Za-z0-9_]', '_', name)
    if not re.match(r'^[A-Za-z_]', rid):
        rid = 'p_' + rid
    return rid

def kind_for(method):   # D1: the kind we WOULD emit if the parser accepted `command`
    return {'GET': 'fn', 'PUT': 'idempotent command', 'DELETE': 'idempotent command',
            'POST': 'command', 'PATCH': 'command'}[method]

# -------------------------------------------------------------------- unit model
# A unit is one section of the document: a markdown heading + prose paragraphs +
# (optionally) a single ```lumen!``` fence carrying its 0.2.3 declaration(s).
class Unit:
    def __init__(self, heading=None, level=2, prose=None, decl=None):
        self.heading = heading
        self.level = level
        self.prose = prose or []          # list of markdown blocks (str)
        self.decl = decl                  # str fence body, or None (prose-only)

def _md_escape_inline(s):
    # keep prose readable; collapse whitespace, leave inline backticks the spec uses
    return re.sub(r'\s+', ' ', s).strip()

def _field_docs_md(schema):
    # per-field descriptions -> markdown bullets (gap A3 recovery). Returns [] if none.
    bullets = []
    for fname, fs in (schema.get('properties', {}) or {}).items():
        if isinstance(fs, dict) and fs.get('description'):
            bullets.append(f'- `{fname}` — {_md_escape_inline(fs["description"])}')
    return bullets

def build_units(doc):
    model = v0x.extract(doc)
    schemas = model['schemas']
    ops = model['operations']

    o2l.GAPS.clear()
    o2l.DEF_NAMES.clear()
    o2l.DEF_NAMES.update(schemas.keys())

    units = []
    ver = (doc.get('info', {}) or {}).get('version', '0.0.0')
    title = (doc.get('info', {}) or {}).get('title', '')

    # title + intro (H1, prose only — not in a fence)
    intro = Unit(heading='v0 — the beads v0 HTTP surface as Lumen', level=1, prose=[
        f'*Source:* {title} (OpenAPI {doc.get("openapi")}, info.version {ver}). '
        'Spec: `gastownhall/beads @ c9d5848a9`, `openapi.v0.yaml` sha256 `f0619771`.',
        'This markdown file is the **source of truth**. The plain `v0.lumen` consumed by '
        'the bridge is **derived** from the `' + FENCE + '` fences below '
        '(`scripts/lumen-md-extract.py`); never hand-edit `v0.lumen`.',
        'Declarations inside the fences are current **Lumen 0.2.3**. Each callable is a '
        '`fn` in the `v0` namespace (BDP op path `v0/<operationId>`) with its HTTP binding '
        'in its `openapi` attribute (a `---` block); the method-derived kind is `openapi.kind`.',
    ])
    units.append(intro)

    # §1 types
    units.append(Unit(heading='Types', level=2, prose=[
        'One Lumen type per component schema (names verbatim). The paragraph under each '
        "heading is the type's description; field-level descriptions are recovered as "
        'prose bullets.']))
    for name, s in schemas.items():
        if not isinstance(s, dict):
            o2l.gap(name, 'schema is not an object'); continue
        dl = list(o2l.emit_def(name, s))
        prose = []
        if s.get('description'):
            prose.append(_md_escape_inline(s['description']))
            # the paragraph under the heading IS the declaration's description (donnabox/lumen#47):
            # the extractor lifts it back, so the fence does not repeat it
            if dl and dl[0] == '/// description: ' + prose[0]:
                dl = dl[1:]
        decl = las.style('\n'.join(dl), 'v0.lumen.md')
        fb = _field_docs_md(s)
        if fb:
            prose.append('\n'.join(fb))
        units.append(Unit(heading=f'`{name}`', level=3, prose=prose, decl=decl))

    # §2 failure-code registry + per-op failure types
    all_codes = sorted({c for o in ops for c in o['failureCodes']})
    code_type = {c: pascal(c) for c in all_codes}
    reg_decl = '\n'.join(f'type {code_type[c]} = "{c}"' for c in all_codes)
    units.append(Unit(heading='Failure codes', level=2, prose=[
        'The distinct 409 `x-bd-codes` across the surface, each a one-member string '
        'type, defined once and referenced by the per-operation failure unions.'],
        decl=reg_decl))

    op_failure = {}
    fu_lines = []
    for o in ops:
        if o['failureCodes']:
            fn_name = pascal(o['operationId']) + 'Failure'
            op_failure[o['operationId']] = fn_name
            arms = ' | '.join(code_type[c] for c in o['failureCodes'])
            fu_lines.append(f'type {fn_name} = {arms}')
    units.append(Unit(heading='Per-operation failures', level=2, prose=[
        "Each operation's failure type is the union of ONLY its own 409 codes (the "
        'rust:v0 contract). Operations with no 409 declare no failure type.'],
        decl='\n'.join(fu_lines)))

    # §3 callables
    units.append(Unit(heading='Operations', level=2, prose=[
        'One `fn` per operationId. Parameter and request-body descriptions are '
        'recovered as prose bullets; the signature carries spec-exact names (a wire '
        'name that is not a Lumen identifier is respelled, with the wire name in '
        '`openapi.params`).']))
    for o in ops:
        decl, prose = emit_callable(o, schemas, op_failure)
        decl = las.style(decl, 'v0.lumen.md')
        units.append(Unit(heading=f'`v0/{o["operationId"]}`', level=3, prose=prose, decl=decl))

    return units, sorted(set(o2l.GAPS))

def emit_callable(o, schemas, op_failure):
    oid = o['operationId']
    order = {'path': 0, 'query': 1, 'header': 2}
    params = sorted(o['params'], key=lambda p: order.get(p['loc'], 3))
    sig, meta_params, used = [], {}, set()
    prose_bullets = []

    def add(name, loc, required, schema, desc):
        rid = ident(name)
        base, i = rid, 1
        while rid in used:
            rid = f'{base}_{i}'; i += 1
        used.add(rid)
        sig.append((rid, not required, o2l.inv_type(schema, f'{oid}.{name}')))
        meta_params[rid] = {'in': loc, 'name': name}
        if desc:
            tag = f'`{rid}`' + ('' if rid == name else f' (wire `{name}`)')
            prose_bullets.append(f'- {tag} — {_md_escape_inline(desc)}')

    for p in params:
        add(p['name'], p['loc'], p['required'], p['schema'], p.get('description'))
    for m in o['bodyMembers']:
        add(m['name'], 'body', m['required'], m['schema'], m.get('description'))

    if o['streaming']:
        elem = 'EventRecord' if 'EventRecord' in schemas else 'any'
        ret = f'source<{elem}>'
    elif o['successSchema']:
        ret = o2l.inv_type(o['successSchema'], f'{oid}.success')
    else:
        ret = None

    meta = {'operationId': oid, 'operationPath': f'v0/{oid}',
            'kind': kind_for(o['method']), 'method': o['method'], 'path': o['path']}
    if o['streaming']:
        meta['streaming'] = True
        meta['callableViaCall'] = False
    if meta_params:
        meta['params'] = meta_params
    meta['codeStatus'] = {str(k): v for k, v in o['codeStatus'].items()}
    if oid in op_failure:
        meta['failure'] = op_failure[oid]

    lines = ['/// openapi = ' + o2l.lumen_lit(meta)]
    if not sig:
        head = f'fn {oid}()'
    else:
        body = ',\n'.join(f'  {rid}{"?" if opt else ""}: {typ}' for rid, opt, typ in sig)
        head = f'fn {oid}(\n{body}\n)'
    if ret:
        head += f' -> {ret}'
    lines.append(head)

    prose = []
    if o.get('summary'):
        prose.append(_md_escape_inline(o['summary']))
    if o.get('description') and o.get('description') != o.get('summary'):
        prose.append(_md_escape_inline(o['description']))
    if prose_bullets:
        prose.append('\n'.join(prose_bullets))
    return '\n'.join(lines), prose

# ------------------------------------------------------------------- renderers
def render_md(units):
    out = []
    for u in units:
        if u.heading:
            out.append('#' * u.level + ' ' + u.heading)
            out.append('')
        for block in u.prose:
            out.append(block); out.append('')
        if u.decl:
            out.append('```' + FENCE)
            out.append(u.decl)
            out.append('```')
            out.append('')
    return '\n'.join(out).rstrip('\n') + '\n'

# the cfront extractor, shared with scripts/lumen-md-extract.py
_FENCE_RE = re.compile(r'^```' + re.escape(FENCE) + r'[ \t]*\n(.*?)\n```[ \t]*$',
                       re.MULTILINE | re.DOTALL)
GENERATED_HEADER = (
    '// GENERATED — do not edit. Derived from v0.lumen.md by\n'
    '// scripts/lumen-md-extract.py (extract of the ```' + FENCE + '``` fences).\n')

def extract_lumen(md_text):
    blocks = [m.group(1).rstrip('\n') for m in _FENCE_RE.finditer(md_text)]
    return GENERATED_HEADER + '\n' + '\n\n'.join(blocks).rstrip('\n') + '\n'

def main():
    if len(sys.argv) < 2:
        print('usage: openapi-to-lumen-v0.py <openapi.json> [out.lumen.md]', file=sys.stderr)
        sys.exit(2)
    doc = json.load(open(sys.argv[1]))
    units, gaps = build_units(doc)
    md = render_md(units)
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    if out_path:
        open(out_path, 'w').write(md)
    else:
        sys.stdout.write(md)
    nops = len(v0x.extract(doc)['operations'])
    nschemas = len((doc.get('components', {}) or {}).get('schemas', {}))
    print(f'rendered v0.lumen.md: {nschemas} types + {nops} v0 callables; '
          f'{len(gaps)} type-level gap(s)', file=sys.stderr)
    if gaps:
        print('GAPS:', file=sys.stderr)
        for g in gaps:
            print('  - ' + g, file=sys.stderr)

if __name__ == '__main__':
    main()
