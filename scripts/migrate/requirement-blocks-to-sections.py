#!/usr/bin/env python3
# One-off migration (Donna 2026-12-10): move a package's ```yaml requirement doc blocks
#
#     ```yaml
#     id: req.<name>
#     type: requirement
#     applies-to: ["#Decl", ...]
#     ```
#
#     #### Title
#
#     body …
#
# into `Requirements` sections with one `[name] Title` heading per requirement — the form
# scripts/lumen-md-extract.py reads (harvest_requirements). The id drops its `req.` prefix.
#
# Where each requirement goes:
#  - one target: under that declaration's heading, in a `Requirements` section one level down,
#    at the end of the declaration's section — so the extractor attaches it to the declaration;
#  - several targets: under the nearest heading that contains all of them, at the end of that
#    section — a document-wide requirement attached to the section. That heading must own no
#    ```lumen! block directly, or the extractor would attach the section to it; this checks.
#
#   requirement-blocks-to-sections.py <in.lumen.md> <out.lumen.md>
import re, sys

HEAD = re.compile(r'^(#{1,6})[ \t]+(.*?)[ \t]*$')


def headings(lines):
    out, fence = [], False
    for k, l in enumerate(lines):
        if l.startswith('```'):
            fence = not fence
            continue
        if not fence:
            m = HEAD.match(l)
            if m:
                out.append((k, len(m.group(1)), m.group(2)))
    return out


def owns_fence(lines, heads, h):
    """Whether heading h directly owns a ```lumen! block (no sub-heading in between)."""
    nxt = next((x[0] for x in heads if x[0] > h[0]), len(lines))
    return any(l.startswith('```lumen!') for l in lines[h[0] + 1:nxt])


def migrate(text, where):
    lines = text.split('\n')
    heads = headings(lines)

    def decl(name):
        c = [h for h in heads if h[2].strip('`') == name]
        if len(c) != 1:
            raise SystemExit(f'{where}: applies-to `{name}` matches {len(c)} headings')
        return c[0]

    def ancestors(h):
        out, lvl = [], h[1]
        for x in reversed([x for x in heads if x[0] < h[0]]):
            if x[1] < lvl:
                out.append(x); lvl = x[1]
        return out

    reqs, drop = [], set()
    k = 0
    while k < len(lines):
        if lines[k].startswith('```yaml'):
            j = next(j for j in range(k + 1, len(lines)) if lines[j].startswith('```'))
            meta = dict(re.match(r'^([\w-]+):\s*(.*)$', b).groups()
                        for b in lines[k + 1:j] if re.match(r'^([\w-]+):', b))
            if meta.get('type') == 'requirement':
                n = j + 1
                while lines[n].strip() == '':
                    n += 1
                hm = HEAD.match(lines[n])
                if not hm:
                    raise SystemExit(f'{where}: line {k + 1}: requirement block not followed by a heading')
                b = n + 1
                while b < len(lines) and not HEAD.match(lines[b]) and not lines[b].startswith('```yaml'):
                    b += 1
                body = lines[n + 1:b]
                while body and body[0].strip() == '':
                    body.pop(0)
                while body and body[-1].strip() == '':
                    body.pop()
                rid = meta['id']
                if not rid.startswith('req.'):
                    raise SystemExit(f'{where}: line {k + 1}: id `{rid}` lacks the `req.` prefix')
                targets = [decl(t.lstrip('#')) for t in re.findall(r'"([^"]+)"', meta['applies-to'])]
                if len(targets) == 1:
                    anchor = targets[0]
                else:
                    common = [a for a in ancestors(targets[0])
                              if all(a in ancestors(t) for t in targets[1:])]
                    if not common:
                        raise SystemExit(f'{where}: line {k + 1}: no heading contains all of {meta["applies-to"]}')
                    anchor = common[0]
                    if owns_fence(lines, heads, anchor):
                        raise SystemExit(f'{where}: line {k + 1}: section `{anchor[2]}` owns a lumen! block; '
                                         'a document-wide Requirements section under it would attach to it')
                if anchor[1] + 2 > 6:
                    raise SystemExit(f'{where}: line {k + 1}: no heading level left under `{anchor[2]}`')
                reqs.append({'id': rid[len('req.'):], 'title': hm.group(2), 'body': body, 'anchor': anchor})
                drop.update(range(k, b))
                k = b
                continue
            k = j + 1
            continue
        k += 1

    # where each anchor's section ends: the next heading at its level or above, in the ORIGINAL
    # numbering, skipping the requirement headings being removed
    groups = {}
    for r in reqs:
        groups.setdefault(r['anchor'], []).append(r)
    inserts = {}
    for a, rs in groups.items():
        end = next((h[0] for h in heads if h[0] > a[0] and h[1] <= a[1] and h[0] not in drop), len(lines))
        sec = ['#' * (a[1] + 1) + ' Requirements', '']
        for r in rs:
            sec += ['#' * (a[1] + 2) + f' [{r["id"]}] {r["title"]}', ''] + r['body'] + ['']
        inserts.setdefault(end, []).append((a[1], sec))
    out, edge = [], False             # edge: just after removed or inserted text
    for k in range(len(lines) + 1):
        if k in inserts:
            while out and out[-1].strip() == '':
                out.pop()
            out.append('')
            for _, sec in sorted(inserts[k], key=lambda x: -x[0]):   # deeper (declaration) first
                out += sec
            edge = True
        if k >= len(lines):
            break
        if k in drop:
            edge = True
            continue
        if edge and lines[k].strip() == '' and out and out[-1].strip() == '':
            continue                  # one blank line where text was cut or added
        edge = False
        out.append(lines[k])
    return '\n'.join(out), len(reqs), sum(1 for a in groups if len([r for r in reqs if r['anchor'] == a]))


if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    text = open(src).read()
    out, n, g = migrate(text, src)
    open(dst, 'w').write(out)
    print(f'{src}: {n} requirements into {g} Requirements sections')
