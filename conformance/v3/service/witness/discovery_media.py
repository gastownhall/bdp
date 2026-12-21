"""Check current Protocol discovery media and point backlinks by anonymous GET."""

import argparse
import http.client
import json
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import quote, urljoin, urlencode

from jsonschema import Draft202012Validator
from markdown_it import MarkdownIt

from bdp_provider import (
    JSON, LINES, Failure, Incomplete, decode, exchange, require, scope, service_links,
)
from .discovery import INDEXES, path_for, validate_inventory

MARKDOWN = "text/markdown"
CAPS = "sys/capabilities"


def read(root, path, accept, expected, *, point=False, pinned=False):
    label = f"GET /{path} (Accept {accept or 'absent'})"
    status, headers, data = exchange(root, path, accept)
    if path and status in (401, 403):
        raise Incomplete(f"{label}: anonymous access denied")
    if pinned and status != 200:
        raise Incomplete(f"{label}: HTTP {status}, no successful pin to check for Link")
    vary = ",".join(headers.get_all("Vary", [])).lower().split(",")
    require("accept" in map(str.strip, vary), f"{label}: missing Vary: Accept")
    if expected is None:
        require(status == 406, f"{label}: expected 406, got {status}")
        return
    require(status == 200, f"{label}: HTTP {status}")
    require(headers.get_content_type() == expected, f"{label}: expected {expected}")
    if point:
        require(service_links(headers, root + path) == {root},
                f"{label}: expected one distinct service target at {root}")
    if expected == LINES:
        require(not data or data.endswith(b"\n"), f"{label}: missing final LF")
        return [decode(line) for line in data.split(b"\n")[:-1]]
    if expected == MARKDOWN:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise Failure(f"{label}: invalid UTF-8 Markdown") from None
        require(text.strip(), f"{label}: empty Markdown")
        return text
    return decode(data)


def same(actual, expected, label):
    require(Draft202012Validator({"const": expected}).is_valid(actual),
            f"{label}: JSON values differ")


def descriptions(path, groups):
    """Accept prose on either side of a link. Avoid guessing across entries."""
    unbound = any(words and not links for links, words in groups)
    ambiguous = False
    for links, words in groups:
        if not links:
            continue
        if not words and not unbound:
            raise Failure(f"{path}: missing description for {links[0]}")
        if not words or len(links) != 1:
            ambiguous = True
    if ambiguous:
        raise Incomplete(f"{path}: cannot associate descriptions with individual members")


def markdown(root, path, text, targets, titles=None):
    """Read CommonMark tokens, never dereference a document link."""
    tokens = MarkdownIt("commonmark").parse(text)
    require(any(t.type == "heading_open" for t in tokens), f"{path}: missing heading")
    links = []
    visible = []
    labels = {}
    groups = []
    items = []
    heading = False
    for block in tokens:
        if block.type == "heading_open":
            heading = True
        elif block.type == "heading_close":
            heading = False
        elif block.type == "list_item_open":
            items.append(([], []))
            groups.append(items[-1])
        elif block.type == "list_item_close":
            items.pop()
        if block.type != "inline":
            continue
        if items:
            entry, words = items[-1]
        else:
            entry, words = [], []
            groups.append((entry, words))
        # A document heading alone is not an entry description.
        member_heading = heading and any(t.type == "link_open" for t in block.children)
        title = None
        for token in block.children:
            if token.type in ("text", "code_inline"):
                visible.append(token.content)
            if token.type == "link_open":
                title = ""
                try:
                    links.append(urljoin(root + path, token.attrGet("href")))
                except ValueError:
                    raise Failure(f"{path}: invalid link target") from None
            elif token.type == "link_close":
                require(title.strip(), f"{path}: empty linked title")
                labels[links[-1]] = title
                entry.append(links[-1])
                title = None
            elif token.type in ("text", "code_inline"):
                if title is not None:
                    title += token.content
                elif (not heading or member_heading) and any(c.isalnum() for c in token.content):
                    words.append(token.content)
            elif title is not None and token.type in ("softbreak", "hardbreak"):
                title += " "
    content = " ".join(visible)
    if path:
        require(Counter(links) == Counter(targets), f"{path}: unexpected index links")
        if titles is not None:
            for target, label in labels.items():
                require(label == titles[target], f"{path}: wrong title for {target}")
            descriptions(path, groups)
        if not targets:
            require(re.search(r"\b(no|none|empty|zero|0)\b", content, re.I),
                    f"{path}: expected an explicit empty inventory message")
    else:
        require(set(targets) <= set(links), "overview: missing public discovery links")
        require("0.2.3" in content, "overview: missing protocol version")


def member_titles(root, points):
    titles = {}
    for identifier, row in points.items():
        body = row.get("body")
        require(isinstance(body, dict), f"{identifier}: missing member body")
        name = body.get("memberName")
        require(name is None or isinstance(name, str), f"{identifier}: invalid memberName")
        titles[root + path_for(identifier)] = name if name and name.strip() else identifier
    return titles


def point_read(root, identifier, params=None):
    path = path_for(identifier)
    if params:
        path += "?" + urlencode(params, quote_via=quote)
    row = read(root, path, JSON, JSON, point=True,
               pinned=bool(params and "revision" in params))
    require(isinstance(row, dict) and isinstance(row.get("id"), dict)
            and row["id"].get("id") == identifier, f"{path}: wrong point identity")
    if params and "revision" in params:
        require(row["id"].get("rev") == params["revision"], f"{path}: wrong pin")
    return row


def check(root, expected, *, sample=None, revision=None):
    validate_inventory(expected)
    require(revision is None or (sample and revision), "supply a sample and nonempty pin")
    if sample is not None:
        path_for(sample)
    for path in ("", CAPS, "-/types", "-/operations", "-/list?limit=1"):
        listing = path.startswith("-/list")
        kind = path[2:] if path.startswith("-/") and not listing else None
        point = path == CAPS
        doc = read(root, path, JSON, JSON, point=point)
        wildcard = read(root, path, "*/*", JSON, point=point)
        if not kind:
            same(wildcard, doc, path + " wildcard")
        if not path:
            require(isinstance(doc, dict) and doc.get("version") == "0.2.3",
                    "expected BDP 0.2.3")
            require(isinstance(doc.get("links"), dict)
                    and doc["links"].get("serviceMeta") == root + CAPS,
                    "wrong serviceMeta mount")
        if point:
            require(isinstance(doc, dict) and isinstance(doc.get("id"), dict)
                    and doc["id"].get("id") == CAPS, "wrong capabilities ID")
        if kind:
            points = {i: point_read(root, i) for i in expected[kind]}
            titles = member_titles(root, points)
        if listing:
            require(isinstance(doc, list) and len(doc) == 1, "expected one List item")
            same(read(root, path, None, JSON), doc, "List default")
            read(root, path, MARKDOWN, None)
        else:
            for accept in (None, MARKDOWN):
                text = read(root, path, accept, MARKDOWN, point=point)
                if not point:
                    targets = ([root + path_for(i) for i in expected[kind]] if kind else
                               [root + CAPS, root + "-/types", root + "-/operations"])
                    markdown(root, path, text, targets, titles if kind else None)
        lines = read(root, path, LINES, LINES if listing or kind else None)
        if listing:
            same(lines, doc, "List JSONL")
        if kind:
            for media, rows in ((JSON, doc), ("*/*", wildcard), (LINES, lines)):
                require(isinstance(rows, list), f"{kind}: expected collection")
                remaining = points.copy()
                for row in rows:
                    ref = row.get("id") if isinstance(row, dict) else None
                    identifier = ref.get("id") if isinstance(ref, dict) else None
                    require(isinstance(identifier, str) and identifier in remaining,
                            f"{kind} {media}: unexpected or duplicate ID")
                    same(row, remaining.pop(identifier), f"{kind} {media} {identifier}")
                require(not remaining, f"{kind} {media}: missing visible ID")
    if sample is not None:
        select = {"select": json.dumps({"include": ["/body/title"]})}
        point_read(root, sample)
        point_read(root, sample, select)
        read(root, path_for(sample), MARKDOWN, MARKDOWN, point=True)
        if revision is not None:
            point_read(root, sample, {"revision": revision})
            point_read(root, sample, {"revision": revision, **select})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=scope)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--sample", help="visible live resource ID for additional point checks")
    parser.add_argument("--revision", help="known retained revision of the sample")
    args = parser.parse_args()
    try:
        check(args.root, decode(args.inventory.read_bytes()),
              sample=args.sample, revision=args.revision)
    except Failure as error:
        print("FAIL", error)
        return 1
    except (Incomplete, OSError, http.client.HTTPException, ValueError) as error:
        print("INCOMPLETE", error)
        return 2
    print("PASS discovery media and member links",
          "selected" if args.sample else "selection untested",
          "pinned" if args.revision else "pins untested")
    return 0


if __name__ == "__main__":
    sys.exit(main())
