"""Replay the remote v0.1.0 bd profile with an explicitly supplied executable."""
import argparse
import hashlib
import os
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "extensions/packages/remote/v0.1.0/conformance"
SENTINEL = "synthetic-remote-fixture-only"


class Service(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        path = urlsplit(self.path).path
        pin = self.headers.get("Bd-Project-Id")
        status = 200
        auth = self.headers.get("Authorization")
        if auth == "Bearer " + SENTINEL + "-denied":
            server.events.append("denied")
            status = 401
            data = dict(code="unauthorized", message="synthetic rejection")
        elif server.require_login and auth != "Bearer " + SENTINEL:
            server.events.append("wrong-account")
            status = 401
            data = dict(code="unauthorized", message="expected prior login")
        elif pin and pin != server.project:
            server.events.append("refused")
            status = 400
            data = dict(code="invalid_argument", reason="project_mismatch", message="project changed")
        elif path == "/team/v0/beads/context":
            if server.interrupt:
                remove = server.interrupt
                server.interrupt = None
                server.events.append(remove())
            server.events.append("context")
            data = dict(api_version="v0", wire_revision=2, project_id=server.project)
        elif path == "/team/v0/beads/issues/docs-42":
            server.events.append("issue")
            data = dict(revision="1", id="docs-42", title="Fixture", status="open", issue_type="task")
        else:
            server.events.append("unexpected")
            self.send_error(404)
            return
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def match(actual, expected, values, field="result"):
    """Check named fields and exact array cardinality/order. Never print client output."""
    if isinstance(expected, dict):
        require(isinstance(actual, dict), field + " must be an object")
        for key, value in expected.items():
            if value is None:
                require(key not in actual, field + "." + key + " must be absent")
            else:
                require(key in actual, field + "." + key + " missing")
                match(actual[key], value, values, field + "." + key)
    elif isinstance(expected, list):
        require(isinstance(actual, list) and len(actual) == len(expected), field + " row count")
        for i, item in enumerate(expected):
            match(actual[i], item, values, f"{field}[{i}]")
    elif expected == "$message":
        require(isinstance(actual, str) and actual.strip(), field + " empty")
    else:
        value = values.get(expected, expected)
        require(type(actual) is type(value) and actual == value, field + " mismatch")


def replay(binary, case, home, server, offline):
    root = home / "workspace"
    root.mkdir()
    env = dict(HOME=str(home), PATH="/usr/bin:/bin", TMPDIR=str(home),
               XDG_CONFIG_HOME=str(home / "config"), XDG_CACHE_HOME=str(home / "cache"),
               XDG_DATA_HOME=str(home / "data"), GIT_CEILING_DIRECTORIES=str(home),
               DO_NOT_TRACK="1", BD_NO_UPDATE="1", BEADS_HTTP_POLICY_CACHE_TTL="off")
    if offline:
        env["BDP_HOME"] = str(home / "bdp")
    url = f"http://127.0.0.1:{server.server_port}/team"
    server.project = "project-one"
    server.events = []
    server.interrupt = None

    def remove_during_login():
        try:
            edit = subprocess.run([binary, "remote", "remove", "work", "--json"], cwd=root,
                                  env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
            if edit.returncode == 0:
                return "removed"
        except (OSError, subprocess.TimeoutExpired):
            pass
        return "edit-failed"

    # Only this adapter supplies argv. Corpus symbols never become arguments.
    commands = {
        "add": ["remote", "add", "work", url],
        "invalidAdd": ["remote", "add", "work", url, "--default", "user"],
        "invalidDefault": ["remote", "default", "work", "--for", "directory"],
        "other": ["remote", "add", "office", url],
        "show": ["remote", "show", "work"],
        "missing": ["remote", "show", "absent"],
        "list": ["remote", "list"],
        "select": ["remote", "default", "work"],
        "inspect": ["remote", "default"],
        "clear": ["remote", "default", "--clear"],
        "collision": ["remote", "default", "work", "--clear"],
        "connect": ["connect", "work"],
        "connectOffice": ["connect", "office"],
        "remove": ["remote", "remove", "work"],
        "force": ["remote", "remove", "work", "--force"],
        "providers": ["remote", "providers", "work"],
        "identity": ["remote", "whoami", "office", "work", "office"],
        "preflight": ["remote", "whoami", "work", "absent"],
        "mixed": ["remote", "login", "work", "--all", "--with-token"],
        "methods": ["remote", "login", "work", "--browser", "--device"],
        "replacement": ["remote", "login", "work", "--token-env", "BD_TOKEN_REPLACEMENT"],
        "login": ["remote", "login", "work", "--token-env", "BD_TOKEN_FIXTURE"],
        "logout": ["remote", "logout", "work", "office", "work"],
        "use": ["-R", "work", "show", "docs-42"],
        "changedProject": ["-R", "work", "show", "docs-42"],
    }
    commands["retained"] = commands["use"]
    commands["race"] = commands["login"]
    require(case["scenario"] and len(case["scenario"]) == len(case["expected"]), "bad step count")
    for action, check in zip(case["scenario"], case["expected"], strict=True):
        require(action in commands, "unknown fixture action")
        if action == "changedProject":
            server.project = "project-two"
        server.require_login = action == "retained"
        server.events.clear()
        child = env.copy()
        if action == "race":
            server.interrupt = remove_during_login
        if action == "replacement":
            child["BD_TOKEN_REPLACEMENT"] = SENTINEL + "-denied"
        if action in ("login", "race", "logout", "retained", "replacement"):
            child["BD_TOKEN_FIXTURE"] = SENTINEL
        result = subprocess.run([binary, *commands[action], "--json"], cwd=root, env=child,
                                capture_output=True, stdin=subprocess.DEVNULL, timeout=15)
        require(SENTINEL.encode() not in result.stdout + result.stderr, "private output")
        require(result.returncode >= 0 and (result.returncode == 0) == check["ok"],
                action + " exit status")
        events = server.events
        if action == "changedProject":
            require(events in (["refused"], ["context"]), "changed project not guarded")
        elif action == "replacement":
            require(events == ["denied"], "unexpected replacement interaction")
        elif action == "retained":
            require(events in (["context", "issue"], ["issue"]), "previous account not retained")
        elif action == "use":
            require(events == ["context", "issue"], "first use not verified")
        elif action == "race":
            require(events == ["removed", "context"], "concurrent removal or login replay")
        elif action == "login":
            require(events == ["context"], "login verification")
        else:
            require(not events, action + " contacted service")
        if "json" in check:
            data = json.loads(result.stdout or result.stderr)
            if action in ("select", "inspect", "clear"):
                require("placement" not in data, "obsolete placement in DefaultSelection")
            if action == "providers" and isinstance(data, list):
                data = [item for item in data if isinstance(item, dict) and item.get("id") == "bearer"]
            if action == "race" and isinstance(data, list) and data and isinstance(data[0], dict):
                error = data[0].get("error")
                if isinstance(error, dict) and error.get("code") == "unavailable":
                    raise ValueError("race expected conflict, got unavailable")
            match(data, check["json"], {"$url": url, "$root": str(root)}, action)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True, help="absolute path to trusted bd")
    parser.add_argument("--offline-only", action="store_true",
                        help="run only shared bd/bdp registration and fallback scenarios")
    args = parser.parse_args()
    if not args.binary.is_absolute() or not args.binary.is_file() or not os.access(args.binary, os.X_OK):
        parser.error("supply an absolute executable file path")
    binary = args.binary.resolve()
    subprocess.run([sys.executable, ROOT / "scripts/check-extensions.py"], check=True)
    with binary.open("rb") as stream:
        print("binary SHA-256", hashlib.file_digest(stream, "sha256").hexdigest())
    counts = dict(pass_count=0, failed=0, unsupported=0)
    shared = {"add", "other", "invalidAdd", "invalidDefault", "show", "missing",
              "list", "select", "inspect", "clear", "collision", "remove", "force"}
    for row in json.loads((CORPUS / "index.json").read_bytes())["cases"]:
        if row["wireProfile"] == "beads.credential/v1":
            continue  # Already scored separately by check-extensions.
        key = row["id"]
        case = json.loads((CORPUS / row["path"]).read_bytes())
        if isinstance(case["scenario"], str):
            print("UNSUPPORTED", key, "no executable fixture")
            counts["unsupported"] += 1
            continue
        if args.offline_only and not set(case["scenario"]).issubset(shared):
            print("UNSUPPORTED", key, "outside shared offline profile")
            counts["unsupported"] += 1
            continue
        try:
            with tempfile.TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), Service) as server:
                worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
                worker.start()
                try:
                    replay(binary, case, Path(tmp).resolve(), server, args.offline_only)
                finally:
                    server.shutdown()
                    worker.join()
        except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
            print("FAIL", key, str(exc) if type(exc) is ValueError else type(exc).__name__)
            counts["failed"] += 1
        else:
            print("PASS", key)
            counts["pass_count"] += 1
    print(json.dumps(counts))
    return 1 if counts["failed"] else 0 if counts["pass_count"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
