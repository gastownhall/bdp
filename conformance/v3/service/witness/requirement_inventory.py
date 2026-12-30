"""Inventory authored clauses. Run from service with python -m witness.requirement_inventory."""
import hashlib
import json
from pathlib import Path
import re

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[4] / "specs/src"
BASELINE = Path(__file__).with_name("requirement_baseline.tsv")
ID = re.compile(r"^\[([^\[\]\s]+)\]\s+\S")
NORM = re.compile(r"\b(?:MUST|SHALL|REQUIRED|SHOULD|MAY)\b")


def inventory(source):
    """Keep source variants distinct, even when two packages reuse a slug."""
    for path, raw in source:
        pin = hashlib.sha256(raw).hexdigest()
        stack, headings, seen = [], {}, set()
        for token in MarkdownIt().parse(raw.decode("utf-8")):
            if token.nesting == 1:
                stack.append(token.tag)
            elif token.nesting == -1:
                stack.pop()
            if token.type != "inline":
                continue
            text = token.content
            line = token.map[0] + 1
            heading = stack[-1].startswith("h") and stack[-1][1:].isdigit()
            if heading:
                level = int(stack[-1][1:])
                headings = {k: v for k, v in headings.items() if k < level}
            match = ID.match(text) if heading or "li" in stack else None
            context = list(headings.values())
            if heading and text.startswith("[") and not match:
                raise ValueError(f"{path}:{line}: review bracketed heading {text!r}")
            if match:
                key = match[1]
                if key in seen:
                    raise ValueError(f"{path}:{line}: duplicate {key}")
                seen.add(key)
                yield dict(source=path, sha256=pin, line=line, context=context,
                           id=key, title=text)
            elif NORM.search(text) and not any(ID.match(h) for h in context):
                yield dict(source=path, sha256=pin, line=line, context=context,
                           audit=text)
            if heading:
                headings[level] = text


def sources():
    for path in sorted(ROOT.rglob("*.lumen.md")):
        yield path.relative_to(ROOT).as_posix(), path.read_bytes()


def compare(rows, baseline):
    actual = {(r["source"], r["id"]) for r in rows if "id" in r}
    if not actual or actual != baseline.keys():
        raise ValueError(f"review added {sorted(actual - baseline.keys())} "
                         f"and removed {sorted(baseline.keys() - actual)}")
    for row in rows:
        if "id" in row:
            status, reason = baseline[row["source"], row["id"]]
            if status not in {"missing", "partial"} or not reason.strip():
                raise ValueError(f"unreviewed clause {row['id']}")
            row.update(suite=status, reason=reason, observation="not run")


def report():
    baseline = {}
    for line in BASELINE.read_text().splitlines():
        path, key, status, reason = line.split("\t")
        if (path, key) in baseline:
            raise ValueError(f"duplicate baseline {path} {key}")
        baseline[path, key] = status, reason
    rows = list(inventory(sources()))
    compare(rows, baseline)
    return rows


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
