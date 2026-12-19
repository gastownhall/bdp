"""Publish the authored Model, Core and Stdlib chapters beside the bound package data."""
import json
import re


def literal(value):
    return json.dumps(value, ensure_ascii=False)


def describe(node):
    return node.get("$metadata", {}).get("description", "")


def expression(node):
    """Render the type expression without folding optionality into nullability."""
    if "const" in node:
        return literal(node["const"])
    if "anyOf" in node:
        return " | ".join(map(expression, node["anyOf"]))
    if "properties" in node:
        fields = [name + ("?" if v.get("optional") else "") + ": " + expression(v)
                  for name, v in node["properties"].items()]
        if "additionalProperties" in node:
            fields.append("...: " + expression(node["additionalProperties"]))
        return "{ " + ", ".join(fields) + " }" if fields else "{}"
    if node["type"] == "stream":
        return "stream<" + expression(node["items"]) + ">"
    if node["type"] == "sequence":
        return "seq<" + expression(node["items"]) + ">"
    if node["type"] == "array":
        return "[" + expression(node["items"]) + "]"
    name = node["type"].split(".")[-1]
    args = node.get("arguments")
    return name + ("<" + ", ".join(map(expression, args)) + ">" if args else "")


def table(title, rows):
    keys = [k for k in rows[0] if any(row[k] for row in rows)]
    def line(values):
        return "| " + " | ".join(v.replace("|", r"\|").replace("\n", " ") or "—"
                                   for v in values) + " |"
    return "\n".join([f"**{title}**", "", line(keys), line(["---"] * len(keys)),
                      *(line(row[k] for k in keys) for row in rows)])


def tables(item, links):
    def display(field):
        value = expression(field)
        # Only link type names, never strings inside enum literals.
        names = re.findall(r'\b[A-Za-z_]\w*\b', re.sub(r'"[^"]*"', "", value))
        refs = list(dict.fromkeys(n for n in names if n in links))
        if refs == [value]:
            return f"[`{value}`]({links[value]})"
        suffix = ", ".join(f"[{n}]({links[n]})" for n in refs)
        return f"`{value}`" + (f" ({suffix})" if suffix else "")

    def fields(title, members):
        rows = [{"Name": f"`{name}`", "Type": display(v),
                 "Presence": "Optional" if v.get("optional") else "Required",
                 "Default": "`" + literal(v["default"]) + "`" if "default" in v else "",
                 "Access": v.get("access", ""), "Description": describe(v)}
                for name, v in members.items()]
        return table(title, rows) if rows else f"**{title}**\n\nNone."

    if "parameters" in item:
        yield fields("Parameters", item["parameters"])
        yield table("Returns", [{"Type": display(item["success"]),
                                 "Description": describe(item.get("returns", {}))}])
    elif item.get("properties"):
        yield fields("Fields", item["properties"])
    elif "arms" in item:
        yield table("Alternatives", [{"Kind": f"`{name}`", "Payload": display(arm),
                                      "Description": describe(arm)}
                                     for name, arm in item["arms"].items()])
    elif "anyOf" in item:
        yield table("Alternatives", [{"Value": display(v), "Description": describe(v)}
                                     for v in item["anyOf"]])


def publish(root, name, docs):
    members = {**docs[name].get("beadTypes", {}), **docs[name]["beadSchemas"],
               **docs[name].get("operations", {})}
    links = {symbol: ("" if pkg == name else f"{pkg}.package.md") + "#" + symbol.lower()
             for pkg, doc in docs.items() for group in ("beadTypes", "beadSchemas")
             for symbol in doc.get(group, {})}
    seen = set()

    def render(match):
        block = match[1]
        if block.strip() == "using model":
            return ""
        names = re.findall(r"^(?:(?:abstract|readonly) )?(?:operation|type) (\w+)", block, re.M)
        if len(names) != 1 or names[0] in seen:
            raise ValueError(f"expected one unique declaration per fence: {names}")
        key, = names
        seen.add(key)
        return "\n\n".join([f"```lumen\n{block}```", *tables(members[key], links)])

    def chapter(stem):
        path = root / "specs/src/packages" / name / (stem + ".lumen.md")
        text = path.read_text().split("---\n", 2)[2].strip()
        text = re.sub(r"^```lumen!\n(.*?)^```$", render, text, flags=re.M | re.S)
        for src, dest in (("../../protocol.lumen.md", "protocol.lumen.md"),
                          ("../model/model.lumen.md", "model.package.md"),
                          ("../core/core.lumen.md", "core.package.md"),
                          ("wire.lumen.md", "#core-wire-formats"),
                          ("core.lumen.md", "#core")):
            text = text.replace("](" + src, "](" + dest)
        if name == "model":
            for file, anchor in (("model", "model"), ("distribution", "publishing-a-package"),
                                 ("values", "shared-values"), ("expressions", "expressions-over-beads-and-graphs")):
                text = text.replace("](" + file + ".lumen.md#", "](#")
                text = text.replace("](" + file + ".lumen.md)", "](#" + anchor + ")")
        return re.sub(r"\n{3,}", "\n\n", text)

    text = chapter(name)
    if name == "model":
        for stem in ("values", "expressions", "distribution"):
            text += "\n\n" + chapter(stem)
    if name == "core":
        text += "\n\n" + chapter("wire")
    if seen != set(members):
        raise ValueError(f"unpublished declarations: {set(members) - seen}")
    return text + "\n"
