"""External execution of the small, read-only V3 Operation AST profile."""

import re

from .service_cases import require

PREFIX = "sys/packages/"
CONTROLS = {
    "operation/map": ({"items", "apply"}, {"args", "item"}),
    "operation/cond": ({"test", "then"}, {"args", "else"}),
}
READS = {
    "core/show": ({"target"}, {"select"}),
    "core/list": (set(), {"where", "sort", "limit", "select", "includeSystem"}),
    "stdlib/query": ({"scope", "where"}, {"sort", "limit", "select"}),
    "stdlib/show": ({"scope"}, {"refs", "select", "current", "asOf"}),
}


def shape(x, required, optional=()):
    require(
        isinstance(x, dict) and required <= x.keys() <= required.union(optional),
        "invalid keys",
    )


def name(s):
    require(
        isinstance(s, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", s), "invalid name"
    )
    return s


def expression(x, env, checking=False):
    require(isinstance(x, dict), "expected expression")
    kind = x.get("kind")
    if kind == "literal":
        shape(x, {"kind", "value"})
        return x["value"]
    if kind == "bindingRef":
        shape(x, {"kind", "name"}, {"path"})
        path = x.get("path", [])
        require(
            isinstance(path, list) and all(isinstance(k, str) for k in path),
            "invalid path",
        )
        require(name(x["name"]) in env, "unknown binding")
        if checking:
            return
        v = env[x["name"]]
        for k in path:
            if isinstance(v, list):
                require(
                    re.fullmatch("0|[1-9][0-9]*", k) and int(k) < len(v), "bad index"
                )
                v = v[int(k)]
            else:
                require(isinstance(v, dict) and k in v, "missing key")
                v = v[k]
        return v
    if kind == "list":
        shape(x, {"kind", "items"})
        require(isinstance(x["items"], list), "expected array")
        return [expression(a, env, checking) for a in x["items"]]
    if kind == "record":
        shape(x, {"kind", "fields"})
        require(isinstance(x["fields"], dict), "expected fields")
        return {k: expression(a, env, checking) for k, a in x["fields"].items()}
    raise ValueError("unsupported expression")


def inline(x):
    shape(x, {"kind", "body"})
    require(x["kind"] == "block", "inline block required")
    return x["body"]


def target(call):
    shape(call, {"op", "arguments"})
    shape(call["op"], {"id"})
    ident = call["op"]["id"]
    require(isinstance(ident, str) and ident.startswith(PREFIX), "bad target")
    op = ident[len(PREFIX) :]
    require(op in READS or op in CONTROLS, "unsupported operation")
    shape(call["arguments"], *(READS | CONTROLS)[op])
    return op


def validate(body, names):
    shape(body, {"steps"}, {"result"})
    require(isinstance(body["steps"], list), "expected steps")
    env = set(map(name, names))
    for step in body["steps"]:
        shape(step, {"call"}, {"label"})
        op = target(step["call"])
        args = step["call"]["arguments"]
        for x in args.values():
            expression(x, env, True)
        if op in CONTROLS:
            require(
                all(
                    v["kind"] == ("record" if k == "args" else "literal")
                    for k, v in args.items()
                ),
                "static control inputs required",
            )
            inner = set(args.get("args", {}).get("fields", {}))
            tree = "items" if op == "operation/map" else "test"
            expression(args[tree]["value"], inner, True)
            if tree == "items":
                item = name(args.get("item", {}).get("value", "item"))
                require(item not in inner, "item shadows argument")
                inner.add(item)
            for key in ("then", "else", "apply"):
                if key in args:
                    validate(inline(args[key]["value"]), inner)
        if "label" in step:
            label = name(step["label"])
            require(label not in env, "shadowed binding")
            env.add(label)
    if "result" in body:
        expression(body["result"], env, True)


def execute(request, read):
    shape(request, {"body"}, {"args"})
    inputs = request.get("args", {})
    require(isinstance(inputs, dict), "invalid args")
    validate(request["body"], inputs)
    budget = 1024

    def block(body, bindings):
        nonlocal budget
        budget -= 1
        require(budget >= 0, "runner block budget")
        env = dict(bindings)
        for step in body["steps"]:
            call = step["call"]
            op = target(call)
            args = {k: expression(x, env) for k, x in call["arguments"].items()}
            local = args.get("args", {})
            if op == "operation/cond":
                test = expression(args["test"], local)
                require(type(test) is bool, "strict boolean required")
                arm = args.get("then" if test else "else")
                value = None if arm is None else block(inline(arm), local)
            elif op == "operation/map":
                items = expression(args["items"], local)
                require(isinstance(items, list), "expected array")
                key = args.get("item", "item")
                value = [
                    block(inline(args["apply"]), {**local, key: item}) for item in items
                ]
            else:
                require(args.get("scope") is None, "local reads only")
                if op == "core/list":
                    require(type(args.get("includeSystem", False)) is bool, "strict boolean required")
                if op == "core/show":
                    ref = args["target"]
                    shape(ref, {"id"}, {"scope", "rev"})
                    require(
                        ref.get("scope") is None
                        and isinstance(ref["id"], str)
                        and re.fullmatch(
                            r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", ref["id"]
                        )
                        and "-" not in ref["id"].split("/"),
                        "invalid local target",
                    )
                value = read(op, args)
            if "label" in step:
                env[step["label"]] = value
        return expression(body["result"], env) if "result" in body else None

    return block(request["body"], inputs)
