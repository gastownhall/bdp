"""Check normalized observations from one disposable Core CLI fixture offline."""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote


def require(condition, message):
    if not condition:
        raise ValueError(message)


def distinct(*values):
    require(all(isinstance(v, str) and v.strip() for v in values)
            and len(set(values)) == len(values), "expected distinct nonempty revisions")


def encode(value):
    # Do not let Python equality confuse a flag with 0 or 1.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def inventory(mount, paths, pins, observed=None):
    """Only fixture inputs and newly allocated revisions can vary between runs."""
    first, second = pins
    distinct(first, second, "absent")
    cases = {}

    def record(name, argv, requests, code, emitted, **state):
        cases[name] = dict(argv=argv, requests=requests, exit=code, emitted=emitted, **state)

    def post(verb, arguments, status):
        return dict(method="POST", path=mount + paths[verb] + "/-/call",
                    arguments=arguments, ifMatch=[], status=status)

    def read(target, rev=None, status=200):
        suffix = "" if rev is None else "?revision=" + quote(rev, safe="")
        request = dict(method="GET", path=mount + "/" + target + suffix, status=status)
        result = dict(id=target, rev=rev) if status == 200 else dict(problem=status)
        return request, result

    def show(name, args, reads, code):
        record("show." + name, ["show", *args], [r for r, _ in reads], code,
               [out for _, out in reads])

    a, b = "item@" + first, "item@" + second
    one, two = read("item", first), read("item", second)
    missing, retired = read("missing", status=404), read("retired", status=410)
    show("pins", [a, b, a], [one, two, one], 0)
    show("flag", ["--target", a], [one], 0)
    show("object", ["--target", encode(dict(id="item", rev=second))], [two], 0)
    show("missing", ["missing"], [missing], 4)
    show("retired", ["retired"], [retired], 4)
    show("conflict", [a, "--target", b], [], 1)
    # Section 10 has no separate aggregation rule for a mixed result.
    mixed = 4 if observed is None else observed["show.mixed"]["exit"]
    require(type(mixed) is int and 0 <= mixed <= 255, "missing mixed Show exit")
    show("mixed", [a, "missing", b, "item@absent", "retired", a],
         [one, missing, two, read("item", "absent", 404), retired, one], mixed)
    record("echo", ["echo", "--target", a], [post("echo", dict(target=a), 200)], 0, [a])

    edit = dict(kind="merge", value=dict(title="Changed"))
    for verb in ("update", "delete"):
        deleting = verb == "delete"
        variants = ["omitted", "current", "stale", "stale-current", "current-stale", "same"]
        if deleting:
            variants += ["default", "preview"]
        for variant in variants:
            name = verb + "." + variant
            row = None if observed is None else observed[name]
            stale = "r0" if row is None else row["previousRev"]
            current = "r1" if row is None else row["before"]["rev"]
            distinct(stale, current)
            before = dict(id="item", status=200, rev=current, body=dict(title="Initial"))
            after = before.copy()
            guards = {"current": [current], "stale": [stale],
                      "stale-current": [stale, current], "current-stale": [current, stale],
                      "same": [current, current]}.get(variant, [])
            argv = [verb, "item"] if guards else [verb, "--target", "item"]
            args = dict(target=dict(id="item"))
            preview = variant in ("default", "preview")
            if deleting:
                args["dryRun"] = preview
                if variant != "default":
                    argv.append("--dry-run=" + str(preview).lower())
            else:
                args["body"] = edit
                argv.extend(["--body", encode(edit)])
            for guard in guards:
                argv.extend(["--if-revision", guard])
            if len(guards) == 1:
                args["ifRevision"] = guards[0]

            if len(guards) > 1:
                requests, code, emitted = [], 1, []
            elif variant == "stale":
                requests, code = [post(verb, args, 412)], 4
                emitted = [dict(problem=412, kind="revision-mismatch")]
            else:
                requests, code = [post(verb, args, 200)], 0
                if not preview:
                    rev = "r2" if row is None else row["after"]["rev"]
                    distinct(stale, current, rev)
                    after.update(rev=rev, status=410 if deleting else 200,
                                 body=None if deleting else edit["value"])
                emitted = [dict(dryRun=preview)] if deleting else [dict(id="item", rev=rev)]
            record(name, argv, requests, code, emitted,
                   previousRev=stale, before=before, after=after)
    return cases


HINTS = {
    "show": {"target": {"positional": 0, "flag": "target"}},
    "update": {"target": {"positional": 0, "flag": "target"}, "ifRevision": {"flag": "if-revision"}},
    "delete": {"target": {"positional": 0, "flag": "target"}, "ifRevision": {"flag": "if-revision"},
               "dryRun": {"default": True}},
    "echo": {"target": {"flag": "target", "type": "string"}},
}


def example(mount=""):
    paths = {verb: "/actions/" + verb for verb in HINTS}
    pins = ["old@1", "new"]
    sample = dict(source="synthetic", client="example", provider="example", mount=mount,
                  paths=paths, hints=HINTS, pins=pins, cases=inventory(mount, paths, pins))
    return json.loads(encode(sample))


def check(data):
    require(data["source"] in ("synthetic", "captured"), "source")
    for key in ("client", "provider"):
        require(isinstance(data[key], str) and data[key].strip(), key)
    require(encode(data["hints"]) == encode(HINTS), "installed descriptor hints")
    mount, paths = data["mount"], data["paths"]
    require(isinstance(paths, dict), "path map")
    require(re.fullmatch(r"(/[\w-]+)*", mount), "mount")
    require(paths.keys() == HINTS.keys() and len(set(paths.values())) == len(paths)
            and all(re.fullmatch(r"(/[\w-]+)+", path) for path in paths.values()), "installed paths")
    require(isinstance(data["pins"], list) and len(data["pins"]) == 2, "two pins")
    require(all("-" not in path.split("/") for path in [mount, *paths.values()]),
            "reserved path segment")
    cases = data["cases"]
    require(isinstance(cases, dict), "case inventory")
    expected = inventory(mount, paths, data["pins"], cases)
    require(cases.keys() == expected.keys(), "case inventory")
    for name, fields in expected.items():
        row = cases[name]
        require(row.keys() == fields.keys(), name + " fields")
        for field, value in fields.items():
            require(encode(row[field]) == encode(value), name + " " + field)
    return (f"{data['source']} (self-reported), {len(cases)} rows consistent. "
            f"Mixed Show exit {cases['show.mixed']['exit']} for review. No coverage claim.")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate JSON key")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--example", action="store_true")
    mode.add_argument("--check", type=Path)
    args = parser.parse_args()
    if args.example:
        print(json.dumps(example(), indent=2))
        return
    try:
        print(check(json.loads(args.check.read_text(encoding="utf8"), object_pairs_hook=unique)))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
