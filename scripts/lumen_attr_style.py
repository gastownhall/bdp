#!/usr/bin/env python3
"""lumen_attr_style.py <file.lumen.md>... — put a literate Lumen source's attributes in house style.

Donna's 2026-12-10 rulings (donnabox/lumen#47, docs/design/attribute-lines.md), inside
```lumen! fences only. The rewrite is deterministic and idempotent, and it never changes the
extract except where a value was itself malformed:

  1. legacy `///` lines (a generator's output) become attribute lines:
       `/// description: x`  -> `---: x`
       `/// key: v`          -> `---key: v`
       `/// key = { … }`     -> `---key: { … }`   (Lumen record -> YAML flow)
  2. spelling: `--- key:` -> `---key:`, and `---normative:` -> `---requirement:`
  3. a requirement or description that is quoted, or would run past WIDTH, becomes a wrapped
     `|` paragraph
  4. a run of three or more keyed attributes, or one with a line past WIDTH, becomes a
     `---` … `---` YAML block, block style (mappings nest; short lists stay `[a, b]`)

Also importable: `style(decl_text)` rewrites one fence body (the asbuilt generator uses it).
"""
import importlib.util
import json
import os
import re
import sys
import textwrap

WIDTH = 100
_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('lumen_md_extract', os.path.join(_HERE, 'lumen-md-extract.py'))
X = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(X)

_KEYED = re.compile(r'^(\s*)---([A-Za-z][\w.-]*):(?: (.*))?$')


# ---------------------------------------------------------------------------------- scalars
def _plain(s):
    try:
        return (s[:1] not in '"\'' and X._yscalar(s, '') == s and s.strip() == s and s != ''
                and not s.startswith('- '))
    except Exception:
        return False


def _yv(v):
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return v if _plain(v) else json.dumps(v, ensure_ascii=False)
    kind, items = v
    if kind == 'seq':
        return '[' + ', '.join(_yv(x) for x in items) + ']'
    return '{ ' + ', '.join(f'{k}: {_yv(x)}' for k, x in items) + ' }'


def _emit(key, v, ind):
    if isinstance(v, tuple) and v[0] == 'map':
        out = [f'{ind}{key}:']
        for k, x in v[1]:
            out += _emit(k, x, ind + '  ')
        return out
    return [f'{ind}{key}: {_yv(v)}']


def _unq(v):
    v = v.rstrip()
    if v.startswith('"'):
        return json.loads(v)
    if v.startswith("'"):
        return v[1:-1].replace("''", "'")
    return v


def _wrap(text, ind):
    return textwrap.wrap(text, WIDTH, initial_indent=ind, subsequent_indent=ind,
                         break_on_hyphens=False, break_long_words=False)


# ---------------------------------------------------------------- short descriptions
DESC_LIMIT = 120     # Donna 2026-12-10: a description is a one-sentence hover line


def short_description(text, limit=DESC_LIMIT):
    """A hover-line summary of `text`: its first sentence when that fits, else a word-boundary cut.
    The caller keeps the full text in the prose."""
    if len(text) <= limit:
        return text
    m = re.match(r'(.+?[.!?])(?=\s+[A-Z(`"\'])', text)
    if m and len(m.group(1)) <= limit:
        return m.group(1)
    # else the longest leading clause that fits, ended as a sentence; never cut inside
    # parentheses, brackets or a code span
    head, top, depth, tick = text[:limit], [], 0, False
    for k, c in enumerate(head):
        if c == '`':
            tick = not tick
        elif not tick and c in '([':
            depth += 1
        elif not tick and c in ')]':
            depth -= 1
        top.append(depth == 0 and not tick)
    for sep in ('; ', ': ', ' — ', ', '):
        k = head.rfind(sep)
        while k >= 40 and not top[k]:
            k = head.rfind(sep, 0, k)
        if k >= 40:
            return head[:k].rstrip('.') + '.'
    cut = text[:limit - 1].rsplit(' ', 1)[0].rstrip(' ,;:—-')
    return cut + '…'


# ------------------------------------------------------------------------ 1. legacy `///`
def _record_to_flow(v):
    # the Lumen record `{ a = "x", 200 = [] }` -> the YAML flow `{ a: "x", 200: [] }`
    out, i, q = [], 0, False
    while i < len(v):
        c = v[i]
        if q:
            out.append(c)
            if c == '\\':
                out.append(v[i + 1]); i += 2; continue
            if c == '"':
                q = False
        elif c == '"':
            q = True; out.append(c)
        elif v.startswith(' = ', i):
            out.append(': '); i += 3; continue
        else:
            out.append(c)
        i += 1
    return ''.join(out)


def _from_legacy(lines):
    out = []
    for l in lines:
        m = re.match(r'^(\s*)/// ([\w.-]+) = (.*)$', l)
        if m:
            out.append(f'{m.group(1)}---{m.group(2)}: {_record_to_flow(m.group(3))}'); continue
        m = re.match(r'^(\s*)/// ([\w.-]+): (.*)$', l)
        if m:
            ind, key, val = m.groups()
            val = val if _plain(val) else json.dumps(val, ensure_ascii=False)
            out.append(f'{ind}---: {val}' if key == 'description' else f'{ind}---{key}: {val}')
            continue
        if re.match(r'^\s*///', l):
            raise SystemExit(f'cannot restyle this `///` line: {l.strip()!r}')
        out.append(l)
    return out


# ---------------------------------------------------- 2–3. spelling and long values as `|`
def _respell(lines):
    out, inreq = [], None
    for l in lines:
        l = re.sub(r'^(\s*)--- ([A-Za-z][\w.-]*):', r'\1---\2:', l)
        l = re.sub(r'^(\s*)---normative:', r'\1---requirement:', l)
        m = re.match(r'^(\s*)---(requirement|):(?: (.*))?$', l)
        if m:
            ind, key, val = m.groups()
            if val is None:
                inreq = len(ind); out.append(l); continue
            inreq = None
            if val != '|' and (val.startswith(('"', "'")) or len(l) > WIDTH):
                out.append(f'{ind}---{key}: |'); out += _wrap(_unq(val), ind + '  '); continue
            out.append(l); continue
        im = re.match(r'^(\s*)- (.*)$', l)
        if inreq is not None and im and len(im.group(1)) > inreq:
            ind, val = im.group(1), im.group(2)
            if val != '|' and (val.startswith(('"', "'")) or len(l) > WIDTH):
                out.append(f'{ind}- |'); out += _wrap(_unq(val), ind + '  '); continue
            out.append(l); continue
        if inreq is not None and l.strip() and len(l) - len(l.lstrip()) <= inreq:
            inreq = None
        out.append(l)
    return out


# ------------------------------------------------------------------------ 4. `---` blocks
def _blocks(L, where='source'):
    out, i = [], 0
    while i < len(L):
        m = _KEYED.match(L[i])
        if not m:
            out.append(L[i]); i += 1; continue
        ind, attrs, j = m.group(1), [], i
        while j < len(L) and _KEYED.match(L[j]) and _KEYED.match(L[j]).group(1) == ind:
            k = j + 1
            while k < len(L) and L[k].strip() and len(L[k]) - len(L[k].lstrip()) > len(ind) \
                    and not L[k].lstrip().startswith('---'):
                k += 1
            attrs.append(L[j:k]); j = k
        if len(attrs) < 3 and not any(len(x) > WIDTH for a in attrs for x in a):
            out += [x for a in attrs for x in a]; i = j; continue
        blk = [f'{ind}---']
        for a in attrs:
            mm = _KEYED.match(a[0]); key, rest = mm.group(2), mm.group(3)
            if rest is None or rest == '|':
                blk.append(f'{ind}{key}:' + (' |' if rest == '|' else '')); blk += a[1:]
            elif rest[:1] in '[{':
                blk += _emit(key, X._yflow(rest, where), ind)
            else:
                blk.append(f'{ind}{key}: {rest}')
        blk.append(f'{ind}---'); out += blk; i = j
    return out


def style(decl, where='source'):
    """One fence body (no fence lines) -> house style."""
    return '\n'.join(_blocks(_respell(_from_legacy(decl.split('\n'))), where))


def style_file(path):
    L = open(path, encoding='utf-8').read().split('\n')
    out, body, fence = [], [], False
    for l in L:
        if not fence and l.startswith('```lumen!'):
            fence = True; out.append(l); body = []; continue
        if fence and l == '```':
            out += style('\n'.join(body), path).split('\n') if body else []
            out.append(l); fence = False; continue
        (body if fence else out).append(l)
    open(path, 'w', encoding='utf-8').write('\n'.join(out))


if __name__ == '__main__':
    for p in sys.argv[1:]:
        style_file(p)
        print('styled', p)
