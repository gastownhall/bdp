#!/usr/bin/env python3
# One-off migration (prototype): move each declaration's top-level `requirement` attribute out of
# its ```lumen! fence into a Markdown `Requirements` section under the declaration's heading — the
# form scripts/lumen-md-extract.py reads back (harvest_requirements). Proof of a pure move: the
# extract of the migrated file is byte-identical to the extract of the original.
#
#   requirements-to-sections.py <in.lumen.md> <out.lumen.md>
#
# A member's requirement (an indented `---requirement:` inside a type body) stays an attribute:
# a member has no heading of its own to hang a section on.
import re, sys

HEADING = re.compile(r'^(#{1,6})[ \t]+')


def ind(l):
    return len(l) - len(l.lstrip())


def block_items(lines, base):
    """`lines` are the indented value lines of a requirement (base = the key's indent). Returns
    [[line, ...], ...], one list per requirement, dedented."""
    body = [l for l in lines]
    while body and body[-1].strip() == '':
        body.pop()
    if not body:
        raise SystemExit('empty requirement value')
    first = body[0].lstrip()
    if not first.startswith('- '):                       # a `|` scalar: one requirement
        cut = ind(body[0])
        return [[l[cut:].rstrip() for l in body]]
    item_ind, items, k = ind(body[0]), [], 0
    while k < len(body):
        head = body[k]
        assert ind(head) == item_ind and head.lstrip().startswith('- '), head
        v = head.lstrip()[2:]
        k += 1
        if v == '|':
            sub = []
            while k < len(body) and (body[k].strip() == '' or ind(body[k]) > item_ind):
                sub.append(body[k]); k += 1
            cut = ind(sub[0])
            items.append([l[cut:].rstrip() for l in sub])
        else:
            items.append([v.strip()])
    return items


def take_value(lines, k, base):
    """From the line after a `key:`/`key: |` line, the value lines (indented deeper than base)."""
    j = k
    while j < len(lines) and (lines[j].strip() == '' or ind(lines[j]) > base):
        j += 1
    while j > k and lines[j - 1].strip() == '':
        j -= 1
    return lines[k:j], j


def split_fence(body):
    """Remove the top-level requirement from a fence body. Returns (new body, items or None)."""
    lines = body
    if lines and lines[0] == '---':                      # a leading YAML attribute block
        end = next(k for k in range(1, len(lines)) if lines[k] == '---')
        for k in range(1, end):
            m = re.match(r'^requirement:\s*(\|)?\s*$', lines[k])
            if m:
                val, j = take_value(lines, k + 1, 0)
                return lines[:k] + lines[j:], block_items(val, 0)
    for k, l in enumerate(lines):
        m = re.match(r'^---requirement:\s*(\|)?\s*$', l)
        if m:
            val, j = take_value(lines, k + 1, 0)
            return lines[:k] + lines[j:], block_items(val, 0)
        m = re.match(r'^---requirement:\s*(\S.*)$', l)
        if m:
            return lines[:k] + lines[k + 1:], [[m.group(1).strip()]]
    return lines, None


def migrate(text):
    lines = text.split('\n')
    out, k, pending = [], 0, None                # pending: (level, items) awaiting the next heading
    last_heading_level = 0
    in_fence = False

    def flush_pending():
        nonlocal pending
        if pending is None:
            return
        level, items = pending
        while out and out[-1] == '':
            out.pop()
        out.extend(['', '#' * level + ' Requirements', ''])
        for it in items:
            out.append('- ' + it[0])
            out.extend('  ' + t for t in it[1:])
        out.append('')
        pending = None

    while k < len(lines):
        l = lines[k]
        if not in_fence and HEADING.match(l):
            if pending is not None:
                flush_pending()
            last_heading_level = len(HEADING.match(l).group(1))
            out.append(l); k += 1; continue
        if not in_fence and l.startswith('```lumen!'):
            close = next(j for j in range(k + 1, len(lines)) if re.match(r'^```[ \t]*$', lines[j]))
            body, items = split_fence(lines[k + 1:close])
            out.append(l); out.extend(body); out.append(lines[close])
            if items:
                if pending is not None:
                    raise SystemExit(f'line {k + 1}: two requirement blocks under one heading')
                pending = (last_heading_level + 1, items)
            k = close + 1; continue
        if not in_fence and l.startswith('```'):
            in_fence = True
        elif in_fence and re.match(r'^```[ \t]*$', l):
            in_fence = False
        out.append(l); k += 1
    if pending is not None:
        flush_pending()
    return '\n'.join(out)


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    text = open(src).read()
    open(dst, "w").write(migrate(text))
