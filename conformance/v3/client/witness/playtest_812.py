"""Opt-in, offline normalized vectors for playtest:8.1.1-1. No CLI execution."""
import json
from copy import deepcopy


def allocated(request, result):
    if type(result) is not str or "@" in result:
        return False
    if any(part in ("", ".", "..", "-") for part in result.split("/")):
        return False
    if request is None:
        return True
    value = request["value"]
    if request["kind"] == "exact":
        return result == value
    if request["kind"] != "prefix":
        raise ValueError("requestedId.kind")
    return result.startswith(value) and len(result) > len(value)


def compare(field, op, value):
    return dict(kind="compare", field=field.split("."), op=op, value=value)


def intrinsic(flags, query, result):
    request = dict(method="GET", operation="list", query=query, status=200)
    return dict(argv=["list", *flags], profile="intrinsic", requests=[request], exit=0, result=result)


def type_test(name, match="is-a", **qualification):
    return {"kind": "is-type", "type": dict(type=name, **qualification), "match": match}


def lookup_cases():
    """Independent lookup outcomes. The principal may see only the first Bug."""
    note = ["urn:example:a", "review/Note"]
    return {
        "Note": note, "review/Note": note, "n/review/Note": note, "opaque/17": note,
        "ote": "miss", "note": "miss", "n/Note": "reject", "n/list": "reject",
        "Bug": "ambiguous", "Card": "ambiguous", "n/Bug": ["urn:example:a", "Bug"],
    }


def lookup_vectors():
    return {p + name: dict(argv=(["core"] if p else []) + ["list", "--type", name],
                           resolution=result, leaked=[], retries=[])
            for p in ("", "core.") for name, result in lookup_cases().items()}


def check_lookup(observations):
    """Compare effective identities separately from the original wire spelling."""
    if observations.keys() != lookup_vectors().keys():
        raise ValueError("lookup inventory")
    for name, outcome in lookup_vectors().items():
        if observations[name] != outcome:
            raise ValueError(name)


def cases(token="opaque+/=.%2F", revision="r7"):
    """Return named invocation records. Values use canonical fixture IDs."""
    if not all(type(x) is str and x for x in (token, revision)):
        raise ValueError("empty input")
    rows = {}
    for prefix in ([], ["core"]):
        def add(name, verb, flags, profile, args=None, result=None, status=200, **extra):
            key = ".".join([*prefix, verb, name])
            if key in rows:
                raise ValueError(key)
            requests = []
            if args is not None:
                route = "GET" if verb == "show" and not prefix else "POST"
                requests.append(dict(method=route, operation=verb, arguments=args, status=status))
            rows[key] = dict(argv=[*prefix, verb, *flags], profile=profile,
                             requests=requests, exit=1 if args is None else 4 if status >= 400 else 0,
                             result=result, **extra)

        # 1429. Keep the requested ID as a single tagged argument.
        base = ["--type", "Note", "--properties", "{}"]
        exact = ["--id", "notes/42"]
        pref = ["--id-prefix", "xy_"]
        create = dict(type="Note", body={})
        add("delegate", "create", base, "allocate", create, "assigned")
        add("exact", "create", base + exact, "allocate",
            dict(create, requestedId=dict(kind="exact", value=exact[1])), exact[1])
        for label, value in [("prefix", "xy_"), ("dot", "parentid."),
                             ("slash", "notes/"), ("bare", "notes")]:
            add(label, "create", base + ["--id-prefix", value], "allocate",
                dict(create, requestedId=dict(kind="prefix", value=value)), value + "42")
        invalid = [exact + pref, pref + exact, exact[:1], pref[:1],
                   ["--id", ""], ["--id-prefix", ""], ["--id="], ["--id-prefix="],
                   exact * 2, pref * 2, exact + ["--id", "x"], pref + ["--id-prefix", "x"],
                   ["--id-root", "notes"], ["--requested-id", "{}"]]
        for i, flags in enumerate(invalid):
            add(f"invalid{i}", "create", base + flags, "allocate",
                diagnostics=["--id", "--id-prefix"] if i < 2 else [])

        # 1431. No condition is inferred from an output projection.
        w = "--where"
        count = "body.count"
        eq = compare(count, "eq", 43)
        numeric = ["integer", "decimal"]
        for name, expr, predicate, hits in [
            ("number", "count = 43", eq, numeric),
            ("text", 'body.count = "43"', compare(count, "eq", "43"), ["string"]),
            ("null", "count = null", compare(count, "eq", None), ["null"]),
            ("bool", "active = true", compare("body.active", "eq", True), ["integer"]),
            ("literal", 'body["Case.Key"] = false',
             dict(kind="compare", field=["body", "Case.Key"], op="eq", value=False), ["decimal"]),
            ("ne", "count != 43", compare(count, "ne", 43), ["lower"]),
            ("lt", "count < 43", compare(count, "lt", 43), ["lower"]),
            ("le", "count <= 42", compare(count, "le", 42), ["lower"]),
            ("gt", "count > 42", compare(count, "gt", 42), numeric),
            ("ge", "count >= 43", compare(count, "ge", 43), numeric),
            ("in", "count in [42,43]", compare(count, "in", [42, 43]), ["lower", *numeric]),
        ]:
            add(name, "list", [w, expr], "numbers" if name in {"ne", "lt", "le", "gt", "ge", "in"}
                else "compare", dict(where=[predicate]), hits)
        negative = [w, "not count = 43"]
        add("negate", "list", negative, "nested",
            dict(where=[dict(kind="not", condition=eq)]), ["lower", "string", "null", "missing"])
        for profile in ("not-only", "compare-only", "intrinsic"):
            add("negate-" + profile, "list", negative, profile)
        flags = [w, "count >= 43", w, 'metadata.team = "export"']
        conditions = [compare(count, "ge", 43), compare("metadata.team", "eq", "export")]
        add("and", "list", flags, "compare", dict(where=conditions), ["integer"])
        add("inline", "list", [w, flags[1] + " and " + flags[3]], "compare",
            dict(where=conditions), ["integer"])
        add("quoted", "list", [w, 'title = "A and B" and count = 42'], "compare",
            dict(where=[compare("body.title", "eq", "A and B"), compare(count, "eq", 42)]),
            ["lower"])
        add("combined", "list", [w, "count >= 42 and count < 44", w, "active = true"],
            "compare", dict(where=[compare(count, "ge", 42), compare(count, "lt", 44),
                                   compare("body.active", "eq", True)]), ["integer"])
        add("hint", "list", flags[:2] + ["--count", "43"] + flags[2:], "hint",
            dict(where=[conditions[0], eq, conditions[1]]), ["integer"])
        add("hint-first", "list", ["--count", "43", *flags[:2]], "hint",
            dict(where=[eq, conditions[0]]), numeric)
        add("repeated", "list", [w, "count = 43", w, "count = 42"], "compare",
            dict(where=[eq, compare(count, "eq", 42)]), [])
        for profile in ("disabled", "no-compare"):
            add(profile, "list", [w, "count = 43"], profile)
        add("cost", "list", [w, "count = 43"], "outside-cheap", dict(where=[eq]), numeric)
        add("cost-refusal", "list", [w, "count = 43"], "outside-refused", dict(where=[eq]),
            dict(problem=422, kind="limit-exceeded"), 422)
        for i, expr in enumerate(["count > 42", "body.nested.count = 43",
                                  'metadata.team = "export"', "count in [42,43]"]):
            add(f"intrinsic-complex{i}", "list", [w, expr], "intrinsic")
        if not prefix:
            for name, expr, query, hits in [
                ("number", "count = 43", {"body.count": "43"}, numeric),
                ("text", 'count = "43"', {"body.count": '"43"'}, ["string"]),
                ("null", "count = null", {"body.count": "null"}, ["null"]),
                ("bool", "active = true", {"body.active": "true"}, ["integer"]),
                ("and", "active = true and count = 43",
                 {"body.active": "true", "body.count": "43"}, ["integer"]),
            ]:
                rows["list.intrinsic-" + name] = intrinsic([w, expr], query, hits)
        add("server-refusal", "list", [w, "count = 43"], "compare-refusal",
            dict(where=[eq]), dict(problem=403), 403)
        add("no-intrinsic", "list", [w, "count = 43", w, "count > 42"], "intrinsic")
        for i, bad in enumerate(["", "count =", "not (count = 43)", "count in 43", "count = 43 OR count = 42",
                                 "count = 43 and", "count = 43 and and active = true",
                                 "count = unquoted", "count = NaN", "count = 43 trailing"]):
            add(f"bad{i}", "list", [w, bad], "compare")

        # 1431. A trusted registry resolves the operand. Keep omission on the wire.
        note = type_test("Note")
        only = type_test("Note", "exact")
        family = ["note", "reply", "detail"]
        for i, spelling in enumerate(["Note", "review/Note", "opaque/17", "n/review/Note"]):
            add(f"type{i}", "list", ["--type", spelling], "declared",
                dict(where=[type_test(spelling)]), family)
        add("exact", "list", ["--exact-type", "Note"], "declared", dict(where=[only]), ["note"])
        add("qualified", "list", ["--authority", "urn:example:a", "--type", "Bug"], "declared",
            dict(where=[type_test("Bug", authority="urn:example:a")]), ["bug"])
        add("numeric", "list", ["--type", "Note", "--count", "43"], "declared",
            dict(where=[note, eq]), ["note", "reply"])
        add("before", "list", ["--count", "43", "--type", "Note"], "declared",
            dict(where=[eq, note]), ["note", "reply"])
        add("text-property", "list", ["--type", "Text", "--count", "43"], "declared",
            dict(where=[type_test("Text"), compare(count, "eq", "43")]), ["text"])
        add("inherited", "list", ["--type", "Note", "--active", "true"], "declared",
            dict(where=[note, compare("body.active", "eq", True)]), ["reply"])
        add("typed-and", "list", ["--type", "Note", "--count", "43", w, "active = true"],
            "declared", dict(where=[note, eq, compare("body.active", "eq", True)]), ["reply"])
        add("hinted", "list", ["--type", "Note", "--priority-at-least", "2"], "declared",
            dict(where=[note, compare("body.priority", "ge", 2)]), ["note"])
        add("reserved", "list", ["--type", "Note", "--limit", "1"], "declared",
            dict(where=[note], limit=1), ["note"])
        add("collision", "list", ["--type", "Note", "--team-id", "3"], "declared")
        add("path", "list", ["--type", "Note", w, 'body["team-id"] = 3'], "declared",
            dict(where=[note, compare("body.team-id", "eq", 3)]), ["note"])
        add("adhoc", "list", ["--type", "draft", w, "count = 43"], "adhoc",
            dict(where=[type_test("draft"), eq]), ["draft", "child"])
        add("adhoc-exact", "list", ["--exact-type", "draft"], "adhoc",
            dict(where=[type_test("draft", "exact")]), ["draft"])
        add("observed", "list", ["--type", "draft", "--count", "43"], "adhoc")
        add("undeclared", "list", ["--type", "Note", "--extra", "9"], "declared")
        add("extra", "list", ["--type", "Note", w, "extra = 9"], "declared",
            dict(where=[note, compare("body.extra", "eq", 9)]), ["detail"])
        add("bad-number", "list", ["--type", "Note", "--count", "bad"], "declared")
        add("no-type-test", "list", ["--type", "Note"], "compare-only")
        add("no-property", "list", ["--type", "Note", "--count", "43"], "type-only")
        add("no-inclusive", "list", ["--type", "Note"], "intrinsic")
        if not prefix:
            rows["list.intrinsic-type"] = intrinsic(["--exact-type", "Note"], {"type": "Note"}, ["note"])
            rows["list.intrinsic-both"] = intrinsic(
                ["--count", "43", "--exact-type", "Note"], {"type": "Note", "body.count": "43"}, ["note"])
            for label in ("type", "both"):
                rows["list.intrinsic-" + label]["profile"] = "intrinsic-declared"

        if prefix:
            add("no-installed-exact", "list", ["--exact-type", "Note"], "intrinsic")

        # 1432. Normalize direct GET to target and decoded query selector.
        paths = ["/body/title", "/body/count"]
        include = ["--include", paths[0], "--include", paths[1]]
        selector = dict(include=paths)
        full = ["--select", json.dumps(selector, separators=(",", ":"))]
        add("project", "list", [w, "count = 43", "--limit", "1", "--include", paths[0]],
            "ordered", dict(where=[eq], limit=1, select=dict(include=paths[:1])),
            [dict(id="integer", type="Note", body=dict(title="A"))])
        for verb in ("list", "show"):
            target = ["item"] if verb == "show" else []
            args = dict(target=dict(id="item")) if target else {}
            identity = dict(id="item", type="Note")
            body = dict(title="A", count=43)
            whole = dict(**body, extra=True)
            for label, options, select, fields in [
                ("whole", [], None, whole),
                ("sugar", include, selector, body),
                ("overlap", include + ["--omit", paths[1]], dict(include=paths, omit=paths[1:]),
                 dict(title="A")),
                ("omit", ["--omit", "/body/count", "--omit", "/body/extra"],
                 dict(omit=["/body/count", "/body/extra"]), dict(title="A")),
                ("expand", ["--expand", "owner", "--expand", "author", "--include", "/id"],
                 dict(expand=["owner", "author"], include=["/id"]), None),
                ("comma", ["--include", "/body/a,b"], dict(include=["/body/a,b"]), None),
                ("identity", ["--include", "/id"], dict(include=["/id"]), None),
                ("preserve", ["--include", "/id", "--omit", "/id", "--omit", "/type"],
                 dict(include=["/id"], omit=["/id", "/type"]), None),
            ]:
                obj = identity if fields is None else dict(identity, body=fields)
                request = args if select is None else dict(args, select=select)
                add(label, verb, target + options, "select", request, obj if target else [obj])
            for i, flags in enumerate([full, ["--select={}"], full + include, include + full]):
                add(f"removed{i}", verb, target + flags, "select")
            for i, flags in enumerate([include, ["--omit", "/body"], ["--expand", "owner"]]):
                # ListLimits.selector=false restricts List only. Both Show routes
                # retain their own selector and expansion support.
                if target:
                    choice = [selector, dict(omit=["/body"]), dict(expand=["owner"])][i]
                    result = [dict(identity, body=body), identity, dict(identity, body=whole)][i]
                    add(f"independent{i}", verb, target + flags, "no-select",
                        dict(args, select=choice), result)
                else:
                    add(f"disabled{i}", verb, target + flags, "no-select")
                if not target:
                    add(f"intrinsic-disabled{i}", verb, flags, "intrinsic")
            add("refused", verb, target + include, "select-refusal", dict(args, select=selector),
                dict(problem=403), 403)
            if not prefix:
                for name, sel, fields in [("whole", {}, whole), ("empty", {"include": []}, None),
                                          ("fields", selector, body)]:
                    obj = identity if fields is None else dict(identity, body=fields)
                    argv = ["call", "actions/" + verb]
                    for key, value in dict(args, select=sel).items():
                        argv.extend(["--arg-json", key + "=" + json.dumps(value, separators=(",", ":"))])
                    request = dict(method="POST", operation=verb, arguments=dict(args, select=sel), status=200)
                    rows[f"call.{verb}.{name}"] = dict(argv=argv, profile="select", requests=[request],
                                                       exit=0, result=obj if target else [obj])

        # 1435. Two isolated branches start from the same preview state.
        target = dict(target=dict(id="item"))
        for supported in (False, True):
            profile = "guard" if supported else "unguarded"
            preview = dict(affected=["item", "child"], cascadeRequired=True, dryRun=True)
            if supported:
                preview["affectedToken"] = token
            for i, suffix in enumerate([[], ["--dry-run=true"]]):
                add(f"{profile}{i}", "delete", ["item", *suffix], profile,
                    dict(target, dryRun=True), preview, effects=[])
        commit = ["item", "--dry-run=false", "--if-affected", token]
        add("unsupported", "delete", commit, "unguarded", effects=[])
        args = dict(target, dryRun=False, ifAffected=token, ifRevision=revision, cascade=True)
        commit += ["--if-revision", revision, "--cascade=true"]
        add("no-consent", "delete", commit[:-1], "guard",
            {k: v for k, v in args.items() if k != "cascade"},
            dict(problem=409, kind="referential-integrity"), 409, effects=[])
        add("commit", "delete", commit, "guard", args, dict(dryRun=False, cascadeRequired=True, affected=["item", "child"]),
            effects=["item", "child"])
        add("changed", "delete", commit, "membership-changed", args,
            dict(problem=412, kind="precondition-failed"), 412, effects=[])
    return {k: deepcopy(row) for k, row in rows.items()}


def population():
    """Fixture order is stipulated by the peer. The first row must fail count = 43."""
    return [
        dict(id="lower", body=dict(count=42, title="A and B")),
        dict(id="integer", body=dict(count=43, title="A", active=True), metadata=dict(team="export")),
        dict(id="decimal", body={"count": 43.0, "Case.Key": False}, metadata=dict(team="other")),
        dict(id="string", body=dict(count="43")),
        dict(id="null", body=dict(count=None)),
        dict(id="missing", body={}),
    ]


def help_cases():
    """Each topic requires evidence in that command's own help, reviewed in context."""
    common = ["fields versus matches", "expand before include before omit", "preserve id and type",
              "authorized expansion", "whole by default", "--include /id",
              "--include /body/title --include /body/count", "repeat --omit and --expand"]
    topics = {
        "create": ["--id", "--id-prefix", "literal prefix", "delegate by omission"],
        "list": common + ["--where 'count = 43'", "inline and", "repeated predicates AND property flags",
                          "discover conditions", "empty conditions disable predicates",
                          "intrinsic whole resources", "installed selector limit"],
        "show": common,
        "delete.guard": ["preview first", "actual preview token", "--if-affected",
                         "--dry-run=false", "unchanged token, scope and target", "affected incarnations",
                         "separate --if-revision", "separate cascade consent", "review again after 412"],
        "delete.unguarded": ["no token", "--if-affected unavailable"],
    }
    topics["list.typed"] = ["--type includes refinements", "--exact-type", "--count", "--active",
                            "--priority-at-least", "use --where for collisions and undeclared fields"]
    return {p + k: dict(argv=(["core"] if p else []) + [k.split(".")[0]]
                       + (["--type", "Note"] if k == "list.typed" else []) + ["--help"], topics=v)
            for p in ("", "core.") for k, v in topics.items()}


def check_help(reviews):
    """Require a human-reviewed, verbatim excerpt for every semantic topic."""
    matrix = help_cases()
    if reviews.keys() != matrix.keys():
        raise ValueError("help inventory")
    for name, case in matrix.items():
        row = reviews[name]
        evidence = row["excerpts"]
        if (row["argv"] != case["argv"] or type(row["text"]) is not str
                or set(evidence) != set(case["topics"])):
            raise ValueError(name)
        for excerpt in evidence.values():
            if type(excerpt) is not str or not excerpt.strip() or excerpt not in row["text"]:
                raise ValueError(name)


def check(observed, token="opaque+/=.%2F", revision="r7"):
    """Compare a complete normalized batch, keeping all application attempts."""
    expected = cases(token, revision)
    if observed.keys() != expected.keys():
        raise ValueError("case inventory")
    for name, want in expected.items():
        got = observed[name]
        if name.split(".")[-2] == "create" and want["exit"] == 0:
            request = want["requests"][0]["arguments"].get("requestedId")
            if not allocated(request, got["result"]):
                raise ValueError(name)
            want["result"] = got["result"]
        # Only property predicates and --where have a required relative order.
        if name.endswith(".before") and got.get("requests"):
            conditions = got["requests"][0]["arguments"]["where"]
            if conditions == list(reversed(want["requests"][0]["arguments"]["where"])):
                want["requests"][0]["arguments"]["where"].reverse()
        if json.dumps(got, sort_keys=True, allow_nan=False) != json.dumps(want, sort_keys=True):
            raise ValueError(name)


if __name__ == "__main__":
    bundle = dict(cases=cases(), lookup=lookup_vectors(), help=help_cases(), population=population())
    print(json.dumps(bundle, allow_nan=False))
