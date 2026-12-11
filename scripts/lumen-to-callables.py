#!/usr/bin/env python3
# Lumen pack -> callable catalog (the op/fault coverage surface for conformance).
#
# Each `command`/`fn` operation in a pack is a CALLABLE — invoked via the generic
# `call` primitive at POST /{path}/-/call, not a REST route of its own. This emits a
# catalog enumerating every callable with: its element path (the module blocks it is
# declared in, joined by `/` with its name, or the op's `bdp.path` metadata where present;
# never read out of prose), cli name, summary,
# parameters (name / type / required), the success return type, the effect markers
# (safe/idempotent), and the declared error set (the E of `Result<T, E>`). Types are
# recorded as their Lumen form (resolvable against the generated schema bundles).
#
# Each callable also carries `metadata.extern.cli`: the CLI hints the source declares on the
# operation and its parameters, in the layout ruled on bdp#699 (Donna 2026-12-11: the hints hang
# off the Operation bead's `metadata`). A service loads that block into the operation's bead, and
# a CLI renders from it. `mount` comes from the package source's front matter (MD, argv[3]), since
# Core has no package resource to hang it on (#735). Keys outside the vocabulary, a `default` that
# does not type-check against its parameter, or non-contiguous positional slots are errors.
#
# Usage: lumen-to-callables.py SRC.lumen [OUT.json [SRC.lumen.md]]
import re, sys, json, os

src_path = sys.argv[1]
out_path = sys.argv[2] if len(sys.argv) > 2 else None
pack = os.path.splitext(os.path.basename(src_path))[0]
src = open(src_path, encoding='utf-8').read().split('\n')


def _braces(line):
    """Net `{`/`}` on a code line, ignoring strings, comments and attribute lines."""
    st = line.strip()
    if st.startswith('//') or st.startswith('---'):
        return 0
    depth, in_str, esc = 0, False, False
    for ch in line:
        if in_str:
            if esc: esc = False
            elif ch == '\\': esc = True
            elif ch == '"': in_str = False
            continue
        if ch == '"': in_str = True
        elif ch == '{': depth += 1
        elif ch == '}': depth -= 1
    return depth


MODULE_RE = re.compile(r'^\s*module\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*\{\s*$')


def unwrap_modules(lines, outer=()):
    """Lift the contents of `module name { … }` blocks out to the top level, dedented, and
    return (lines, module path of each line). A file with no module block comes back as is."""
    out, where, i = [], [], 0
    while i < len(lines):
        m = MODULE_RE.match(lines[i])
        if not m:
            out.append(lines[i]); where.append(outer); i += 1
            continue
        depth, j = 1, i + 1
        while j < len(lines):
            depth += _braces(lines[j])
            if depth == 0:
                break
            j += 1
        if depth != 0:
            sys.exit(f"{src_path}: line {i + 1}: `module {m.group(1)}` is not closed")
        if lines[j].strip() != '}':
            sys.exit(f"{src_path}: line {j + 1}: put a module block's closing `}}` on a line of its own")
        body = lines[i + 1:j]
        indents = [len(l) - len(l.lstrip()) for l in body if l.strip()]
        cut = min(indents) if indents else 0
        inner, inner_where = unwrap_modules([l[cut:] for l in body],
                                            outer + tuple(m.group(1).split('.')))
        out += [''] + inner + ['']
        where += [outer] + inner_where + [outer]
        i = j + 1
    return out, where


src, src_module = unwrap_modules(src)

# the CLI hint vocabulary (bdp#699 ruling, Brianna's bdp-cli layout). Until
# specs/src/bdp-cli.lumen.md declares it, it is stated here.
OP_HINTS = {'name', 'aliases', 'hidden'}
PARAM_HINTS = {'positional', 'flag', 'short', 'default', 'hidden'}
HINT_RE = re.compile(r'^\s*/// extern\.cli\.([\w.]+):\s*(.*?)\s*$')

def fail(msg):
    sys.exit(f"{src_path}: {msg}")

def unquote(v):
    return v[1:-1] if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'' else v

def hint_value(key, raw, where):
    if key == 'aliases':
        if not (raw.startswith('[') and raw.endswith(']')):
            fail(f"{where}: `aliases` must be a list, got `{raw}`")
        return [unquote(a.strip()) for a in raw[1:-1].split(',') if a.strip()]
    if key == 'hidden':
        if raw not in ('true', 'false'):
            fail(f"{where}: `hidden` must be true or false, got `{raw}`")
        return raw == 'true'
    if key == 'positional':
        if not re.fullmatch(r'\d+', raw):
            fail(f"{where}: `positional` must be a slot number from 0, got `{raw}`")
        return int(raw)
    if key == 'flag':
        if raw.startswith('-') or not re.fullmatch(r'[a-z0-9][a-z0-9-]*', unquote(raw)):
            fail(f"{where}: `flag` must be a bare long name (no dashes in front), got `{raw}`")
        return unquote(raw)
    if key == 'short':
        if not re.fullmatch(r'[A-Za-z]', unquote(raw)):
            fail(f"{where}: `short` must be one letter, got `{raw}`")
        return unquote(raw)
    return unquote(raw)        # name; default is typed later, against its parameter

def typed_default(raw, typ, where):
    """A `default` is a JSON value of its parameter's own type (#684)."""
    t = typ.strip()
    if t.endswith('?'):
        t = t[:-1].strip()
    base = re.split(r'[\s{<]', t, maxsplit=1)[0]
    try:
        if base == 'integer':
            return int(raw)
        if base == 'number':
            return float(raw)
        if base == 'bool':
            if raw not in ('true', 'false'):
                raise ValueError
            return raw == 'true'
    except ValueError:
        fail(f"{where}: `default: {raw}` does not type-check against `{typ}`")
    lits = re.findall(r'"([^"]*)"', t)
    if lits and re.fullmatch(r'\s*"[^"]*"(\s*\|\s*"[^"]*")*\s*', t):
        if unquote(raw) not in lits:
            fail(f"{where}: `default: {raw}` is not one of {lits}")
    return unquote(raw)

mount = None
if len(sys.argv) > 3:
    fm = re.match(r'^---\n(.*?)\n---\n', open(sys.argv[3], encoding='utf-8').read(), re.S)
    mm = fm and re.search(r'^extern\.cli\.mount:\s*(\S+)\s*$', fm.group(1), re.M)
    if mm:
        mount = unquote(mm.group(1))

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

OP_RE = re.compile(r'^((?:(?:idempotent|safe|readonly|cacheable|atomic)\s+)*)(command|fn|operation)\s+([A-Za-z_]\w*)')

# --- collect op declarations with their preceding /// description --------------
ops = []
i, n = 0, len(src)
desc, cli_name, path_meta = None, None, None
op_hints = {}
while i < n:
    l = src[i]; s = l.strip()
    dm = re.match(r'^/// description: ?(.*)$', l)
    cm = re.match(r'^/// extern\.cli\.name:\s*"([^"]+)"', l)
    pm = re.match(r'^/// bdp\.path:\s*(\S+)\s*$', l)
    if pm:
        path_meta = pm.group(1); i += 1; continue
    if dm:
        desc = dm.group(1).strip(); i += 1; continue
    if cm:
        cli_name = cm.group(1)
    hm = HINT_RE.match(l)
    if hm:
        op_hints[hm.group(1)] = (hm.group(2), i + 1); i += 1; continue
    if s.startswith('///'):
        i += 1; continue
    om = OP_RE.match(s)
    if om:
        start = i
        body, bdepth = [], 0
        param_hints, pending = {}, {}
        while i < n:
            ln = src[i]; st = ln.strip()
            ph = HINT_RE.match(ln)
            if ph and body:
                pending[ph.group(1)] = (ph.group(2), i + 1); i += 1; continue
            if body and bdepth <= 0 and (st == '' or st.startswith('///')
                    or st.startswith('//') or OP_RE.match(st)
                    or re.match(r'^(?:abstract\s+)?type\s', st) or re.match(r'^## ', ln)
                    or re.match(r'^// [#=]{5,}', ln) or re.match(r'^// -{5,}', ln)):
                break
            if st == '' or st.startswith('///') or st.startswith('//'):
                i += 1; continue
            body.append(re.sub(r'\s+//.*$', '', ln))
            pn = re.match(r'^\s*(?:\(\s*)?([A-Za-z_]\w*)\??\s*:', ln if len(body) > 1 else ln.split('(', 1)[-1])
            if pending:
                if not pn:
                    fail(f"line {i + 1}: CLI hints {sorted(pending)} are not followed by a parameter")
                param_hints[pn.group(1)] = pending; pending = {}
            bdepth += ln.count('(') + ln.count('[') + ln.count('{') \
                    - ln.count(')') - ln.count(']') - ln.count('}')
            i += 1
        if pending:
            fail(f"operation {om.group(3)}: CLI hints {sorted(pending)} are not followed by a parameter")
        module = src_module[start]
        path = path_meta or ('/'.join(module + (om.group(3),)) if module else None)
        # Inside modules, the CLI command is the path without its package, each segment's
        # camelCase lowered to a dashed word (`issue/gate/addWaiter` is `gate add-waiter`),
        # unless the source names it.
        if module and not cli_name and 'name' not in op_hints:
            cli_name = ' '.join(re.sub(r'(?<!^)(?=[A-Z])', '-', seg).lower()
                                for seg in module[1:] + (om.group(3),))
            op_hints['name'] = (json.dumps(cli_name), start + 1)
        ops.append({'markers': om.group(1), 'kind': om.group(2), 'name': om.group(3),
                    'desc': desc, 'cli': cli_name, 'path': path, 'body': body,
                    'op_hints': op_hints, 'param_hints': param_hints})
        desc, cli_name, path_meta, op_hints = None, None, None, {}
        continue
    if s == '' or s.startswith('##') or re.match(r'^(?:abstract\s+)?type\s', s):
        desc, cli_name, path_meta, op_hints = None, None, None, {}
    i += 1

# --- parse one op signature: params + return -----------------------------------
def signature(body):
    joined = ' '.join(b.strip() for b in body)
    start = joined.find('(')
    if start < 0:
        return [], None
    d, end = 0, len(joined)
    for j in range(start, len(joined)):
        if joined[j] == '(': d += 1
        elif joined[j] == ')':
            d -= 1
            if d == 0:
                end = j; break
    params = []
    for p in split_top(joined[start + 1:end]):
        pm = re.match(r'^([A-Za-z_]\w*)(\??)\s*:\s*(.+)$', p.strip())
        if pm:
            # `name: T = v` carries a default, which already makes the parameter
            # omissible: Lumen forbids `?` beside a default (lumen#49 B5)
            parts = split_top(pm.group(3), '=')
            typ = parts[0].strip()
            has_default = len(parts) > 1
            params.append({"name": pm.group(1), "type": typ,
                           "required": pm.group(2) != '?' and not has_default})
    rm = re.search(r'->\s*(.+)$', joined[end + 1:])
    return params, (rm.group(1).strip() if rm else None)

# --- success type + declared error set from a return like Result<rep<Issue>, E> --
def return_and_errors(ret):
    if not ret:
        return None, []
    m = re.match(r'^Result<(.+)>$', ret) or re.match(r'^Outcome<(.+)>$', ret)
    if m:
        args = split_top(m.group(1))
        success = args[0].strip() if args else None
        errors = [a.strip() for a in args[1:]]
        return success, errors
    return ret, []

# --- the callable element path is the op's `bdp.path` metadata; it is wire, so it is
# never inferred from prose or defaulted from the op name -----------------------------
missing = [op['name'] for op in ops if not op['path']]
if missing:
    sys.exit(f"{src_path}: callable(s) outside any module block and without `bdp.path` metadata: "
             f"{', '.join(missing)}")
seen = {}
for op in ops:
    if op['path'] in seen:
        sys.exit(f"{src_path}: `{seen[op['path']]}` and `{op['name']}` share the path `{op['path']}`")
    seen[op['path']] = op['name']
clis = {}
for op in ops:
    if op['cli'] and op['cli'] in clis:
        sys.exit(f"{src_path}: `{clis[op['cli']]}` and `{op['name']}` are both the command `{op['cli']}`")
    clis[op['cli']] = op['name']

def cli_hints(op, params):
    """The operation's `metadata.extern.cli` block: op-level hints, `mount`, and `parameters`
    keyed by parameter name (only hinted parameters appear)."""
    out = {}
    for key, (raw, line) in op['op_hints'].items():
        if key not in OP_HINTS:
            fail(f"line {line}: `extern.cli.{key}` is not an operation hint (one of {sorted(OP_HINTS)})")
        out[key] = hint_value(key, raw, f"line {line}")
    if mount:
        out['mount'] = mount      # on every operation, so placement never depends on other hints
    ps = param_block(f"operation {op['name']}", op['param_hints'],
                     {p['name']: p['type'] for p in params}, 'parameter')
    if ps:
        out['parameters'] = ps
    return out

def param_block(owner, hinted, types, kind):
    """`{name: {hint: value}}` for hinted parameters or properties, with typed defaults and
    contiguous positional slots from 0."""
    ps, slots = {}, []
    for pname, hs in hinted.items():
        if pname not in types:
            fail(f"{owner}: CLI hints on `{pname}`, which is not a {kind}")
        h = {}
        for key, (raw, line) in hs.items():
            if key not in PARAM_HINTS:
                fail(f"line {line}: `extern.cli.{key}` is not a {kind} hint (one of {sorted(PARAM_HINTS)})")
            h[key] = (typed_default(raw, types[pname], f"line {line}") if key == 'default'
                      else hint_value(key, raw, f"line {line}"))
            if key == 'positional':
                slots.append(h[key])
        ps[pname] = h
    if sorted(slots) != list(range(len(slots))):
        fail(f"{owner}: positional slots {sorted(slots)} are not contiguous and unique from 0")
    return ps

# --- type-level hints: a record's field hints go on its BeadType bead's
# `metadata.extern.cli.properties`, keyed by property name (bdp#699) -----------------------
TYPE_RE = re.compile(r'^(?:abstract\s+)?type\s+([A-Za-z_]\w*)\b[^{=]*(?:=\s*)?\{\s*$')
FIELD_RE = re.compile(r'^\s*(?:(?:computed|readonly|initOnly|serviceManaged)\s+)*([A-Za-z_]\w*)\??\s*:\s*(.+?)\s*,?\s*$')
type_hints = []
i = 0
while i < n:
    tm = TYPE_RE.match(src[i].strip())
    if not tm:
        i += 1; continue
    tname, fields, hinted, pending, depth = tm.group(1), {}, {}, {}, 1
    i += 1
    while i < n and depth > 0:
        ln = src[i]
        hm = HINT_RE.match(ln)
        if hm:
            pending[hm.group(1)] = (hm.group(2), i + 1)
        elif not ln.strip().startswith('//') and ln.strip():
            fm = FIELD_RE.match(ln) if depth == 1 else None
            if fm:
                fields[fm.group(1)] = split_top(fm.group(2), '=')[0].strip()
                if pending:
                    hinted[fm.group(1)] = pending
                pending = {}
            depth += ln.count('{') - ln.count('}')
        i += 1
    if pending:
        fail(f"type {tname}: CLI hints {sorted(pending)} are not followed by a property")
    if hinted:
        type_hints.append({"type": tname, "metadata": {"extern": {"cli": {
            "properties": param_block(f"type {tname}", hinted, fields, 'property')}}}})

catalog = {"pack": pack, "callables": []}
for op in ops:
    params, ret = signature(op['body'])
    success, errors = return_and_errors(ret)
    entry = {
        "path": op['path'],
        "operation": op['name'],
        "safe": op['kind'] == 'fn' or bool({'safe', 'readonly'} & set((op['markers'] or '').split())),
        "idempotent": 'idempotent' in (op['markers'] or '').split(),
    }
    # A safe callable is idempotent by definition (RFC 9110 §9.2.2: safe methods are
    # idempotent): repeating a read changes nothing. Emitting `safe: true, idempotent: false`
    # told a client it must not retry a read.
    entry["idempotent"] = entry["idempotent"] or entry["safe"]
    if op.get('cli'):
        entry["cli"] = op['cli']
    if op['desc']:
        # the first sentence, without its full stop (a one-sentence description ends in one)
        entry["summary"] = op['desc'].split('. ')[0].removesuffix('.')[:140]
    entry["parameters"] = params
    if success:
        entry["returns"] = success
    if errors:
        entry["errors"] = errors
    hints = cli_hints(op, params)
    if hints:
        entry["metadata"] = {"extern": {"cli": hints}}
    catalog["callables"].append(entry)

if type_hints:
    catalog["types"] = type_hints
text = json.dumps(catalog, indent=2, ensure_ascii=False) + '\n'
if out_path:
    open(out_path, 'w', encoding='utf-8').write(text)
print(f"{pack}: {len(catalog['callables'])} callables")
