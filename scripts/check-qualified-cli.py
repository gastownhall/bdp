"""Qualified operand probes. Supply an absolute trusted bd or bdp path."""
import argparse
from contextlib import contextmanager
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import runpy
import secrets
import shlex
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit


def check(ok, label):
    if not ok:
        raise ValueError(label)


def refused(handler, group, account):
    if not getattr(handler.server, "protected", False):
        return False
    if account and (account, group) not in {("west", "a"), ("east", "a"), ("north", "b")}:
        handler.server.unexpected.append("credential crossed mounts")
    if account:
        return False
    handler.send_response(401)
    handler.send_header("Content-Type", "application/json")
    handler.end_headers()
    handler.wfile.write(b'{"code":"unauthorized","message":"login required"}')
    return True


class V0(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def do_GET(self):
        group, _, path = self.path.lstrip("/").partition("/")
        if group not in ("a", "b"):
            self.server.unexpected.append("route")
            self.send_error(404)
            return
        pin = self.headers.get("Bd-Project-Id")
        account = getattr(self.server, "accounts", {}).get(self.headers.get("Authorization"))
        if refused(self, group, account):
            return
        status = 200
        if pin and pin != group:
            self.server.unexpected.append("project_mismatch")
            status = 400
            doc = dict(code="invalid_argument", reason="project_mismatch", message="project changed")
        elif path == "v0/beads/context":
            doc = dict(api_version="v0", wire_revision=2, project_id=group)
        elif path == "v0/beads/issues/docs-42":
            self.server.reads.append(group)
            doc = dict(id="docs-42", title=account or group, revision="1", status="open", issue_type="task")
        else:
            self.server.unexpected.append("path")
            self.send_error(404)
            return
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(doc).encode())

    def mutation(self):
        self.server.unexpected.append("mutation")
        self.send_error(405)

    do_POST = do_PATCH = do_DELETE = do_PUT = mutation


@contextmanager
def fixture(handler):
    with HTTPServer(("127.0.0.1", 0), handler) as server:
        server.reads = []
        server.unexpected = []
        worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def exercise(binary, root, v0=None):
    env = dict(HOME=str(root), BDP_HOME=str(root / "client"), PATH="/usr/bin:/bin",
               TMPDIR=str(root), XDG_CONFIG_HOME=str(root / "config"),
               GIT_CEILING_DIRECTORIES=str(root), DO_NOT_TRACK="1", BD_NO_UPDATE="1")

    def run(*args, refuse=False, ambient=None):
        child = env.copy()
        if ambient:
            child["BD_REMOTE" if v0 else "BDP_REMOTE"] = ambient
        result = subprocess.run([binary, *args, "--json"], env=child, cwd=root, timeout=20,
                                stdin=subprocess.DEVNULL, capture_output=True)
        check(result.returncode >= 0 and (result.returncode != 0) == refuse,
              args[0] + (" accepted invalid target" if refuse else " failed"))
        if refuse:
            return
        return json.loads(result.stdout)

    resource = "docs-42" if v0 else "folder/doc"
    for name, group in [("west", "a"), ("east", "b")]:
        if v0:
            run("remote", "add", name, f"http://127.0.0.1:{v0.server_port}/{group}", "--protocol", "v0")
        else:
            directory = root / group
            directory.mkdir()
            endpoint = "pipe:" + shlex.join([str(binary), "--scope", "rust:fs:" + str(directory),
                                             "serve", "--rc7"])
            run("remote", "add", name, endpoint)
            run("-R", name, "create", "--type", "note", "--requested-id",
                json.dumps(dict(kind="exact", value=resource)), "--body", json.dumps(dict(title=group)))

    west, east = ("//" + n + "/" + resource for n in ("west", "east"))

    def titles(*targets, ambient):
        data = run("show", *targets, ambient=ambient)
        rows = data if isinstance(data, list) else [data]
        return [row.get("body", row)["title"] for row in rows]

    check(titles(west, east, west, ambient="missing") == ["a", "b", "a"], "qualified order")
    check(titles(west, resource, ambient="east") == ["a", "b"], "relative selection")
    print("PASS qualified order, duplicates, absent ambient, mixed relative read")
    if v0:
        v0.reads.clear()
    for bad in (west + "@missing", west + "@", "//missing/" + resource, "//west/../doc"):
        run("show", bad, refuse=True)
    if v0:
        check(not v0.reads, "retried at head")
    print("PASS missing name, invalid grammar and revision refusal")
    options = ["--title", "changed"] if v0 else ["--body", '{"kind":"replace","value":{"title":"changed"}}']
    run("-R", "east", "update", west, *options, refuse=True)
    run("update", west + "@missing", *options, refuse=True)
    if v0:
        run("update", west, east, *options, refuse=True)
        check(not v0.unexpected, "unexpected service operation")
    else:
        run("delete", west, east, refuse=True)
        run("delete", west + "@missing", refuse=True)
    check(titles(west, east, ambient="missing") == ["a", "b"], "write before preflight")
    print("PASS conflicting selector, unsupported revision, cross-target write refusal")
    if v0:
        print("UNSUPPORTED v0 probe: positive writes and pinned reads")
        return
    run("update", west, *options, ambient="missing")
    check(titles(west, east, ambient="east") == ["changed", "b"], "wrong update effect")
    run("delete", west, ambient="east")
    run("show", west, refuse=True)
    check(titles(east, ambient="missing") == ["b"], "wrong delete effect")
    print("PASS qualified update and delete with independently read effects")


class BdpRead(BaseHTTPRequestHandler):
    """A revisioned BDP Get fixture. Keep a record of every read and write."""
    timeout = 5

    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        group, _, path = url.path.lstrip("/").partition("/")
        if group not in ("a", "b"):
            self.send_error(404)
            return
        account = getattr(self.server, "accounts", {}).get(self.headers.get("Authorization"))
        if refused(self, group, account):
            return
        status = 200
        if not path:
            doc = dict(version="0.2.3", scope="urn:fixture:" + group)
        elif path == "sys/capabilities" and not getattr(self.server, "reflect", False):
            doc = dict(body=dict(core=dict(get={})))
        elif path == "sys/capabilities":
            doc = dict(id=dict(id="sys/capabilities"), type="capabilities", body=dict(
                core=dict(get={}), basis=dict(get={}, delete={}, operations={}),
                scope=dict(revisionModel="unversioned", idModel="reusable", storageClasses=[])))
        elif path == "-/operations" and getattr(self.server, "reflect", False):
            doc = [dict(id=dict(id="sys/packages/core/show"), type="operation", body=dict(
                memberName="show", packageAuthority=dict(scope="uri", id="https://pkg.gastownhall.dev/core")))]
        elif path == "notes/a":
            self.server.reads.append((group, url.query))
            if url.query == "revision=missing" or group in self.server.deleted:
                status = 404
                doc = dict(status=404, code="resource-not-found")
            else:
                doc = dict(id=dict(id=path, rev="r1"), type="item", body=dict(title=account or group))
        else:
            self.send_error(404)
            return
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(doc).encode())

    def mutation(self):
        self.server.unexpected.append((self.command, self.path))
        if self.command == "DELETE" and self.path == "/a/notes/a":
            self.server.deleted.add("a")
        self.send_response(204)
        self.end_headers()

    do_POST = do_PATCH = do_DELETE = do_PUT = mutation


def bd_revisioned(binary, root):
    env = dict(HOME=str(root), XDG_CONFIG_HOME=str(root / "config"), PATH="/usr/bin:/bin",
               TMPDIR=str(root), BD_REMOTE="missing", DO_NOT_TRACK="1", BD_NO_UPDATE="1",
               GIT_CEILING_DIRECTORIES=str(root))

    def run(*args, refuse=False):
        result = subprocess.run([binary, *args, "--json"], cwd=root, env=env, timeout=15,
                                stdin=subprocess.DEVNULL, capture_output=True)
        check(result.returncode > 0 if refuse else result.returncode == 0, args[0] + " exit")
        return result.stdout

    with fixture(BdpRead) as server:
        server.deleted = set()
        for name, group in [("west", "a"), ("east", "b")]:
            run("remote", "add", name, f"http://127.0.0.1:{server.server_port}/{group}",
                "--protocol", "bdp")
        west, east = "//west/notes/a", "//east/notes/a"
        rows = json.loads(run("show", west + "@r1", east))
        check([item["body"]["title"] for item in rows] == ["a", "b"], "wrong destination")
        check(server.reads == [("a", "revision=r1"), ("b", "")], "incorrect revision on wire")
        server.reads.clear()
        run("show", west + "@missing", refuse=True)
        check(server.reads == [("a", "revision=missing")], "missing revision retried")
        print("PASS pinned reads and no current retry")
        run("-R", "east", "bdp", "delete", west, "--force", refuse=True)
        run("bdp", "delete", west + "@r1", "--force", refuse=True)
        check(not server.unexpected, "mutation before preflight")
        run("bdp", "delete", west, "--force")
        check(server.unexpected == [("DELETE", "/a/notes/a")], "wrong delete")
        run("show", west, refuse=True)
        check(json.loads(run("show", east))[0]["body"]["title"] == "b", "changed other service")
        print("PASS qualified delete and independently observed isolation")


def same_url(binary, root, revisioned, helpers=False, rust=False):
    """Give both registrations identical URL, project, object ID and revision."""
    env = dict(HOME=str(root), XDG_CONFIG_HOME=str(root / ".config"), PATH="/usr/bin:/bin",
               TMPDIR=str(root), BD_REMOTE="east", DO_NOT_TRACK="1", BD_NO_UPDATE="1",
               GIT_CEILING_DIRECTORIES=str(root))
    tokens = {name: secrets.token_hex(24) for name in ("west", "east")}

    def variable(name):
        return "BD_TOKEN_" + name.upper()

    if rust:
        env["BDP_HOME"] = str(root / "client")
        env["BDP_REMOTE"] = env.pop("BD_REMOTE")
    if helpers:
        env["PATH"] = str(Path(sys.executable).parent) + ":" + env["PATH"]
        env["BEADS_FIXTURE_FILTER"] = "must-be-removed"
        tokens.update(north=secrets.token_hex(24), denied=secrets.token_hex(24), malformed=secrets.token_hex(24))
    else:
        env.update({variable(name): token for name, token in tokens.items()})

    def run(*args, refuse=False, conflict=False):
        result = subprocess.run([binary, *args, "--json"], cwd=root, env=env, timeout=15,
                                stdin=subprocess.DEVNULL, capture_output=True)
        check(all(t.encode() not in result.stdout + result.stderr for t in tokens.values()),
              "exposed private input")
        check(result.returncode > 0 if refuse else result.returncode == 0,
              "same URL " + args[0] + " exit")
        if conflict:
            reason = (result.stdout + result.stderr).lower()
            check(b"conflict" in reason or b"single remote" in reason, "unexpected refusal")
        return result.stdout

    with fixture(BdpRead if revisioned else V0) as server:
        server.deleted = set()
        server.accounts = {"Bearer " + token: name for name, token in tokens.items()}
        server.reflect = rust
        server.protected = helpers
        origin = f"http://127.0.0.1:{server.server_port}"
        url = origin + "/a"
        names = ["west", "east"]
        if helpers:
            names.append("north")
            home = Path(env["BDP_HOME"]) if rust else Path(env["XDG_CONFIG_HOME"]) / "bd"
            install = runpy.run_path(str(Path(__file__).with_name("check-credential-helper.py")))["install"]
            accounts = dict(west="person", east="robot", north="person", denied="denied", malformed="malformed")
            install(root, home, [("test-" + k, accounts[k], origin + "/b" if k == "north" else url, v)
                                 for k, v in tokens.items()])
        for name in names:
            endpoint = origin + "/b" if name == "north" else url
            flags = [] if rust else ["--protocol", "bdp" if revisioned else "v0"]
            run("remote", "add", name, endpoint, *flags)
            if helpers:
                run("remote", "login", name, "--provider", "test-" + name)
            else:
                run("remote", "login", name, "--token-env", variable(name))
        resource = "notes/a" if revisioned else "docs-42"
        west, east = ("//" + name + "/" + resource for name in names[:2])
        rows = json.loads(run("show", west, resource, east, west))
        check([row.get("body", row)["title"] for row in rows] == ["west", "east", "east", "west"],
              "same URL account order")
        print("PASS same URL distinct accounts, mixed and repeated reads")
        if rust:
            run("-R", "east", "delete", west, refuse=True, conflict=True)
        elif revisioned:
            run("-R", "east", "bdp", "delete", west, "--force", refuse=True, conflict=True)
        else:
            run("-R", "east", "update", west, "--title", "changed", refuse=True, conflict=True)
            run("update", west, east, "--title", "changed", refuse=True, conflict=True)
        check(not server.unexpected, "same URL conflicting mutation reached service")
        print("PASS same URL conflicting mutation refused before effects")
        if helpers:
            north = "//north/" + resource

            def titles(*args):
                data = json.loads(run("show", *args))
                return [x.get("body", x)["title"] for x in (data if isinstance(data, list) else [data])]

            check(titles(west, north, east) == ["west", "north", "east"], "mount isolation")
            for bad in ("denied", "malformed"):
                run("remote", "login", "west", "--provider", "test-" + bad, refuse=True)
                check(bad + " login" in (root / "events").read_text().splitlines(), "missing negative action")
                check(titles(west) == ["west"], "failed replacement")
            run("remote", "logout", "west")
            check("person logout" in (root / "events").read_text().splitlines(), "missing logout")
            check(titles(east, north) == ["east", "north"], "logout crossed accounts or mounts")
            run("show", west, refuse=True)
            check(not server.unexpected, "unexpected service request")
            print("PASS helper mounts, refused replacement and logout isolation")


class RefService(BaseHTTPRequestHandler):
    """A reflected operation with positional, named, repeated and constrained inputs."""
    timeout = 5

    def log_message(self, *args):
        pass

    def answer(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/team/":
            self.server.unexpected.append("registration discovery")
            self.send_error(401)
        elif self.path == "/sys/capabilities":
            scope = dict(revisionModel="unversioned", idModel="reusable", storageClasses=[])
            self.answer(dict(id=dict(id="sys/capabilities"), type="capabilities",
                             body=dict(scope=scope, basis=dict(call={}, operations={}))))
        elif self.path == "/-/operations":
            params = [
                dict(name="source", type=dict(kind="ref"), required=True,
                     metadata=dict(extern=dict(cli=dict(positional=0)))),
                dict(name="link", type=dict(kind="ref")),
                dict(name="links", type=dict(kind="array", element=dict(kind="ref"))),
                dict(name="literal", type=dict(kind="scalar", of="string")),
                dict(name="local", type=dict(kind="ref", localOnly=True)),
                dict(name="pinned", type=dict(kind="ref", pinned=True)),
            ]
            self.answer([dict(id=dict(id="sys/packages/demo/inspect"), type="operation",
                              body=dict(memberName="demo/inspect", signature=dict(parameters=params)),
                              metadata=dict(extern=dict(cli=dict(name="probe"))))])
        else:
            self.server.unexpected.append("retargeted discovery")
            self.send_error(404)

    def do_POST(self):
        if self.path != "/sys/packages/demo/inspect/-/call":
            self.server.unexpected.append("retargeted call")
            self.send_error(404)
            return
        size = int(self.headers["Content-Length"])
        self.server.calls.append(json.loads(self.rfile.read(size))["arguments"])
        self.answer(dict(callId="probe", cause="test", outcome=dict(kind="success", value={"ok": True})))


def references(binary, root):
    env = dict(HOME=str(root), BDP_HOME=str(root / "client"), TMPDIR=str(root), PATH="/usr/bin:/bin")
    with fixture(RefService) as server:
        server.calls = []
        here = f"http://127.0.0.1:{server.server_port}"
        there = here + "/team"
        def call(*args):
            return subprocess.run([binary, *args, "--json"], cwd=root, env=env, timeout=10,
                                  stdin=subprocess.DEVNULL, capture_output=True)

        check(call("remote", "add", "west", there).returncode == 0, "reference setup")
        if server.unexpected:
            print("GAP remote add contacted the reference endpoint during setup")
        endpoint = "pipe:" + shlex.join([str(binary), "serve", "--rc7"])
        check(call("remote", "add", "child", endpoint).returncode == 0, "local setup")
        ref = "//west/folder/doc@r7"
        wire = dict(scope=there, id="folder/doc", rev="r7")
        probe = ["--scope", here, "probe"]
        controls = [
            ("bind", [ref, "--link", ref, "--links", ref, "--links", "doc", "--literal", ref],
             dict(source=wire, link=wire, links=[wire, dict(id="doc")], literal=ref)),
            ("pinned", ["doc", "--pinned", ref], dict(source=dict(id="doc"), pinned=wire)),
            ("local-only", ["doc", "--local", ref], None),
            ("pin-required", ["doc", "--pinned", "//west/doc"], None),
            ("private-endpoint", ["//child/doc"], None),
            ("unknown-name", ["//unknown/doc"], None),
            ("ambiguous", ["//west/doc@r7@r8"], None),
        ]
        failed = []
        for label, args, expected in controls:
            server.calls.clear()
            server.unexpected.clear()
            result = call(*probe, *args)
            if expected is None:
                ok = result.returncode > 0 and not server.calls
            else:
                ok = result.returncode == 0 and server.calls == [expected]
            if not ok or server.unexpected:
                failed.append(label)
                print("FAIL typed", label)
            else:
                print("PASS typed", label)
        check(not failed, "typed reference checks failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--bdp", type=Path)
    choice.add_argument("--bd", type=Path)
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument("--revisioned", action="store_true", help="test bd against a revisioned BDP fixture")
    profile.add_argument("--references", action="store_true", help="test the bdp projection profile")
    parser.add_argument("--helpers", action="store_true", help="exercise disposable v1 accounts")
    args = parser.parse_args()
    if args.helpers and (args.references or (args.bdp and args.revisioned)):
        parser.error("use --helpers with bd, bd --revisioned or bdp")
    binary = args.bd or args.bdp
    if not binary.is_absolute() or not binary.is_file():
        parser.error("absolute binary path required")
    with binary.open("rb") as stream:
        print("binary SHA-256", hashlib.file_digest(stream, "sha256").hexdigest())
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        if args.helpers:
            same_url(binary, root, args.revisioned or bool(args.bdp), True, bool(args.bdp))
        elif args.revisioned:
            if args.bdp:
                parser.error("the revisioned fixture requires bd")
            bd_revisioned(binary, root)
        elif args.references:
            if args.bd:
                parser.error("the reference fixture requires the bdp projection profile")
            references(binary, root)
        elif args.bd:
            with fixture(V0) as server:
                exercise(binary, root, server)
        else:
            exercise(binary, root)

    if args.bd and not args.helpers:
        with tempfile.TemporaryDirectory() as tmp:
            same_url(binary, Path(tmp).resolve(), args.revisioned)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as exc:
        print("FAIL", str(exc) if type(exc) is ValueError else type(exc).__name__)
        raise SystemExit(1) from None
