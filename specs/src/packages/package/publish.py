"""Publish this draft's root module. Requires PyYAML 6.0.5 and Lumen 93fb35f.

python3 publish.py /path/to/lumen [--check]

This example handles the types in the Package manifest only. Consumers of
the resulting Markdown and bundle do not need the source compiler.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "published"
FENCE = re.compile(r"^(`{3,})([^`\n]*)\n(.*?)^\1[ \t]*$", re.M | re.S)
# Source arm identifiers and descriptor tags differ for these two unions.
TAGS = {
    "BeadSchema": {
        "Scalar": "scalar", "Any": "any", "Literal": "literal",
        "Record": "record", "DU": "d-u", "Union": "union", "Array": "array",
        "Set": "set", "Ref": "ref", "JsonType": "json-type",
    },
    "JsonSchemaSource": {"Inline": "inline", "Url": "url"},
}
SUMMARY = {
    "LocalName": "A single name segment matching `^[A-Za-z][A-Za-z0-9_-]*$`.",
    "TypeRef": "A type path resolved relative to its defining authority.",
    "Markdown": "A string containing Markdown prose.",
    "Bead": "The root of the bead type hierarchy.",
    "Content": "The base description for content resources.",
    "BeadType": "A descriptor for a bead body, its ancestry and its presentation.",
    "BeadSchema": "The recursive language of value descriptions.",
    "JsonSchemaSource": "An inline schema or a URL identifying one.",
    "PackageMember": "The identity and documentation common to installed members.",
    "Operation": "The signature and guarantees of a callable resource.",
    "Signature": "The input declarations, possible results and return annotations.",
    "ParameterDeclaration": "One named input, including its schema and presence rule.",
    "Package": "The installed bindings for one package version.",
    "AbsoluteUri": "A URI with a scheme.",
    "BdpScope": "An absolute URI identifying a BDP scope.",
    "Scope": "The context that determines how to interpret an ID.",
    "ResourceId": "A resource identifier with optional scope and revision.",
    "ResourceRef": "A reference expressed as a ResourceId.",
    "Rev": "An opaque revision string.",
    "Metadata": "An open record of annotations with JSON values.",
    "Authority": "A resource reference identifying a defining authority.",
    "integer": "A number with no fractional part.",
    "PathString": "A string representing a path.",
    "SemVer": "A semantic version string.",
    "Duration": "An ISO 8601 duration with uppercase designators, such as `PT15M`.",
    "TransferFormat": "One of `json`, `jsonl` or `sse`.",
    "LocalNode": "The operators available without traversing an edge.",
    "BeadExpression": "An expression restricted to one bead.",
    "Traversal": "A step to a neighbor along a relationship.",
    "GraphExpression": "An expression that permits traversal in child positions.",
}


def keyed(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise ValueError(f"duplicate name {key}")
        result[key] = value
    return result


def annotations(node):
    result = {}
    if node.get("optional"):
        result["optional"] = True
    if node.get("modifier"):
        result["access"] = node["modifier"]
    if node.get("default") is not None:
        raise ValueError("unexpected default in Package vocabulary")
    if node.get("metadata"):
        # Omit empty parser slots, preserving nulls in arbitrary tool data.
        result["$metadata"] = {
            k: v for k, v in node["metadata"].items()
            if v is not None or k not in ("title", "description")
        }
        # Keep source annotations while exposing validation constraints to readers.
        for key, value in result["$metadata"].get("jsonschema", {}).items():
            if (key, value) == ("type", "integer"):
                result["multipleOf"] = 1
            elif key in {"pattern", "format", "minItems", "uniqueItems"}:
                result[key] = value
            else:
                raise ValueError(f"unexpected constraint {key}")
    return result


def record(node):
    result = {"properties": keyed(
        (f["name"], schema(f["type"]) | annotations(f)) for f in node["fields"]
    )}
    if node["additionalFields"]:
        result["additionalProperties"] = schema(node["additionalFields"])
    return result


def schema(tree, owner=None):
    (kind, node), = tree.items()
    if kind in ("TypeRef", "TypeApplication"):
        result = {"type": ".".join(node["name"]["path"])}
        if kind == "TypeApplication":
            result["arguments"] = [schema(arg) for arg in node["arguments"]]
        return result
    if kind == "LiteralType":
        return {"const": node["value"]}
    if kind == "ArrayType":
        return {"type": "array", "items": schema(node["element"])}
    if kind == "RecordType":
        return record(node)
    if kind != "UnionType" or any(node.get("optionMetadata") or []):
        raise ValueError(f"unsupported shape in {owner}: {kind}")
    options = [schema(option) for option in node["options"]]
    if not all("const" in opt.get("properties", {}).get("kind", {}) for opt in options):
        return {"anyOf": options}
    arms = []
    for option in options:
        name = option["properties"].pop("kind")["const"]
        tag = TAGS[owner][name] if owner in TAGS else name
        arms.append((tag, option))
    return {"arms": keyed(arms)}


def lower(declarations):
    # Resolve ancestry before classifying declarations, irrespective of file order.
    beads = {"Bead"}
    result = {}
    for name, node in declarations.items():
        item = annotations(node)
        if node["parameters"]:
            item["typeParameters"] = keyed((a["name"], {}) for a in node["parameters"])
        if node["body"]:
            if node["conformance"]:
                parent, = node["conformance"]
                item["refines"] = schema(parent)["type"]
            item.update(record(node["body"]))
        else:
            target, = node["conformance"]
            item.update(schema(target, name))
        result[name] = item
    while more := {n for n, v in result.items() if v.get("refines") in beads} - beads:
        beads.update(more)
    return {n: ("beadTypes" if n in beads else "beadSchemas", v)
            for n, v in result.items()}


def dump(value):
    return yaml.safe_dump(value, sort_keys=False, width=100, allow_unicode=True)


def render(source, entries):
    def section(name):
        group, value = entries[name]
        text = f"### {name}\n\n{SUMMARY[name]}"
        if value.get("properties") or "arms" in value or "arguments" in value or name == "GraphExpression":
            text += "\n\n```yaml\n" + dump({group: {name: value}}) + "```"
        return text

    def block(match):
        if match[2] != "lumen!":
            return match[0]
        return "\n\n".join(section(name) for name in re.findall(r"^type (\w+)", match[3], re.M))

    # A chapter's editorial front matter belongs to its source file.
    if source.startswith("---\n"):
        _, _, source = source.split("---\n", 2)
        source = source.lstrip("\n")
    text = FENCE.sub(block, source)
    # Only the first heading of each source is a chapter title.
    text = re.sub(r"^# ", "## ", text, count=1)
    text = re.sub(r"\]\((?:distribution|package)\.lumen\.md#", "](#", text)
    return text.replace("](../", "](../../").replace(
        "](distribution.lumen.md)", "](#publishing-a-package)"
    ).replace("](package.lumen.md)", "](../package.lumen.md)").replace(
        "](published/package.package.md)", "](#package-vocabulary)"
    )


def verify(markdown, bundle, entries):
    def contract(text):
        start, front, _ = text.split("---\n", 2)
        if start:
            raise ValueError("expected leading YAML")
        return yaml.safe_load(front)

    if contract(markdown) != yaml.safe_load(bundle) or contract(FENCE.sub("", markdown)) != contract(markdown):
        raise ValueError("bundle or fence removal changed the contract")
    headings = re.findall(r"^#+ (.+)$", FENCE.sub("", markdown), re.M)
    for name in entries:
        if headings.count(name) != 1 or sum(h.casefold() == name.casefold() for h in headings) != 1:
            raise ValueError(f"missing or ambiguous heading for {name}")
    # The publishing chapter contains partial fragments and a separate ticket package.
    examples = markdown.split("\n## Publishing a package\n")[0]
    for block in FENCE.finditer(examples):
        if block[2] != "yaml":
            continue
        heading = re.findall(r"^### (.+)$", markdown[:block.start()], re.M)[-1]
        group, value = entries[heading]
        if yaml.safe_load(block[3]) != {group: {heading: value}}:
            raise ValueError(f"illustration drift for {heading}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lumen")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = ROOT / "package.lumen.md"
    _, front, primary = root.read_text().split("---\n", 2)
    manifest = yaml.safe_load(front)
    files = [root] + [ROOT / f for f in manifest["files"]]
    declarations = []
    for path in files:
        ast = json.loads(subprocess.check_output([args.lumen, "parse", path, "--json"]))
        for item in ast["items"]:
            if "Declaration" in item:
                node = item["Declaration"]["TypeDeclaration"]
                declarations.append((node["name"], node))
    entries = lower(keyed(declarations))
    doc = {k: manifest[k] for k in ("package", "version")}
    for name, (group, value) in entries.items():
        doc.setdefault(group, {})[name] = value
    bundle = dump(doc)
    intro = """# Package vocabulary

**Working draft** · [YAML bundle](package.yaml) · [Declaration index](#declaration-index)

Use this document to interpret installed types and operations. The front
matter contains the complete structured contract. The examples below
show individual declarations alongside their requirements.

## Declaration index
"""
    index = "\n".join(f"- [{name}](#{name.lower()})" for name in entries)
    parts = [intro + "\n" + index, render(primary[primary.index("## Identity"):], entries)]
    parts.extend(render(path.read_text(), entries) for path in files[1:])
    markdown = "---\n" + bundle + "---\n\n" + "\n\n".join(s.strip() for s in parts) + "\n"
    verify(markdown, bundle, entries)
    if not args.check:
        OUTPUT.mkdir(exist_ok=True)
    for name, content in (("package.package.md", markdown), ("package.yaml", bundle)):
        path = OUTPUT / name
        if args.check:
            if path.read_text() != content:
                raise SystemExit(f"stale output: {path}")
        else:
            path.write_text(content)
    print(f"{len(entries)} declarations, {len(doc['beadTypes'])} bead types")


if __name__ == "__main__":
    main()
