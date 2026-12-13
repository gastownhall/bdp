#!/usr/bin/env python3
# core.lumen -> OpenAPI 3.1.1 catalog, per core.lumen Appendix C.
#
# FIRST CUT. Reads the `## op` declarations (command/fn) carrying `/// openapi = {...}`
# and emits an OpenAPI 3.1.1 document: one path-item/operation per primitive, with
# parameters, request body, responses and response headers, all referencing the
# generated JSON Schema bundle (components/schemas <- specs/generated/schema/core.schema.json).
#
# The literal path for each pathItem comes from the §13.1 route table (encoded in
# ROUTES below) keyed by operationId — the `/// openapi` hint gives method + pathItem
# (a category), not the literal path (that is the old bindings.json's job; folding it
# into the hints is a later spec pass).
import os, re, sys, json

src = open(sys.argv[1], encoding='utf-8').read().split('\n')
out_path = sys.argv[2] if len(sys.argv) > 2 else None

# route table (Appendix D §13.1): operationId -> literal path template
ROUTES = {
    "show": "/{id}", "create": "/-/create", "put": "/{id}", "patch": "/{id}",
    "delete": "/{id}", "enumerate": "/-/enumerate", "revisions": "/{id}/-/revisions",
    "call": "/{opPath}/-/call", "cancel": "/{asyncResultId}/-/cancel",
    "pull": "/{channel}/-/pull", "push": "/{channel}/-/push", "export": "/-/export", "import": "/-/import",
}

def split_top(s, sep=','):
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

def parse_value(s):
    # recursive Lumen literal -> python (dict / list / str / int / bool)
    s = s.strip()
    if s.startswith('{') and s.endswith('}'):
        d = {}
        for pair in split_top(s[1:-1]):
            if not pair: continue
            m = re.match(r'^([A-Za-z_]\w*)\s*=\s*(.+)$', pair, re.S)
            if m:
                d[m.group(1)] = parse_value(m.group(2))
        return d
    if s.startswith('[') and s.endswith(']'):
        return [parse_value(x) for x in split_top(s[1:-1]) if x.strip()]
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        # unescape `\"`: a quoted literal inside a string value (`schema = "\"*\""`) must
        # reach schema_ref as `"*"`, or it lowers to an empty schema (If-None-Match, #613)
        return s[1:-1].replace('\\"', '"')
    if s in ('true', 'false'):
        return s == 'true'
    if re.match(r'^-?\d+$', s):
        return int(s)
    return s

# a schema expression from a hint (e.g. "Rev", "Filter", "rep<AsyncResult>", "\"*\"")
def schema_ref(expr):
    expr = (expr or '').strip()
    if not expr:
        return {}
    if expr.startswith('"') and expr.endswith('"'):   # a literal like "*" or "sync" | "async"
        inner = expr[1:-1]
        alts = [a.strip().strip('"') for a in inner.split('|')]
        return {"enum": alts} if len(alts) > 1 else {"const": inner}
    prim = {'string': "string", 'number': "number", 'integer': "integer",
            'boolean': "boolean", 'bool': "boolean", 'text': "string"}
    if expr in prim:
        return {"type": prim[expr]}
    if expr == 'AbsoluteHttpUrl':
        return {"type": "string", "format": "uri"}
    m = re.match(r'^[A-Za-z_]\w*<(.+)>$', expr)        # rep<T>/ref<T> -> the carried base
    if m:
        return {"$ref": f"#/components/schemas/{m.group(1).strip()}"}
    if re.match(r'^[A-Za-z_]\w*$', expr):
        return {"$ref": f"#/components/schemas/{expr}"}
    return {}

PROBLEM = {"$ref": "#/components/schemas/Problem"}

# An array-typed parameter (`[T]`, #613). A bare `schema_ref` returns `{}` for it, which
# published `?sort=`, `?include=`, `?omit=` and `?expand=` with an EMPTY schema. Two encodings:
#  - items that are scalars (JsonPointer, LocalName): core's comma-separated list (§ selector,
#    "comma-separated JSON Pointers" / "comma-separated names") = OpenAPI `style: form`,
#    `explode: false`, typed `array` of the item;
#  - items that are objects (SortKey): no comma form can carry them, so the value is the
#    URL-encoded JSON of the array — the same baseline encoding core states for a `Filter` —
#    published as OpenAPI's JSON-encoded parameter (`content: application/json`).
_DEFS = None

def _item_is_object(name):
    global _DEFS
    if _DEFS is None:
        try:
            _DEFS = json.load(open("specs/generated/schema/core.schema.json", encoding="utf-8")).get("$defs", {})
        except OSError:
            _DEFS = {}
    d = _DEFS.get(name, {})
    return d.get("type") == "object" or "properties" in d

def param_schema(expr):
    """(schema-or-content key, value, extra) for a parameter's schema expression."""
    m = re.match(r'^\[\s*([A-Za-z_]\w*)\s*\]$', (expr or '').strip())
    if not m:
        return "schema", schema_ref(expr), {}
    item = m.group(1)
    arr = {"type": "array", "items": schema_ref(item)}
    if _item_is_object(item):
        return "content", {"application/json": {"schema": arr}}, {}
    return "schema", arr, {"style": "form", "explode": False}

def build_operation(opid, hint, desc):
    op = {"operationId": opid}
    if desc:
        op["summary"] = desc.split('. ')[0][:120]
    if hint.get("tags"):
        op["tags"] = hint["tags"]
    # parameters
    # Two inputs may share one carrier: `put`'s `ifRevision` (`If-Match: "<Rev>"`) and
    # `ifPresent` (`If-Match: *`) are both the `If-Match` header. OpenAPI identifies a parameter by
    # its name and location, so they publish as ONE parameter whose schema admits either value.
    params = []
    by_carrier = {}
    for key, p in (hint.get("params") or {}).items():
        if not isinstance(p, dict):
            continue
        where, value, extra = param_schema(p.get("schema"))
        name, loc = p.get("name", key), p.get("in", "query")
        prior = by_carrier.get((name, loc))
        if prior is not None:
            if where != "schema" or "schema" not in prior or extra:
                raise SystemExit(f"{opid}: {name} ({loc}) is declared twice and cannot be merged")
            prior["schema"] = {"anyOf": prior["schema"].get("anyOf", [prior["schema"]]) + [value]}
            prior["required"] = prior["required"] and bool(p.get("required", False))
            continue
        param = {
            "name": name,
            "in": loc,
            "required": bool(p.get("required", False)),
            where: value,
            **extra,
        }
        by_carrier[(name, loc)] = param
        params.append(param)
    if params:
        op["parameters"] = params
    # request body
    req = hint.get("request")
    if isinstance(req, dict) and req.get("contentType"):
        media = {"schema": schema_ref(req["schema"])} if req.get("schema") else {}
        op["requestBody"] = {"required": True, "content": {req["contentType"]: media}}
    # responses
    responses = {}
    if isinstance(hint.get("success"), dict):
        succ = hint["success"]
        responses[str(succ.get("status", 200))] = {
            "description": "success",
            **({"content": {succ.get("contentType", "application/json"):
                            {"schema": schema_ref(succ["schema"])}}}
               if succ.get("schema") else {}),
        }
    for r in (hint.get("responses") or []):
        if isinstance(r, dict) and r.get("status"):
            responses[str(r["status"])] = {
                "description": r.get("description", ""),
                **({"content": {"application/json": {"schema": schema_ref(r.get("schema"))}}}
                   if r.get("schema") else {}),
            }
    for st in ((hint.get("problem") or {}).get("status") or []):
        responses[str(st)] = {"description": "problem",
                              "content": {"application/problem+json": {"schema": PROBLEM}}}
    # response headers
    rh = hint.get("responseHeaders")
    if isinstance(rh, dict):
        hdrs = {h: {"schema": schema_ref(v.get("schema") if isinstance(v, dict) else v)}
                for h, v in rh.items()}
        # attach headers to the 2xx responses
        for code, body in responses.items():
            if code.startswith("2"):
                body["headers"] = hdrs
    if not responses:
        responses["default"] = {"description": ""}
    op["responses"] = responses
    return op

# --- scan the ops: `## op` with command/fn + a `/// openapi = {...}` hint ---------
paths, count = {}, 0
i, n = 0, len(src)
while i < n:
    m = re.match(r'^## (\S.*)$', src[i])
    if not m:
        i += 1; continue
    i += 1
    desc, hint = None, None
    while i < n and not re.match(r'^## ', src[i]) and not re.match(r'^// [#=]{5,}', src[i]):
        l = src[i]
        dm = re.match(r'^/// description: ?(.*)$', l)
        om = re.match(r'^/// openapi\s*=\s*(\{.*\})\s*$', l)
        if dm and desc is None:
            desc = dm.group(1).strip()
        elif om:
            hint = parse_value(om.group(1))
        elif l.strip() and not l.lstrip().startswith('/') and not l.lstrip().startswith('//'):
            # first code line of a non-op decl without an openapi hint: stop scanning it
            pass
        i += 1
    if not hint:
        continue
    opid = hint.get("operationId")
    method = (hint.get("method") or "GET").lower()
    path = ROUTES.get(opid, f"/-/{opid}")
    paths.setdefault(path, {})[method] = build_operation(opid, hint, desc)
    count += 1

# the spec version: the literate source's front matter `version:` (argv[3]); else a legacy
# `// Version: x.y.z` header comment in the plain source
ver = None
if len(sys.argv) > 3:
    fm = re.match(r'^---\n(.*?)\n---\n', open(sys.argv[3], encoding='utf-8').read(), re.S)
    vm = fm and re.search(r'^version:\s*([0-9]+\.[0-9]+\.[0-9]+)\s*$', fm.group(1), re.M)
    if not vm:
        sys.exit(f"{sys.argv[3]}: no `version: x.y.z` in its front matter")
    ver = vm.group(1)
for l in ([] if ver else src[:40]):
    vm = re.search(r'Version:\s*([0-9]+\.[0-9]+\.[0-9]+)', l)
    if vm:
        ver = vm.group(1); break
ver = ver or "0.2.0"

# embed the generated schema bundle under components/schemas (refs rewritten from
# #/$defs/ to #/components/schemas/) so the OpenAPI document is self-contained
try:
    _b = json.load(open("specs/generated/schema/core.schema.json", encoding="utf-8"))
    _defs = json.dumps(_b.get("$defs", {})).replace("#/$defs/", "#/components/schemas/")
    components_schemas = json.loads(_defs)
except Exception:
    components_schemas = {"$comment": "run lumen-to-jsonschema.py first to populate schemas"}

# the source the document is generated from, named as given: the literate source (argv[3]) when
# there is one, else the plain source (argv[1]). Derived, not written in, so a source move cannot
# leave the description naming a file that no longer exists (#768: it named the retired
# `specs/src/core/core.lumen` after #751 moved core to `core.lumen.md`).
source_name = (sys.argv[3] if len(sys.argv) > 3 else sys.argv[1]).replace(os.sep, '/')

doc = {
    "openapi": "3.1.1",
    "info": {"title": "BDP Core", "version": ver,
             "description": f"Generated from {source_name} (Appendix C lowering)."},
    "jsonSchemaDialect": "https://json-schema.org/draft/2020-12/schema",
    "paths": paths,
    "components": {"schemas": components_schemas},
}
text = json.dumps(doc, indent=2, ensure_ascii=False) + '\n'
if out_path:
    open(out_path, 'w', encoding='utf-8').write(text)
print(f"emitted {count} operations across {len(paths)} paths; openapi {doc['openapi']} v{ver}")
