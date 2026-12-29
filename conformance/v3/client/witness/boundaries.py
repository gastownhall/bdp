"""Additional declaration-driven controls, separate from the frozen CI sample."""

from dataclasses import replace

from .generated import Case, JSON, TEXT, TYPES, compact, validator


def extra(add, operations, cases):
    # Mutate both input and the peer's typed result. Keep the request oracle
    # independent of stdout, even for empty collections and false values.
    indexed = {c.name: c for c in cases}
    boundaries = {
        "text": ["", "00", "false", "λ\t\n😀", "/a+b%20", "--help"],
        "integer": [-9007199254740991, -1, 0, 9007199254740991],
        "number": [-0.25, 0, 1.25, 1e-12],
        "bool": [True, False],
        "bytes": ["", "AA==", "/w==", "AAH/"],
        "tags": [[], [""], ["a,b", 'c"d', "λ"]],
        "grid": [[], [[]], [["0", "false"], [""]]],
        "record": [dict(enabled=True, count=-1), dict(enabled=False, count=0)],
        "union": [0, "0", "false"],
        "set": [[], [""], ["a", "b"]],
        "literal": ["ok"],
        "reference": [dict(id="a+b"), dict(id="a b", rev="r1")],
        "any": [None, 0, False, {}, [], {"a/b": {"~": [True, 0, "0", None]}}],
    }
    assert set(boundaries) == set(TYPES)
    for label, values in boundaries.items():
        c = indexed[label + ".literal"]
        key = next(iter(c.arguments))
        for i, value in enumerate(values):
            yield replace(
                c,
                name=f"{label}.boundary{i}",
                argv=c.argv[:-1] + [key + "=" + compact(value)],
                arguments={key: value},
                value=value,
            )
    target, words = add(
        "forms",
        [
            ("title", TEXT, True),
            ("description", TEXT, True),
            ("labels", dict(kind="array", element=TEXT), True),
        ],
    )
    params = operations[-1]["body"]["signature"]["parameters"]
    hints = [
        dict(positional=0, flag="title"),
        dict(flag="description", aliases=["body"], short="d", source=dict(file="body-file")),
        dict(flag="labels"),
    ]
    for param, hint in zip(params, hints):
        param["metadata"] = {"extern.cli": hint}
    validator("core.rep__model.Operation").validate(operations[-1])
    args = dict(title="example", description="white space λ", labels=["a", "b,c", 'd"e'])
    for flag in ("--description", "--body", "-d", "--body-file"):
        family = "forms" + flag.lstrip("-")
        operand = ["body fixture.txt" if flag == "--body-file" else args["description"]]
        tail = ["--labels", "a", "--labels", '"b,c","d""e"']
        for key, title in [("typed", ["--title", "example"]), ("position", ["example"])]:
            yield Case(
                family + "." + key,
                JSON + words + title + [flag, *operand, *tail],
                target,
                args,
                args,
            )
        yield Case(family + ".missing", JSON + words + ["--title", "example", *tail, flag], exit=1)
        yield Case(
            family + ".csv",
            JSON + words + ["example", flag, *operand, "--labels", '"unclosed'],
            exit=1,
        )
        yield Case(family + ".title", JSON + words + [flag, *operand, *tail, "--title"], exit=1)
    yield Case(
        "array.invalid-related",
        JSON + [words[0], "check", "related", "--related", '"unfinished'],
        exit=1,
    )
    for i, old in enumerate(["--output-mode", "--kind"]):
        c = indexed["text.typed"]
        yield Case("text.retired" + str(i), c.argv + [old, "json"], exit=1)


def core(seed):
    from .modifiers import modifiers
    from .core_peer import lifecycle

    for explicit in (False, True):
        prefix = ["core"] if explicit else []
        name = "modifier." + ("core." if explicit else "")
        for verb in ("show", "update", "delete"):
            flags = ["--target", "item"]
            args = dict(target=dict(id="item"))
            if verb == "update":
                flags += ["--properties", '{"count":0}']
                args["body"] = dict(kind="merge", value=dict(count=0))
            if verb == "delete":
                flags += ["--dry-run=true"]
                args["dryRun"] = True
            direct = verb == "show" and not explicit
            c = Case(
                name + verb + ".named",
                JSON + prefix + [verb, *flags],
                "item" if direct else "sys/packages/core/" + verb,
                args,
                next(lifecycle()).value if verb == "show" else None,
                method="GET" if direct else "POST",
                profile="modifiers",
            )
            yield c
            yield Case(
                name + verb + ".both",
                JSON + prefix + [verb, "item", *flags],
                exit=1,
                profile=c.profile,
            )
        c = next(
            x
            for x in modifiers()
            if x.name.startswith(name + "list.") and x.target and "--include-system" in x.argv
        )
        yield Case(name + "list.repeated", c.argv + ["--include-system"], exit=1, profile=c.profile)
        yield Case(name + "list.limit", c.argv[:-1], exit=1, profile=c.profile)
        yield Case(
            name + "list.authority",
            JSON + prefix + ["list", "--type", "Bug", "--authority"],
            exit=1,
            profile="declared",
        )
        for flag, bad in [("--priority-at-least", "NaN"), ("--active", "perhaps")]:
            yield Case(
                name + "list.invalid-" + flag[2:],
                JSON + prefix + ["list", "--type", "Note", flag, bad],
                exit=1,
                profile="declared",
            )
        for field in ("properties", "metadata"):
            flag = "--patch-" + field
            patch = '[{"op":"add","path":"/k","value":0}]'
            yield Case(
                name + "update.repeat-" + field,
                JSON + prefix + ["update", "item", flag, patch, flag, patch],
                exit=1,
                profile="modifiers",
            )
        # Both hostile inputs end with a potential commit. Seed each with
        # real working guards so an accidental last-wins parser can mutate.
        from .core_peer import vectors

        commit = next(
            c
            for c in vectors(seed)
            if c.name == "core-vector." + ("core." if explicit else "") + "delete.commit"
        )
        for suffix, flags in [
            ("repeat-dry", ["--dry-run=true", "--dry-run=false"]),
            ("numeric", ["--dry-run=0"]),
            ("repeat-cascade", ["--dry-run=false", "--cascade=true"]),
        ]:
            pos = commit.argv.index("--dry-run=false")
            yield Case(
                name + "delete." + suffix,
                commit.argv[:pos] + flags + commit.argv[pos + 1 :],
                exit=1,
                profile="guard",
            )
