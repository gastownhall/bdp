#!/usr/bin/env python3
# core.lumen -> JSON Schema 2020-12 bundle ($defs), per core.lumen Appendix C.
#
# FIRST CUT (structural correctness; byte-exact fidelity to the sealed v0 bundle is a
# later gate, pending the conformance contract). Lowers the type declarations of a
# Lumen source into one `{$schema, $id, $defs}` bundle. Operations (`command`/`fn`) are
# skipped here — they lower to OpenAPI (a separate emitter), not to $defs.
#
# Mapping (Appendix C):
#   ## Name                      -> $defs.Name
#   /// description:             -> "description"
#   /// jsonschema = { k = v }   -> merged keyword (format/pattern/minLength/closed/type)
#     on a declaration: merged into its schema; on a field or parameter: merged into the
#     field's schema, with `items = { … }` merged into an array's `items`
#   type X is string             -> {"type":"string"} (+ refinements)
#   type X = Y                   -> {"$ref":"#/$defs/Y"}
#   type X { a: T, b?: U }       -> object + properties + required + additionalProperties:false
#   { ...: any }                 -> additionalProperties:true
#   [ T ]                        -> {"type":"array","items":T}
#   "a" | "b"                    -> {"enum":[...]}
#   A | B                        -> {"oneOf":[A,B]}
#   type X is Y { ... }          -> allOf [ {$ref Y}, {narrowing} ]
#   union { Tag {f} ... }        -> {"oneOf":[...],"discriminator":{"propertyName":"kind"}}
#   ref<T>/pinned<T>/unpinned<T> -> {"$ref":"#/$defs/ResourceRef"} (T erases)
#   G<A> where G carries `extern.jsonschema.name: "{T}G"` -> {"$ref":"#/$defs/AG"}, AG = G with T := A
#   type X is G<A> (G templated) -> $defs.X = G with T := A;  any other G<A> -> {"$ref":"#/$defs/G"}
import re, sys, json

SCHEMA_URI = "https://json-schema.org/draft/2020-12/schema"
BUNDLE_ID = "https://github.com/gastownhall/bdp/specs/generated/schema/core.schema.json"

src = open(sys.argv[1]).read().split('\n')
out_path = sys.argv[2] if len(sys.argv) > 2 else None

LEGACY_INHERIT_REST = '--legacy-inherit-rest' in sys.argv[3:]
LEGACY_UNTYPED_REST = LEGACY_INHERIT_REST or '--legacy-untyped-rest' in sys.argv[3:]

PRIMITIVES = {'string', 'number', 'integer', 'bool', 'boolean', 'any', 'text'}
DEF_NAMES = set()   # populated after pass 1; used by the lowering to tell refs from nullary tags
# scalar types used in core.lumen but declared elsewhere (no `## ` def here)
KNOWN_SCALARS = {'AbsoluteHttpUrl': {"type": "string", "format": "uri"}}

# --- generic shared lexer: split on a separator at bracket-depth 0, outside quotes ---
def split_top(s, sep='|'):
    parts, buf, depth, q = [], '', 0, None
    for ch in s:
        if q:
            buf += ch
            if ch == q: q = None
            continue
        if ch in '"\'': q = ch; buf += ch; continue
        if ch in '{[(<': depth += 1
        elif ch in '}])>': depth = max(0, depth - 1)
        if ch == sep and depth == 0:
            parts.append(buf); buf = ''
        else:
            buf += ch
    parts.append(buf)
    return [p.strip() for p in parts]

def split_fields(body):
    # record fields separate on a top-level ',' OR newline (Lumen allows either)
    parts, buf, depth, q = [], '', 0, None
    for ch in body:
        if q:
            buf += ch
            if ch == q: q = None
            continue
        if ch in '"\'': q = ch; buf += ch; continue
        if ch in '{[(<': depth += 1
        elif ch in '}])>': depth = max(0, depth - 1)
        if (ch == ',' or ch == '\n') and depth == 0:
            if buf.strip(): parts.append(buf.strip())
            buf = ''
        else:
            buf += ch
    if buf.strip(): parts.append(buf.strip())
    return parts

# --- parse a Lumen metadata literal `{ k = v, k = v }` into a dict (jsonschema hints) ---
def parse_meta(body):
    d = {}
    for pair in split_top(body, ','):
        pair = pair.strip()
        if not pair: continue
        # `k = v` (core's attribute extract) or `k: v` (the packages' extract)
        m = re.match(r'^([A-Za-z_]\w*)\s*[=:]\s*(.+)$', pair, re.S)
        if not m: continue
        k, v = m.group(1), m.group(2).strip()
        d[k] = _scalar(v)
    return d

def _scalar(v):
    v = v.strip()
    if v.startswith('{') and v.endswith('}'):   # a nested map, e.g. `items = { maxLength = 255 }`
        return parse_meta(v[1:-1])
    if v.startswith('"') and v.endswith('"'): return v[1:-1]
    if v in ('true', 'false'): return v == 'true'
    if re.match(r'^-?\d+$', v): return int(v)
    if re.match(r'^-?\d+\.\d+$', v): return float(v)
    # a bracketed list of scalars e.g. ["a","b"]
    if v.startswith('[') and v.endswith(']'):
        return [_scalar(x) for x in split_top(v[1:-1], ',') if x.strip()]
    return v  # bare token -> string

# --- parse inline type constraints `{ minLength: 1 }` / `{ 0..4 }` / `{ pattern: "x" }` ---
def parse_constraints(body):
    body = body.strip()
    out = {}
    rng = re.match(r'^(-?\d+)\s*\.\.\s*(-?\d+)$', body)
    if rng:
        out['minimum'], out['maximum'] = int(rng.group(1)), int(rng.group(2))
        return out
    for pair in split_top(body, ','):
        pair = pair.strip()
        m = re.match(r'^([A-Za-z_]\w*)\s*:\s*(.+)$', pair)
        if not m: continue
        k, v = m.group(1), _scalar(m.group(2))
        key = {'min': 'minimum', 'max': 'maximum'}.get(k, k)
        out[key] = v
    return out

# --- recursively lower a Lumen type expression to a JSON Schema fragment ---------
WARN = []
def lower_type(expr):
    expr = expr.strip().rstrip(',').strip()
    if not expr:
        return {}
    # array  [ T ]
    if expr.startswith('[') and expr.endswith(']'):
        return {"type": "array", "items": lower_type(expr[1:-1])}
    # inline record / open record  { ... }
    if expr.startswith('{') and expr.endswith('}'):
        return lower_inline_record(expr[1:-1])
    # top-level union  A | B  (or string enum "a" | "b")
    parts = split_top(expr, '|')
    if len(parts) > 1:
        sp = [p.strip() for p in parts]
        if all(re.match(r'^"[^"]*"$', p) for p in sp):
            return {"enum": [p[1:-1] for p in sp]}
        # nullary-tag union: every arm a bare name, none a primitive or a known def -> enum
        if all(re.match(r'^[A-Za-z_]\w*$', p) and p not in PRIMITIVES and p not in DEF_NAMES
               for p in sp):
            return {"enum": sp}
        # discriminated union written with pipes: arms are `Tag { fields }`
        if any(re.match(r'^[A-Za-z_]\w*\s*\{', p) for p in sp):
            return {"oneOf": [lower_arm(p) for p in sp],
                    "discriminator": {"propertyName": "kind"}}
        return {"oneOf": [lower_type(p) for p in sp]}
    # refinement with trailing constraints:  Base { ... }
    m = re.match(r'^(.+?)\s*\{(.+)\}$', expr)
    if m and '<' not in m.group(1)[-1:]:
        base = lower_type(m.group(1).strip())
        base.update(parse_constraints(m.group(2)))
        return base
    # generic wrapper  G<T>
    m = re.match(r'^([A-Za-z_]\w*)<(.+)>$', expr)
    if m:
        return lower_generic(m.group(1), m.group(2).strip())
    # scalar primitives
    prim = {'string': {"type": "string"}, 'number': {"type": "number"},
            'integer': {"type": "integer"}, 'bool': {"type": "boolean"},
            'boolean': {"type": "boolean"}, 'any': {}, 'text': {"type": "string"},
            'null': {"type": "null"}}
    if expr in prim:
        return dict(prim[expr])
    # string literal const
    if re.match(r'^"[^"]*"$', expr):
        return {"const": expr[1:-1]}
    # generic type variable (T, E, F, U) erases to `any`
    if re.match(r'^[A-Z]$', expr):
        return {}
    # bare named type -> $ref (or a known external scalar)
    if re.match(r'^[A-Za-z_]\w*$', expr):
        if expr not in DEF_NAMES and expr in KNOWN_SCALARS:
            return dict(KNOWN_SCALARS[expr])
        return {"$ref": f"#/$defs/{expr}"}
    WARN.append(expr)
    return {"$comment": f"UNLOWERED: {expr}"}

def lower_generic(g, inner):
    # ref<T>/pinned<T>/unpinned<T> erase T -> ResourceRef (Appendix C)
    if g in ('ref', 'pinned', 'unpinned'):
        return {"$ref": "#/$defs/ResourceRef"}
    # a generic with a name template gets its own named schema per use (see GENERICS below)
    if g in GENERICS:
        nm = instance_name(g, inner)
        if nm:
            return {"$ref": f"#/$defs/{nm}"}
    # `rep<T>` refs the `rep` envelope def itself (T erases to an open `body`).
    # It must NOT ref `Resource`: core.lumen declares `type Resource = rep<any>`,
    # so routing rep through Resource made Resource's own RHS a pure self-cycle
    # (`$defs/Resource = {$ref: #/$defs/Resource}`), which no validator can compile.
    if g in ('set',):
        return {"type": "array", "items": lower_type(inner), "uniqueItems": True}
    if g in ('source',):
        return {"type": "array", "items": lower_type(inner)}  # a stream of T
    # a nominal generic (Result<T,E>, Outcome<T,E>, rel<F,T>, …) refs its base def
    return {"$ref": f"#/$defs/{g}"}

def lower_inline_record(body):
    # body is the content between { }  — fields separated at top level by ','
    props, required, additional = {}, [], False
    for field in split_fields(body):
        field = field.strip()
        if not field: continue
        sm = re.match(r'^\.\.\.([A-Za-z_]\w*)$', field)
        if sm:
            # `...Name` SPREAD: Name's members, inlined in place. This used to be read as the
            # open marker alone, so a spread record published only its own members — every
            # ChangeEnvelope member was missing from the schema while the source declared it.
            # The record STAYS OPEN, as before: a spread implied openness when ChangeEvent's
            # records were written as spreads. They are `is` refinements now, tagged and closed
            # (#791), so no core record relies on this any more.
            target = RECORD_BODIES.get(sm.group(1))
            if target is None:
                WARN.append(f"[spread] {field}: not a record declared `type {sm.group(1)} = {{ … }}`")
                continue
            inner = lower_inline_record(target)
            if isinstance(inner["additionalProperties"], dict) or isinstance(additional, dict):
                raise ValueError("unsupported typed rest in spread")
            props.update(inner["properties"])
            required.extend(inner.get("required", []))
            additional = True
            continue
        if field.startswith('...'):   # { ...: any }
            if LEGACY_UNTYPED_REST:
                additional = True
                continue
            match = re.fullmatch(r'\.\.\.(?:\s*:\s*(.+))?', field)
            if not match or additional is not False:
                raise ValueError(f"unsupported typed rest: {field}")
            expr = match.group(1) or "any"
            warnings = len(WARN)
            additional = True if expr == "any" else lower_type(expr)
            if not additional or len(WARN) != warnings:
                raise ValueError(f"unsupported typed rest: {field}")
            continue
        f = parse_field(field)
        if f:
            nm, opt, sch = f
            props[nm] = sch
            if not opt: required.append(nm)
    sch = {"type": "object", "properties": props}
    if required: sch["required"] = required
    sch["additionalProperties"] = additional
    return sch

# The access modes EXACTLY as `PropertyDeclaration` declares them in core.lumen.
#
# THIS LIST USED TO CARRY THE HYPHENATED SPELLINGS and silently deleted fields because of it. It
# read `'service-managed', 'init-only', 'read-only'` — the spelling in core.lumen's own §1.8
# comment — while the declaration uses `initOnly` / `serviceManaged` / `readOnly`. A modifier that
# is not in this list is never popped, so `parse_field`'s regex then sees `readOnly foo: T`, binds
# `readOnly` as the field NAME, demands a colon, finds `foo`, and returns None — and the caller
# drops the field. The result is a property missing from the generated schema, with no error: the
# drift gate regenerates and compares against what is committed, so a self-consistent commit
# passes, and a schema short a property still compiles.
#
# `serviceManaged` was listed in BOTH spellings, which is the only reason it worked, and why the
# asymmetry survived unnoticed — `readOnly` and `initOnly` have zero field usages corpus-wide, so
# nothing ever exercised the broken half.
#
# The hyphenated spellings are REMOVED rather than kept as aliases: no field in any of the six
# `.lumen` sources uses one (verified, with a positive control), and accepting a spelling the spec
# does not declare is a divergence that no test covers.
MODIFIERS = ('computed', 'readonly', 'initOnly',
             'unique', 'acyclic', 'abstract')
NON_SETTABLE = {'computed', 'readonly'}
# A field-level `/// jsonschema = { … }` line is carried to the field it precedes as this prefix
# (see pass 1), so the attribute travels with the field through record splitting.
# The non-greedy `.*?` stops at the first `}@`. That is the prefix's own end as long as no `}`
# inside the attribute is directly followed by `@`: true of every map it carries, nested
# `items = { … }` included, because the carrier always writes ` }@` after the closing brace
# of the whole map and the attribute values themselves never contain `}@`.
FIELD_JS = re.compile(r'^@js\{(.*?)\}@\s*', re.S)
# A member's `/// description:` (its `---:` about, #886) is carried to the member it precedes as
# `@dN@`, an index into FIELD_DESCS, so its text never passes through record splitting (it may hold
# commas, braces or quotes). parse_field emits it as the property's `description`.
FIELD_DESCS = []
FIELD_DESC = re.compile(r'^@d(\d+)@\s*')

def apply_field_js(sch, js):
    # The attribute's keywords join the field's schema in the order written, as the brace
    # constraints they replace did (`string { maxLength: 255 }`). `items` applies to the
    # elements of an array: `[ string ]` with `items = { maxLength = 255 }` bounds each string.
    sch = dict(sch)
    for k, v in js.items():
        if k == 'items' and isinstance(v, dict) and isinstance(sch.get('items'), dict):
            sch['items'] = {**sch['items'], **v}
        else:
            sch[k] = v
    return sch

def parse_field(field):
    js, about = {}, None
    field = field.strip()
    dmm = FIELD_DESC.match(field)
    if dmm:
        about = FIELD_DESCS[int(dmm.group(1))]
        field = field[dmm.end():]
    jm = FIELD_JS.match(field)
    if jm:
        js = parse_meta(jm.group(1))
        field = field[jm.end():]
    toks = field.split()                          # strip leading access modifiers
    mods = set()
    while toks and toks[0] in MODIFIERS:
        mods.add(toks.pop(0))
    field = ' '.join(toks)
    m = re.match(r'^([A-Za-z_]\w*)(\??)\s*:\s*(.+)$', field)
    if not m:
        return None
    nm, opt, typ = m.group(1), m.group(2) == '?', m.group(3).strip()
    # A NON-SETTABLE member (#718, Donna 2026-12-08) is never `required`. `computed` and
    # `readonly` are set by the service, never by a writer: the `rep` access-mode rule refuses
    # one on `create` (400) and ignores one on `put`. One schema serves reads and writes, so a
    # `required` computed member would demand, on a create, the very value core refuses. A
    # read still carries it; the schema just does not insist on it.
    opt = opt or bool(mods & NON_SETTABLE)
    default = None                                 # field default `= v`
    dparts = split_top(typ, '=')
    if len(dparts) == 2:
        typ, default = dparts[0].strip(), _scalar(dparts[1].strip())
        # A default makes the member omissible (Lumen's rule B5, donnabox/lumen#49): a writer
        # who leaves it out gets the default, so the schema must not require it (#875). This
        # matches lumen-to-callables.py, which reads a defaulted parameter the same way. Keyed
        # on the `=` itself, so a `= null` default counts too.
        opt = True
    sch = lower_type(typ)
    if js:
        sch = apply_field_js(sch, js)
    if default is not None:
        sch = {**sch, "default": default}
    if about:
        sch = {"description": about, **{k: v for k, v in sch.items() if k != "description"}}
    return nm, opt, sch

# --- pass 1: collect declarations. Works for both the `## Name` + `type Name` style
# (core.lumen) and the bare `/// desc` + `type Name` style (packs): the name comes from
# the `type`/`command`/`fn` line itself; buffered `/// description` / `/// jsonschema`
# attach to the next declaration.
DECL_RE = re.compile(
    r'^(?:abstract\s+)?(?:type|idempotent\s+command|safe\s+command|command|fn)\s+([A-Za-z_]\w*)')
def parse_decls(src):
    decls = []
    i, n = 0, len(src)
    desc, js_hint, jname = None, {}, None
    while i < n:
        l = src[i]; s = l.strip()
        dm = re.match(r'^/// description: ?(.*)$', l)
        jm = re.match(r'^/// jsonschema\s*[=:]\s*\{(.*)\}\s*$', l)
        if dm:
            desc = dm.group(1).strip(); i += 1; continue
        if jm:
            js_hint.update(parse_meta(jm.group(1))); i += 1; continue
        xm = re.match(r'^/// extern\.jsonschema\.name:\s*(.+?)\s*$', l)
        if xm:
            jname = xm.group(1).strip().strip("\""); i += 1; continue
        if s.startswith('///'):                        # other `///` metadata — keep pending desc/js
            i += 1; continue
        dmatch = DECL_RE.match(s)
        if dmatch:
            name, body, bdepth, field_js, field_desc = dmatch.group(1), [], 0, None, None
            while i < n:
                ln = src[i]; st = ln.strip()
                # once the decl is balanced and non-empty, the next decl / metadata / blank /
                # comment / section ends it (packs put declarations back-to-back)
                if body and bdepth <= 0 and (
                        st == '' or st.startswith('///') or st.startswith('//')
                        or DECL_RE.match(st) or re.match(r'^## ', ln)
                        or re.match(r'^// [#=]{5,}', ln) or re.match(r'^// -{5,}', ln)):
                    break
                fj = re.match(r'^/// jsonschema\s*[=:]\s*\{(.*)\}\s*$', st)
                if fj and body:                         # a field's own jsonschema attribute
                    field_js = (field_js + ', ' if field_js else '') + fj.group(1).strip()
                    i += 1; continue
                fd = re.match(r'^/// description: ?(.*)$', st)
                if fd and body:                         # a member's own description (#886)
                    field_desc = fd.group(1).strip()
                    i += 1; continue
                if st == '' or st.startswith('///') or st.startswith('//'):
                    i += 1; continue                    # interior blank / param-/// / comment (bdepth>0)
                code = re.sub(r'\s+//.*$', '', ln)
                if field_js is not None:                # carry it to the field it precedes
                    if not re.match(r'^\s*(?:[A-Za-z_]\w*\s+)*[A-Za-z_]\w*\??\s*:', code):
                        sys.exit(f"lumen-to-jsonschema: a `jsonschema` attribute in {name} is "
                                 f"followed by `{code.strip()}`, not a member; it would be dropped")
                    code = re.sub(r'^(\s*)', lambda m: f'{m.group(1)}@js{{ {field_js} }}@ ', code, count=1)
                    field_js = None
                if field_desc is not None:
                    # only a member takes it: a description above a union arm, a literal option or a
                    # spread is not a property's, and stays unprojected as before
                    bare = re.sub(r'^\s*@js\{.*?\}@\s*', '', code, count=1, flags=re.S)
                    if re.match(r'^\s*(?:[A-Za-z_]\w*\s+)*[A-Za-z_]\w*\??\s*:', bare):
                        FIELD_DESCS.append(field_desc)
                        code = re.sub(r'^(\s*)', lambda m: f'{m.group(1)}@d{len(FIELD_DESCS) - 1}@ ', code, count=1)
                    field_desc = None
                body.append(code)
                bdepth += code.count('{') + code.count('[') - code.count('}') - code.count(']')
                i += 1
            if field_js is not None:
                sys.exit(f"lumen-to-jsonschema: a `jsonschema` attribute ends {name} with no member "
                         f"after it; it would be dropped")
            pm = re.match(r'^(?:abstract\s+)?type\s+[A-Za-z_]\w*\s*<([^>]*)>', body[0].strip()) if body else None
            params = [x.strip() for x in pm.group(1).split(',')] if pm else []
            decls.append({'name': name, 'desc': desc, 'js': js_hint, 'body': body,
                          'params': params, 'jname': jname})
            desc, js_hint, jname = None, {}, None
            continue
        if s == '' or s.startswith('##'):              # blank / section header resets pending meta
            desc, js_hint, jname = None, {}, None
        i += 1
    return decls

decls = parse_decls(src)

def split_arms(body):
    # DU arms: each is a "literal", a bare `Name`/`Ref<...>`, or `Name { ... }`.
    out, i, nn = [], 0, len(body)
    while i < nn:
        while i < nn and body[i] in ' \t\n\r,': i += 1
        if i >= nn: break
        start = i
        if body[i] == '"':                       # string-literal arm
            i += 1
            while i < nn and body[i] != '"': i += 1
            i += 1
            out.append(body[start:i]); continue
        depth = 0                                 # identifier arm (+ optional record)
        while i < nn:
            c = body[i]
            if c == '<': depth += 1; i += 1
            elif c == '>': depth -= 1; i += 1
            elif c == '{':                        # pull in the arm's record block
                bd = 0
                while i < nn:
                    if body[i] == '{': bd += 1
                    elif body[i] == '}':
                        bd -= 1
                        if bd == 0: i += 1; break
                    i += 1
                break
            elif c in ' \t\n\r,' and depth == 0:
                j = i                       # whitespace between a tag and its `{record}` is
                while j < nn and body[j] in ' \t\n\r,': j += 1   # not an arm boundary — peek
                if j < nn and body[j] == '{':
                    i = j
                else:
                    break
            else:
                i += 1
        out.append(body[start:i])
    return out

def _kebab(name):
    return re.sub(r'(?<!^)(?=[A-Z])', '-', name).lower()

def lower_arm(arm):
    # one DU arm: `Tag { fields }` (internally-tagged record), bare `Ref`, or nullary tag
    arm = arm.strip()
    am = re.match(r'^([A-Za-z_][\w<>]*)\s*(\{.*\})?\s*$', arm, re.S)
    if am and am.group(2):
        rec = lower_type(am.group(2))
        rec.setdefault("properties", {})["kind"] = {"const": _kebab(am.group(1))}
        req = rec.get("required", [])
        rec["required"] = ["kind"] + [r for r in req if r != "kind"]
        return rec
    if am:
        nm = re.sub('<.*>', '', am.group(1))
        return {"$ref": f"#/$defs/{nm}"} if nm in DEF_NAMES else {"const": _kebab(nm)}
    return lower_type(arm)

def lower_du(body):
    # closed discriminated union (the `union { ... }` form)
    arms = [lower_arm(a) for a in split_arms(body) if a.strip()]
    if arms and all(list(a.keys()) == ["const"] for a in arms):   # all nullary -> enum
        return {"enum": [a["const"] for a in arms]}
    return {"oneOf": arms, "discriminator": {"propertyName": "kind"}}

DEF_NAMES.update(d['name'] for d in decls)   # now the lowering can tell refs from nullary tags
# `type Name { … }` (or the retired `type Name = { … }`) record bodies, by name, for inlining a `...Name` spread.
RECORD_BODIES = {}
for _d in decls:
    _m = re.match(r'^type\s+([A-Za-z_]\w*)\s*=?\s*\{(.*)\}\s*$',
                  '\n'.join(b.rstrip() for b in _d['body'] if b.strip()), re.S)
    if _m:
        RECORD_BODIES[_m.group(1)] = _m.group(2)

# --- declared-open union projection (`/// jsonschema = { open = true }`) ---------
# A closed union (plain `oneOf`/`enum`) REJECTS an unrecognized arm: an unknown
# discriminator value matches no subschema. core.lumen declares two unions OPEN —
# IdentityBasis and Outcome's non-domain set — where a reader MUST tolerate an
# unrecognized arm, so the generated schema MUST validate one. `open` is a generator
# DIRECTIVE, not a schema keyword: it is consumed here and never emitted.
def collect_known_kinds(arms, defs):
    # the `kind` consts an open record union already recognizes. A direct record arm
    # contributes its own const; a `$ref` arm to another discriminated union contributes
    # that union's consts one level down (Outcome's `Result` arm contributes
    # `success`/`failure` — the closed domain set stays strict). Source order is kept so
    # the generated `not.enum` is deterministic; a kind reachable twice is listed once.
    kinds = []
    for arm in arms:
        if "$ref" in arm:
            target = defs.get(arm["$ref"].rsplit("/", 1)[-1], {})
            if "oneOf" in target:
                kinds += collect_known_kinds(target["oneOf"], defs)
            elif "enum" in target:
                kinds += list(target["enum"])
        else:
            k = arm.get("properties", {}).get("kind", {}).get("const")
            if k is not None:
                kinds.append(k)
    seen, out = set(), []
    for k in kinds:
        if k not in seen:
            seen.add(k); out.append(k)
    return out

def open_union(name, schema, defs):
    # Project a declared-open union to a schema that VALIDATES an unrecognized arm.
    # `open` must already be popped from the js hints (it is never a schema key).
    meta = {k: v for k, v in schema.items()
            if k not in ("enum", "oneOf", "discriminator")}
    if "enum" in schema:
        # value union (IdentityBasis): an OPEN ENUM. The known values survive as strict
        # `const` arms AND any other string validates through ONE escape arm whose `not.enum`
        # excludes exactly the known values. This lowers by the SAME partition rule as the
        # record union below (enumerate known members + a not-known escape), so the two open
        # unions have one visible open-union story, and the known set is normative — codegen
        # sees `"v1"|"v2"|…|string`, not a bare `string` with a non-binding `examples`.
        # `oneOf` exactly-one holds: a known value hits only its `const` (it IS in the enum,
        # so the escape's `not` fails); an unknown or empty string hits only the escape; a
        # non-string matches nothing and is rejected.
        vals = list(schema["enum"])
        arms = [{"const": v} for v in vals]
        arms.append({"type": "string", "not": {"enum": vals}})
        return {**meta, "oneOf": arms}
    if "oneOf" in schema:
        # record union (Outcome): keep the strict known arms — a MALFORMED known arm still
        # fails (it matches no strict arm, and the fallback's `not.enum` excludes its kind)
        # — and add ONE fallback matching exactly the objects whose `kind` is none of the
        # known kinds. `oneOf`'s exactly-one invariant holds: a known kind hits only its
        # strict arm, an unknown kind only the fallback. No `additionalProperties` on the
        # fallback: an unknown arm carries members this schema cannot enumerate.
        #
        # Each of the union's OWN record arms is an OPEN record (#616: "each arm is an open
        # record — a reader MUST ignore a member it does not know"), so it drops
        # `additionalProperties: false`: a known arm carrying an extension member validates,
        # while a known arm MISSING a required member still fails. A `$ref` arm is left as
        # its own declaration lowers it — Outcome's `Result` is a closed domain union used
        # on its own elsewhere, and this directive does not reach into it.
        known = collect_known_kinds(schema["oneOf"], defs)
        fallback = {"type": "object", "required": ["kind"],
                    "properties": {"kind": {"type": "string", "not": {"enum": known}}}}
        arms = [arm if "$ref" in arm else {k: v for k, v in arm.items()
                                            if not (k == "additionalProperties" and v is False)}
                for arm in schema["oneOf"]]
        out = {**meta, "oneOf": arms + [fallback]}
        if "discriminator" in schema:
            out["discriminator"] = schema["discriminator"]
        return out
    WARN.append(f"[open] {name}: open=true on a non-union ({sorted(schema)})")
    return schema

# --- pass 2: classify + lower each declaration ----------------------------------
defs = {}
REFINED = {}              # X -> [Base, …], for `type X is Base { members }` (flattened below, #757)
REL_MODIFIERS = {}        # X -> store-enforced relationship modifiers (`unique`, `acyclic`, `symmetric`, `reflexive`), #760
REL_MODIFIER_WORDS = ('unique', 'acyclic', 'symmetric', 'reflexive')
# `--base <bundle.json>` (repeatable): bundles generated earlier (core first), whose defs a
# refinement here may build on — `type Issue is Bead { … }` in a package, `Bead` in core.
BASE_DEFS = {}
for _i, _a in enumerate(sys.argv):
    if _a == '--base':
        BASE_DEFS.update(json.load(open(sys.argv[_i + 1], encoding='utf-8')).get('$defs', {}))
# --- named generic instances (`/// extern.jsonschema.name: "{T}Page"`) ----------------------
# A generic declaration that carries `extern.jsonschema.name` gets ONE named schema per use with
# concrete arguments. The template's `{P}` placeholders are replaced by each argument's schema name,
# and the declaration's parameters by the arguments themselves, so `Page<ProjectedResource>` is
# `$defs/ProjectedResourcePage` with typed `items`. A nested argument is named first (its own
# template, or an alias). A named alias `type X is G<A>` IS that instance, under X's name, and every
# other use of `G<A>` refs X. Without the attribute a generic erases as before: its uses `$ref` the
# base def and the arguments drop. Uses whose arguments are all `any` also ref the base def. A name
# that clashes with a declared type, or two uses that give one name, fail the build.
GENERICS = {}             # G -> its declaration (params, name template, body)
ALIASES = {}              # (G, args) -> X, for `type X is G<args>`
INSTANCES = {}            # instance name -> (G, args)
PENDING = []              # instance declarations still to lower
DECLARED = set(DEF_NAMES) # names this source declares (an instance may not take one)
GS_DECLARED = set()       # names a `--generic-source` declares

def _register_generics(ds):
    for gd in ds:
        if not gd.get('jname'):
            continue
        if not gd['params']:
            sys.exit(f"lumen-to-jsonschema: `extern.jsonschema.name` on {gd['name']}, "
                     f"which has no type parameters")
        holes = re.findall(r'\{([A-Za-z_]\w*)\}', str(gd['jname']))
        if sorted(set(holes)) != sorted(gd['params']):
            sys.exit(f"lumen-to-jsonschema: {gd['name']}'s name template {gd['jname']!r} must use "
                     f"each of its parameters {gd['params']} as {{P}}, and no other")
        GENERICS.setdefault(gd['name'], gd)

def _norm(a):
    return re.sub(r'\s+', '', a)

def _args(g, inner):
    args = [x.strip() for x in split_top(inner, ',')]
    if len(args) != len(GENERICS[g]['params']):
        sys.exit(f"lumen-to-jsonschema: {g}<{inner}> gives {len(args)} arguments for "
                 f"{len(GENERICS[g]['params'])} parameters")
    return args

def _instance_body(gd, args, name):
    # the generic's declaration, renamed, with each parameter (a whole word, outside quotes)
    # replaced by its argument
    lines = list(gd['body'])
    lines[0] = re.sub(r'^(\s*(?:abstract\s+)?type\s+)[A-Za-z_]\w*\s*<[^>]*>',
                      lambda m: m.group(1) + name, lines[0], count=1)
    amap = dict(zip(gd['params'], args))
    pat = re.compile(r'\b(' + '|'.join(map(re.escape, gd['params'])) + r')\b')
    def sub(line):
        return ''.join(part if part.startswith('"') else pat.sub(lambda m: amap[m.group(1)], part)
                       for part in re.split(r'("[^"]*")', line))
    return [sub(l) for l in lines]

def _alias_of(d):
    joined = ' '.join(b.strip() for b in d['body'] if b.strip())
    m = re.match(r'^type\s+([A-Za-z_]\w*)\s+is\s+([A-Za-z_]\w*)\s*<(.+)>$', joined)
    if m and m.group(2) in GENERICS:
        return m.group(1), m.group(2), _args(m.group(2), m.group(3))
    return None

def _arg_name(a):
    if re.match(r'^[A-Za-z_]\w*$', a) and a not in PRIMITIVES and (
            a in DEF_NAMES or a in BASE_DEFS or a in GS_DECLARED):
        return a
    m = re.match(r'^([A-Za-z_]\w*)\s*<(.+)>$', a)
    if m and m.group(1) in GENERICS:
        nm = instance_name(m.group(1), m.group(2))
        if nm:
            return nm
    sys.exit(f"lumen-to-jsonschema: the generic argument `{a}` has no schema name to put in a name "
             f"template; declare it as a named type (an alias) and use that name")

def instance_name(g, inner):
    # the schema name of the use `g<inner>`, registering (and queueing) the instance on first use;
    # None when every argument is `any`, so the base def already is the instance
    args = _args(g, inner)
    if all(a == 'any' for a in args):
        return None
    key = (g, tuple(_norm(a) for a in args))
    if key in ALIASES:
        return ALIASES[key]
    name = str(GENERICS[g]['jname'])
    for prm, a in zip(GENERICS[g]['params'], args):
        name = name.replace('{' + prm + '}', _arg_name(a))
    if name in INSTANCES:
        if INSTANCES[name] != key:
            sys.exit(f"lumen-to-jsonschema: {g}<{inner}> and {INSTANCES[name][0]}<"
                     f"{', '.join(INSTANCES[name][1])}> both name their schema {name}")
        return name
    if name in DECLARED or name in GS_DECLARED:
        sys.exit(f"lumen-to-jsonschema: {g}<{inner}> names its schema {name}, which is already "
                 f"a declared type")
    INSTANCES[name] = key
    if name in BASE_DEFS:                 # an earlier bundle already holds this instance
        return name
    DEF_NAMES.add(name)
    gd = GENERICS[g]
    PENDING.append({'name': name, 'desc': gd['desc'], 'js': dict(gd['js'] or {}),
                    'body': _instance_body(gd, args, name), 'params': [], 'jname': None})
    return name

_register_generics(decls)
# `--generic-source <file.lumen>` (repeatable): another source (core) whose templated generics and
# their named aliases a use here may reach, as a package's `Page<X>` reaches core's `Page`.
_gs_decls = []
for _i, _a in enumerate(sys.argv):
    if _a == '--generic-source':
        _gs = parse_decls(open(sys.argv[_i + 1], encoding='utf-8').read().split('\n'))
        GS_DECLARED.update(_d['name'] for _d in _gs)
        _register_generics(_gs)
        _gs_decls += _gs
for _d in _gs_decls:
    _al = _alias_of(_d)
    if _al:
        ALIASES.setdefault((_al[1], tuple(_norm(a) for a in _al[2])), _al[0])
# a named alias here becomes the instance itself, under its own name and description
for _d in decls:
    _al = _alias_of(_d)
    if _al:
        _x, _g, _a = _al
        _key = (_g, tuple(_norm(a) for a in _a))
        if _key in ALIASES and ALIASES[_key] != _x:
            sys.exit(f"lumen-to-jsonschema: {_x} and {ALIASES[_key]} both alias {_g}<{', '.join(_a)}>")
        ALIASES[_key] = _x
        _d['body'] = _instance_body(GENERICS[_g], _a, _x)
        _d['js'] = {**(GENERICS[_g]['js'] or {}), **(_d['js'] or {})}

skipped_ops, lowered, projected_types = [], [], []
def lower_decl(d):
    body = [b for b in d['body'] if b.strip()]
    if not body:
        return
    head = body[0].strip()
    # operations lower to OpenAPI, not $defs
    if re.match(r'^(idempotent command|safe command|command|fn)\b', head):
        skipped_ops.append(d['name']); return
    joined = '\n'.join(b.rstrip() for b in body)
    # strip the `type Name` / `abstract type Name` prefix, keep the RHS
    tm = re.match(r'^(?:abstract\s+)?type\s+([A-Za-z_]\w*(?:<[^>]*>)?)\s*(is|=)?\s*(.*)$',
                  joined, re.S)
    if not tm:
        WARN.append(f"[decl] {d['name']}: {joined[:60]}"); return
    op, rhs = tm.group(2), tm.group(3).strip()
    # a nominal record written `type X { ... }` (no is/=) — RHS is the brace body
    if op is None and rhs.startswith('{'):
        schema = lower_type(rhs)
    elif op == 'is':
        # `type X is T` mints a nominal identity, and Lumen erases that on lowering: with one
        # operand and no record body, X lowers exactly as T would (a union, a literal set, an
        # array, an alias). Only `is Base { … }` and the relation form refine below.
        rm = re.match(r'^([A-Za-z_]\w*(?:<[^>]*>)?)\s*(\{.*\})?\s*$', rhs, re.S)
        um = re.match(r'^union\s*\{(.*)\}\s*$', rhs, re.S)
        if um:
            schema = lower_du(um.group(1))
        elif len(split_top(rhs, '|')) > 1 or (rm and not rm.group(2)):
            schema = lower_type(rhs)
        elif rm and rm.group(1) in ('string', 'number', 'integer', 'bool', 'boolean', 'text'):
            schema = lower_type(rhs)                       # scalar newtype
        elif rm:
            base = {"$ref": f"#/$defs/{re.sub('<.*>', '', rm.group(1))}"}
            if rm.group(2):
                schema = {"allOf": [base, lower_type('{' + rm.group(2)[1:-1] + '}')]}
                REFINED[d['name']] = [re.sub('<.*>', '', rm.group(1))]
            else:
                schema = base
        elif (mm := re.match(r'^((?:(?:unique|acyclic|symmetric|reflexive)\s+|[A-Za-z_]\w*(?:<[^>]*>)?\s*,?\s*)+?)\s*(\{.*\})?\s*$', rhs, re.S)):
            # a relationship type (#760): `is [Base,] <modifiers> rel<F, T> { members }`. Every
            # base is a record to flatten; the modifiers are store-enforced (JSON Schema cannot
            # say "unique per pair" or "acyclic") and ride along as a $comment.
            head = re.sub(r'<[^>]*>', '', mm.group(1))
            words = [w for w in re.split(r'[\s,]+', head) if w]
            mods = [w for w in words if w in REL_MODIFIER_WORDS]
            bases = [w for w in words if w not in REL_MODIFIER_WORDS]
            own = lower_type('{' + (mm.group(2) or '{}')[1:-1] + '}')
            schema = {"allOf": [{"$ref": f"#/$defs/{b}"} for b in bases] + [own]}
            REFINED[d['name']] = bases
            if mods: REL_MODIFIERS[d['name']] = mods
        else:
            schema = lower_type(rhs)
    else:  # `=`
        # union { ... } (closed DU)
        um = re.match(r'^union\s*\{(.*)\}\s*$', rhs, re.S)
        if um:
            schema = lower_du(um.group(1))
        else:
            schema = lower_type(rhs)
    # `open` / `projected` are projection DIRECTIVES — pop them before the js merge so they
    # never leak as schema keywords, and apply after desc/js so the projected form keeps them.
    is_open = bool(d['js'].pop('open', False)) if d['js'] else False
    is_projected = bool(d['js'].pop('projected', False)) if d['js'] else False
    if d['desc']:
        schema = {"description": d['desc'], **schema}
    if d['js']:
        schema.update(d['js'])
    if is_open:
        schema = open_union(d['name'], schema, defs)
    defs[d['name']] = schema
    if is_projected:
        projected_types.append(d['name'])
    lowered.append(d['name'])

for d in decls:
    lower_decl(d)
while PENDING:                    # generic instances found while lowering (below)
    lower_decl(PENDING.pop(0))

# --- deep-partial projection (`/// jsonschema = { projected = true }`) ------------
# A projected type's OPTIONAL structured members are deep-partial under a selector: a
# nested selector (e.g. include=/provenance/committedAt) returns the member PRESENT but
# PARTIAL, so the schema must not assert its full required-set. For each such member we
# emit a required-stripped `<T>__projected` $def over the transitive closure (recursing
# through nested records and arrays of records) and point the member at it. The type's
# OWN required members (id, type on ProjectedResource) are UNCONDITIONAL — never dropped,
# never partial — so they keep their full defs; scalars, enums, `any` and open records
# are not record-projectable and are left unchanged, so `projected` is a no-op on them.
# `projected` is a generator DIRECTIVE (popped above), never an emitted schema key.
PROJ_SUFFIX = "__projected"
PROJ_MEMO = {}            # def name -> name to reference (itself when nothing is stripped)
# --- flatten `is` refinements (#757) ------------------------------------------------------
# `type X is Base { members }` lowered to allOf[{$ref Base}, {members}], and each branch is a
# CLOSED object (additionalProperties:false). Closedness does not compose under allOf: every branch
# judges the whole instance, so the base rejects the members X adds and NO document validates.
# Emit one effective object with all declared members and their constraints. Only the
# concrete declaration admits extra keys, even for an empty refinement of an open base.
# Historical bundles inherited free extras (notably from rel<T>). Reproduce that behavior
# only on explicit request from the compatibility pipeline.
FLAT_MEMO = {}
def _merge_member(prev, new):
    """A member both a base and its refinement declare. The same schema apart from its description
    is one member, not a narrowing (#886): keep the refinement's description, else the base's.
    Otherwise both constraints hold, allOf[base's, refinement's]."""
    if prev is None or prev == new:
        return new
    strip = lambda x: {k: v for k, v in x.items() if k != "description"} if isinstance(x, dict) else x
    if strip(prev) == strip(new):
        return new if "description" in new else prev
    # a real narrowing: both constraints hold. The description describes the member, not one
    # branch, so it sits beside the allOf (the refinement's, else the base's), where a reader
    # looking at the property finds it.
    about = (new.get("description") if isinstance(new, dict) else None) or \
            (prev.get("description") if isinstance(prev, dict) else None)
    merged = {"allOf": [strip(prev), strip(new)]}
    return {"description": about, **merged} if about else merged

def flat_record(name, seen=()):
    if name in FLAT_MEMO: return FLAT_MEMO[name]
    d = defs.get(name) if name in defs else BASE_DEFS.get(name)   # a base may live in another bundle
    if name in seen or not isinstance(d, dict): return None
    if name in REFINED:
        al = d.get("allOf", [])
        own = al[-1] if len(al) == len(REFINED[name]) + 1 else None
        parts = [flat_record(b, seen + (name,)) for b in REFINED[name]]
        base = None
        if parts and all(p is not None for p in parts):
            base = {"properties": {}, "required": [], "additionalProperties": True}
            for p in parts:                     # several bases: the union of their members
                for k, v in p.get("properties", {}).items():
                    base["properties"][k] = _merge_member(base["properties"].get(k), v)
                base["required"] += [r for r in p.get("required", []) if r not in base["required"]]
                if p.get("additionalProperties") is False: base["additionalProperties"] = False
        if len(REFINED[name]) == 1 and base is None and own == {"type": "object", "properties": {}, "additionalProperties": False}:
            # `X is Base {}` over a base that is not a record (an unlowered form): X adds no
            # members, so X is exactly Base — never Base AND a closed empty object.
            FLAT_MEMO[name] = None
            defs[name] = {k: v for k, v in d.items() if k != "allOf"} | {"$ref": al[0]["$ref"]}
            return None
        if base is None or not isinstance(own, dict) or own.get("type") != "object":
            WARN.append(f"[is] {name}: base {REFINED[name]} is not a record; left as allOf")
            FLAT_MEMO[name] = None; return None
        props = dict(base.get("properties", {}))
        for k, v in own.get("properties", {}).items():
            props[k] = _merge_member(props.get(k), v)
        req = list(base.get("required", [])) + [r for r in own.get("required", []) if r not in base.get("required", [])]
        flat = {k: v for k, v in d.items() if k != "allOf"}
        flat["type"] = "object"
        flat["properties"] = props
        if req: flat["required"] = req
        for k, v in own.items():
            if k not in ("type", "properties", "required", "additionalProperties"): flat.setdefault(k, v)
        flat["additionalProperties"] = own.get("additionalProperties", False)
        for parent in parts:
            inherited = parent.get("additionalProperties")
            if isinstance(inherited, dict) and flat["additionalProperties"] not in (False, inherited):
                raise ValueError(f"unproved typed rest refinement in {name}")
        if LEGACY_INHERIT_REST and base["additionalProperties"]:
            flat["additionalProperties"] = True
        if name in REL_MODIFIERS:
            flat["$comment"] = "store-enforced, not expressible here: " + ", ".join(REL_MODIFIERS[name])
        FLAT_MEMO[name] = flat; return flat
    if _is_pure_ref_def(d):
        r = flat_record(d["$ref"].rsplit("/", 1)[-1], seen + (name,))
        FLAT_MEMO[name] = r; return r
    r = d if d.get("type") == "object" else None
    FLAT_MEMO[name] = r; return r

def _is_pure_ref_def(s):
    return isinstance(s, dict) and "$ref" in s and set(s) <= {"$ref", "description", "default"}

for _n in list(REFINED):
    _f = flat_record(_n)
    if _f is not None:
        defs[_n] = {k: _f[k] for k in (["description"] if "description" in _f else []) + [k for k in _f if k != "description"]}

# --- tag the records a union names as its options (#791) ----------------------------------
# A union option written inline (`Tag { … }`) gets `kind: { const: "<tag>" }` in lower_arm. An
# option that NAMES a record (`union { Created  Updated … }`) refs that record's def, which
# declared no `kind`, so the discriminator named a property no option declared, and the records
# had to stay open for any real event to validate. The tag is the option's name in kebab-case
# (core.lumen, the convention of Outcome and ChangeEvent), so it goes on the record itself: first
# among its members, and required. A record two unions name gets one tag, since the tag is its
# own name. Runs after `is` flattening, so it tags the record a refinement produced.
for _name, _d in list(defs.items()):
    if _d.get("discriminator", {}).get("propertyName") != "kind":
        continue
    for _arm in _d.get("oneOf", []):
        _t = _arm.get("$ref", "").rsplit("/", 1)[-1] if "$ref" in _arm else None
        _rec = defs.get(_t)
        if not _rec or _rec.get("type") != "object":
            continue                    # a named union (Outcome's `Result`) carries its own tags
        _props = _rec.get("properties", {})
        if "kind" in _props and _props["kind"] != {"const": _kebab(_t)}:
            sys.exit(f"{_t}: declares `kind` as something other than its union tag \"{_kebab(_t)}\"")
        _rec["properties"] = {"kind": {"const": _kebab(_t)}} | {k: v for k, v in _props.items() if k != "kind"}
        _rec["required"] = ["kind"] + [r for r in _rec.get("required", []) if r != "kind"]

PROJ_INPROGRESS = set()   # cycle guard

def _is_pure_ref(s):
    return isinstance(s, dict) and "$ref" in s and set(s) <= {"$ref", "description", "default"}

def _strip_inline(s):
    # required-strip + recurse an inline object subschema (a narrowing inside an allOf)
    if isinstance(s, dict) and s.get("type") == "object" and "properties" in s:
        out = {k: v for k, v in s.items() if k != "required"}
        out["properties"] = {k: project_schema(v) for k, v in s["properties"].items()}
        return out
    return s

def project_schema(v):
    # redirect a MEMBER schema's structured parts to their projected variants: a $ref to a
    # record -> the record's `__projected` variant; an array-of-records -> items projected;
    # an inline record -> required-stripped + recursed. Non-records are returned unchanged.
    if not isinstance(v, dict):
        return v
    if _is_pure_ref(v):
        tgt = v["$ref"].rsplit("/", 1)[-1]
        ptgt = project_def(tgt)
        if ptgt == tgt:
            return v
        out = dict(v); out["$ref"] = f"#/$defs/{ptgt}"; return out
    if v.get("type") == "array" and "items" in v:
        pit = project_schema(v["items"])
        if pit == v["items"]:
            return v
        out = dict(v); out["items"] = pit; return out
    if v.get("type") == "object" and "properties" in v:
        return _strip_inline(v)
    return v

def project_def(name):
    # Return the def name to reference for a deep-partial variant of $defs[name]: a new
    # `<name>__projected` (memoized, added to `defs`) when stripping changes anything, else
    # `name` unchanged. A record strips ALL its required and recurses every member; a pure
    # alias projects its target; anything else (enum / oneOf / scalar / open record) is left
    # as-is, so a ref to it is unchanged and no empty variant is emitted.
    if name in PROJ_MEMO:
        return PROJ_MEMO[name]
    if name in PROJ_INPROGRESS:         # cyclic ref — do not project through the cycle
        WARN.append(f"[projected] cycle at {name}")
        return name
    PROJ_INPROGRESS.add(name)
    d = defs.get(name)
    body = None
    if isinstance(d, dict):
        if _is_pure_ref(d):
            tgt = d["$ref"].rsplit("/", 1)[-1]
            ptgt = project_def(tgt)
            if ptgt != tgt:
                body = dict(d); body["$ref"] = f"#/$defs/{ptgt}"
        elif d.get("type") == "object" and "properties" in d:
            newprops, changed = {}, "required" in d
            for k, pv in d["properties"].items():
                npv = project_schema(pv)
                newprops[k] = npv
                if npv != pv:
                    changed = True
            if changed:
                body = {k: v for k, v in d.items() if k != "required"}
                body["properties"] = newprops
        elif "allOf" in d:
            new_all, changed = [], False
            for sub in d["allOf"]:
                psub = project_schema(sub) if _is_pure_ref(sub) else _strip_inline(sub)
                new_all.append(psub)
                if psub != sub:
                    changed = True
            if changed:
                body = dict(d); body["allOf"] = new_all
    PROJ_INPROGRESS.discard(name)
    if body is None:
        PROJ_MEMO[name] = name
        return name
    pname = name + PROJ_SUFFIX
    defs[pname] = body
    PROJ_MEMO[name] = pname
    return pname

for _tname in projected_types:
    _t = defs.get(_tname, {})
    _req = set(_t.get("required", []))
    _props = _t.get("properties", {})
    for _k in list(_props):
        if _k in _req:                  # unconditional members (id, type) keep their full def
            continue
        _props[_k] = project_schema(_props[_k])

bundle = {
    "$schema": SCHEMA_URI,
    "$id": BUNDLE_ID,
    "$defs": defs,
}
text = json.dumps(bundle, indent=2, ensure_ascii=False) + '\n'
if out_path:
    open(out_path, 'w').write(text)
print(f"lowered {len(lowered)} type defs; skipped {len(skipped_ops)} ops; "
      f"{len(set(WARN))} unlowered forms")
if WARN:
    print("UNLOWERED:", "; ".join(sorted(set(str(w) for w in WARN))[:25]))
