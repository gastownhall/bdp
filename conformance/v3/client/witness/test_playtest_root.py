"""#1433 offline checks on normalized help sections, without client invocation."""
from copy import deepcopy
import unittest


def require(ok, field):
    if not ok:
        raise ValueError(field)


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


ROOT = tuple("connect scope create show list update delete revisions changes "
             "types operations call export import".split())
WRITES = ("create", "update", "delete")
LOCAL = ("connect", "scope")
MEMBERS = tuple(k for k in ROOT if k not in LOCAL)
# Independently established fixture facts, not inferred from the help text.
PROFILES = {
    "offline": (False, False),
    "unknown": (False, False),
    "kernel": (True, False),
    "installed": (True, True),
}


def listing(rows):
    """Only immediate command entries. Keep repeated rows until validated."""
    names = set()
    for name, short in rows:
        require(isinstance(name, str) and name.split() == [name] and "/" not in name,
                "nested command")
        require(name not in names and isinstance(short, str) and short.strip() and len(short.splitlines()) == 1, "duplicate or blank")
        names.add(name)
    return names


def no_application(profile, requests):
    # Complete ordered trace, including refused attempts, normalized to route roles.
    for method, role in requests:
        require(profile != "offline" and method == "GET" and
                role in {"root", "capabilities", "types", "operations", "binding-proof"},
                "dispatch")


def bdp(profile, root, children, pages, guidance, requests, history_flag=None, packages=None):
    """Controlled fixtures offer all nine intrinsics and either zero or one Core tree.
    pages maps command paths to (documented command, availability, binding requirement).
    """
    verified, installed = PROFILES[profile]
    no_application(profile, requests)
    trees = {"core": MEMBERS} if installed else {}
    if packages:
        require(verified and not (packages.keys() & (set(ROOT) | {"core", "invoke"})),
                "unverified or shadowed package")
        trees.update(packages)
    require(listing(root) == set(ROOT) | trees.keys(), "root commands")
    require(children.keys() == trees.keys(), "discovered trees")
    for tree, expected in trees.items():
        require(listing(children[tree]) == set(expected), "tree commands")
    paths = set(ROOT) | {f"{tree} {name}" for tree in trees for name in trees[tree]}
    require(pages.keys() == paths, "command help")
    for path in paths:
        name = path.split()[-1]
        binding = name in WRITES or " " in path
        if name in LOCAL:
            state = "built-in"
        elif not verified:
            state = "conditional" if profile == "offline" else "unknown"
        elif binding and not installed:
            state = "unavailable"
        else:
            state = "available"
        require(same(pages[path], (path, state, binding)), "help identity, availability or binding")

    levels = {"root", "command"}
    if installed:
        levels.update(("core", "core-command"))
    require(guidance.keys() == levels, "missing guidance")
    # No history spelling is assigned by this checker. Supply independently approved
    # current syntax, or None for a fixture with current-only backup.
    require(history_flag != "--revisions", "legacy history")
    for level, guide in guidance.items():
        require(same(guide, {
            "delete": ("preview", "--dry-run=false", "--if-revision"),
            "export": ("current", history_flag),
            "revisions": ("target", "after", "limit"),
            "requires_binding": WRITES,
            "invoke_spelling": "call",
        }), level)


def native_bd(baseline, observed, additions, requests):
    """Keys are tuples of native path segments. Compare against a separate approved snapshot."""
    no_application("connected", requests)
    require(() in baseline and baseline.keys().isdisjoint(additions), "native collision")
    combined = {**baseline, **additions}
    require(all(path == () or path[:-1] in combined for path in combined), "missing parent")
    require(same(observed, combined), "native surface drift")


def fixture(profile):
    root = [(name, "Help for " + name) for name in ROOT]
    children = {}
    pages = {}
    levels = ["root", "command"]
    if profile == "installed":
        root.append(("core", "Installed operations"))
        children["core"] = [(k, "Use " + k) for k in MEMBERS]
        levels += ["core", "core-command"]
        for key in MEMBERS:
            path = "core " + key
            pages[path] = (path, "available", True)
    for name in ROOT:
        state = {"offline": "conditional", "unknown": "unknown",
                 "kernel": "unavailable" if name in WRITES else "available",
                 "installed": "available"}[profile]
        pages[name] = (name, "built-in" if name in LOCAL else state, name in WRITES)
    guide = dict(delete=("preview", "--dry-run=false", "--if-revision"),
                 export=("current", None), revisions=("target", "after", "limit"),
                 requires_binding=("create", "update", "delete"), invoke_spelling="call")
    requests = [] if profile == "offline" else [("GET", "root"), ("GET", "capabilities")]
    return [profile, root, children, pages, {level: guide.copy() for level in levels}, requests]


class Root(unittest.TestCase):
    def test_vocabulary(self):
        for profile in PROFILES:
            case = fixture(profile)
            bdp(*case)
            for index, (name, _) in enumerate(case[1]):
                for action in ("omit", "duplicate", "blank"):
                    bad = deepcopy(case)
                    if action == "omit":
                        bad[1].pop(index)
                    elif action == "duplicate":
                        bad[1].append(bad[1][index])
                    else:
                        bad[1][index] = (name, " ")
                    with self.assertRaises(ValueError):
                        bdp(*bad)
            for row in ("connect URI", "connect --show", "core list", "core/show", "invoke"):
                bad = deepcopy(case)
                bad[1].append((row, "Extra"))
                with self.assertRaises(ValueError):
                    bdp(*bad)
            for key, (name, state, binding) in case[3].items():
                for change in (None, ("other", state, binding), (name, state, not binding),
                               (name, "unknown" if state == "unavailable" else "unavailable", binding)):
                    bad = deepcopy(case)
                    if change is None:
                        del bad[3][key]
                    else:
                        bad[3][key] = change
                    with self.assertRaises(ValueError):
                        bdp(*bad)
            for request in (("GET", "show"), ("GET", "list"), ("POST", "call"),
                            ("GET", "call"), ("POST", "import")):
                with self.assertRaises(ValueError):
                    bdp(*case[:-1], case[-1] + [request])
        with self.assertRaises(ValueError):
            no_application("offline", [("GET", "root")])

    def test_second_tree(self):
        case = fixture("installed")
        packages = {"notes": ("find", "add")}
        case[1].append(("notes", "Manage notes"))
        case[2]["notes"] = [("find", "Find notes"), ("add", "Add a note")]
        for key in ("notes find", "notes add"):
            case[3][key] = (key, "available", True)
        bdp(*case, packages=packages)
        for listing_index, row in ((1, ("notes", "Duplicate")), (1, ("notes add", "Flattened")),
                                   (2, ("find", "Duplicate"))):
            bad = deepcopy(case)
            rows = bad[1] if listing_index == 1 else bad[2]["notes"]
            rows.append(row)
            with self.assertRaises(ValueError):
                bdp(*bad, packages=packages)

    def test_levels(self):
        case = fixture("installed")
        for level in case[4]:
            for key, wrong in (("delete", ("commit", "--force", "--if-revision")),
                               ("export", ("current", "--revisions")),
                               ("revisions", ("global",)), ("requires_binding", ()),
                               ("invoke_spelling", "invoke")):
                bad = deepcopy(case)
                bad[4][level][key] = wrong
                with self.assertRaises(ValueError):
                    bdp(*bad)
        for level in case[4]:
            case[4][level]["export"] = ("current", "--history=true")
        bdp(*case, history_flag="--history=true")
        case[2]["core"].pop()
        with self.assertRaises(ValueError):
            bdp(*case)

    def test_preserve_native(self):
        # Illustrative baseline only. No Rust vocabulary or routing applied here.
        baseline = {(): (["--native"], False, "local"),
                    ("create",): (["--title"], 0, "native-create"),
                    ("group",): ([], None, "native-group"),
                    ("group", "child"): ([], None, "native-child")}
        extra = {("fixture-only",): ([], None, "agreed")}
        native_bd(baseline, baseline, {}, [])
        native_bd(baseline, {**baseline, **extra}, extra, [])
        for value in (([], 0, "native-create"), (["--title"], False, "native-create"),
                      (["--title"], 0, "core-create")):
            with self.assertRaises(ValueError):
                native_bd(baseline, {**baseline, ("create",): value}, {}, [])
        for key in (("group", "child"), ("export",)):
            bad = baseline.copy()
            if key in bad:
                del bad[key]
            else:
                bad[key] = ([], None, "unapproved")
            with self.assertRaises(ValueError):
                native_bd(baseline, bad, {}, [])
        with self.assertRaises(ValueError):
            native_bd(baseline, baseline, baseline, [])
        with self.assertRaises(ValueError):
            native_bd(baseline, baseline, {}, [("GET", "show")])


CONNECT = ("connect <url>", "connect", "connect --clear")


def connection(forms, argv, result, requests, writes, verified=True):
    """Normalized help forms and complete ordered effects, including attempted writes."""
    require(sorted(forms) == sorted(CONNECT), "connect help")
    url = "https://example.org/stores/a/"
    expected = {
        (): ("display", [], []),
        ("--clear",): ("clear", [], [("remove",)]),
        (url,): ("save", [("verify", url)], [("save", url)]) if verified else
                ("error", [("verify", url)], []),
    }.get(argv, ("usage", [], []))
    require(same((result, requests, writes), expected), "connect effects")


class Connect(unittest.TestCase):
    def test_forms(self):
        url = "https://example.org/stores/a/"
        connection(CONNECT, (), "display", [], [])
        connection(CONNECT, ("--clear",), "clear", [], [("remove",)])
        connection(CONNECT, (url,), "save", [("verify", url)], [("save", url)])
        connection(CONNECT, (url,), "error", [("verify", url)], [], verified=False)
        with self.assertRaises(ValueError):
            connection(CONNECT, (url,), "error", [("verify", url)], [("save", url)], verified=False)
        for forms in (CONNECT[:-1], CONNECT + ("connect --show",), CONNECT + ("connect",)):
            with self.assertRaises(ValueError):
                connection(forms, (), "display", [], [])
        for args in (("--show",), ("--show", url), (url, "--show"), ("--clear", "--show"),
                     ("--clear", url), (url, "--clear"), (url, url), ("--clear", "--clear")):
            connection(CONNECT, args, "usage", [], [])
            for effects in (("display", [], []), ("usage", [("verify", url)], []),
                            ("usage", [], [("remove",)])):
                with self.assertRaises(ValueError):
                    connection(CONNECT, args, *effects)
