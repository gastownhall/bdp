#!/usr/bin/env python3
# OpenAPI 3.x + JSON Schema -> Lumen (operations + types). The REVERSE of
# scripts/lumen-to-openapi.py + scripts/lumen-to-jsonschema.py.
#
# Target is Lumen (the source-of-truth form); BDP falls out of the forward
# Lumen->BDP generators once we have Lumen. The forward direction is lossy, so
# this recovers only the OpenAPI-observable surface and emits a FLAT, canonical
# Lumen NORMAL FORM (plain records + operations) — not re-inferred refinement
# chains, rel<F,T>, is-hierarchies or the package/member model (all erased by
# forward). See docs/reverse-translator/design-note.md for the rule-by-rule
# inverse and the recoverable-vs-lost ledger.
#
# The inverse targets the forward's OUTPUT FORMS, not its input constructs:
# a doc our forward produced re-forwards to an IDENTICAL OpenAPI (the round-trip
# invariant, checked by openapi-to-lumen-roundtrip.py).
#
# Usage:  openapi-to-lumen.py <openapi.json> [out.lumen]
#         (JSON only — stdlib-only, like the forward scripts. Convert YAML first.)
#
# A `GAPS:` report on stderr lists every OpenAPI construct the Lumen/forward
# model cannot yet express (the model-growth worklist). Exit is still 0 — gaps
# are data, not failure.
import re, sys, json

# --------------------------------------------------------------------------- io
def ref_name(ref):
    # "#/components/schemas/X" or "#/$defs/X" -> "X"
    return ref.rsplit('/', 1)[-1]

GAPS = []
def gap(where, msg):
    GAPS.append(f"{where}: {msg}")

# -------------------------------------------------- JSON Schema -> Lumen type expr
# Inverts lower_type / lower_inline_record (the rich components.schemas context).

def _kebab(name):
    return re.sub(r'(?<!^)(?=[A-Z])', '-', name).lower()

def _pascal(kebab):
    return ''.join(p[:1].upper() + p[1:] for p in kebab.split('-'))

def _qstr(v):
    # a Lumen string literal. parse does not interpret escapes, so a value that
    # contains a quote cannot round-trip; callers that need round-trip must avoid
    # those (they do not occur in forward-produced output).
    return '"' + str(v) + '"'

_PRIM = {'string': 'string', 'number': 'number', 'integer': 'integer',
         'boolean': 'bool'}

def _constraints_expr(extras):
    # inverse of parse_constraints: emit `k: v` in the SAME dict order so the
    # re-lowered keyword order matches. keys are already the final names
    # (minimum/maximum/pattern/format/minLength/...).
    parts = []
    for k, v in extras.items():
        if isinstance(v, str):
            parts.append(f'{k}: {_qstr(v)}')
        elif isinstance(v, bool):
            parts.append(f'{k}: {"true" if v else "false"}')
        elif isinstance(v, (int, float)):
            parts.append(f'{k}: {v}')
        else:
            gap('constraint', f'{k}={v!r} not a scalar')
    return ', '.join(parts)

def _default_lit(v, where):
    # a field default `= v`; parse_field decodes it via _scalar (string/bool/num/list).
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return _qstr(v)
    if isinstance(v, list) and all(isinstance(x, (str, int, float, bool)) for x in v):
        return '[' + ', '.join(_default_lit(x, where) for x in v) + ']'
    gap(where, f'field default {v!r} not a scalar/list (dropped)')
    return 'null'

_REFINED_PRIM = re.compile(r'^(string|integer|number|bool)\s*\{')

def inv_type(s, where='type'):
    # a Lumen type expression for a JSON Schema fragment. OpenAPI-3.0 `nullable:true`
    # (A8) maps to a `| null` union arm; the rest is delegated. Nested calls route
    # back through here, so nullability composes.
    if isinstance(s, dict) and s.get('nullable') is True:
        inner = inv_type({k: v for k, v in s.items() if k != 'nullable'}, where)
        # The forward lowers `plain | null`, `[T] | null`, `[T]{bounds} | null` and
        # `{..} | null`, but NOT a refined-PRIMITIVE arm (`string { facets } | null`
        # mis-lowers). For that one shape keep the refinement (the matching bound)
        # and record the dropped nullability as the A8 residual.
        if _REFINED_PRIM.match(inner):
            gap(where, f'nullable on a refined primitive ({inner!r}): kept the '
                       f'refinement, dropped `| null` (forward cannot lower a refined '
                       f'scalar union arm) — A8 residual on this field')
            return inner
        return inner + ' | null'
    return _inv_type0(s, where)

def _inv_type0(s, where='type'):
    # a Lumen type expression for a JSON Schema fragment (field type / array item
    # / union arm / top-level RHS). Returns a string.
    if s is None or s == {}:
        return 'any'
    # `description` is never representable on a nested type/field and is always
    # dropped (the caller logs the gap); strip it so it cannot defeat the enum/
    # const guards below (which key off the exact remaining key set).
    if isinstance(s, dict) and 'description' in s:
        s = {k: v for k, v in s.items() if k != 'description'}
    keys = set(s.keys())
    # pure $ref
    if keys == {'$ref'}:
        return ref_name(s['$ref'])
    # const (string literal)
    if keys == {'const'}:
        if isinstance(s['const'], str):
            return _qstr(s['const'])
        gap(where, f'non-string const {s["const"]!r}')
        return 'any'
    # enum of strings (possibly with a redundant companion `type:string`, which a
    # Lumen enum does not reproduce — it lowers to a bare {enum})
    if 'enum' in keys and keys <= {'enum', 'type'}:
        if all(isinstance(v, str) for v in s['enum']):
            if s.get('type') == 'string':
                gap(where, 'inline enum carries type:string (Lumen enum lowers to bare {enum}, type dropped)')
            return ' | '.join(_qstr(v) for v in s['enum'])
        gap(where, f'non-string enum {s["enum"]!r}')
        return 'any'
    t = s.get('type')
    if t == 'null' and keys == {'type'}:
        return 'null'
    if t == 'string':
        extras = {k: v for k, v in s.items() if k not in ('type', 'description')}
        expr = _constraints_expr(extras) if extras else ''
        return 'string { ' + expr + ' }' if expr else 'string'
    if t in ('number', 'integer', 'boolean'):
        base = _PRIM[t]
        extras = {k: v for k, v in s.items() if k not in ('type', 'description')}
        expr = _constraints_expr(extras) if extras else ''
        return base + ' { ' + expr + ' }' if expr else base
    if t == 'array':
        inner = '[ ' + inv_type(s.get('items', {}), where) + ' ]'
        bounds = {k: s[k] for k in ('minItems', 'maxItems') if k in s}
        other = {k for k in s if k not in
                 ('type', 'items', 'description', 'minItems', 'maxItems')}
        if 'uniqueItems' in other:
            gap(where, 'array uniqueItems (set<T>) not emitted as a generic')
        if other - {'uniqueItems'}:
            gap(where, f'array extra keys {sorted(other)}')
        # array count bounds lower through a trailing refinement block
        # `[ T ] { minItems: N, maxItems: M }` (the forward reads the brace block;
        # the spec's `#` count sugar is not what the forward consumes).
        if bounds:
            return inner + ' { ' + _constraints_expr(bounds) + ' }'
        return inner
    if t == 'object':
        return '{ ' + inv_record_fields(s, where, inline=True) + ' }'
    # oneOf / allOf appearing inline (rare)
    if 'oneOf' in keys:
        return ' | '.join(inv_type(a, where) for a in s['oneOf'])
    gap(where, f'unhandled inline schema keys {sorted(keys)}')
    return 'any'

def inv_record_fields(s, where, inline):
    # object schema -> "a: T, b?: U, ...: any" (inline) or newline-joined (block).
    props = s.get('properties', {})
    required = set(s.get('required', []))
    extra_keys = {k for k in s if k not in
                  ('type', 'properties', 'required', 'additionalProperties', 'description')}
    if extra_keys:
        gap(where, f'object extra keys {sorted(extra_keys)}')
    fields = []
    for name, fs in props.items():
        if isinstance(fs, dict) and fs.get('description'):
            gap(where, f'field {name!r} has a description (dropped; fields carry none)')
        opt = '' if name in required else '?'
        default = None
        if isinstance(fs, dict) and 'default' in fs:
            default = fs['default']
            fs = {k: v for k, v in fs.items() if k != 'default'}
        texpr = inv_type(fs, where + '.' + name)
        if default is not None:
            texpr += ' = ' + _default_lit(default, where + '.' + name)
        fields.append(f'{name}{opt}: {texpr}')
    ap = s.get('additionalProperties')
    if isinstance(ap, dict):
        # A typed map `additionalProperties: <schema>` (A5). 0.2.3 has no `map<K,V>`
        # surface and the forward has no typed-overflow or opaque-passthrough form,
        # so emit the closest LOWERABLE shape — an OPEN record — which re-forwards
        # to additionalProperties:true. The VALUE TYPE is lost (tracked: map<K,V> is
        # a 0.2.4 Lumen addition); openness is preserved (better than a closed {}).
        fields.append('...: any')
        gap(where, f'typed map additionalProperties:<schema> -> open `...: any` '
                   f'(value type {inv_type(ap, where)!r} lost; needs map<K,V>, 0.2.4)')
    elif ap is True:
        fields.append('...: any')
    elif ap is None and s.get('type') == 'object':
        # The spec OMITS additionalProperties. In JSON Schema an omitted
        # additionalProperties means OPEN (equivalent to `true`), so emit an open
        # record: it lowers to additionalProperties:true, which is semantically
        # identical to the omission. Forward-PRODUCED docs always emit
        # additionalProperties explicitly (true/false), so `ap is None` never
        # holds on round-trip input — the core fixpoint is unaffected.
        fields.append('...: any')
    elif ap not in (False, None):
        gap(where, f'additionalProperties is a schema, not bool (not expressible)')
    # ap is False -> a closed record (no sentinel), matching the forward default.
    sep = ',\n  ' if not inline else ', '
    return sep.join(fields)

# ---------------------------------------------------- open-union detection
def _is_record_fallback(arm):
    # the open RECORD-union escape arm open_union() adds.
    return (arm.get('type') == 'object' and arm.get('required') == ['kind']
            and set(arm.get('properties', {})) == {'kind'}
            and arm['properties']['kind'].get('type') == 'string'
            and 'not' in arm['properties']['kind']
            and set(arm['properties']['kind']['not']) == {'enum'})

def _is_enum_fallback(arm):
    # the open VALUE-union escape arm.
    return (arm.get('type') == 'string' and set(arm) == {'type', 'not'}
            and set(arm.get('not', {})) == {'enum'})

# ------------------------------------------------- discriminated-union arm inverse
DEF_NAMES = set()   # populated in induce(); lets us tell a nullary tag from a $ref arm

def inv_disc_arm(arm, where):
    # inverse of lower_arm. Either `Tag { fields }`, a bare `$ref` arm, a nullary
    # tag `Tag` ({const}), or (if the tag can't be reconstructed) a gap.
    if set(arm) == {'$ref'}:
        return ref_name(arm['$ref'])
    if set(arm) == {'const'} and isinstance(arm['const'], str):
        # nullary tag: lower_arm emitted {const: kebab(Tag)} for a bare Tag not in DEF_NAMES
        tag = _pascal(arm['const'])
        if _kebab(tag) != arm['const']:
            gap(where, f'nullary tag const {arm["const"]!r} does not round-trip through kebab(Pascal)')
        if tag in DEF_NAMES:
            gap(where, f'nullary tag {tag!r} collides with a type name (would lower to a $ref)')
        return tag
    props = arm.get('properties', {})
    kind = props.get('kind')
    if not (isinstance(kind, dict) and 'const' in kind):
        gap(where, f'union arm without a kind const {sorted(arm)}')
        return None
    const = kind['const']
    tag = _pascal(const)
    if _kebab(tag) != const:
        gap(where, f'kind const {const!r} does not round-trip through kebab(Pascal)')
    # rebuild the arm record WITHOUT the synthetic kind property/required entry
    body = {'type': 'object',
            'properties': {k: v for k, v in props.items() if k != 'kind'},
            'additionalProperties': arm.get('additionalProperties', False)}
    req = [r for r in arm.get('required', []) if r != 'kind']
    if req:
        body['required'] = req
    inner = inv_record_fields(body, where + '.' + const, inline=True)
    return f'{tag} {{ {inner} }}' if inner else tag

# --------------------------------------------------------------- a top-level def
def emit_def(name, s):
    desc = s.get('description')
    body = {k: v for k, v in s.items() if k != 'description'}
    keys = set(body.keys())
    js_hint = {}          # residual scalar keys -> /// jsonschema
    where = name
    emit = None

    # structural keys each branch "spends"; everything else becomes a js hint/gap
    def residual(spent):
        for k, v in body.items():
            if k in spent:
                continue
            if isinstance(v, (str, bool, int, float)):
                js_hint[k] = v
            else:
                gap(where, f'residual non-scalar key {k!r} (not expressible as /// jsonschema)')

    if keys == {'$ref'}:
        emit = f'type {name} = {ref_name(body["$ref"])}'
        residual({'$ref'})
    elif 'allOf' in keys:
        members = body['allOf']
        refs = [m for m in members if set(m) == {'$ref'}]
        objs = [m for m in members if m.get('type') == 'object']
        if len(members) == 2 and len(refs) == 1 and len(objs) == 1 and members[0] is refs[0]:
            base = ref_name(refs[0]['$ref'])
            inner = inv_record_fields(objs[0], where, inline=True)
            emit = f'type {name} is {base} {{ {inner} }}'
            residual({'allOf'})
        else:
            gap(where, f'allOf shape not [ref, object] ({len(members)} members)')
            emit = f'type {name} = any'
            residual(set())
    elif 'oneOf' in keys:
        arms = list(body['oneOf'])
        disc = 'discriminator' in keys
        is_open = False
        if disc and arms and _is_record_fallback(arms[-1]):
            is_open = True
            arms = arms[:-1]
        if not disc and arms and _is_enum_fallback(arms[-1]):
            # open VALUE union: strict arms are consts
            is_open = True
            consts = [a['const'] for a in arms[:-1] if set(a) == {'const'}]
            if len(consts) == len(arms) - 1:
                emit = f'type {name} = ' + ' | '.join(_qstr(c) for c in consts)
                js_hint['open'] = True
                residual({'oneOf'})
        if emit is None:
            if disc:
                rendered = [inv_disc_arm(a, where) for a in arms]
                if all(r is not None for r in rendered):
                    emit = f'type {name} = union {{ ' + ', '.join(rendered) + ' }'
                else:
                    gap(where, 'discriminated union with an un-invertible arm')
                    emit = f'type {name} = any'
                if is_open:
                    js_hint['open'] = True
            else:
                emit = f'type {name} = ' + ' | '.join(inv_type(a, where) for a in arms)
            residual({'oneOf', 'discriminator'})
    elif 'enum' in keys:
        if all(isinstance(v, str) for v in body['enum']):
            emit = f'type {name} = ' + ' | '.join(_qstr(v) for v in body['enum'])
        else:
            gap(where, f'non-string enum {body["enum"]!r}')
            emit = f'type {name} = any'
        residual({'enum'})
    elif body.get('type') == 'object':
        inner = inv_record_fields(body, where, inline=False)
        emit = f'type {name} {{\n  {inner}\n}}' if inner else f'type {name} {{ }}'
        residual({'type', 'properties', 'required', 'additionalProperties'})
    elif body.get('type') == 'array':
        emit = f'type {name} = {inv_type(body, where)}'
        residual({'type', 'items', 'uniqueItems'})
    elif body.get('type') in ('string', 'number', 'integer', 'boolean'):
        emit = f'type {name} is {inv_type(body, where)}'
        residual({'type', 'format', 'pattern', 'minLength', 'maxLength',
                  'minimum', 'maximum', 'multipleOf', 'minItems', 'maxItems'})
    else:
        gap(where, f'unhandled top-level schema keys {sorted(keys)}')
        emit = f'type {name} = any'
        residual(set())

    lines = []
    if desc is not None:
        lines.append(f'/// description: {_clean_desc(desc)}')
    if js_hint:
        lines.append('/// jsonschema = { ' +
                     ', '.join(_hint_pair(k, v) for k, v in js_hint.items()) + ' }')
    lines.append(emit)
    return lines

def _clean_desc(d):
    # /// is line-oriented; collapse newlines so a multi-line description survives.
    one = re.sub(r'\s*\n\s*', ' ', d).strip()
    if one != d.strip():
        gap('description', 'multi-line description collapsed to one line')
    return one

def _hint_pair(k, v):
    if isinstance(v, bool):
        return f'{k} = {"true" if v else "false"}'
    if isinstance(v, (int, float)):
        return f'{k} = {v}'
    return f'{k} = {_qstr(v)}'

# ------------------------------------------------- OpenAPI schema_ref-context inverse
# Inverts schema_ref() (the simpler params/request/response/header resolver).
def inv_schemaref(s, where):
    # returns a schema-expr STRING for the /// openapi hint, or None to omit it
    # (an omitted/empty schema re-forwards to {}).
    if not s:
        return None
    keys = set(s.keys())
    if keys == {'$ref'}:
        return ref_name(s['$ref'])
    if s == {'type': 'string', 'format': 'uri'}:
        return 'AbsoluteHttpUrl'
    if keys == {'type'} and s['type'] in ('string', 'number', 'integer', 'boolean', 'bool'):
        return s['type']
    # const / enum: expressible on the wire but NOT round-trippable through the hint
    # (schema_ref needs embedded quotes, which Lumen string parse cannot escape —
    # this is exactly why core's `mode` enum degraded to {}). Best-effort + gap.
    if keys == {'const'} and isinstance(s['const'], str):
        gap(where, f'const {s["const"]!r} in a wire schema does not round-trip (-> {{}})')
        return None
    if keys == {'enum'} and all(isinstance(v, str) for v in s['enum']):
        gap(where, f'enum {s["enum"]!r} in a wire schema does not round-trip (-> {{}})')
        return None
    gap(where, f'wire schema not expressible by the openapi param/response resolver: {sorted(keys)} (-> {{}})')
    return None

# ------------------------------------------------------------------ an operation
ROUTES = {
    "show": "/{id}", "create": "/-/create", "put": "/{id}", "patch": "/{id}",
    "delete": "/{id}", "enumerate": "/{collection}/-/enumerate", "revisions": "/{id}/-/revisions",
    "call": "/{opPath}/-/call", "cancel": "/{asyncResultId}/-/cancel",
    "pull": "/{channel}/-/pull", "push": "/{channel}/-/push",
    "export": "/-/export", "import": "/-/import",
}

def _san_key(name, used):
    k = re.sub(r'[^A-Za-z0-9_]', '', name) or 'p'
    if not re.match(r'^[A-Za-z_]', k):
        k = 'p' + k
    base, i = k, 1
    while k in used:
        k = f'{base}{i}'; i += 1
    used.add(k)
    return k

def emit_op(path, method, op):
    opid = op.get('operationId')
    where = f'op {opid or path+"/"+method}'
    if not opid:
        gap(where, 'operation has no operationId (forward keys everything on it)')
        opid = re.sub(r'[^A-Za-z0-9_]', '_', f'{method}_{path}')
    if opid not in ROUTES:
        gap(where, f'operationId {opid!r} not in the forward ROUTES table (path becomes /-/{opid})')

    hint = {}
    hint['operationId'] = opid
    hint['method'] = method.upper()
    if op.get('tags'):
        hint['tags'] = list(op['tags'])

    # parameters
    params = {}
    used = set()
    for p in op.get('parameters', []):
        pname = p.get('name', '')
        key = _san_key(pname, used)
        entry = {'in': p.get('in', 'query'), 'name': pname}
        expr = inv_schemaref(p.get('schema', {}), where + f'.param[{pname}]')
        if expr is not None:
            entry['schema'] = expr
        entry['required'] = bool(p.get('required', False))
        params[key] = entry
    if params:
        hint['params'] = params

    # requestBody
    rb = op.get('requestBody')
    if isinstance(rb, dict):
        content = rb.get('content', {})
        if len(content) != 1:
            gap(where, f'requestBody has {len(content)} content types (forward carries one)')
        if rb.get('required') is False:
            gap(where, 'requestBody required=false (forward always emits required:true)')
        if content:
            ct = next(iter(content))
            req = {'contentType': ct}
            sch = content[ct].get('schema')
            expr = inv_schemaref(sch, where + '.request') if sch else None
            if expr is not None:
                req['schema'] = expr
            hint['request'] = req

    # responses: split into success / responses-list / problem (+ responseHeaders)
    success = None
    responses_list = []
    problem_status = []
    resp_headers = None
    for code, body in op.get('responses', {}).items():
        if not isinstance(body, dict):
            continue
        content = body.get('content', {})
        if code.startswith('2') and body.get('headers'):
            hdrs = {}
            for h, hv in body['headers'].items():
                hs = hv.get('schema') if isinstance(hv, dict) else None
                expr = inv_schemaref(hs, where + f'.header[{h}]') if hs else None
                hdrs[h] = {'schema': expr} if expr is not None else {}
            resp_headers = hdrs  # identical across 2xx (forward attaches the same dict)
        # the forward `problem` bucket is exactly {application/problem+json: Problem},
        # with a fixed description "problem". Any response of that shape routes here;
        # a descriptive summary on it (as v0 carries) is not representable and is lost.
        is_problem = ('application/problem+json' in content
                      and set(content.get('application/problem+json', {}).get('schema', {})) == {'$ref'}
                      and ref_name(content['application/problem+json']['schema']['$ref']) == 'Problem')
        if is_problem:
            if body.get('description') not in (None, '', 'problem'):
                gap(where, f'problem response {code} has a custom description (forward forces "problem")')
            if set(content) != {'application/problem+json'}:
                gap(where, f'problem response {code} has extra content types {sorted(content)}')
            problem_status.append(int(code) if code.isdigit() else code)
            continue
        if body.get('description') == 'success':
            success = {'status': int(code) if code.isdigit() else code}
            if 'application/json' in content and content['application/json'].get('schema'):
                expr = inv_schemaref(content['application/json']['schema'], where + f'.resp[{code}]')
                if expr is not None:
                    success['schema'] = expr
            for ct in content:
                if ct != 'application/json':
                    success['contentType'] = ct
                    gap(where, f'success content type {ct} (non-default)')
            continue
        # a general response-list entry
        entry = {'status': int(code) if code.isdigit() else code}
        sch = content.get('application/json', {}).get('schema') if content else None
        if sch:
            expr = inv_schemaref(sch, where + f'.resp[{code}]')
            if expr is not None:
                entry['schema'] = expr
        if content and 'application/json' not in content:
            gap(where, f'response {code} content types {sorted(content)} (forward assumes application/json)')
        if 'description' in body:
            if _hint_str(body['description']) != body['description']:
                gap(where, f'response {code} description collapsed to a single line / quotes stripped for the hint')
            entry['description'] = body['description']
        responses_list.append(entry)

    if success is not None:
        hint['success'] = success
    if responses_list:
        hint['responses'] = responses_list
    if resp_headers is not None:
        hint['responseHeaders'] = resp_headers
    if problem_status:
        hint['problem'] = {'status': problem_status}

    lines = [f'## {opid}']
    summary = op.get('summary')
    if summary:
        lines.append(f'/// description: {_clean_desc(summary)}')
    lines.append('/// openapi = ' + lumen_lit(hint))
    return lines

# ------------------------------------------------------ Lumen literal serializer
# Inverse of parse_value: a dict -> `{ k = v }`, list -> `[ v, v ]`, str -> "v".
def lumen_lit(v):
    if isinstance(v, dict):
        return '{ ' + ', '.join(f'{k} = {lumen_lit(val)}' for k, val in v.items()) + ' }'
    if isinstance(v, list):
        return '[' + ', '.join(lumen_lit(x) for x in v) + ']'
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        # the /// openapi hint MUST stay on one line (the forward reads it with a
        # single-line regex) and cannot carry a `"` (Lumen string parse has no
        # escapes). Free-text values (descriptions) are collapsed/quote-stripped;
        # this is a no-op on forward-produced output, whose hint strings are
        # identifiers / media types / short labels.
        return _qstr(_hint_str(v))
    raise ValueError(f'cannot serialize {v!r}')

def _hint_str(s):
    return re.sub(r'\s+', ' ', s).strip().replace('"', "'")

# --------------------------------------------------------------------------- main
def induce(doc):
    out = []
    ver = (doc.get('info', {}) or {}).get('version', '0.0.0')
    title = (doc.get('info', {}) or {}).get('title', '')
    out.append('// Induced by scripts/openapi-to-lumen.py — a FLAT canonical Lumen')
    out.append('// NORMAL FORM of an OpenAPI document. NOT a reconstruction of any')
    out.append('// hand-authored source: refinement chains, rel<F,T>, is-hierarchies')
    out.append('// and the package model are not OpenAPI-observable (see design note).')
    if title:
        out.append(f'// Source title: {title}')
    out.append(f'// Version: {ver}')
    out.append('')
    out.append('// ===========================================================================')
    out.append('// Types (components.schemas)')
    out.append('// ===========================================================================')
    out.append('')
    schemas = (doc.get('components', {}) or {}).get('schemas', {})
    DEF_NAMES.clear()
    DEF_NAMES.update(schemas.keys())
    for name, s in schemas.items():
        if not isinstance(s, dict):
            gap(name, 'schema is not an object'); continue
        out.extend(emit_def(name, s))
        out.append('')
    out.append('// ===========================================================================')
    out.append('// Operations (paths)')
    out.append('// ===========================================================================')
    out.append('')
    for path, item in (doc.get('paths', {}) or {}).items():
        if not isinstance(item, dict):
            continue
        for method in ('get', 'put', 'post', 'patch', 'delete', 'head', 'options', 'trace'):
            if method in item and isinstance(item[method], dict):
                out.extend(emit_op(path, method, item[method]))
                out.append('')
    return '\n'.join(out).rstrip('\n') + '\n'

def main():
    if len(sys.argv) < 2:
        print('usage: openapi-to-lumen.py <openapi.json> [out.lumen]', file=sys.stderr)
        sys.exit(2)
    doc = json.load(open(sys.argv[1]))
    text = induce(doc)
    out_path = sys.argv[2] if len(sys.argv) > 2 else None
    if out_path:
        open(out_path, 'w').write(text)
    else:
        sys.stdout.write(text)
    nschemas = len((doc.get('components', {}) or {}).get('schemas', {}))
    npaths = len(doc.get('paths', {}) or {})
    nops = sum(1 for _, it in (doc.get('paths', {}) or {}).items() if isinstance(it, dict)
               for m in it if m in ('get', 'put', 'post', 'patch', 'delete'))
    print(f'induced {nschemas} types + {nops} operations across {npaths} paths; '
          f'{len(GAPS)} gap(s)', file=sys.stderr)
    if GAPS:
        uniq = []
        seen = set()
        for g in GAPS:
            if g not in seen:
                seen.add(g); uniq.append(g)
        print('GAPS:', file=sys.stderr)
        for g in uniq:
            print('  - ' + g, file=sys.stderr)

if __name__ == '__main__':
    main()
