#!/usr/bin/env python3
# lumen-md-extract — the cfront / C-preprocessor-style docblock extractor for the
# primordial literate Lumen form. Pulls every ```lumen!``` fenced block from a
# `.lumen.md` document, in document order, and concatenates them into a plain
# `.lumen` file that the existing (non-literate) Lumen backend eats unchanged.
#
# This is deliberately a FRONT-END, not a grammar: the declaration language inside
# the fences is ordinary current-syntax Lumen. Self-contained (stdlib only) so the
# BDP backend can vendor it verbatim.
#
#   v0.lumen  ==  extract(v0.lumen.md)      # source of truth is the .md
#
# Usage:
#   lumen-md-extract.py <in.lumen.md> [out.lumen]     # write (or stdout) the .lumen
#   lumen-md-extract.py --check <in.lumen.md> <out.lumen>   # drift check (exit 1 on drift)
#   --attrs (core) reads attribute lines (lower_literate).
#   --markers (core) restores the `## Name` line above each top-level declaration.
#   --lower (before the other arguments) lowers `///` doc comments and `---` metadata to
#   the legacy `/// key:` form the generators read (see lower_doc_comments).
import os, re, sys

FENCE = 'lumen!'
_FENCE_RE = re.compile(r'^```' + re.escape(FENCE) + r'[ \t]*\n(.*?)\n```[ \t]*$',
                       re.MULTILINE | re.DOTALL)

# The derived `.lumen` is a generated artifact; its banner names the `.lumen.md` it
# was extracted from, so the provenance line is true per package (issue.lumen.md,
# memory.lumen.md, stdlib.lumen.md, ops.lumen.md; v0.lumen.md for the v0/asbuilt
# induction). A neutral fallback is used when the caller has no filename.
def _generated_header(source_name):
    return (
        f'// GENERATED — do not edit. Derived from {source_name} by\n'
        '// scripts/lumen-md-extract.py (extract of the ```' + FENCE + '``` fences).\n')

# Doc-comment lowering (Lumen metadata.md §1, donnabox/lumen#45/#46). A migrated package
# writes a description as a `///` doc comment (Markdown; prefixed lines, or `///` followed
# by a fence) and keyed metadata as `---` (single-line `---key: value`, or a `---` … `---`
# block). The generators still read the legacy one-line `/// key: value` form, so the
# extractor LOWERS the new carriers to it: a doc comment becomes `/// description: <text>`
# (lines and paragraphs joined by single spaces), and each metadata entry becomes
# `/// key: value` at the same indentation and position (a block-sequence value, one
# node per `- ` line, becomes its one-line flow form `key: [node, node]`). Legacy `/// key:` lines are
# rejected in a lowered file, so one file never mixes the two forms.
_LEGACY_KEY_RE = re.compile(r'^(description\s*:|[A-Za-z][\w-]*(\.[\w-]+)+\s*[:=])')
_META_LINE_RE = re.compile(r'^(\s*)---(?:([A-Za-z][\w.-]*:(?: .*)?))?[ \t]*$')
_DOC_LINE_RE = re.compile(r'^(\s*)///(?: (.*))?$')


class LoweringError(ValueError):
    pass


def lower_doc_comments(text, where='source'):
    lines = text.split('\n')
    out, i, n = [], 0, len(lines)
    def fail(k, msg):
        raise LoweringError(f'{where}: fence line {k + 1}: {msg}: {lines[k].strip()!r}')
    while i < n:
        line = lines[i]
        a = re.match(r'^(\s*)---: (.*)$', line)
        if a:                                    # `---: text` / `---: |` — a description
            indent, val = a.group(1), a.group(2)
            if val == '|':
                body, j = [], i + 1
                while j < n and (lines[j].strip() == '' or
                                 len(lines[j]) - len(lines[j].lstrip()) > len(indent)):
                    body.append(lines[j]); j += 1
                while body and not body[-1].strip():     # trailing blanks are not the value's
                    body.pop(); j -= 1
                body = [b for b in body if b.strip()]
                if not body:
                    fail(i, 'empty | value')
                cut = len(body[0]) - len(body[0].lstrip())
                joined = ' '.join(b[cut:].rstrip() for b in body)
                i = j
            else:
                joined = _unscalar(val)
                i += 1
            if not joined:
                fail(i - 1, 'empty description')
            out.append(indent + '/// description: ' + joined)
            continue
        if _DOC_LINE_RE.match(line):
            fail(i, '`///` is removed: write the description as `---: text` (donnabox/lumen#47)')
        if re.match(r'^\s*--- [A-Za-z]', line):
            fail(i, 'write `---key: value`, with no space after `---`')
        m = _META_LINE_RE.match(line)
        if m and m.group(2) is None:            # `---` … `---` block
            j = i + 1
            while j < n and not _META_LINE_RE.match(lines[j]):
                j += 1
            if j == n or _META_LINE_RE.match(lines[j]).group(2) is not None:
                fail(i, 'unterminated --- block')
            body = [b for b in lines[i + 1:j] if b.strip()]
            k = 0
            while k < len(body):
                entry = body[k].strip()
                items = []
                # a key whose value is a block sequence of one-line nodes (`  - {…}`)
                # lowers to its one-line flow form: `key: [node, node]`
                while (entry.endswith(':') and k + 1 < len(body)
                        and re.match(r'^\s+- \S', body[k + 1])):
                    k += 1
                    items.append(body[k].strip()[2:].strip())
                    if not (k + 1 < len(body) and re.match(r'^\s+- \S', body[k + 1])):
                        break
                if items:
                    entry = entry + ' [' + ', '.join(items) + ']'
                elif re.match(r'^\s', body[k]):
                    fail(i, 'nested --- block value (only a sequence of one-line nodes lowers)')
                out.append(m.group(1) + '/// ' + entry)
                k += 1
            i = j + 1
            continue
        if m:                                    # single-line `---key: value`
            out.append(m.group(1) + '/// ' + m.group(2))
            i += 1
            continue
        d = _DOC_LINE_RE.match(line)
        if d:
            indent, first = d.group(1), (d.group(2) or '').rstrip()
            fm = re.match(r'^(`{3,})', first)
            if fm:                               # fenced doc comment
                run, body, j = fm.group(1), [], i + 1
                while j < n and not (lines[j].strip().startswith(run)
                                     and set(lines[j].strip()) == {'`'}):
                    body.append(lines[j].strip())
                    j += 1
                if j == n:
                    fail(i, 'unterminated fenced doc comment')
                i = j + 1
            else:                                # prefixed doc lines
                body, j = [], i
                while j < n and _DOC_LINE_RE.match(lines[j]) \
                        and _DOC_LINE_RE.match(lines[j]).group(1) == indent:
                    s = (_DOC_LINE_RE.match(lines[j]).group(2) or '').rstrip()
                    if _LEGACY_KEY_RE.match(s):
                        fail(j, 'legacy /// key in a doc-comment file (use ---)')
                    body.append(s)
                    j += 1
                i = j
            joined = ' '.join(s for s in body if s)
            if not joined:
                fail(i - 1, 'empty doc comment')
            out.append(indent + '/// description: ' + joined)
            continue
        out.append(line)
        i += 1
    return '\n'.join(_rejoin_unprojected(out, where))


# A RETURN CLAUSE (`-> T` on its own line) and an option of a LITERAL UNION written one option
# per line are rejoined into the one-line shape the generators parse (`) -> T`,
# `type E = "a" | "b"`). A return clause's description is kept: it follows the rejoined line as
# `/// returns.description: …`, which lumen-to-callables reads as the return clause's `about`
# (bdp#873, Core `Signature.returns`). A union option's description has no slot yet and is lifted
# out. Keyed metadata on either is an error, never dropped.
_OPT_RE = re.compile(r'^\s*(\|\s*)?"[^"]*"\s*$')


def _rejoin_unprojected(out, where):
    res = []
    for line in out:
        s = line.strip()
        if s.startswith('->') or (_OPT_RE.match(line) and res and
                                 (res[-1].rstrip().endswith('=') or _OPT_RE.match(res[-1].split('=')[-1] or '')
                                  or res[-1].lstrip().startswith('type ') or res[-1].lstrip().startswith('///'))):
            about = None
            while res and res[-1].lstrip().startswith('///'):
                if not res[-1].lstrip().startswith('/// description:'):
                    raise LoweringError(f'{where}: metadata on a return clause or union option is not '
                                        f'projected yet: {res[-1].strip()!r}')
                about = res.pop().lstrip()[len('/// description:'):].strip()
            if res and (s.startswith('->') or res[-1].lstrip().startswith('type ')):
                res[-1] = res[-1].rstrip() + ' ' + s
                if s.startswith('->') and about:
                    indent = re.match(r'^\s*', res[-1]).group(0)
                    res.append(f'{indent}/// returns.description: {about}')
                continue
        res.append(line)
    return res


# Attribute lines (`--attrs`, BDP core; donnabox/lumen#47). The literate source writes a
# declaration's description as the paragraph under its `#### `Name`` heading, and every other
# annotation as YAML on `---` lines inside the block:
#   `---key: value`   a keyed attribute         `---: value`  a member's description
#   `---key: |`       one paragraph on the following lines, deeper than the `---`; folds to one line
#   `---key: { a: "x" }`  a structured value, YAML flow style
#   `---` … `---`      a YAML attribute block (block style) — for 3+ attributes or a long value
# The generators still read the legacy `///` lines, so `lower_literate` rewrites the source back
# to that form before extraction; it is a pure function of the text, so the extract is exactly
# what the legacy source produced.
_ATTR_RE = re.compile(r'^(\s*)---(?:: (.*)|([A-Za-z][\w.-]*):(?: (.*))?)$')


def _unscalar(v):
    v = v.rstrip()
    if v.startswith('"'):
        import json
        return json.loads(v)
    if v.startswith("'"):
        return v[1:-1].replace("''", "'")
    return v


def _flow_to_record(v):
    # YAML flow `{ a: "x", b: [..] }` -> the Lumen record `{ a = "x", b = [..] }`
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
        elif v.startswith(': ', i):
            out.append(' = '); i += 2; continue
        else:
            out.append(c)
        i += 1
    return ''.join(out)


def _fold(text_lines, where, head):
    # a wrapped `|` value: its lines join with single spaces into one line
    if any(t.strip() == '' for t in text_lines):
        raise LoweringError(f'{where}: a `|` value is one paragraph (no blank lines): {head.strip()!r}')
    return ' '.join(t.strip() for t in text_lines)


# ---------------------------------------------------------------------------------------------
# A `---` … `---` attribute block: a YAML mapping, block style. The subset: nested mappings by
# indentation; plain or double-quoted scalars (a plain `200` / `true` is a number / boolean);
# `|` paragraphs (folded to one line); block sequences (`- item`); one-line flow sequences
# (`[a, b]`) and flow mappings (`{ k: v }`). Lowered to the `///` forms the generators read: a
# scalar `/// key: value`, a sequence one `/// key: item` per item, a mapping a Lumen record
# `/// key = { k = v, … }`.

def _ind(l):
    return len(l) - len(l.lstrip())


def _yscalar(v, where):
    v = v.strip()
    if v.startswith('"'):
        import json
        return json.loads(v)
    if v.startswith("'"):
        return v[1:-1].replace("''", "'")
    if re.fullmatch(r'-?\d+', v):
        return int(v)
    if v in ('true', 'false'):
        return v == 'true'
    if v[:1] in '[]{}&*!|>%@`' or ': ' in v or ' #' in v:
        raise LoweringError(f'{where}: quote this YAML value: {v!r}')
    return v


def _yflow(v, where):
    # one-line flow `[ … ]` / `{ … }` -> (kind, items) with scalars typed
    out, i = _yflow_at(v.strip(), 0, where)
    if v.strip()[i:].strip():
        raise LoweringError(f'{where}: trailing text after a flow value: {v!r}')
    return out


def _yflow_at(s, i, where):
    while s[i] == ' ': i += 1
    if s[i] in '[{':
        close = ']' if s[i] == '[' else '}'
        items, i = [], i + 1
        while True:
            while s[i] == ' ': i += 1
            if s[i] == close:
                return (('seq', items) if close == ']' else ('map', items)), i + 1
            if close == '}':
                m = re.match(r'([A-Za-z0-9_][\w.-]*): ', s[i:])
                if not m:
                    raise LoweringError(f'{where}: bad flow mapping key at {s[i:i+20]!r}')
                i += m.end()
                val, i = _yflow_at(s, i, where)
                items.append((m.group(1), val))
            else:
                val, i = _yflow_at(s, i, where)
                items.append(val)
            while s[i] == ' ': i += 1
            if s[i] == ',': i += 1
    if s[i] == '"':
        j = i + 1
        while s[j] != '"':
            j += 2 if s[j] == '\\' else 1
        return _yscalar(s[i:j + 1], where), j + 1
    m = re.match(r'[^,\]}]+', s[i:])
    return _yscalar(m.group(0), where), i + m.end()


def _yblock(lines, where):
    """lines (dedented to 0) -> [(key, value)]"""
    items, k = [], 0
    while k < len(lines):
        l = lines[k]
        if not l.strip():
            k += 1; continue
        m = re.match(r'^([A-Za-z0-9_][\w.-]*):(?: (.*))?$', l)
        if not m or _ind(l):
            raise LoweringError(f'{where}: not a YAML mapping entry: {l.strip()!r}')
        key, rest = m.group(1), (m.group(2) or '').strip()
        j = k + 1
        while j < len(lines) and (not lines[j].strip() or _ind(lines[j]) > 0):
            j += 1
        child = lines[k + 1:j]
        while child and not child[-1].strip():
            child.pop()
        if rest == '|':
            items.append((key, _yfold(child, where, l)))
        elif rest:
            if child:
                raise LoweringError(f'{where}: a value on the key line AND below it: {l!r}')
            items.append((key, _yflow(rest, where) if rest[0] in '[{' else _yscalar(rest, where)))
        else:
            if not child:
                raise LoweringError(f'{where}: `{key}:` has no value')
            cut = _ind(child[0])
            child = [c[cut:] for c in child]
            if child[0].startswith('- '):
                items.append((key, ('seq', _yseq(child, where))))
            else:
                items.append((key, ('map', _yblock(child, where))))
        k = j
    return items


def _yseq(lines, where):
    out, k = [], 0
    while k < len(lines):
        l = lines[k]
        if not l.startswith('- '):
            raise LoweringError(f'{where}: not a sequence item: {l.strip()!r}')
        j = k + 1
        while j < len(lines) and (not lines[j].strip() or _ind(lines[j]) > 0):
            j += 1
        rest, child = l[2:].strip(), [c for c in lines[k + 1:j]]
        while child and not child[-1].strip():
            child.pop()
        if rest == '|':
            out.append(_yfold(child, where, l))
        elif rest[:1] in '[{':
            out.append(_yflow(rest, where))
        else:
            out.append(_yscalar(rest, where))
        k = j
    return out


def _yfold(child, where, head):
    if not child:
        raise LoweringError(f'{where}: empty | value: {head.strip()!r}')
    cut = _ind(child[0])
    return _fold([c[cut:] for c in child], where, head)


def _yrec(v):
    import json
    if isinstance(v, bool):
        return 'true' if v else 'false'
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    kind, items = v
    if kind == 'map':
        return '{ ' + ', '.join(f'{k} = {_yrec(x)}' for k, x in items) + ' }' if items else '{ }'
    # the two legacy record writers spell lists differently; reproduce both: numbers `[1,2]`,
    # other scalars `["a", "b"]`, records `[ { … }, { … } ]`
    if all(isinstance(x, int) and not isinstance(x, bool) for x in items):
        return '[' + ','.join(_yrec(x) for x in items) + ']'
    if all(not isinstance(x, tuple) for x in items):
        return '[' + ', '.join(_yrec(x) for x in items) + ']'
    return '[ ' + ', '.join(_yrec(x) for x in items) + ' ]'


def _lower_yaml_block(body, ind, where):
    cut = min((_ind(b) for b in body if b.strip()), default=0)
    out = []
    for key, v in _yblock([b[cut:] for b in body], where):
        if key == 'normative':
            raise LoweringError(f'{where}: `normative` is now `requirement`')
        lk = 'normative' if key == 'requirement' else ('description' if key == 'about' else key)
        if isinstance(v, tuple) and v[0] == 'map':
            out.append(f'{ind}/// {lk} = {_yrec(v)}')
        elif isinstance(v, tuple) and v[0] == 'seq' and key == 'requirement':
            out.extend(f'{ind}/// {lk}: {x}' for x in v[1])
        elif isinstance(v, tuple):
            out.append(f'{ind}/// {lk} = {_yrec(v)}')
        else:
            out.append(f'{ind}/// {lk}: {v if isinstance(v, str) else _yrec(v)}')
    return out


def _lower_block(text, where):
    lines, out, i, seen = text.split('\n'), [], 0, set()
    while i < len(lines):
        y = re.match(r'^(\s*)---\s*$', lines[i])
        if y:                                    # a `---` … `---` YAML attribute block
            j = i + 1
            while j < len(lines) and not re.match(r'^' + re.escape(y.group(1)) + r'---\s*$', lines[j]):
                j += 1
            if j == len(lines):
                raise LoweringError(f'{where}: unterminated --- block')
            out.extend(_lower_yaml_block(lines[i + 1:j], y.group(1), where))
            seen = set()
            i = j + 1
            continue
        m = _ATTR_RE.match(lines[i])
        if not m:
            if lines[i].lstrip().startswith('///'):
                raise LoweringError(f'{where}: `///` is removed: write `---: text` or `---key: value` '
                                    f'(donnabox/lumen#47): {lines[i].strip()[:60]!r}')
            if re.match(r'^\s*--- [A-Za-z]', lines[i]):
                raise LoweringError(f'{where}: write `---key: value`, with no space after `---`: '
                                    f'{lines[i].strip()!r}')
            if lines[i].lstrip().startswith('---'):
                raise LoweringError(f'{where}: not an attribute line: {lines[i].strip()!r}')
            seen = set()                         # an attribute block ends at a non-attribute line
            out.append(lines[i]); i += 1; continue
        ind = m.group(1)
        key, val = ('description', m.group(2)) if m.group(2) is not None else (m.group(3), m.group(4))
        if key == 'normative':
            raise LoweringError(f'{where}: `normative` is now `requirement`: {lines[i].strip()!r}')
        # a requirement is one statement: its `|` lines fold into one line (blank lines are refused)
        # every `|` value folds to ONE line: each consumer (generators, gate, renderer) reads an
        # attribute as a single line, so a continuation line would be silently dropped
        fold = True
        if key == 'requirement':
            key = 'normative'                    # the generators and the gate read `/// normative:`
        if key in seen:                          # YAML keys are unique; repeat values are a list
            raise LoweringError(f'{where}: `{key}` repeated in one attribute block (write a list): '
                                f'{lines[i].strip()!r}')
        seen.add(key)
        if val is None:
            # a list: `---key:` then `- item` lines indented deeper; each item lowers to its own
            # `/// key: item` line (an item may itself be a `|` value)
            j, items = i + 1, []
            while j < len(lines) and (lines[j].strip() == '' or
                                      len(lines[j]) - len(lines[j].lstrip()) > len(ind)):
                items.append(lines[j]); j += 1
            while items and items[-1].strip() == '':
                items.pop(); j -= 1
            if not items or not items[0].lstrip().startswith('- '):
                raise LoweringError(f'{where}: `{key}:` with no value and no list: {lines[i].strip()!r}')
            item_ind = len(items[0]) - len(items[0].lstrip())
            k = 0
            while k < len(items):
                head = items[k]
                if not (len(head) - len(head.lstrip()) == item_ind and head.lstrip().startswith('- ')):
                    raise LoweringError(f'{where}: not a list item: {head.strip()!r}')
                v = head.lstrip()[2:]
                k += 1
                if v == '|':
                    body = []
                    while k < len(items) and (items[k].strip() == '' or
                                              len(items[k]) - len(items[k].lstrip()) > item_ind):
                        body.append(items[k]); k += 1
                    while body and body[-1].strip() == '':
                        body.pop()
                    cut = len(body[0]) - len(body[0].lstrip())
                    tl = [b_[cut:] for b_ in body]
                    if fold:
                        out.append(f'{ind}/// {key}: {_fold(tl, where, lines[i])}')
                    else:
                        out.append(f'{ind}/// {key}: {tl[0]}')
                        out.extend(f'{ind}/// {x}'.rstrip() for x in tl[1:])
                else:
                    out.append(f'{ind}/// {key}: {_unscalar(v)}')
            i = j; continue
        if val == '|':
            j, body = i + 1, []
            while j < len(lines) and (lines[j].strip() == '' or
                                      len(lines[j]) - len(lines[j].lstrip()) > len(ind)):
                body.append(lines[j]); j += 1
            while body and body[-1].strip() == '':
                body.pop(); j -= 1
            if not body:
                raise LoweringError(f'{where}: empty | value: {lines[i].strip()!r}')
            cut = len(body[0]) - len(body[0].lstrip())
            text_lines = [b[cut:] for b in body]
            if fold:
                out.append(f'{ind}/// {key}: {_fold(text_lines, where, lines[i])}')
            else:
                out.append(f'{ind}/// {key}: {text_lines[0]}')
                out.extend(f'{ind}/// {x}'.rstrip() for x in text_lines[1:])
            i = j; continue
        if val.startswith('{'):
            out.append(f'{ind}/// {key} = {_flow_to_record(val)}')
        else:
            out.append(f'{ind}/// {key}: {_unscalar(val)}')
        i += 1
    return '\n'.join(out)


# Requirements sections (Donna 2026-12-10: "the normative blocks cry out to be on the markdown
# side"). Requirements are written as Markdown: a heading whose text is exactly `Requirements`,
# holding only a list. Each top-level list item (`- ` or `1. `) is one requirement (one paragraph:
# its wrapped lines fold to one line, as a `|` value does).
#
# Where it affiliates is decided by its parent (the nearest heading above it at a lower level):
#  - a DECLARATION section — the parent heading owns a ```lumen! block directly (not under a
#    sub-heading): the requirements belong to that declaration's first block. The extractor moves
#    the list back into that fence as a `requirement` attribute, so every consumer (generators,
#    gate ledger, core.md) reads exactly what the attribute form gave it.
#  - any other section (Donna 2026-12-10: "let live outside of a decl"): the requirements are
#    DOCUMENT-WIDE, attached to that section. They stay in the Markdown untouched (no declaration
#    to carry them into the extract); a reader that counts them, like the gate's §4 guarantees,
#    reads them from the literate source. The list-only shape is still enforced.
_HEADING_RE = re.compile(r'^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$')
_REQ_HEADING = 'Requirements'
_ITEM_RE = re.compile(r'^(?:- |[0-9]+\. )')


def _req_items(body, where, at):
    items, cur = [], None
    for k, l in enumerate(body):
        if l.strip() == '':
            if cur is not None:
                items.append(cur); cur = None
            continue
        m = _ITEM_RE.match(l)
        if m:
            if cur is not None:
                items.append(cur)
            cur = [l[m.end():].rstrip()]
        elif cur is not None and l.startswith('  '):
            cur.append(l.strip())
        else:
            raise LoweringError(f'{where}: line {at + k + 1}: a `{_REQ_HEADING}` section holds only a list '
                                f'(one `- ` or `1. ` item per requirement): {l.strip()[:60]!r}')
    if cur is not None:
        items.append(cur)
    if not items:
        raise LoweringError(f'{where}: line {at}: an empty `{_REQ_HEADING}` section')
    return items


# A requirement with an id (Donna 2026-12-10: "[name-of-req]"): one heading per requirement, one
# level below `Requirements`, reading `[id] Title`; its body is the text up to the next heading.
# The id is the requirement's stable name — rewording the title or the body keeps it. Ids are
# lowercase words joined by `-`, unique within the document. In the extract the body folds to one
# line (paragraphs joined by a space), as a `|` value would; the id and title stay in the
# Markdown, where an id-keyed reader (the gate's ledger) reads them.
_REQ_ID_HEADING = re.compile(r'^\[([a-z0-9]+(?:-[a-z0-9]+)*)\][ \t]+(\S.*)$')


def _req_section(lines, k, end, level, sub, where, seen_ids):
    """The requirements of the `Requirements` section at line k: a list, or one `[id]` heading each."""
    if not sub:
        return _req_items(lines[k + 1:end], where, k + 1)
    lead = [l for l in lines[k + 1:sub[0][0]] if l.strip()]
    if lead:
        raise LoweringError(f'{where}: line {k + 1}: a `{_REQ_HEADING}` section holds either a list or '
                            f'one `[id] Title` heading per requirement, not both: {lead[0].strip()[:60]!r}')
    items = []
    for m, (hk, hlevel, htext) in enumerate(sub):
        if hlevel != level + 1:
            raise LoweringError(f'{where}: line {hk + 1}: a requirement heading sits one level below '
                                f'`{_REQ_HEADING}`: {htext[:60]!r}')
        mm = _REQ_ID_HEADING.match(htext)
        if not mm:
            raise LoweringError(f'{where}: line {hk + 1}: a requirement heading reads `[id] Title` '
                                f'(id: lowercase words joined by `-`): {htext[:60]!r}')
        rid = mm.group(1)
        if rid in seen_ids:
            raise LoweringError(f'{where}: line {hk + 1}: requirement id `{rid}` is already used at '
                                f'line {seen_ids[rid]}')
        seen_ids[rid] = hk + 1
        stop = sub[m + 1][0] if m + 1 < len(sub) else end
        body = ' '.join(l.strip() for l in lines[hk + 1:stop] if l.strip())
        if not body:
            raise LoweringError(f'{where}: line {hk + 1}: requirement `{rid}` has no text')
        items.append([body])
    return items


def _inject_requirements(fence_body, items):
    """Put `items` back into a fence as the `requirement` attribute, where the attribute form sits:
    inside a leading `---` block after its `about:` entry, else after the `---:` description."""
    lines = fence_body
    as_yaml = ['requirement:'] + [x for it in items for x in (['  - |'] + ['    ' + t for t in it])]
    as_attr = ['---requirement:'] + [x for it in items for x in (['  - |'] + ['    ' + t for t in it])]
    if lines and lines[0] == '---':
        end = next(k for k in range(1, len(lines)) if lines[k] == '---')
        k = next((k for k in range(1, end) if lines[k].startswith('about:')), None)
        if k is not None:
            k += 1
            while k < end and (lines[k].startswith(' ') or lines[k].strip() == ''):
                k += 1
            return lines[:k] + as_yaml + lines[k:]
        return lines[:end] + as_yaml + lines[end:]
    k = next((k for k, l in enumerate(lines) if re.match(r'^---: ', l)), None)
    if k is None:                                # no description: after the leading attributes
        k = 0
        while k < len(lines) and lines[k].startswith('---'):
            k += 1
            while k < len(lines) and lines[k].startswith(' '):
                k += 1
        return lines[:k] + as_attr + lines[k:]
    k += 1
    while k < len(lines) and (lines[k].startswith(' ') or lines[k].strip() == ''):
        if lines[k].strip() == '' and not (k + 1 < len(lines) and lines[k + 1].startswith(' ')):
            break
        k += 1
    return lines[:k] + as_attr + lines[k:]


def harvest_requirements(md_text, where='source'):
    lines = md_text.split('\n')
    heads, fences, fence = [], [], None          # heads: (line, level, text); fences: (open, close)
    for k, l in enumerate(lines):
        if fence is None:
            if re.match(r'^```', l):
                fence = (k, l.startswith('```' + FENCE))
                continue
            h = _HEADING_RE.match(l)
            if h:
                heads.append((k, len(h.group(1)), h.group(2)))
        elif re.match(r'^```[ \t]*$', l):
            if fence[1]:
                fences.append((fence[0], k))
            fence = None
    cuts, injects, seen_ids = [], {}, {}
    for n, (k, level, text) in enumerate(heads):
        if text != _REQ_HEADING:
            continue
        parent = next((h for h in reversed(heads[:n]) if h[1] < level), None)
        # the section runs to the next heading at its own level or above; its requirement
        # headings (one level down) are inside it
        end = next((h[0] for h in heads[n + 1:] if h[1] <= level), len(lines))
        sub = [h for h in heads[n + 1:] if h[0] < end]
        items = _req_section(lines, k, end, level, sub, where, seen_ids)
        if parent is None:                       # top of the document: document-wide
            continue
        # the parent's OWN blocks: those whose nearest heading above is the parent itself
        target = [f for f in fences if parent[0] < f[0] < k
                  and max(h[0] for h in heads if h[0] < f[0]) == parent[0]]
        if not target:
            continue                             # document-wide: validated, left in place
        # the declaration's FIRST block: where its leading attributes (and so its requirements) sit
        if target[0] in injects:
            raise LoweringError(f'{where}: line {k + 1}: a second `{_REQ_HEADING}` for one block')
        injects[target[0]] = items
        cuts.append((k, end))
    if not cuts:
        return md_text
    out, k = [], 0
    cut_at = {a: b for a, b in cuts}
    fence_at = {a: b for a, b in injects}
    while k < len(lines):
        if k in cut_at:
            k = cut_at[k]; continue
        if k in fence_at:
            close = fence_at[k]
            items = injects[(k, close)]
            out.append(lines[k])
            out.extend(_inject_requirements(lines[k + 1:close], items))
            out.append(lines[close])
            k = close + 1; continue
        out.append(lines[k]); k += 1
    return '\n'.join(out)


def lower_literate(md_text, where='source'):
    """The literate source with attribute lines -> the legacy `///` form."""
    md_text = harvest_requirements(md_text, where)
    segs, cur, fence = [], [], False
    for line in md_text.split('\n'):
        if not fence and re.match(r'^```' + re.escape(FENCE) + r'[ \t]*$', line):
            segs.append(('prose', cur)); cur, fence = [line], True; continue
        if fence and re.match(r'^```[ \t]*$', line):
            cur.append(line); segs.append(('fence', cur)); cur, fence = [], False; continue
        cur.append(line)
    segs.append(('prose', cur))
    # A declaration's description is its explicit `---:` attribute (Donna 2026-12-10). The prose
    # under a heading is prose: it is never captured, so no prose edit can change a schema.
    for n, (kind, lines) in enumerate(segs):
        if kind == 'fence':
            segs[n] = (kind, [lines[0]] + _lower_block('\n'.join(lines[1:-1]), where).split('\n') + [lines[-1]])
    return '\n'.join(l for _, lines in segs for l in lines)


# Declaration markers (`--markers`, BDP core). Core's consumers (the conformance gate, the
# provider kit's history) read a `## Name` line above each top-level declaration of the
# extract. In the literate source the declaration's name is its Markdown heading, so the
# marker is not written there: the extractor puts it back, above the declaration's leading
# `///` lines (a doc run may span blank lines, and may sit in an earlier block).
_DECL_RE = re.compile(r'^(?:abstract\s+|idempotent\s+|safe\s+)*(?:type|fn|command|channel)\s+([A-Za-z_]\w*)')


def add_markers(lines):
    at = {}
    for k, line in enumerate(lines):
        m = _DECL_RE.match(line)
        if not m:
            continue
        s = k
        while s > 0 and (lines[s - 1].startswith('///') or
                         (lines[s - 1] == '' and s > 1 and lines[s - 2].startswith('///'))):
            s -= 1
        at[s] = m.group(1)
    out = []
    for k, line in enumerate(lines):
        if k in at:
            out.append('## ' + at[k])
        out.append(line)
    return out


# Module names (donnabox/lumen modules.md: dotted declaration names, prelude modules; Donna
# 2026-12-11). `type issue.gate.Gate` is `module issue { module gate { type Gate } }`, and `core` is
# BDP's prelude, so `core.Scope` and `Scope` name one type. The generators read bare names, and a
# module is not wire (a schema name stays bare), so the extract lowers module names away: every
# `core.` qualifier goes (Core is the prelude), and so does any module qualifier in front of a type
# name. A dotted OPERATION name stays dotted: lumen-to-callables.py turns it into the operation's
# path. Comment lines and string literals are left alone. A source with no dotted names is unchanged.
PRELUDE_RE = re.compile(r'\bcore\.(?=[A-Za-z_])')
TYPE_QUALIFIER_RE = re.compile(r'\b(?:[a-z_]\w*\.)+(?=[A-Z])')


HEADER_RE = re.compile(r'^module\s+core\s*$')
# `using a.b [as X]` changes lookup only (modules.md, *Using names*). The generators read bare type
# names already, so a `using` has nothing left to tell them; the extract drops it.
USING_RE = re.compile(r'^\s*using\s+[A-Za-z_][\w.]*(?:\s+as\s+[A-Za-z_]\w*)?\s*$')


def _lower_code(line):
    """Lower module names in one line of code; string literals and a trailing `// …` comment stay."""
    parts, out = re.split(r'("(?:[^"\\]|\\.)*")', line), []
    for k, part in enumerate(parts):
        if k % 2:
            out.append(part)
            continue
        code, sep, comment = part.partition('//')
        out.append(TYPE_QUALIFIER_RE.sub('', PRELUDE_RE.sub('', code)) + sep + comment)
        if sep:                                  # the rest of the line is comment
            out.extend(parts[k + 1:])
            break
    return ''.join(out)


def lower_module_names(text):
    """Also drops `using` lines and a `module core` file header (Core is the prelude, so its names are bare). Any
    other header stays: lumen-to-callables.py reads it as the module of every operation below.
    Prose is never rewritten: `//` comments, `///` doc comments, `---: text` descriptions and `---key:`
    metadata (each with any more-indented continuation, `|` or plain) and `---` … `---` blocks
    pass through as written, so a `[[core.lumen#x]]` link in a description survives the extract."""
    out, dropped, prose_indent, in_block = [], False, None, False
    for line in text.split('\n'):
        if in_block:                             # inside a `---` … `---` metadata block
            out.append(line)
            if re.match(r'^\s*---\s*$', line):
                in_block = False
            continue
        if prose_indent is not None:             # continuation of a `---` description or value
            if not line.strip() or len(line) - len(line.lstrip()) > prose_indent:
                out.append(line)
                continue
            prose_indent = None
        if HEADER_RE.match(line) or USING_RE.match(line):
            dropped = True
            continue
        if dropped and not line.strip():
            continue
        dropped = False
        stripped = line.lstrip()
        if stripped.startswith('//'):
            out.append(line)
            continue
        if stripped.startswith('---'):
            out.append(line)
            if re.match(r'^\s*---\s*$', line):
                in_block = True
            else:                                # a more-indented next line continues it
                prose_indent = len(line) - len(stripped)
            continue
        out.append(_lower_code(line))
    return '\n'.join(out)


def lower_fenced_module_names(md_text):
    """`lower_module_names` on the body of each top-level ```lumen! fence of a literate source, for
    a renderer that reads the literate text itself; prose is never touched."""
    out, fence = [], None
    for line in md_text.split('\n'):
        if fence is None:
            m = re.match(r'^(`{3,})lumen!\s*$', line)
            if m:
                fence = m.group(1)
            out.append(line)
        elif re.match(r'^' + fence + r'`*\s*$', line):
            fence = None
            out.append(line)
        else:
            out.append(lower_module_names(line))
    return '\n'.join(out)


def extract(md_text, source_name=None, lower=False, markers=False, attrs=False):
    name = source_name or 'the source .lumen.md'
    if attrs:
        md_text = lower_literate(md_text, name)
    else:
        # The extract reads only the fences, so `Requirements` sections do not reach it on this
        # path; their shape and ids are still checked, so a malformed one fails here too.
        harvest_requirements(md_text, name)
    blocks =[m.group(1).rstrip('\n') for m in _FENCE_RE.finditer(md_text)]
    if lower:
        blocks = [lower_doc_comments(b, name) for b in blocks]
    blocks = [lower_module_names(b) for b in blocks]
    body = '\n\n'.join(blocks).rstrip('\n')
    if markers:
        body = '\n'.join(add_markers(body.split('\n')))
    return _generated_header(name) + '\n' + body + '\n'

def main():
    args = sys.argv[1:]
    lower = markers = attrs = False
    while args and args[0] in ('--lower', '--markers', '--attrs'):
        lower, markers = lower or args[0] == '--lower', markers or args[0] == '--markers'
        attrs = attrs or args[0] == '--attrs'
        args = args[1:]
    if args and args[0] == '--check':
        if len(args) != 3:
            print('usage: lumen-md-extract.py --check <in.lumen.md> <out.lumen>', file=sys.stderr)
            sys.exit(2)
        md = open(args[1], encoding='utf-8').read()
        want = open(args[2], encoding='utf-8').read()
        got = extract(md, os.path.basename(args[1]), lower, markers, attrs)
        if got != want:
            print(f'DRIFT: extract({args[1]}) != {args[2]} — regenerate the .lumen', file=sys.stderr)
            sys.exit(1)
        print(f'ok: {args[2]} == extract({args[1]})')
        return
    if not args:
        print('usage: lumen-md-extract.py <in.lumen.md> [out.lumen]', file=sys.stderr)
        sys.exit(2)
    md = open(args[0], encoding='utf-8').read()
    out = extract(md, os.path.basename(args[0]), lower, markers, attrs)
    if len(args) > 1:
        open(args[1], 'w', encoding='utf-8').write(out)
    else:
        sys.stdout.write(out)

if __name__ == '__main__':
    main()
