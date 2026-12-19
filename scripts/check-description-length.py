#!/usr/bin/env python3
"""check-description-length.py — every `---:` description fits on a hover line.

Donna ruled 2026-12-10: a description (`---:` on a declaration or member) is what `--help` and an
editor's hover show, so it is at most LIMIT characters — one sentence. The full explanation is
prose, outside the fence. This check extracts each source exactly as the generators do and fails
on any description past the limit.

Sources are listed in ENFORCED as each is brought within the limit; a source not listed is
reported but does not fail.
"""
import importlib.util
import os
import re
import sys
import subprocess

LIMIT = 120
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location('mdx', os.path.join(ROOT, 'scripts', 'lumen-md-extract.py'))
mdx = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mdx)

# (source, extract options) — the same options the generators use
SOURCES = {
    'rc6/core.lumen.md': dict(attrs=True, markers=True),
    'specs/src/packages/proposed/proposed.lumen.md': dict(lower=True),
    'specs/src/packages/issue/issue.lumen.md': dict(lower=True),
    'specs/src/packages/memory/memory.lumen.md': dict(lower=True),
    'specs/src/packages/ops/ops.lumen.md': dict(lower=True),
    'specs/src/packages/stdlib/stdlib.lumen.md': dict(lower=True),
    'specs/src/packages/asbuilt/asbuilt.lumen.md': dict(attrs=True),
}
ENFORCED = set(SOURCES)

_DESC = re.compile(r'^\s*/// description: (.*)$', re.M)


def main():
    failed = False
    for src, opts in SOURCES.items():
        if src == 'rc6/core.lumen.md':
            source = subprocess.check_output([sys.executable, 'scripts/rc6-source.py', 'core'],
                                             cwd=ROOT, text=True)
        else:
            with open(os.path.join(ROOT, src), encoding='utf-8') as f:
                source = f.read()
        text = mdx.extract(source,
                           os.path.basename(src), **opts)
        long = [d for d in _DESC.findall(text) if len(d) > LIMIT]
        enforced = src in ENFORCED
        if long and enforced:
            failed = True
            print(f'FAIL {src}: {len(long)} description(s) over {LIMIT} characters:')
            for d in long:
                print(f'  - ({len(d)}) {d[:90]}…')
        else:
            state = 'ok  ' if not long else 'todo'
            print(f'{state} {src}: {len(long)} over {LIMIT}' + ('' if enforced else ' (not enforced yet)'))
    if failed:
        print(f'\nA description is a one-sentence hover line (≤{LIMIT}); move the rest into the prose.')
        sys.exit(1)


if __name__ == '__main__':
    main()
