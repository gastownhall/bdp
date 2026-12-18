#!/usr/bin/env python3
# Lumen pack -> callable catalog (the op/fault coverage surface for conformance).
#
# Each `command`/`fn` operation in a pack is a CALLABLE — invoked via the generic
# `call` primitive, not a REST route of its own. Its element path (`stdlib/query`) is the
# member's name, not its call address: installed, it is called at its path from the root,
# POST /sys/packages/<binding>/<name>/-/call, where <binding> is the binding the package is
# installed under (the package's name unless the service rebinds it) and <name> is the
# member's memberName (`query`), which is its element path without the package
# (core.lumen.md#call, gastownhall/bdp#727). This emits a
# catalog enumerating every callable with: its element path (the module blocks it is
# declared in, joined by `/` with its name, or the op's `bdp.path` metadata where present;
# never read out of prose), cli name, its `about`, parameters (name / type / required / about /
# metadata), the success return type, the effect markers (safe/idempotent), and the declared
# error set (the E of `Result<T, E>`). Types are recorded as their Lumen form (resolvable against
# the generated schema bundles).
#
# `about` is the declaration's full description, carried verbatim (bdp#873 Q1/Q3, Donna
# 2026-12-11): there is no derived summary, since a client takes short help from its first
# sentence. CLI hints sit where bdp-cli §6.1 puts them: an operation's under its own
# `metadata.extern.cli`, a parameter's under the parameter's own `metadata.extern.cli`, and a
# record property's under the property's own. A service loads them into the matching
# declarations, and a CLI renders from them. `mount` comes from the package source's front matter (MD, argv[3]), since
# Core has no package resource to hang it on (#735). Keys outside the vocabulary, a `default` that
# does not type-check against its parameter, or non-contiguous positional slots are errors.
#
# The catalog's names are its own, flat, and map onto Core's `Operation` / `Signature` when a
# service loads an entry: `returns` (the success type, as Lumen text) is `Signature.success`,
# `errors` is `Signature.failure`, `returnsAbout` is `Signature.returns.about`, and each
# parameter is a `ParameterDeclaration`. `returns` stays a string because every catalog reader
# takes it as one; nesting the return clause's text under it would break them all.
#
# Usage: lumen-to-callables.py SRC.lumen [OUT.json [SRC.lumen.md]]
import re, sys, json, os, glob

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


OP_LINE_START = re.compile(r'^(?:(?:abstract|idempotent|safe|readonly|cacheable|atomic)\s+)*(?:type|command|fn|operation)\s')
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


# A file-level header `module a.b` (no `{`, before every declaration; donnabox/lumen modules.md)
# makes a.b the module of the whole file.
HEADER_LINE_RE = re.compile(r'^module\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\s*$')
# The front matter of the literate source (argv[3]) may name it instead, as `module: a.b`; never both.
file_module = ()
if len(sys.argv) > 3:
    _fm = re.match(r'^---\n(.*?)\n---\n', open(sys.argv[3], encoding='utf-8').read(), re.S)
    _mm = _fm and re.search(r'^module:\s*["\']?([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)["\']?\s*$', _fm.group(1), re.M)
    if _mm:
        file_module = tuple(_mm.group(1).split('.'))
fm_module = bool(file_module)
for k, line in enumerate(src):
    hm = HEADER_LINE_RE.match(line)
    if hm:
        if fm_module:
            sys.exit(f"{src_path}: line {k + 1}: the front matter already names this file's module")
        if file_module:
            sys.exit(f"{src_path}: line {k + 1}: a second file-level `module` header")
        if any(OP_LINE_START.match(l.strip()) for l in src[:k]):
            sys.exit(f"{src_path}: line {k + 1}: the file-level `module` header must come before every declaration")
        file_module = tuple(hm.group(1).split('.'))
        src[k] = ''
src, src_module = unwrap_modules(src, file_module)


def _type_aliases(lines, keyword="type"):
    """`{Name: right-hand side}` for each scalar or union type declaration (`type P is integer`,
    `type T = "a" | "b"`, a union over several lines). Records (a `{` body) are left out."""
    out, k = {}, 0
    while k < len(lines):
        m = re.match(rf'^\s*(?:abstract\s+)?{keyword}\s+([A-Za-z_]\w*)\s*(?:is|=)\s*(.*?)\s*$', lines[k])
        k += 1
        if not m:
            continue
        rhs = m.group(2)
        while k < len(lines) and (rhs.endswith(('|', '=')) or rhs == ''
                                  or lines[k].lstrip().startswith('|')):
            nxt = lines[k].strip()
            if nxt.startswith('//'):
                k += 1
                continue
            rhs = (rhs + ' ' + nxt).strip()
            k += 1
        if not rhs.endswith('{') and not re.match(r'^[A-Za-z_]\w*\s*\{', rhs):
            out[m.group(1)] = rhs
    return out



# the CLI hint vocabulary: bdp-cli.lumen.md §6.1 (`CliOperationHints`, `CliParameterHints`,
# `CliPropertyHints`, `CliTypeHints`), checked closed (`cli-hint-closed`).
OP_HINTS = {'name', 'aliases', 'hidden', 'modeOf'}
PARAM_HINTS = {'positional', 'flag', 'short', 'default', 'hidden', 'filters', 'source', 'aliases'}
PROPERTY_HINTS = {'positional', 'flag', 'short', 'default', 'hidden', 'filters', 'aliases'}
TYPE_HINTS = {'selectors'}
SELECTOR_KEYS = {'include', 'omit', 'expand'}
LOCAL_NAME_RE = re.compile(r'[A-Za-z_]\w*')
FLAG_RE = re.compile(r'[a-z0-9][a-z0-9-]*')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Named types a `default` is typed against: this source first, then the committed packages, then
# Core (each bare: the extract has lowered module qualifiers away).
TYPEDEFS = {}
for _f in [os.path.join(ROOT, 'specs/generated/core.lumen')] + sorted(
        glob.glob(os.path.join(ROOT, 'specs/generated/packages/*.lumen'))):
    if not _f.endswith('/asbuilt.lumen'):
        TYPEDEFS.update(_type_aliases(open(_f, encoding='utf-8').read().split('\n')))
TYPEDEFS.update(_type_aliases(src))
# ISO 8601 duration (`P1D`, `PT30M`, `P1DT2H`), the form Core's `Duration` carries.
ISO_DURATION = re.compile(r'^P(?!$)(\d+Y)?(\d+M)?(\d+W)?(\d+D)?(T(?=\d)(\d+H)?(\d+M)?(\d+(\.\d+)?S)?)?$')


def _condition_arms():
    """Core's condition kinds as sent on the wire (`ConditionKind`, kebab-cased: `contains-any`) and
    `compare`'s operators, read from the committed core.lumen. A filter flag's `arm` is what a client
    puts on the wire, so it is checked against that spelling (G2; bdp-cli.lumen.md §6.1 `CliFilter`)."""
    core = open(os.path.join(ROOT, 'specs/generated/core.lumen'), encoding='utf-8').read()
    km = re.search(r'^type ConditionKind is (.+)$', core, re.M)
    cm = re.search(r'^\s*compare\s*\{[^}]*\bop:\s*([^,}]+)', core, re.M)
    if not km or not cm:
        sys.exit("core.lumen: no `ConditionKind` or `compare` arm to check filter flags against")
    return set(re.findall(r'"([^"]+)"', km.group(1))), set(re.findall(r'"([^"]+)"', cm.group(1)))


def _scalar(v, where):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return v[1:-1]
    if v in ('true', 'false'):
        return v == 'true'
    if re.fullmatch(r'[\w./-]+', v):
        return v
    fail(f"{where}: `{v}` is not a string, a bool or a bare word")


def flow_map(raw, where, keys, required=()):
    """A one-line YAML flow mapping `{ k: v, … }` of scalars, with only the given keys."""
    raw = raw.strip()
    if not (raw.startswith('{') and raw.endswith('}')):
        fail(f"{where}: expected a mapping `{{ … }}`, got `{raw}`")
    out = {}
    for part in split_top(raw[1:-1]):
        if not part:
            continue
        k, sep, v = part.partition(':')
        k = k.strip()
        if not sep or k not in keys:
            fail(f"{where}: `{part}` is not one of the keys {sorted(keys)}")
        if k in out:
            fail(f"{where}: `{k}` is given twice")
        out[k] = _scalar(v, where)
    missing = [k for k in required if k not in out]
    if missing:
        fail(f"{where}: missing {', '.join(missing)}")
    return out


def flow_list(raw, where):
    raw = raw.strip()
    if not (raw.startswith('[') and raw.endswith(']')):
        fail(f"{where}: expected a list `[ … ]`, got `{raw}`")
    return [p for p in split_top(raw[1:-1]) if p]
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
    if key == 'modeOf':
        v = flow_map(raw, where, {'of', 'flag'}, ('of', 'flag'))
        if not isinstance(v['flag'], str) or not FLAG_RE.fullmatch(v['flag']):
            fail(f"{where}: `modeOf.flag` must be a bare long name, got `{v['flag']}`")
        return v
    if key == 'source':
        v = flow_map(raw, where, {'file', 'stdin'})
        if not v:
            fail(f"{where}: `source` needs `file`, `stdin`, or both")
        if 'file' in v and (not isinstance(v['file'], str) or not FLAG_RE.fullmatch(v['file'])):
            fail(f"{where}: `source.file` must be a bare long flag name, got `{v['file']}`")
        if 'stdin' in v and not isinstance(v['stdin'], bool):
            fail(f"{where}: `source.stdin` must be true or false")
        return v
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
    # A named type is typed through its declaration: `Priority` is `integer`, `IssueType` is its
    # literal union, and a `Duration` default must be an ISO 8601 duration.
    seen = set()
    while base in TYPEDEFS and base not in seen and base not in ('integer', 'number', 'bool', 'string'):
        seen.add(base)
        if base == 'Duration' and not ISO_DURATION.match(unquote(raw)):
            fail(f"{where}: `default: {raw}` is not an ISO 8601 duration (`{typ}` is a Duration; e.g. P1D, PT30M)")
        t = TYPEDEFS[base]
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

OP_RE = re.compile(r'^((?:(?:idempotent|safe|readonly|cacheable|atomic)\s+)*)(command|fn|operation)\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)')

# --- collect op declarations with their preceding /// description --------------
ops = []
i, n = 0, len(src)
desc, cli_name, path_meta = None, None, None
op_hints = {}
formats = {}
while i < n:
    l = src[i]; s = l.strip()
    fm = re.match(r'^/// extern\.bdp\.(accepts|produces):\s*(.*)$', l)
    if fm:
        key, raw = fm.groups()
        if key in formats or not re.fullmatch(r'\[.*\]', raw):
            fail(f"line {i+1}: expected one list for {key}")
        values = [v.strip().strip('"') for v in raw[1:-1].split(',')]
        if key == 'accepts':
            fail(f"line {i+1}: calls accept only JSON requests, remove accepts")
        allowed = {'json', 'jsonl', 'sse'}
        if set(values) - allowed or len(values) != len(set(values)):
            fail(f"line {i+1}: invalid or repeated {key} format")
        formats[key] = values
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
        param_hints, pending, param_about, pending_about = {}, {}, {}, None
        returns_about = None
        while i < n:
            ln = src[i]; st = ln.strip()
            ra = re.match(r'^\s*/// returns\.description: ?(.*)$', ln)
            if ra and body and bdepth <= 0:
                # the return clause's description, which the extractor puts after `) -> T`
                returns_about = ra.group(1).strip(); i += 1; continue
            ph = HINT_RE.match(ln)
            if ph and body:
                pending[ph.group(1)] = (ph.group(2), i + 1); i += 1; continue
            pd = re.match(r'^\s*/// description: ?(.*)$', ln)
            if pd and body and bdepth == 1:
                pending_about = pd.group(1).strip(); i += 1; continue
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
            if pending_about is not None:
                # a parameter's `about` is the description directly above it, at the parameter
                # list's own depth (a nested record's field descriptions belong to that record)
                if pn:
                    param_about[pn.group(1)] = pending_about
                pending_about = None
            bdepth += ln.count('(') + ln.count('[') + ln.count('{') \
                    - ln.count(')') - ln.count(']') - ln.count('}')
            i += 1
        if pending:
            fail(f"operation {om.group(3)}: CLI hints {sorted(pending)} are not followed by a parameter")
        # A dotted name is its modules (`operation issue.gate.addWaiter` is `module issue.gate {
        # operation addWaiter }`, donnabox/lumen modules.md), relative to any enclosing block.
        *dotted, op_name = om.group(3).split('.')
        module = src_module[start] + tuple(dotted)
        path = path_meta or ('/'.join(module + (op_name,)) if module else None)
        # Inside modules, the CLI command is the path without its package, each segment's
        # camelCase lowered to a dashed word (`issue/gate/addWaiter` is `gate add-waiter`),
        # unless the source names it.
        if module and not cli_name and 'name' not in op_hints and 'modeOf' not in op_hints:
            cli_name = ' '.join(re.sub(r'(?<!^)(?=[A-Z])', '-', seg).lower()
                                for seg in module[1:] + (op_name,))
            op_hints['name'] = (json.dumps(cli_name), start + 1)
        ops.append({'markers': om.group(1), 'kind': om.group(2), 'name': op_name,
                    'desc': desc, 'cli': cli_name, 'path': path, 'body': body,
                    'op_hints': op_hints, 'param_hints': param_hints, 'param_about': param_about,
                    'returns_about': returns_about, 'formats': formats})
        formats = {}
        desc, cli_name, path_meta, op_hints = None, None, None, {}
        continue
    if s == '' or s.startswith('##') or re.match(r'^(?:abstract\s+)?type\s', s):
        formats = {}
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

# Unwrap only a constructor that spans the whole expression. In particular
# Result<[A], E> | Result<B, F> is a union, not a Result with success [A].
def outer_body(expr, opening, closing):
    if not expr.startswith(opening):
        return None
    depth, quote, escaped = 0, None, False
    for i, ch in enumerate(expr):
        if quote:
            if not escaped and ch == quote:
                quote = None
            escaped = not escaped and ch == '\\'
        elif ch in ('"', "'"):
            quote = ch
        elif ch == opening:
            depth += 1
        elif ch == closing:
            depth -= 1
            if depth == 0:
                return expr[1:i].strip() if i == len(expr) - 1 else None
    return None


def return_and_errors(ret):
    if not ret:
        return None, []
    m = re.match(r'^(?:Result|Outcome)\s*(?=<)', ret)
    if m:
        body = outer_body(ret[m.end():], '<', '>')
        if body:
            args = split_top(body)
            return args[0], args[1:]
    return ret, []


# Resolve structural aliases from this source only. A nominal type with
# the same spelling in another package cannot authorize streaming here.
SCHEMAS = _type_aliases(src, "schema")


def array_success(result):
    seen = set()
    while result in SCHEMAS:
        if result in seen:
            return False
        seen.add(result)
        result = SCHEMAS[result]
    return bool(outer_body(result or '', '[', ']'))


# --- the callable element path is the op's `bdp.path` metadata; it is the member's
# published name, so it is never inferred from prose or defaulted from the op name -----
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


def command_path(v):
    """An absolute `PathString` naming a command: a leading `/`, then non-empty segments, none of them
    the reserved action fence `-` (core.lumen#PathString)."""
    segs = v[1:].split('/') if v.startswith('/') else None
    return bool(segs) and all(g and g != '-' and not re.search(r'\s', g) for g in segs)


def cli_hints(op, params):
    """The operation's own `metadata.extern.cli` block (op-level hints and `mount`), and each
    hinted parameter's hints by name, for that parameter's own `metadata.extern.cli`."""
    out = {}
    for key, (raw, line) in op['op_hints'].items():
        if key not in OP_HINTS:
            fail(f"line {line}: `extern.cli.{key}` is not an operation hint (one of {sorted(OP_HINTS)})")
        out[key] = hint_value(key, raw, f"line {line}")
        if key == 'aliases':
            # `CliOperationHints.aliases: [ PathString ]`: more ABSOLUTE command paths (`/remember`)
            bad = [a for a in out[key] if not command_path(a)]
            if bad or not out[key]:
                fail(f"line {line}: an operation's `aliases` are absolute command paths such as "
                     f"`/remember`, got `{raw}`")
    if mount:
        out['mount'] = mount      # on every operation, so placement never depends on other hints
    ps = param_block(f"operation {op['name']}", op['param_hints'],
                     {p['name']: p['type'] for p in params}, 'parameter')
    return out, ps

def property_filters(raw, where):
    """G2 on a record property: `[ { flag, arm, op?, short? }, … ]`, `arm` one of Core's
    `ConditionKind` values (wire spelling), `op` one of `compare`'s operators and only with `compare`."""
    arms, ops = _condition_arms()
    out = []
    for item in flow_list(raw, where):
        f = flow_map(item, where, {'flag', 'arm', 'op', 'short'}, ('flag', 'arm'))
        if not isinstance(f['flag'], str) or not FLAG_RE.fullmatch(f['flag']):
            fail(f"{where}: filter flag `{f['flag']}` must be a bare long name")
        if f['arm'] not in arms:
            fail(f"{where}: filter `{f['flag']}`: `{f['arm']}` is not a Core condition kind (one of {sorted(arms)})")
        if f['arm'] == 'compare' and 'op' not in f:
            fail(f"{where}: filter `{f['flag']}` compares, so it needs an `op` (one of {sorted(ops)})")
        if 'op' in f and (f['arm'] != 'compare' or f['op'] not in ops):
            fail(f"{where}: filter `{f['flag']}`: `op: {f['op']}` needs `arm: compare` and one of {sorted(ops)}")
        if 'short' in f and not re.fullmatch(r'[A-Za-z]', str(f['short'])):
            fail(f"{where}: filter `{f['flag']}`: `short` must be one letter")
        out.append(f)
    return out

def param_block(owner, hinted, types, kind):
    """`{name: {hint: value}}` for hinted parameters or properties, with typed defaults and
    contiguous positional slots from 0."""
    ps, slots = {}, []
    for pname, hs in hinted.items():
        if pname not in types:
            fail(f"{owner}: CLI hints on `{pname}`, which is not a {kind}")
        h = {}
        vocab = PARAM_HINTS if kind == 'parameter' else PROPERTY_HINTS
        for key, (raw, line) in hs.items():
            if key not in vocab:
                fail(f"line {line}: `extern.cli.{key}` is not a {kind} hint (one of {sorted(vocab)})")
            if key == 'filters' and kind == 'parameter':
                h[key] = flow_map(raw, f"line {line}", {'from'}, ('from',))
                base = types[pname].strip().rstrip('?').strip()
                if base != 'QueryExpr':
                    fail(f"line {line}: `filters` goes on a `QueryExpr` parameter; `{pname}` is `{types[pname]}`")
                continue
            if key == 'filters':
                h[key] = property_filters(raw, f"line {line}")
                continue
            if key == 'aliases':
                # extra long flag names for the same value (bdp-cli §6.1, Brianna 2026-12-11)
                h[key] = hint_value(key, raw, f"line {line}")
                bad = [a for a in h[key] if not FLAG_RE.fullmatch(a)]
                if bad or not h[key]:
                    fail(f"line {line}: a {kind}'s `aliases` are bare long flag names, got `{raw}`")
                continue
            h[key] = (typed_default(raw, types[pname], f"line {line}") if key == 'default'
                      else hint_value(key, raw, f"line {line}"))
            if key == 'positional':
                slots.append(h[key])
        ps[pname] = h
    if sorted(slots) != list(range(len(slots))):
        fail(f"{owner}: positional slots {sorted(slots)} are not contiguous and unique from 0")
    return ps

# --- type-level hints: a record's field hints go on each property's own `metadata.extern.cli`
# (bdp-cli §6.1), and the type's own hints on its BeadType bead's `metadata.extern.cli` -------
TYPE_RE = re.compile(r'^(?:abstract\s+)?type\s+([A-Za-z_]\w*)\b[^{=]*(?:=\s*)?\{\s*$')
# A record with no properties of its own, written on one line: `type Bug is Issue {}`.
EMPTY_TYPE_RE = re.compile(r'^(?:abstract\s+)?type\s+([A-Za-z_]\w*)\b[^{=]*\{\s*\}\s*$')
# A record header's `abstract` marker and its `is` clause (everything up to the opening brace).
TYPE_HEAD_RE = re.compile(r'^(abstract\s+)?type\s+[A-Za-z_]\w*\s*(?:<[^>]*>)?\s*(?:is\s+([^{]*?))?\s*\{')
META_RE = re.compile(r'^\s*/// ([A-Za-z_][\w-]*(?:\.[A-Za-z_][\w-]*)*): ?(.*?)\s*$')
FIELD_RE = re.compile(r'^\s*(?:(?:computed|readonly|initOnly|serviceManaged)\s+)*([A-Za-z_]\w*)\??\s*:\s*(.+?)\s*,?\s*$')
def parse_flow(raw, where):
    """A one-line YAML flow value: `{ k: v, … }`, `[ a, b ]`, or a scalar, nested to any depth."""
    raw = raw.strip()
    if raw.startswith('{') and raw.endswith('}'):
        out = {}
        for part in split_top(raw[1:-1]):
            if not part:
                continue
            k, sep, v = part.partition(':')
            k = k.strip()
            if not sep or not k:
                fail(f"{where}: `{part}` is not a `key: value` entry")
            if k in out:
                fail(f"{where}: `{k}` is given twice")
            out[k] = parse_flow(v, where)
        return out
    if raw.startswith('[') and raw.endswith(']'):
        return [parse_flow(p, where) for p in split_top(raw[1:-1]) if p]
    return _scalar(raw, where)


def _pointer_head(ptr):
    """The first reference token of a JSON Pointer (RFC 6901); a leading `/` is optional (core.lumen#selector)."""
    tok = ptr[1:] if ptr.startswith('/') else ptr
    return tok.split('/', 1)[0].replace('~1', '/').replace('~0', '~')


def type_selectors(raw, where, tname, fields, taken):
    """`CliTypeHints.selectors`: `[ { flag, selector }, … ]` (bdp-cli §6.1 `CliSelector`). Each selector
    is a Core `selector` whose `include`/`omit` pointers start at a property the type declares
    (`cli-selector-checked`); no flag is given twice or clashes with the type's filter flags."""
    items = parse_flow(raw, where)
    if not isinstance(items, list) or not items:
        fail(f"{where}: `selectors` must be a non-empty list of `{{ flag, selector }}`, got `{raw}`")
    out = []
    for it in items:
        if not isinstance(it, dict) or set(it) != {'flag', 'selector'}:
            fail(f"{where}: a selector hint is `{{ flag, selector }}`, got `{it}`")
        flag, sel = it['flag'], it['selector']
        if not isinstance(flag, str) or not FLAG_RE.fullmatch(flag):
            fail(f"{where}: selector flag `{flag}` must be a bare long name")
        if flag in taken:
            fail(f"{where}: selector flag `--{flag}` clashes with `--{flag}` from {taken[flag]}")
        taken[flag] = 'a selector'
        if not isinstance(sel, dict) or not sel or set(sel) - SELECTOR_KEYS:
            fail(f"{where}: `--{flag}`: a selector has only {sorted(SELECTOR_KEYS)}, got `{sel}`")
        for k, v in sel.items():
            if not isinstance(v, list) or not v or not all(isinstance(x, str) and x for x in v):
                fail(f"{where}: `--{flag}`: selector `{k}` must be a non-empty list of names, got `{v}`")
            if k == 'expand':
                bad = [x for x in v if not LOCAL_NAME_RE.fullmatch(x)]
                if bad:
                    fail(f"{where}: `--{flag}`: `expand` takes names (LocalName), got {bad}")
                continue
            bad = [x for x in v if _pointer_head(x) not in fields]
            if bad:
                fail(f"{where}: `--{flag}`: `{k}` pointer(s) {bad} name no property of `{tname}` "
                     f"(it declares {sorted(fields)})")
        out.append({'flag': flag, 'selector': sel})
    return out


def preceding_hints(k):
    """The `extern.cli` hints in the comment block directly above line k (a type's own hints)."""
    hints, j = {}, k - 1
    while j >= 0 and src[j].strip().startswith('//'):
        hm = HINT_RE.match(src[j])
        if hm:
            hints.setdefault(hm.group(1), (hm.group(2), j + 1))
        j -= 1
    return hints

def meta_value(raw, where):
    """A metadata value as the source wrote it: a flow map or list, a quoted string, a bool,
    null, a number, or else the bare text itself."""
    raw = raw.strip()
    if raw[:1] in '{[':
        return parse_flow(raw, where)
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in '"\'':
        return raw[1:-1]
    if raw in ('true', 'false'):
        return raw == 'true'
    if raw in ('null', '~'):
        return None
    if re.fullmatch(r'-?(0|[1-9]\d*)', raw):
        return int(raw)
    if re.fullmatch(r'-?(0|[1-9]\d*)(\.\d+)?([eE][-+]?\d+)?', raw):
        return float(raw)
    return raw

def preceding_meta(k):
    """The type's metadata bag: every `/// key: value` line in the comment block directly above
    line k, nested by its dotted key, except repeatable normative prose, `description` (the type's `about`) and `extern.cli.*`
    (checked as type hints, then put back under `extern.cli`)."""
    lines, j = [], k - 1
    while j >= 0 and src[j].strip().startswith('//'):
        lines.append(j)
        j -= 1
    bag = {}
    for j in reversed(lines):
        mm = META_RE.match(src[j])
        if not mm or mm.group(1) in ('description', 'normative') or mm.group(1).startswith('extern.cli.'):
            continue
        *path, leaf = mm.group(1).split('.')
        node = bag
        for seg in path:
            node = node.setdefault(seg, {})
            if not isinstance(node, dict):
                fail(f"line {j + 1}: metadata `{mm.group(1)}` goes under a key that already has a value")
        if leaf in node:
            fail(f"line {j + 1}: metadata `{mm.group(1)}` is given twice")
        node[leaf] = meta_value(mm.group(2), f"line {j + 1}")
    return bag

def preceding_about(k):
    """The description in the comment block directly above line k, or None."""
    j = k - 1
    while j >= 0 and src[j].strip().startswith('//'):
        dm = re.match(r'^\s*/// description: ?(.*)$', src[j])
        if dm:
            return dm.group(1).strip()
        j -= 1
    return None


type_hints, records = [], []
i = 0
while i < n:
    tm = TYPE_RE.match(src[i].strip()) or EMPTY_TYPE_RE.match(src[i].strip())
    if not tm:
        if re.match(r'^(?:abstract\s+)?type\s', src[i].strip()) and preceding_hints(i):
            fail(f"line {i + 1}: CLI type hints {sorted(preceding_hints(i))} go on a record type")
        i += 1; continue
    own_hints, type_about, type_meta = preceding_hints(i), preceding_about(i), preceding_meta(i)
    head = TYPE_HEAD_RE.match(src[i].strip())
    parents = [x.strip() for x in split_top(head.group(2) or '')] if head else []
    tname, fields, hinted, pending = tm.group(1), {}, {}, {}
    depth = 0 if tm.re is EMPTY_TYPE_RE else 1
    prop_about, pending_about = {}, None
    i += 1
    while i < n and depth > 0:
        ln = src[i]
        hm = HINT_RE.match(ln)
        pd = re.match(r'^\s*/// description: ?(.*)$', ln)
        if hm:
            pending[hm.group(1)] = (hm.group(2), i + 1)
        elif pd and depth == 1:
            pending_about = pd.group(1).strip()
        elif not ln.strip().startswith('//') and ln.strip():
            fm = FIELD_RE.match(ln) if depth == 1 else None
            if fm:
                fields[fm.group(1)] = split_top(fm.group(2), '=')[0].strip()
                if pending:
                    hinted[fm.group(1)] = pending
                if pending_about is not None:
                    prop_about[fm.group(1)] = pending_about
                pending = {}
            pending_about = None
            depth += ln.count('{') - ln.count('}')
        i += 1
    if pending:
        fail(f"type {tname}: CLI hints {sorted(pending)} are not followed by a property")
    cli, props = {}, param_block(f"type {tname}", hinted, fields, 'property') if hinted else {}
    for key, (raw, line) in own_hints.items():
        if key not in TYPE_HINTS:
            fail(f"line {line}: `extern.cli.{key}` is not a type hint (one of {sorted(TYPE_HINTS)})")
        taken = {f['flag']: f"the filter on `{pn}`" for pn, prop in props.items()
                 for f in prop.get('filters', [])}
        cli['selectors'] = type_selectors(raw, f"line {line}", tname, fields, taken)
    # A record with exactly one named parent `refines` it; `is unique rel<…>` and lists don't.
    refines = parents[0] if len(parents) == 1 and re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*', parents[0]) else None
    records.append({"name": tname, "refines": refines, "hinted": bool(cli or props),
                    "abstract": bool(head and head.group(1)), "about": type_about, "meta": type_meta,
                    "fields": fields, "prop_about": prop_about, "props": props, "cli": cli})

# A catalog exports each hinted record and each bead type: a record whose `refines` chain reaches
# Core's `Bead`. A client resolves a type word (`bug`) to its type (`Bug`, refining `Issue`) here.
_parent = {r["name"]: r["refines"] for r in records}
def _is_bead(name, seen=()):
    up = _parent.get(name)
    if up is None or name in seen:
        return False
    return up.rsplit('.', 1)[-1] == 'Bead' or _is_bead(up, seen + (name,))

for r in records:
    if r["hinted"] or _is_bead(r["name"]):
        tname, fields, prop_about, props, cli = r["name"], r["fields"], r["prop_about"], r["props"], r["cli"]
        # Every property, in declaration order, with its `about` and, when hinted, its own
        # `metadata.extern.cli`: a CLI's create and update help needs them all.
        entry = {"type": tname}
        if r["about"]:
            entry["about"] = r["about"]
        if r["abstract"]:
            entry["abstract"] = True
        if r["refines"]:
            entry["refines"] = r["refines"]
        entry["properties"] = []
        for fname in fields:
            prop = {"name": fname}
            if fname in prop_about:
                prop["about"] = prop_about[fname]
            if fname in props:
                prop["metadata"] = {"extern": {"cli": props[fname]}}
            entry["properties"].append(prop)
        # The type's metadata bag, as the source wrote it (bdp `create`/`update` registrations
        # among others), with its checked CLI hints under `extern.cli`.
        meta = r["meta"]
        if cli:
            ext = meta.setdefault("extern", {})
            if not isinstance(ext, dict) or "cli" in ext:
                fail(f"type {tname}: metadata `extern` clashes with its `extern.cli` hints")
            ext["cli"] = cli
        if meta:
            entry["metadata"] = meta
        type_hints.append(entry)

# --- checks across operations for the G1/G2/G4 hints (Donna, 2026-12-11) -----------------------
def dashed(name):
    return re.sub(r'(?<!^)(?=[A-Z])', '-', name).lower()

def _hint(op, pname, key):
    raw = op['param_hints'].get(pname, {}).get(key)
    return raw[0] if raw else None

def own_flags(op):
    """The long flags an operation's command has (bdp-cli `cli-own-flags`): each parameter that is not
    positional and not filled from a source, by its `flag` or its dashed name; a positional or source
    parameter only by an explicit `flag`; each alias and `source.file`. A filter `where` has none."""
    flags = {}
    for prm in op['params']:
        n = prm['name']
        src_raw, filt = _hint(op, n, 'source'), _hint(op, n, 'filters')
        explicit = _hint(op, n, 'flag')
        if filt:
            # a filter `where` contributes no own flag of any kind (bdp-cli `cli-own-flags`); its
            # flags are its type's filter flags, checked against these below
            continue
        if src_raw:
            f = hint_value('source', src_raw, f"operation {op['name']}").get('file')
            if f:
                if f in flags:
                    fail(f"operation {op['name']}: `source.file: {f}` on `{n}` clashes with `--{f}` "
                         f"(from `{flags[f]}`)")
                flags[f] = n
        # A positional or source parameter has a flag only when its `flag` hint names one
        # (bdp-cli `cli-own-flags`); any other parameter's flag is its `flag` or its dashed name.
        if src_raw or _hint(op, n, 'positional') is not None:
            names = [unquote(explicit)] if explicit else []
        else:
            names = [unquote(explicit or dashed(n))]
        al = _hint(op, n, 'aliases')
        names += hint_value('aliases', al, f"operation {op['name']}") if al else []
        for f in names:
            if f in flags:
                fail(f"operation {op['name']}: `--{f}` comes from both `{flags[f]}` and `{n}`")
            flags[f] = n
    return flags

for op in ops:
    op['params'] = signature(op['body'])[0]
by_path = {op['path']: op for op in ops}

declared_types = set()
for k, line in enumerate(src):
    tm = TYPE_RE.match(line.strip())
    if tm:
        declared_types.add('/'.join(src_module[k] + (tm.group(1),)))
for other in glob.glob(os.path.join(ROOT, 'specs/generated/packages/*.lumen')):
    name = os.path.splitext(os.path.basename(other))[0]
    if name in ('asbuilt', pack):
        continue
    for line in open(other, encoding='utf-8'):
        tm = TYPE_RE.match(line.strip())
        if tm:
            declared_types.add(f"{name}/{tm.group(1)}")
type_filter_flags = {t['type']: {f['flag'] for prop in t['properties']
                                 for f in prop.get('metadata', {}).get('extern', {}).get('cli', {}).get('filters', [])}
                     for t in type_hints}

# Short flags count in `cli-flag-clash` too (#912): `-s` is one flag however it was declared.
def own_shorts(op):
    """The short flags an operation's command has: each parameter's `short` hint. Two parameters
    with the same short fail the build."""
    shorts = {}
    for prm in op['params']:
        raw = _hint(op, prm['name'], 'short')
        if not raw:
            continue
        sh = hint_value('short', raw, f"operation {op['name']}")
        if sh in shorts:
            fail(f"operation {op['name']}: `-{sh}` comes from both `{shorts[sh]}` and `{prm['name']}`")
        shorts[sh] = prm['name']
    return shorts

type_filter_shorts = {}
for t in type_hints:
    shorts = {}
    for prop in t['properties']:
        for f in prop.get('metadata', {}).get('extern', {}).get('cli', {}).get('filters', []):
            if 'short' not in f:
                continue
            sh = str(f['short'])
            if sh in shorts:
                fail(f"type {t['type']}: filter short `-{sh}` is on both `--{shorts[sh]}` and `--{f['flag']}`")
            shorts[sh] = f['flag']
    type_filter_shorts[t['type']] = shorts

modes = {}
for op in ops:
    flags = own_flags(op)
    shorts = own_shorts(op)
    stdin = [prm['name'] for prm in op['params'] if _hint(op, prm['name'], 'source')
             and hint_value('source', _hint(op, prm['name'], 'source'), op['name']).get('stdin')]
    if len(stdin) > 1:
        fail(f"operation {op['name']}: only one parameter may read stdin; {', '.join(stdin)} all do")
    for prm in op['params']:
        raw = _hint(op, prm['name'], 'filters')
        if not raw:
            continue
        frm = flow_map(raw, f"operation {op['name']}", {'from'}, ('from',))['from']
        if frm not in declared_types:
            fail(f"operation {op['name']}: `filters.from: {frm}` names no declared type")
        clash = sorted(type_filter_flags.get(frm.rsplit('/', 1)[-1], set()) & set(flags))
        if clash:
            fail(f"operation {op['name']}: filter flags of `{frm}` clash with its own flags: {', '.join(clash)}")
        tshorts = type_filter_shorts.get(frm.rsplit('/', 1)[-1], {})
        for sh in sorted(set(tshorts) & set(shorts)):
            fail(f"operation {op['name']}: `-{sh}` comes from both `{shorts[sh]}` and the filter "
                 f"`--{tshorts[sh]}` of `{frm}`")
    if 'modeOf' in op['op_hints']:
        raw, line = op['op_hints']['modeOf']
        mo = hint_value('modeOf', raw, f"line {line}")
        if op['cli']:
            fail(f"operation {op['name']}: a `modeOf` operation has no command of its own; drop `extern.cli.name`")
        target = by_path.get(mo['of'])
        # Temporary bridge while createGraph lives in proposed and its base
        # command lives in split Core. Do not emit a second create operation.
        if not target and pack == 'proposed' and op['path'] == 'stdlib/createGraph' and mo['of'] == 'core/create':
            from pathlib import Path
            core = Path(__file__).resolve().parents[1] / 'specs/src/packages/core/core.lumen.md'
            decl = re.search(r'^---bdp\.path: core/create\s+operation create\(([^()]*)\)',
                             core.read_text(encoding='utf-8'), re.M)
            if decl:
                base_params, _ = signature([decl[0]])
                if len(base_params) != len(split_top(decl[1])):
                    fail("cannot determine Core create flags for createGraph")
                target = {'name': 'create', 'params': base_params, 'param_hints': {}}
        if not target:
            fail(f"operation {op['name']}: `modeOf.of: {mo['of']}` names no operation in this source")
        if mo['flag'] in own_flags(target):
            fail(f"operation {op['name']}: mode flag `--{mo['flag']}` clashes with a flag `{mo['of']}` already has")
        key = (mo['of'], mo['flag'])
        if key in modes:
            fail(f"operations {modes[key]} and {op['name']} both claim `--{mo['flag']}` on `{mo['of']}`")
        modes[key] = op['name']

catalog = {"pack": pack, "callables": []}
for op in ops:
    params, ret = signature(op['body'])
    success, errors = return_and_errors(ret)
    if any(re.search(r'\bseq\s*<', t or '') for t in [ret, *(p['type'] for p in params)]):
        fail(f"{op['name']}: seq<T> is unsupported, use an array result")
    if set(op['formats'].get('produces', [])) - {'json'}:
        if not array_success(success):
            fail(f"{op['name']}: streaming formats require an array success")
    entry = {
        **op['formats'],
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
        entry["about"] = op['desc']
    hints, param_hints = cli_hints(op, params)
    for prm in params:
        if prm['name'] in op['param_about']:
            prm["about"] = op['param_about'][prm['name']]
        if prm['name'] in param_hints:
            prm["metadata"] = {"extern": {"cli": param_hints[prm['name']]}}
    entry["parameters"] = params
    if success:
        entry["returns"] = success
    if errors:
        entry["errors"] = errors
    if op['returns_about']:
        # the return clause's own description: Core's `Signature.returns.about` (bdp#873 Q2)
        entry["returnsAbout"] = op['returns_about']
    if hints:
        entry["metadata"] = {"extern": {"cli": hints}}
    catalog["callables"].append(entry)

if type_hints:
    catalog["types"] = type_hints
text = json.dumps(catalog, indent=2, ensure_ascii=False) + '\n'
if out_path:
    open(out_path, 'w', encoding='utf-8').write(text)
print(f"{pack}: {len(catalog['callables'])} callables")
