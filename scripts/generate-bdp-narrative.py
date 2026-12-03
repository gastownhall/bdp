#!/usr/bin/env python3
"""Generate specs/generated/bdp.md from specs/src/bdp.md.

The narrative is authored with wikilinks (`[[core.lumen#Form]]`) that are not
dereferenceable. This is a LIGHT pass: strip the authoring frontmatter, resolve
each wikilink to the generated Core reference anchor (`core.md#Form`), and write
the reader copy. Nothing else is transformed.

A wikilink whose target has no `<a id="...">` anchor in the generated core.md is an
authoring error (a reference to a form that does not exist). For now such a target
is emitted as plain code and reported; it does NOT fail the build. (TODO: once the
known `TypeBead` -> `TypeDef` typo in the source is fixed — a stamped-file edit, so
it waits for the next core touch — make an unresolved target a hard failure, so the
narrative's references stay a checked second witness against core.md.)

Usage:
    python3 scripts/generate-bdp-narrative.py \\
        specs/src/bdp.md specs/generated/core.md specs/generated/bdp.md
"""
import re
import sys

WIKILINK = re.compile(r"\[\[core\.lumen#([^\]|]+)\]\]")
ANCHOR = re.compile(r'<a id="([^"]+)">')


def core_anchors(core_md_path):
    with open(core_md_path, encoding="utf-8") as f:
        return set(ANCHOR.findall(f.read()))


def strip_frontmatter(text):
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5:]
    return text


def main(argv):
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    src_path, core_md_path, out_path = argv[1], argv[2], argv[3]
    anchors = core_anchors(core_md_path)
    with open(src_path, encoding="utf-8") as f:
        text = strip_frontmatter(f.read())

    total = 0
    unresolved = set()

    def repl(match):
        nonlocal total
        total += 1
        target = match.group(1)
        if target in anchors:
            return f"[{target}](core.md#{target})"
        unresolved.add(target)
        return f"`{target}`"

    body = WIKILINK.sub(repl, text)
    notice = (
        "<!-- GENERATED from specs/src/bdp.md by scripts/generate-bdp-narrative.py. "
        "Do not edit; change the source and regenerate. -->\n"
    )
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(notice + body)

    msg = (f"generate-bdp-narrative: {src_path} -> {out_path}; "
           f"{total - len(unresolved)}/{total} wikilinks resolved")
    if unresolved:
        msg += f"; UNRESOLVED (emitted as plain code): {', '.join(sorted(unresolved))}"
    print(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
