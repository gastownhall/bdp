#!/usr/bin/env python3
# v0 bridge — OpenAPI -> intermediate operation/type model (the shared extraction
# layer for the v0/<operationId> callable emitter). D6-INDEPENDENT: no Lumen syntax
# here, so it is stable across the 0.2.3/0.3.0 choice.
#
# Per the consumer brief (donnabox/bdp-rs bridge/integration docs/bridge/06):
#   - one callable per operationId (verbatim), namespace v0
#   - params = path + query + header params (components.parameters $refs resolved)
#            + the request body's top-level members, each under its spec name
#   - success type = the 200 response schema
#   - failure type = the union of ONLY the op's 409 x-bd-codes (rust:v0 contract,
#     brief 01); 12/46 ops have one. All coded responses + bare statuses go in a
#     complete code->status binding map.
#   - HTTP binding metadata: method, path template, each param's location, wire name.
#
# Usage:
#   v0_extract.py <openapi.json>            # print readiness report to stdout
#   v0_extract.py <openapi.json> --json     # dump the intermediate model as JSON
import re, sys, json

IDENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')

def ref_name(ref):
    return ref.rsplit('/', 1)[-1]

def resolve(doc, node):
    # one-hop $ref resolution within this document (components.*)
    seen = 0
    while isinstance(node, dict) and '$ref' in node and seen < 10:
        parts = node['$ref'].lstrip('#/').split('/')
        node = doc
        for p in parts:
            node = node.get(p, {})
        seen += 1
    return node

def schema_summary(s):
    # a short, human-readable type label for the report (NOT Lumen syntax)
    if not isinstance(s, dict) or s == {}:
        return 'any'
    if '$ref' in s:
        return ref_name(s['$ref'])
    t = s.get('type')
    if t == 'array':
        return '[' + schema_summary(s.get('items', {})) + ']'
    if 'enum' in s:
        return 'enum(' + '|'.join(map(str, s['enum'])) + ')'
    if t:
        return t + (f"<{s['format']}>" if s.get('format') else '')
    for k in ('oneOf', 'allOf', 'anyOf'):
        if k in s:
            return k
    return 'object' if 'properties' in s else 'any'

def extract(doc):
    comps = doc.get('components', {}) or {}
    schemas = comps.get('schemas', {})
    model = {'schemas': schemas, 'operations': []}
    for path, item in (doc.get('paths', {}) or {}).items():
        if not isinstance(item, dict):
            continue
        for method in ('get', 'put', 'post', 'patch', 'delete'):
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            model['operations'].append(extract_op(doc, path, method, op))
    model['operations'].sort(key=lambda o: o['operationId'])
    return model

def extract_op(doc, path, method, op):
    oid = op.get('operationId')
    params = []
    for p in op.get('parameters', []):
        p = resolve(doc, p)
        sch = p.get('schema', {})
        # a param's human doc may sit on the parameter or on its schema
        pdesc = p.get('description') or (sch.get('description') if isinstance(sch, dict) else None)
        params.append({
            'name': p.get('name'),
            'loc': p.get('in'),
            'required': bool(p.get('required', False)),
            'schema': sch,
            'type': schema_summary(sch),
            'description': pdesc,
        })
    # request body -> flattened top-level members
    body_members = []
    body_ref = None
    rb = op.get('requestBody')
    if isinstance(rb, dict):
        content = rb.get('content', {})
        js = content.get('application/json', {})
        sch = js.get('schema')
        if sch:
            if isinstance(sch, dict) and '$ref' in sch:
                body_ref = ref_name(sch['$ref'])
            resolved = resolve(doc, sch)
            req = set(resolved.get('required', []))
            for pname, psch in (resolved.get('properties', {}) or {}).items():
                body_members.append({
                    'name': pname,
                    'required': pname in req,
                    'schema': psch,
                    'type': schema_summary(psch),
                    'description': psch.get('description') if isinstance(psch, dict) else None,
                })
    # responses
    responses = op.get('responses', {})
    success_schema = None
    success_media = None
    streaming = False
    for code, body in responses.items():
        if code.startswith('2'):
            content = body.get('content', {}) if isinstance(body, dict) else {}
            if 'application/json' in content:
                success_schema = content['application/json'].get('schema')
                success_media = 'application/json'
            for ct in content:
                if ct.startswith('text/event-stream'):
                    streaming = True
                    success_media = ct
                    success_schema = content[ct].get('schema')
            break
    failure_codes = responses.get('409', {}).get('x-bd-codes') or []
    # complete code->status binding map: every status, its x-bd-codes (or [])
    code_status = {}
    for code, body in responses.items():
        if isinstance(body, dict):
            code_status[code] = list(body.get('x-bd-codes') or [])
    return {
        'operationId': oid,
        'method': method.upper(),
        'path': path,
        'summary': op.get('summary'),
        'description': op.get('description'),
        'params': params,
        'bodyRef': body_ref,
        'bodyMembers': body_members,
        'successSchema': success_schema,
        'successType': schema_summary(success_schema) if success_schema else None,
        'successMedia': success_media,
        'streaming': streaming,
        'failureCodes': failure_codes,
        'codeStatus': code_status,
    }

# ------------------------------------------------------------------ readiness report
def report(doc):
    model = extract(doc)
    ops = model['operations']
    out = []
    w = out.append
    w('# v0 bridge — extraction readiness report')
    w('')
    w(f'Input: vendored `openapi.v0.yaml` @ gastownhall/beads c9d5848a9 '
      f'(sha256 f0619771), OpenAPI {doc.get("openapi")}.')
    w('')
    # op-set == 46
    oids = [o['operationId'] for o in ops]
    missing_id = [f'{o["method"]} {o["path"]}' for o in ops if not o['operationId']]
    w(f'## Operation set: {len(ops)} operations')
    w(f'- distinct operationIds: {len(set(oids))}')
    w(f'- operations without an operationId: {len(missing_id)} {missing_id or ""}')
    import collections
    methods = collections.Counter(o['method'] for o in ops)
    w(f'- methods: {dict(methods)}')
    w(f'- **check op-set == 46: {"PASS" if len([o for o in ops if o["operationId"]]) == 46 else "FAIL"}**')
    w('')
    # failure types (409-only)
    with_fail = [o for o in ops if o['failureCodes']]
    all_codes = sorted({c for o in with_fail for c in o['failureCodes']})
    w(f'## Failure types (409-only rule): {len(with_fail)}/{len(ops)} ops')
    w(f'- shared registry = {len(all_codes)} distinct 409 codes: {all_codes}')
    for o in with_fail:
        w(f'  - `{o["operationId"]}` → {o["failureCodes"]}')
    w('')
    # identifier respelling needs
    respell = []
    collisions = []
    for o in ops:
        names = [(p['name'], p['loc']) for p in o['params']] + \
                [(m['name'], 'body') for m in o['bodyMembers']]
        seen = {}
        for n, loc in names:
            if n and not IDENT.match(n):
                respell.append((o['operationId'], n, loc))
            seen.setdefault(n, []).append(loc)
        for n, locs in seen.items():
            if len(locs) > 1:
                collisions.append((o['operationId'], n, locs))
    w('## Consumer requirements')
    w(f'- param/body names needing a wire-name in metadata (not a Lumen identifier): '
      f'{len(respell)}')
    for oid, n, loc in respell:
        w(f'  - `{oid}`: `{n}` ({loc})')
    w(f'- param/body name collisions within an op (brief says none expected): '
      f'{len(collisions)} {collisions or ""}')
    w('')
    # streaming
    stream = [o['operationId'] for o in ops if o['streaming']]
    w(f'## Streaming ops (source, not callable via `call`): {stream}')
    w('')
    # per-op shape table
    w('## Per-operation shape')
    w('')
    w('| operationId | method | path | #params | #body | success | failure |')
    w('|---|---|---|---|---|---|---|')
    for o in ops:
        fail = ','.join(o['failureCodes']) if o['failureCodes'] else '—'
        w(f'| `{o["operationId"]}` | {o["method"]} | `{o["path"]}` | '
          f'{len(o["params"])} | {len(o["bodyMembers"])} | '
          f'{o["successType"] or "—"}{" (stream)" if o["streaming"] else ""} | {fail} |')
    w('')
    w(f'## Component schemas: {len(model["schemas"])}')
    return '\n'.join(out) + '\n'

def main():
    if len(sys.argv) < 2:
        print('usage: v0_extract.py <openapi.json> [--json]', file=sys.stderr)
        sys.exit(2)
    doc = json.load(open(sys.argv[1]))
    if '--json' in sys.argv[2:]:
        print(json.dumps(extract(doc), indent=2, ensure_ascii=False))
    else:
        sys.stdout.write(report(doc))

if __name__ == '__main__':
    main()
