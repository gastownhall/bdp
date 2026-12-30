"""Independent edit vectors. The server applies the received edit to a fresh row."""

from copy import deepcopy

from .generated import Case, JSON, compact


def modifiers():
    obj = {"a/b": False, "n": 0, "nested": [None, True]}
    for prefix in ([], ["core"]):

        def case(verb, name, flags, args=None, value=None):
            label = ".".join(["modifier", *prefix, verb, name])
            return Case(
                label,
                JSON + prefix + [verb] + flags,
                "sys/packages/core/" + verb if args is not None else "",
                args or {},
                value,
                exit=1 if args is None else 0,
                profile="modifiers",
            )

        init = ["--type", "Note"]
        for flag in ["--properties", "--body"]:
            yield case(
                "create",
                flag[2:],
                init + [flag, compact(obj), "--metadata", '{"k":false}'],
                dict(type="Note", body=obj, metadata={"k": False}),
            )
        yield case(
            "create",
            "set",
            init + ["--set-property", "title=hello", "--set-metadata", "key=value"],
            dict(type="Note", body={"title": "hello"}, metadata={"key": "value"}),
        )
        for i, flags in enumerate(
            [
                ["--properties", "{}", "--body", "{}"],
                ["--body", "{}", "--properties", "{}"],
                ["--body", "{}", "--set-property", "title=hi"],
                ["--body", "[]"],
                ["--body", "null"],
                ["--replace-properties", "{}"],
                ["--patch-metadata", "[]"],
                ["--unset-property", "title"],
                ["--metadata", '{"a":1}', "--set-metadata", "a=value"],
                ["--type", "--include"],
            ]
        ):
            yield case("create", f"bad{i}", init + flags)
        for doc, plural, single, key in [
            ("body", "properties", "property", "title"),
            ("metadata", "metadata", "metadata", "a/b"),
        ]:
            path = "/" + key.replace("/", "~1")
            remove = [dict(op="remove", path=path)]
            for name, flags, edit in [
                ("merge", ["--" + plural, compact(obj)], dict(kind="merge", value=obj)),
                ("replace", ["--replace-" + plural, compact(obj)], dict(kind="replace", value=obj)),
                (
                    "set",
                    ["--set-" + single, "key=hello", "--set-" + single, "another=value"],
                    dict(kind="merge", value=dict(key="hello", another="value")),
                ),
                ("unset", ["--unset-" + single, key], dict(kind="jsonpatch", operations=remove)),
                (
                    "patch",
                    ["--patch-" + plural, compact(remove)],
                    dict(kind="jsonpatch", operations=remove),
                ),
            ]:
                yield case(
                    "update",
                    doc + "." + name,
                    ["item", *flags],
                    {"target": {"id": "item"}, doc: edit},
                )
            for i, flags in enumerate(
                [
                    ["--replace-" + plural, "{}", "--set-" + single, "k=v"],
                    ["--patch-" + plural, "[]", "--unset-" + single, key],
                    ["--set-" + single, "k=v", "--set-" + single, "k=v"],
                    ["--" + plural, '{"k":0}', "--unset-" + single, "k"],
                ]
            ):
                yield case("update", doc + ".bad" + str(i), ["item", *flags])
        yield case(
            "update",
            "atomic",
            ["item", "--properties", "{}", "--unset-metadata", "a/b", "--if-revision", "r7"],
            dict(
                target=dict(id="item"),
                body=dict(kind="merge", value={}),
                metadata=dict(kind="jsonpatch", operations=remove),
                ifRevision="r7",
            ),
        )
        for verb in ["update", "delete"]:
            yield case(
                verb,
                "duplicate",
                ["item", "--if-revision", "r7", "--if-revision", "r7"]
                + (["--properties", "{}"] if verb == "update" else []),
            )
        yield case(
            "list",
            "system",
            ["--include-system", "--limit", "2"],
            dict(includeSystem=True, limit=2),
            ["item"],
        )


def apply(row, args):
    result = deepcopy(row)
    if args["target"] != {"id": "item"}:
        raise ValueError("target")
    for name in ("body", "metadata"):
        if name not in args:
            continue
        edit = args[name]
        if edit["kind"] == "merge":
            result[name].update(edit["value"])
        elif edit["kind"] == "replace":
            result[name] = edit["value"]
        elif edit["kind"] == "jsonpatch":
            for step in edit["operations"]:
                if step["op"] != "remove":
                    raise ValueError("unexpected patch")
                del result[name][step["path"][1:].replace("~1", "/").replace("~0", "~")]
        else:
            raise ValueError("unexpected edit")
    result["id"]["rev"] = "r8"
    return result
