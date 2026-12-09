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
# by a fence) and keyed metadata as `---` (single-line `--- key: value`, or a `---` … `---`
# block). The generators still read the legacy one-line `/// key: value` form, so the
# extractor LOWERS the new carriers to it: a doc comment becomes `/// description: <text>`
# (lines and paragraphs joined by single spaces), and each metadata entry becomes
# `/// key: value` at the same indentation and position (a block-sequence value, one
# node per `- ` line, becomes its one-line flow form `key: [node, node]`). Legacy `/// key:` lines are
# rejected in a lowered file, so one file never mixes the two forms.
_LEGACY_KEY_RE = re.compile(r'^(description\s*:|[A-Za-z][\w-]*(\.[\w-]+)+\s*[:=])')
_META_LINE_RE = re.compile(r'^(\s*)---(?:[ \t]+(\S.*))?[ \t]*$')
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
        if m:                                    # single-line `--- key: value`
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


# The generators have no slot yet for a description on a RETURN CLAUSE (`-> T` on its own
# line) or on an option of a LITERAL UNION written one option per line. Lowering lifts those
# doc comments out and rejoins the lines into the one-line shape the generators parse
# (`) -> T`, `type E = "a" | "b"`). Keyed metadata there is an error, never dropped.
_OPT_RE = re.compile(r'^\s*(\|\s*)?"[^"]*"\s*$')


def _rejoin_unprojected(out, where):
    res = []
    for line in out:
        s = line.strip()
        if s.startswith('->') or (_OPT_RE.match(line) and res and
                                 (res[-1].rstrip().endswith('=') or _OPT_RE.match(res[-1].split('=')[-1] or '')
                                  or res[-1].lstrip().startswith('type ') or res[-1].lstrip().startswith('///'))):
            while res and res[-1].lstrip().startswith('///'):
                if not res[-1].lstrip().startswith('/// description:'):
                    raise LoweringError(f'{where}: metadata on a return clause or union option is not '
                                        f'projected yet: {res[-1].strip()!r}')
                res.pop()
            if res and (s.startswith('->') or res[-1].lstrip().startswith('type ')):
                res[-1] = res[-1].rstrip() + ' ' + s
                continue
        res.append(line)
    return res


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


def extract(md_text, source_name=None, lower=False, markers=False):
    name = source_name or 'the source .lumen.md'
    blocks = [m.group(1).rstrip('\n') for m in _FENCE_RE.finditer(md_text)]
    if lower:
        blocks = [lower_doc_comments(b, name) for b in blocks]
    body = '\n\n'.join(blocks).rstrip('\n')
    if markers:
        body = '\n'.join(add_markers(body.split('\n')))
    return _generated_header(name) + '\n' + body + '\n'

def main():
    args = sys.argv[1:]
    lower = markers = False
    while args and args[0] in ('--lower', '--markers'):
        lower, markers = lower or args[0] == '--lower', markers or args[0] == '--markers'
        args = args[1:]
    if args and args[0] == '--check':
        if len(args) != 3:
            print('usage: lumen-md-extract.py --check <in.lumen.md> <out.lumen>', file=sys.stderr)
            sys.exit(2)
        md = open(args[1], encoding='utf-8').read()
        want = open(args[2], encoding='utf-8').read()
        got = extract(md, os.path.basename(args[1]), lower, markers)
        if got != want:
            print(f'DRIFT: extract({args[1]}) != {args[2]} — regenerate the .lumen', file=sys.stderr)
            sys.exit(1)
        print(f'ok: {args[2]} == extract({args[1]})')
        return
    if not args:
        print('usage: lumen-md-extract.py <in.lumen.md> [out.lumen]', file=sys.stderr)
        sys.exit(2)
    md = open(args[0], encoding='utf-8').read()
    out = extract(md, os.path.basename(args[0]), lower, markers)
    if len(args) > 1:
        open(args[1], 'w', encoding='utf-8').write(out)
    else:
        sys.stdout.write(out)

if __name__ == '__main__':
    main()
