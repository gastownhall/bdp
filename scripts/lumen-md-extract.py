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

def extract(md_text, source_name=None):
    name = source_name or 'the source .lumen.md'
    blocks = [m.group(1).rstrip('\n') for m in _FENCE_RE.finditer(md_text)]
    return _generated_header(name) + '\n' + '\n\n'.join(blocks).rstrip('\n') + '\n'

def main():
    args = sys.argv[1:]
    if args and args[0] == '--check':
        if len(args) != 3:
            print('usage: lumen-md-extract.py --check <in.lumen.md> <out.lumen>', file=sys.stderr)
            sys.exit(2)
        md = open(args[1], encoding='utf-8').read()
        want = open(args[2], encoding='utf-8').read()
        got = extract(md, os.path.basename(args[1]))
        if got != want:
            print(f'DRIFT: extract({args[1]}) != {args[2]} — regenerate the .lumen', file=sys.stderr)
            sys.exit(1)
        print(f'ok: {args[2]} == extract({args[1]})')
        return
    if not args:
        print('usage: lumen-md-extract.py <in.lumen.md> [out.lumen]', file=sys.stderr)
        sys.exit(2)
    md = open(args[0], encoding='utf-8').read()
    out = extract(md, os.path.basename(args[0]))
    if len(args) > 1:
        open(args[1], 'w', encoding='utf-8').write(out)
    else:
        sys.stdout.write(out)

if __name__ == '__main__':
    main()
