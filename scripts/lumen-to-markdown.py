#!/usr/bin/env python3
# core.lumen -> plain-old-markdown (a human reference).
#   ## Name          -> ### `Name`
#   /// description:  -> prose
#   /// normative:    -> > **Normative.** blockquote
#   /// bdp|openapi|jsonschema -> omitted
#   record / union / op members -> a standardized | Member | Type | Description | table
#   declared union of named arms -> arm descriptions looked up from each arm's own decl
#   sum alias (A | B | C), arms one-line or multi-line -> an | Alternative | table
#   one-line string union ("a" | "b") -> an inline "One of `a`, `b`." line
#   scalar / single alias -> a compact inline `type X is Y` line
#   op Returns -> the return type's own one-line description, looked up
#   // comment prose -> paragraphs; "- "/"N." -> md lists; | pipe tables | -> md tables
import os, re, sys

def from_literate(md):
    """A literate `.lumen.md` -> the commented `.lumen` form this renderer reads. Its prose is the
    former `//` commentary: `##`/`###` headings become part/section banners, prose lines become `//`
    lines, a `#### Name` declaration heading is dropped (the fence's own `## Name` line renders
    it), and the file's preface (before the first section heading or block) is the literate file's
    own front matter, not rendered."""
    out, prose, fence, started, in_fence, glued = [], [], [], False, False, False
    prose_code = text_block = False
    def flush():
        nonlocal glued
        while prose and prose[0] == '': prose.pop(0)
        while prose and prose[-1] == '': prose.pop()
        out.extend('//' if x == '' else '// ' + x for x in prose); prose.clear()
        if out and out[-1] != '' and not glued: out.append('')
        glued = False
    for l in md.split('\n'):
        if in_fence:
            if l != '```': fence.append(l); continue
            in_fence = False
            # a block of only `/// id:` anchors sits inside the commentary it anchors: glue it in
            if fence and all(x.startswith('/// id:') for x in fence):
                while out and out[-1] == '': out.pop()
                out.extend(fence); glued = True
            else:
                out.extend(fence + [''])
            fence.clear(); continue
        if l.startswith('```lumen!'):
            started = True; flush(); in_fence = True; continue
        # a code fence in the prose (```lumen, ```jsonc, …) stays a fence, open and close, so
        # render_comment can pass it through; only a ```text block's own fence lines are dropped
        if prose_code:
            prose.append(l)
            if l == '```': prose_code = False
            continue
        if l == '```text':
            text_block = True; continue
        if l == '```' and text_block:
            text_block = False; continue
        if l.startswith('```'):
            prose.append(l); prose_code = True; continue
        h = re.match(r'^(#{2,4}) (.*)$', l)
        if h: started = True
        if not started: continue
        if h:
            flush()
            if len(h.group(1)) < 4:
                bar = '// ' + ('=' if len(h.group(1)) == 2 else '-') * 77
                out.extend([bar, '// ' + h.group(2), bar, ''])
            continue
        prose.append(l)
    flush()
    # The `## Name` declaration markers are not in the literate source (the heading names the
    # declaration); put each back above the declaration's leading `///` lines. A doc run may span
    # blank lines and `//` commentary that sits between it and its declaration.
    at = {}
    for k, l in enumerate(out):
        m = re.match(r'^(?:abstract\s+|idempotent\s+|safe\s+)*(?:type|fn|command|channel)\s+([A-Za-z_]\w*)', l)
        if not m:
            continue
        s, first = k, None
        while s > 0 and (out[s - 1].startswith('//') or out[s - 1] == ''):
            s -= 1
            if out[s].startswith('///'):
                first = s
        if first is not None:
            at[first] = m.group(1)
    res = []
    for k, l in enumerate(out):
        if k in at:
            res.append('## ' + at[k])
        res.append(l)
    return res

src = open(sys.argv[1], encoding='utf-8').read()
if sys.argv[1].endswith('.lumen.md'):
    # attribute lines and heading descriptions -> the `///` form this renderer reads
    import importlib.util
    _s = importlib.util.spec_from_file_location('lumen_md_extract', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lumen-md-extract.py'))
    _x = importlib.util.module_from_spec(_s); _s.loader.exec_module(_x)
    src = from_literate(_x.lower_fenced_module_names(_x.lower_literate(src, os.path.basename(sys.argv[1]))))
else:
    src = src.split('\n')
# A literate extract (lumen-md-extract.py) opens with a `// GENERATED — do not edit` header
# and a blank line; that is build provenance, not spec content, so it is not rendered.
if src and src[0].startswith('// GENERATED — do not edit.'):
    src = src[src.index('') + 1:]

# --- pre-pass: every `## Name` -> its first `/// description:` line -------------
# Lets named union arms and operation Returns show the referenced type's meaning
# without restating it in the referencing declaration.
DESC = {}
for idx, l in enumerate(src):
    m = re.match(r'^## (\S.*)$', l)
    if not m:
        continue
    name = m.group(1).strip()
    for j in range(idx + 1, min(idx + 10, len(src))):
        if re.match(r'^## ', src[j]):
            break
        d = re.match(r'^/// description: ?(.*)$', src[j])
        if d:
            DESC[name] = d.group(1).strip()
            break

def inner_type(t):
    # First Capitalized identifier; the by-value/by-ref wrappers (rep/ref/source/
    # pinned/unpinned) are lowercase, so they never shadow the carried type.
    m = re.findall(r'[A-Z][A-Za-z0-9_]+', t or '')
    return m[0] if m else None

out, i, n = [], 0, len(src)

def is_banner(s): return bool(re.match(r'^// [#=]{5,}', s))
def is_rule(s):   return bool(re.match(r'^// -{5,}', s))
def collapse(s):  return re.sub(r' {2,}', ' ', s).strip()
def cell(s):      return collapse(s).replace('|', r'\|')

def bracket_delta(l):
    # net open-bracket depth a CODE line contributes, used to tell a body-internal
    # comment (body still open) from a trailing one (body closed). `///` metadata
    # is prose, not structure; a trailing `// comment` and quoted strings may carry
    # unbalanced brackets — strip all three before counting.
    if l.lstrip().startswith('///'): return 0
    s = re.sub(r'\s+//.*$', '', l)
    s = re.sub(r'"(?:[^"\\]|\\.)*"', '', s)
    return (s.count('{') + s.count('(') + s.count('[')
            - s.count('}') - s.count(')') - s.count(']'))

def split_top(s, sep='|'):
    # split on `sep` only at bracket depth 0 and outside quotes, so a `|` inside
    # a `{ of: "string" | "number" }` payload does not split the arm
    parts, buf, depth, q = [], '', 0, None
    for ch in s:
        if q:
            buf += ch
            if ch == q: q = None
            continue
        if ch in '"\'': q = ch; buf += ch; continue
        if ch in '{[(': depth += 1
        elif ch in '}])': depth = max(0, depth - 1)
        if ch == sep and depth == 0:
            parts.append(buf); buf = ''
        else:
            buf += ch
    parts.append(buf)
    return [p.strip() for p in parts]

FIELD = re.compile(r'^\s*([A-Za-z_]\w*)(\??):\s*(.+?)\s*,?\s*(?://\s*(.*))?$')

def parse_record(decl):
    rows, pend = [], None
    for l in decl:
        dm = re.match(r'^\s*/// description: ?(.*)$', l)
        if dm: pend = dm.group(1); continue
        if l.lstrip().startswith('///'): continue
        m = FIELD.match(l)
        if m and '->' not in l:
            name, opt, typ, cmt = m.groups()
            rows.append((name + (opt or ''), typ.rstrip(','), pend or cmt or ''))
            pend = None
    return rows

def parse_op(decl):
    joined = ' '.join(x.strip() for x in decl)
    rm = re.search(r'->\s*(.+?)\s*$', joined)
    ret = rm.group(1).strip() if rm else None
    rows, pend = [], None
    for l in decl:
        dm = re.match(r'^\s*/// description: ?(.*)$', l)
        if dm: pend = dm.group(1); continue
        if l.lstrip().startswith('///'): continue
        if '->' in l: continue
        m = FIELD.match(l)
        if m:
            name, opt, typ, cmt = m.groups()
            rows.append((name + (opt or ''), typ.rstrip(','), pend or cmt or ''))
            pend = None
    return rows, ret

def parse_union(decl):
    rows, pend = [], None
    for l in decl:
        dm = re.match(r'^\s*/// description: ?(.*)$', l)
        if dm: pend = dm.group(1); continue
        if l.lstrip().startswith('///'): continue
        s = l.strip()
        if not s or s.startswith('type ') or s.endswith('union {') or s in ('{', '}'):
            continue
        m = re.match(r'^\s*("[^"]+"|[A-Za-z_][\w<>,.\s]*?)\s*(\{.*\})?\s*,?\s*(?://\s*(.*))?$', l)
        if m:
            tag = m.group(1).strip()
            d = pend or m.group(3) or ''
            if not d and tag in DESC:        # a bare named arm — borrow its own meaning
                d = DESC[tag]
            rows.append((tag, (m.group(2) or '').strip(), d))
            pend = None
    return rows

def clean_frag(decl):
    # the Lumen declaration itself: drop /// metadata/description lines and trailing
    # // comments (their text lands in the table), leaving clean code for the frag
    out = []
    for l in decl:
        if l.lstrip().startswith('///'): continue
        l = re.sub(r'\s+//.*$', '', l).rstrip()
        if l.strip(): out.append(l)
    return out

def emit_members(decl):
    # drop inline review-marker comments (TYPES-PASS:/>DB?/>L/>>>) from any member line
    decl = [re.sub(r'\s*//\s*(?:TYPES-PASS:|>DB\?|>L\b|>>>).*$', '', l) for l in decl]
    joined = '\n'.join(decl)
    head = decl[0].strip() if decl else ''
    # Every form shows its Lumen fragment first; the member/param/arm table follows.
    frag = clean_frag(decl)
    res = ['```lumen', *frag, '```', ''] if frag else []
    # operations ---------------------------------------------------------------
    if re.match(r'^(idempotent command|safe command|command|fn)\b', head):
        rows, ret = parse_op(decl)
        if rows:
            res += ['| Parameter | Type | Description |', '|---|---|---|']
            res += [f'| `{nm}` | `{cell(t)}` | {cell(d)} |' for nm, t, d in rows]
            res += ['']
        if ret:
            rd = DESC.get(inner_type(ret), '')
            res += [f'**Returns** `{cell(ret)}`' + (f' — {cell(rd)}' if rd else ''), '']
        return res
    # declared unions ----------------------------------------------------------
    if 'union {' in joined:
        rows = parse_union(decl)
        if rows:
            res += ['| Variant | Payload | Description |', '|---|---|---|']
            res += [f'| `{tg}` | {("`"+cell(p)+"`") if p else "—"} | {cell(d)} |'
                    for tg, p, d in rows]
            res += ['']
        return res
    # sum of named arms / sum-of-types alias (`A | B | C`) -> an Alternative table.
    # MUST precede the record branch: an arm payload record that spans lines (e.g.
    # BeadSchema's `Scalar { ... constraints?: { ... } }`) exposes continuation lines
    # that start `field?:`, which the record probe below would otherwise read as
    # top-level members, shattering the whole arm list into garbage rows. Detect the
    # sum on the JOINED declaration so a multi-line arm list is still one `A | B | C`.
    oneline = ' '.join(x.strip() for x in frag)
    am = re.match(r'^type\s+(\w+(?:<[^>]*>)?)\s*(is|=)\s*(.+)$', oneline)
    if am:
        alts = split_top(am.group(3).strip())
        if len(alts) > 1 and not all(re.match(r'^"[^"]*"$', a) for a in alts):
            res += ['| Alternative | Description |', '|---|---|']
            for a in alts:
                res += [f'| `{cell(a)}` | {cell(DESC.get(inner_type(a), ""))} |']
            res += ['']
            return res
    # records ------------------------------------------------------------------
    if '{' in joined and re.search(r'^\s*[A-Za-z_]\w*\??:\s*\S', joined, re.M):
        rows = parse_record(decl)
        if rows:
            res += ['| Member | Type | Description |', '|---|---|---|']
            res += [f'| `{nm}` | `{cell(t)}` | {cell(d)} |' for nm, t, d in rows]
            res += ['']
        return res
    return res

def render_list(sub, ordered):
    items = []
    for l in sub:
        m = re.match(r'^\s*(?:[-*]|\d+\.)\s+(.*)$', l)
        if m: items.append(collapse(m.group(1)))
        elif items: items[-1] += ' ' + collapse(l)
    return [f'{k+1}. {t}' for k, t in enumerate(items)] if ordered else [f'- {t}' for t in items]

def render_table(sub):
    rows = []
    for l in sub:
        s = l.strip()
        if not s.startswith('|'): continue
        if re.match(r'^\|[\s:|-]+\|$', s): continue       # a Markdown separator row: re-emitted below
        # split on unescaped pipes only; an escaped `\|` stays in its cell
        rows.append([c.strip() for c in re.split(r'(?<!\\)\|', s[1:-1] if s.endswith('|') else s[1:])])
    if len(rows) < 2: return None
    w = max(len(r) for r in rows)
    rows = [r + [''] * (w - len(r)) for r in rows]
    res = ['| ' + ' | '.join(rows[0]) + ' |', '|' + '|'.join(['---'] * w) + '|']
    res += ['| ' + ' | '.join(r) + ' |' for r in rows[1:]]
    return res

def render_sub(sub):
    if sum(1 for l in sub if l.strip().startswith('|')) >= 2:
        t = render_table([l for l in sub if l.strip().startswith('|')])
        if t: return t
    bullets  = sum(1 for l in sub if re.match(r'^\s*[-*]\s+\S', l))
    numbered = sum(1 for l in sub if re.match(r'^\s*\d+\.\s+\S', l))
    if numbered >= 2: return render_list(sub, True)
    if bullets  >= 2: return render_list(sub, False)
    if any('{' in l or '}' in l for l in sub) \
       or sum(1 for l in sub if re.search(r'\S {2,}\S', l)) >= 2 \
       or sum(1 for l in sub if re.match(r'^  +\S', l)) >= 2:
        return ['```', *sub, '```']
    text = collapse(' '.join(l.strip() for l in sub))
    mh = re.match(r'^-{2,}\s*(.*?)\s*-{2,}$', text)       # "--- a mini-heading ---"
    if mh: return [f'**{mh.group(1)}**']
    return [text]

def render_comment(buf):
    res, sub, fence = [], [], False
    for b in buf + ['']:
        # a fenced code block in the prose (```lumen, ```jsonc, …) passes through verbatim
        if b.lstrip().startswith('```'):
            if not fence and sub:
                res += render_sub(sub) + ['']; sub = []
            fence = not fence; sub.append(b)
            if not fence:
                res += sub + ['']; sub = []
            continue
        if fence:
            sub.append(b); continue
        if b.strip() == '':
            if sub:
                if not any(re.search(r'>DB\?|>L\b|>>>|TYPES-PASS:', x) for x in sub):
                    res += render_sub(sub) + ['']
                sub = []
        else: sub.append(b)
    return res

while i < n:
    line = src[i]
    if is_banner(line):
        if i+2 < n and src[i+1].startswith('//') and is_banner(src[i+2]):
            out += [f'# {src[i+1][2:].strip()}', '']; i += 3; continue
        i += 1; continue
    if is_rule(line):
        if i+2 < n and src[i+1].startswith('//') and is_rule(src[i+2]):
            out += [f'## {src[i+1][2:].strip()}', '']; i += 3; continue
        i += 1; continue
    m = re.match(r'^## (\S.*)$', line)
    if m:
        name = m.group(1).strip()
        # Explicit, case-preserving anchor = the exact Lumen form-id, so bdp.md can
        # deep-link every form as `…/core.md#FormName` independent of the renderer's
        # own heading-slug rules.
        out += [f'<a id="{name}"></a>', '', f'### `{name}`', '']
        i += 1
        desc, norms, decl, in_decl, depth = [], [], [], False, 0
        while i < n:
            l = src[i]
            if re.match(r'^## ', l) or is_banner(l) or is_rule(l): break
            if l.strip() == '':
                if in_decl: break
                i += 1; continue
            dm = re.match(r'^/// (description|normative|doc|review-todo): ?(.*)$', l)
            om = re.match(r'^/// (bdp|openapi|jsonschema) ?=', l)
            if (dm or om) and not in_decl:
                if dm and dm.group(1) == 'description': desc.append(dm.group(2))
                elif dm and dm.group(1) == 'normative': norms.append(dm.group(2))
                i += 1; continue
            if not in_decl and l.lstrip().startswith('//'):   # leading comment before the decl
                i += 1; continue
            if in_decl and l.lstrip().startswith('//') and not l.lstrip().startswith('///'):
                if depth > 0:                                  # body-internal comment — not the end
                    i += 1; continue
                break                                          # trailing comment after the decl body
            in_decl = True; depth += bracket_delta(l); decl.append(l); i += 1
        for d in desc:    out += [collapse(d), '']
        for nrm in norms: out += [f'> **Normative.** {collapse(nrm)}', '']
        while decl and decl[-1].strip() == '': decl.pop()
        if decl: out += emit_members(decl)
        continue
    if line.startswith('//'):
        buf = []
        while i < n and src[i].startswith('//') and not is_banner(src[i]) and not is_rule(src[i]):
            # A doc-comment (e.g. a `/// id:` standalone anchor) is metadata, not appendix
            # prose; skip it so it does not leak into the rendered comment block.
            if src[i].lstrip().startswith('///'):
                i += 1
                continue
            t = src[i][2:]
            buf.append((t[1:] if t.startswith(' ') else t).rstrip())
            i += 1
        out += render_comment(buf)
        continue
    i += 1

SRC_STEM = sys.argv[1].split('/')[-1].split('.')[0]   # e.g. "core" for core.lumen / core.lumen.md
def linkify(s):
    # [[Form]] / [[<thisdoc>.lumen#Form]] -> [Form](#Form) (a same-doc anchor).
    # A cross-doc ref ([[other.lumen#Form]]) renders as plain `Form`: the target's
    # generated doc is emitted separately, so a local #anchor would dangle. Code
    # fences are left untouched.
    def repl(m):
        target = m.group(1)
        if '#' in target:
            filepart, anchor = target.split('#', 1)
            if filepart and filepart.split('.')[0] != SRC_STEM:
                return anchor
            return f'[{anchor}](#{anchor})'
        return f'[{target}](#{target})'
    return re.sub(r'\[\[([^\]]+)\]\]', repl, s)

res, in_fence = [], False
for l in out:
    if l.startswith('```'):
        in_fence = not in_fence
    elif not in_fence:
        l = linkify(l)
    if l == '' and res and res[-1] == '': continue
    res.append(l)
open(sys.argv[2], 'w', encoding='utf-8').write('\n'.join(res).strip() + '\n')
print(f'wrote {sys.argv[2]}: {len(res)} lines')
