"""Additional declaration-driven controls, separate from the frozen CI sample."""

from dataclasses import replace
import re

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
    for row in operations:
        label = row["body"]["memberName"].split("/")[-1]
        words = row["metadata"]["bdp.cli.paths"][0]["words"]
        if label.startswith("encoded"):
            yield Case(
                "address." + label,
                JSON + words + ["--text", "λ"],
                row["id"]["id"],
                {"text": "λ"},
                label,
            )
        elif label == "convert":
            yield Case(
                "argument.convert",
                JSON + words + ["--payload", '{"typed":true}'],
                row["id"]["id"],
                dict(payload=dict(typed=True)),
                {"ok": True},
            )
    address, cmd = add("swatch", [("favoriteColor", TEXT, True)], TEXT)
    yield Case(
        "text.swatch",
        JSON + cmd + ["--favorite-color", "teal"],
        address,
        dict(favoriteColor="teal"),
        "teal",
    )
    # Cross every subset, including the empty and full optional populations.
    from .generated import scalar

    target, words = add(
        "mix",
        [
            ("subject", TEXT, True),
            ("depth", scalar("integer"), True),
            ("active", scalar("bool"), False),
            ("ratio", scalar("number"), False),
            ("items", dict(kind="array", element=TEXT), False),
            ("memo", TEXT, False),
        ],
    )
    mandatory = ["--subject", "item", "--depth", "0"]
    opts = [
        ("active", False, ["--active=false"]),
        ("ratio", -0.125, ["--ratio", "-0.125"]),
        ("items", ["a,b", "c"], ["--items", '"a,b",c']),
        ("memo", "", ["--memo="]),
    ]
    for mask in range(1 << len(opts)):
        args = {"subject": "item", "depth": 0}
        argv = words + mandatory
        for i, (key, val, flags) in enumerate(opts):
            if mask & (1 << i):
                args[key] = val
                argv += flags
        argv = argv + JSON if mask % 2 else JSON + argv
        yield Case(
            "mix." + ("typed" if not mask else str(mask)),
            argv,
            target,
            args,
            {"returned": mask, "empty": [], "flag": False},
        )
    for i, flags in enumerate(
        [mandatory[:2], mandatory[2:], mandatory + ["--unknown"], mandatory + ["--ratio", "NaN"]]
    ):
        yield Case(f"mix.invalid{i}", JSON + words + flags, exit=1)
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
    yield Case(
        "formsdescription.omit-title",
        JSON + words + ["--description", args["description"], *tail],
        exit=1,
    )
    yield Case("formsdescription.omit-body", JSON + words + ["--title", "example", *tail], exit=1)
    yield Case(
        "formsdescription.omit-labels",
        JSON + words + ["--title", "example", "--description", args["description"]],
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


def spellings(param):
    name = param["name"]
    hints = param.get("metadata", {}).get("extern.cli", {})
    flags = []
    if "flag" in hints or ("positional" not in hints and "source" not in hints):
        flags.append("--" + hints.get("flag", re.sub(r"([A-Z])", r"-\1", name).lower()))
    flags.extend("--" + x for x in hints.get("aliases", []))
    if "short" in hints:
        flags.append("-" + hints["short"])
    if "file" in hints.get("source", {}):
        flags.append("--" + hints["source"]["file"])
    return flags


def check_help(case, text):
    """Match one anchored entry per child, or the supplied operation and parameter help."""
    if len(case.argv) < 4:
        prefix = case.argv[:-1]
        for word in case.help:
            path = r"\s+".join(map(re.escape, [*prefix, word]))
            pattern = re.compile(
                r"^\s*(?:[-*]\s+)?(?:(?:bdp?|\S+/bdp?)\s+)?(?:"
                + path
                + "|"
                + re.escape(word)
                + r")(?=\s|$|:)"
            )
            entries = [
                line[m.end() :].strip(" \t:-–—")
                for line in text.splitlines()
                if (m := pattern.match(line))
            ]
            if len(entries) != 1 or not entries[0]:
                return False
        return True
    normalized = " ".join(text.split())
    for token in case.help:
        if not re.search(r"(?<![\w-])" + re.escape(token) + r"(?![\w-])", normalized):
            return False
    return True


def sweep(operations, cases):
    """Independently walk the public paths and each reachable flag spelling."""
    from .reflected import PATHS

    binding = operations[0]["metadata"][PATHS][0]["words"][0]
    yield Case("sweep-root.help", ["--help"], help=(binding,))
    yield Case("sweep-package.help", [binding, "--help"], help=("check",))
    yield Case(
        "sweep-group.help",
        [binding, "check", "--help"],
        help=tuple(o["body"]["memberName"].split("/")[-1] for o in operations),
    )
    for row in operations:
        words = row["metadata"][PATHS][0]["words"]
        target = row["id"]["id"]
        label = words[-1]
        expected = [row["body"]["about"], label]
        for param in row["body"]["signature"]["parameters"]:
            if not param.get("metadata", {}).get("extern.cli", {}).get("hidden"):
                expected.extend([param["about"], *spellings(param)])
        if label not in TYPES:
            yield Case(
                f"sweep-{label}.help", words + ["--help"], help=tuple(expected), profile="leaf"
            )
        else:
            next(c for c in cases if c.name == label + ".help").help = tuple(expected)
        for ordinal, param in enumerate(row["body"]["signature"]["parameters"]):
            name = param["name"]
            flags = spellings(param)
            for index, flag in enumerate(flags):
                # Pick the shortest explicitly projected success, never a generic Call.
                matches = [
                    c
                    for c in cases
                    if c.target == target
                    and c.argv[: 2 + len(words)] == JSON + words
                    and c.exit == 0
                    and any(t.partition("=")[0] == flag for t in c.argv)
                ]
                if not matches:
                    matches = [
                        c
                        for c in cases
                        if c.target == target
                        and c.argv[: len(words)] == words
                        and c.exit == 0
                        and any(t.partition("=")[0] == flag for t in c.argv)
                    ]
                if not matches:
                    raise ValueError(f"No positive for {label} {flag}")
                choice = min(matches, key=lambda c: len(c.argv))
                root = f"sweep-{label}-{ordinal}-{index}"
                argv = choice.argv
                if argv[-2:] == JSON:
                    argv = JSON + argv[:-2]
                site = dict(target=target, flag=flag, parameter=name, words=words)
                yield replace(choice, name=root + ".typed", argv=argv, site=site)
                # A separate recognized flag cannot supply an operand. Boolean
                # flags instead get an explicitly invalid value.
                pos = next(i for i, a in enumerate(argv) if a.partition("=")[0] == flag)
                if param["type"] == {"kind": "scalar", "of": "bool"}:
                    bad = argv[:pos] + [flag + "=invalid"] + argv[pos + 1 :]
                else:
                    if "=" in argv[pos]:
                        bad = argv[:pos] + [flag] + argv[pos + 1 :]
                    else:
                        bad = argv[:pos] + [flag] + argv[pos + 2 :]
                yield Case(root + ".invalid", bad, exit=1, site=site)
