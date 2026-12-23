"""Run the same isolated helper regressions against explicit Unix client binaries."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import secrets
import signal
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
routes = runpy.run_path(str(HERE / "check-qualified-cli.py"))
install = runpy.run_path(str(HERE / "check-credential-helper.py"))["install"]
check = routes["check"]
NAMES = ["first", "second", "third"]


class Client:
    def __init__(self, binary, profile, root, server):
        self.binary, self.root, self.server = binary, root, server
        rust = profile == "bdp"
        self.v0 = profile == "v0"
        self.flags = [] if rust else ["--protocol", "v0" if self.v0 else "bdp"]
        self.path = "docs-42" if self.v0 else "notes/a"
        self.url = f"http://127.0.0.1:{server.server_port}/a"
        self.env = dict(HOME=str(root), TMPDIR=str(root), XDG_CONFIG_HOME=str(root / ".config"),
                        PATH=str(Path(sys.executable).parent) + ":/usr/bin:/bin", DO_NOT_TRACK="1",
                        FOO_PROFILE="fixture-profile", BD_TEST="excluded", BEADS_TEST="excluded",
                        GIT_CEILING_DIRECTORIES=str(root), BD_NO_UPDATE="1")
        home = root / ".config/bd"
        if rust:
            home = root / "client"
            self.env["BDP_HOME"] = str(home)
        self.control = root / "control.json"
        self.mode()
        self.tokens = {name: secrets.token_hex(24) for name in NAMES + ["replacement"]}
        install(root, home, [(name, name, self.url, self.tokens[name]) for name in NAMES])
        self.catalog = home / "authn.json"
        server.deleted = set()
        server.accounts = {"Bearer " + token: "west" for token in self.tokens.values()}
        server.reflect = rust
        server.protected = True
        server.attempts = []
        server.reject = None
        server.tokens = self.tokens

    def mode(self, **modes):
        self.control.write_text(json.dumps(modes))

    def calls(self):
        path = self.root / "calls"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def run(self, *args, fail=False, interrupt=False):
        with subprocess.Popen([self.binary, *args, "--json"], env=self.env, cwd=self.root,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              start_new_session=True) as proc:
            try:
                if interrupt:
                    deadline = time.monotonic() + 8
                    while not (self.root / "waiting").exists():
                        check(proc.poll() is None and time.monotonic() < deadline, "middle action not reached")
                        time.sleep(.02)
                    proc.send_signal(signal.SIGINT)
                out, err = proc.communicate(timeout=8 if interrupt else 20)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
        check(all(t.encode() not in out + err for t in self.tokens.values()), "private output")
        check(proc.returncode > 0 if fail else proc.returncode == 0, "unexpected exit " + " ".join(args[:2]))
        self.output = out + err
        if args[0] == "remote":
            return json.loads(out or err)
        return None

    def add(self, name, url=None):
        self.run("remote", "add", name, url or self.url, *self.flags)

    def login(self, name, provider, fail=False):
        return self.run("remote", "login", name, "--provider", provider, fail=fail)

    def start(self):
        self.add("one")
        self.login("one", "first")

    def read(self, name="one", fail=False):
        return self.run("show", "//" + name + "/" + self.path, fail=fail)


def environment(c):
    c.mode(first="environment")
    c.start()
    c.read()


def diagnostics(c):
    c.start()
    c.mode(first="diagnostics")
    c.read(fail=True)
    check(b"probe-diagnostic" in c.output and b"discard-this-tail" not in c.output, "diagnostic bounds")


def canonical(c):
    # Stop in the local helper before any credential or service interaction.
    c.mode(first="record")
    entries = json.loads(c.catalog.read_text())
    values = ["https://localhost/M/", "https://localhost/M"]
    entries[0]["resources"] = values
    c.catalog.write_text(json.dumps(entries))
    tokens = c.root / "synthetic.json"
    tokens.write_text(json.dumps({json.dumps(["first", v]): c.tokens["first"] for v in values}))
    for name, spelling, expected in zip(NAMES, ["HTTPS://LOCALHOST:443/M/", *values],
                                        [values[0], *values]):
        c.add(name, spelling)
        before = len(c.calls())
        c.login(name, "first", fail=True)
        check(c.calls()[before:] == [["first", "login", expected, False]], "canonical resource or origin")


def selection(c):
    c.add("one")
    ids = {row["id"] for row in c.run("remote", "providers", "one") if row.get("eligible")}
    check(ids.issuperset(NAMES), "eligible IDs")
    c.run("remote", "login", "one", fail=True)
    check(b"ambiguous" in c.output.lower() and all(n.encode() in c.output for n in NAMES), "ambiguity")
    check(not c.calls(), "activation before selection")
    c.login("one", "first")
    before = len(c.calls())
    c.run("remote", "login", "one")
    calls = c.calls()[before:]
    check(calls and all(row[:2] == ["first", "get"] for row in calls), "saved provider")
    if c.flags:
        check("bearer" in ids, "missing built-in")
        c.run("remote", "login", "one", "--provider", "bearer", "--with-token", fail=True)
        check(b"unknown provider" not in c.output.lower() and b"token" in c.output.lower(), "built-in selection")


def shared(c):
    c.start()
    c.add("two")
    entries = json.loads(c.catalog.read_text())
    entries.append(dict(entries[0], id="other"))
    c.catalog.write_text(json.dumps(entries))
    c.login("two", "other")
    c.login("one", "first")
    check([r[1] for r in c.calls()].count("login") == 1, "mutating shared login")
    c.read("two")
    prior = c.run("remote", "show", "two")
    c.mode(first="interaction")
    c.login("two", "first", fail=True)
    check(b"logout" in c.output.lower(), "missing logout recovery")
    c.mode(second="malformed")
    c.login("two", "second", fail=True)
    check(prior == c.run("remote", "show", "two"), "changed registration")
    c.read()
    c.read("two")
    check(all(r[:2] != ["first", "logout"] for r in c.calls()), "live credential retired")
    rows = c.run("remote", "logout", "one", "two")
    check([r["name"] for r in rows] == ["one", "two"] and
          all(r["removed"] and sorted(r["aliases"]) == ["one", "two"] for r in rows), "shared aliases")
    calls = c.calls()
    check(sum(r[1] == "logout" for r in calls) == 1, "duplicate helper logout")
    row, = c.run("remote", "logout", "two", fail=True)
    check(row["error"]["code"] == "unavailable" and row["removed"] is False and
          row["aliases"] == row["directories"] == [] and row["revocation"] == "notRequested", "repeat logout")
    c.read("one", fail=True)
    check(c.calls() == calls, "implicit reactivation")


def conflict(c):
    c.start()
    c.add("two")
    entries = json.loads(c.catalog.read_text())
    entries.append(dict(entries[0], id="other", config=dict(account="first", profile="different")))
    c.catalog.write_text(json.dumps(entries))
    calls = c.calls()
    c.login("two", "other", fail=True)
    check(calls == c.calls() and b"conflict" in c.output.lower(), "conflicting configuration")
    c.read()


def malformed(c):
    c.add("one")
    for mode in ("missing-version", "bad-version", "bad-action"):
        c.mode(first=mode)
        before = len(c.calls())
        c.login("one", "first", fail=True)
        check([r[1] for r in c.calls()[before:]] == ["login"], "invalid error caused fallback")
        check("provider" not in c.run("remote", "show", "one"), "invalid binding")


def cancel(c, verb):
    for name in NAMES:
        c.add(name)
        c.login(name, name)
    prior = c.run("remote", "show", "third")
    before = len(c.calls())
    action = "logout" if verb == "logout" else "get"
    c.mode(second="wait-" + action)
    args = ["remote", verb, *NAMES]
    rows = c.run(*args, fail=True, interrupt=True)
    check([r["name"] for r in rows] == NAMES and "error" not in rows[0] and
          all(r["error"]["code"] == "cancelled" for r in rows[1:]), "cancellation rows")
    check(not any(r[0] == "third" for r in c.calls()[before:]), "continued after cancellation")
    check(c.calls()[-1][:2] == ["second", action], "action after cancellation")
    if verb == "whoami":
        check(all(row.get("state") == "unavailable" for row in rows[1:]), "cancelled identity state")
    if verb == "logout":
        check(rows[2].get("aliases") == rows[2].get("directories") == [] and rows[2].get("removed") is False
              and rows[2].get("revocation") == "notRequested", "unstarted logout")
    check(prior == c.run("remote", "show", "third"), "third registration changed")
    c.read("third")


def refresh(c, mode):
    c.start()
    server = c.server
    token = c.tokens["first" if mode == "same" else "replacement"]
    challenge = dict(scheme="Bearer", error="invalid_token")
    server.challenge = 'Bearer error="invalid_token"'
    if mode == "challenge":
        challenge["realm"] = "a,b"
        server.challenge = ('Basic realm="skip", Bearer realm="a,b", error="invalid_token", '
                            'scope="one", Scope="two", resource_metadata="' + "x" * 1025 + '", unknown="skip"')
    (c.root / "refresh.json").write_text(json.dumps(dict(token=token, challenge=challenge)))
    server.reject = mode
    before = len(c.calls())
    c.read(fail=mode not in ("retry", "challenge"))
    expected = ["first", "replacement"] if mode in ("retry", "twice", "challenge") else ["first"]
    check(server.attempts == expected, "credential replay sequence")
    calls = c.calls()[before:]
    check(all(row[:2] == ["first", "get"] for row in calls), "unexpected action on retry")
    check([r[3] for r in calls] == ([False] if mode == "forbidden" else [False, True]), "refresh count")
    check((c.root / "refresh-validated").exists() == (mode != "forbidden"), "refresh inputs")
    if mode in ("same", "twice"):
        check(any(word in c.output.lower() for word in (b"401", b"reject", b"unauth")), "lost rejection")


def service(base):
    class Recording(base):
        def do_GET(self):
            server = self.server
            if getattr(server, "reject", None) and self.path.endswith(("/docs-42", "/notes/a")):
                header = self.headers.get("Authorization")
                name = next((k for k, v in server.tokens.items() if header == "Bearer " + v), None)
                if name and (not server.attempts or self.path == server.initial):
                    server.initial = self.path
                    server.attempts.append(name)
                    if name != "replacement" or server.reject == "twice":
                        self.send_response(403 if server.reject == "forbidden" else 401)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("WWW-Authenticate", server.challenge)
                        self.end_headers()
                        self.wfile.write(b'{"code":"unauthorized","message":"rejected"}')
                        return
            super().do_GET()
    return Recording


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bd", type=Path)
    parser.add_argument("--bdp", type=Path)
    parser.add_argument("--only", action="append", choices=["canonical", "environment", "diagnostics", "selection", "shared", "conflict", "malformed",
                        "login", "whoami", "logout", "retry", "challenge", "same", "twice", "forbidden"])
    args = parser.parse_args()
    if not (args.bd or args.bdp):
        parser.error("supply --bd or --bdp")
    failures = 0
    for profile, binary in (("v0", args.bd), ("bdp-http", args.bd), ("bdp", args.bdp)):
        if not binary:
            continue
        if not binary.is_absolute() or not binary.is_file():
            parser.error("trusted absolute executable required")
        with binary.open("rb") as stream:
            print(profile, hashlib.file_digest(stream, "sha256").hexdigest())
        tests = [(fn.__name__, fn, []) for fn in (canonical, environment, diagnostics, selection, shared, conflict, malformed)]
        tests += [(name, cancel, [name]) for name in ("login", "whoami", "logout")]
        tests += [(name, refresh, [name]) for name in ("retry", "challenge", "same", "twice", "forbidden")]
        for name, fn, extra in tests:
            if args.only and name not in args.only:
                continue
            handler = service(routes["V0" if profile == "v0" else "BdpRead"])
            try:
                with tempfile.TemporaryDirectory() as tmp, routes["fixture"](handler) as server:
                    client = Client(binary, profile, Path(tmp).resolve(), server)
                    fn(client, *extra)
                    check(not server.unexpected, "unexpected request")
                print("PASS", profile, name)
            except (ValueError, OSError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired) as e:
                failures += 1
                print("FAIL", profile, name, str(e) if type(e) is ValueError else type(e).__name__)
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
