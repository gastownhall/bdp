"""Launch disposable loopback services and run historical HTTP smoke probes.

Keep the sequence oracle imports inside the historical probes. The launcher
also runs in source archives without the pinned Git objects.
"""
from contextlib import contextmanager, ExitStack
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HOST = "127.0.0.1"


def verify_listener(proc, port):
    """Never dispatch a disposable run to another process that won the bind."""
    endpoint = f"{HOST}:{port}"
    result = subprocess.run(
        [
            "lsof",
            "-nP",
            "-a",
            "-p",
            str(proc.pid),
            "-iTCP@" + endpoint,
            "-sTCP:LISTEN",
            "-Fn",
        ],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    lines = result.stdout.splitlines()
    if (
        result.returncode
        or f"p{proc.pid}" not in lines
        or "n" + endpoint not in lines
        or proc.poll() is not None
    ):
        raise RuntimeError(f"cannot verify launched listener on {endpoint}")


@contextmanager
def launch(cmd, cwd, env, *, verify=False):
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen([*cmd, str(port) if cmd[-1] == "--port" else f"{HOST}:{port}"],
                            env=env, cwd=cwd, stdout=sys.stderr)
    try:
        for _ in range(150):
            if proc.poll() is not None:
                raise RuntimeError("service exited")
            try:
                with socket.create_connection((HOST, port), .2):
                    break
            except ConnectionRefusedError:
                time.sleep(.08)
        else:
            raise RuntimeError("service startup timeout")
        if verify:
            verify_listener(proc, port)
        yield port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def populated(port):
    from .test_sequences import valid

    def request(path, value=None):
        conn = http.client.HTTPConnection(HOST, port, timeout=4)
        try:
            if value is None:
                conn.request("GET", path)
            else:
                conn.request("PUT", path, json.dumps(dict(type="sample", body=dict(n=value))),
                             {"Content-Type": "application/json"})
            r = conn.getresponse()
            data = r.read(1048577)
            if r.status != 200 or len(data) > 1048576 or r.length:
                raise RuntimeError((path, r.status, data[:100]))
            if value is None and not data.endswith(b"\n"):
                raise ValueError("missing LF")
            return [json.loads(line) for line in data.splitlines()]
        finally:
            conn.close()

    results = []
    heads = {}
    commits = []
    for key, value in (("poppy", 1), ("iris", 2), ("poppy", 3)):
        ident, = request("/"+key, value)
        commits.append(ident)
        heads[key] = (ident, value)
        changes = [valid("ChangeEvent", e) for e in request("/-/changes?limit=10")]
        begin, *records, end = request("/-/export")
        valid("ExportBegin", begin)
        valid("ExportEnd", end)
        for row in records:
            valid("Resource", row)
        checks = dict(events=[e["subject"] for e in changes] == commits,
                      cut=bool(changes) and begin.get("changeOrdinal") == changes[-1]["ordinal"] > 0,
                      count=end["count"] == len(records) == len(heads),
                      state={r["id"]["id"]: (r["id"], r["body"]["n"]) for r in records} == heads)
        results.append(dict(position=begin.get("changeOrdinal"), count=end["count"], checks=checks))
    return results


@contextmanager
def provider(kind, path):
    from .test_sequences import NAMED

    if not NAMED or kind not in ("bd", "bdp"):
        raise ValueError("expected named profile and bd or bdp")
    binary = str(Path(path).resolve(strict=True))
    with open(binary, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        root = Path(tmp)
        home, cwd, sql = root/"home", root/"home"/"service", root/"sql"
        for folder in (home, cwd, sql):
            folder.mkdir()
        env = dict(HOME=str(home), PATH=os.environ["PATH"],
                   BD_DISABLE_METRICS="1", BD_DISABLE_EVENT_FLUSH="1",
                   DOLT_CLI_DISABLE_METRICS="1", BD_EXPERIMENTAL_PROPOSED="1")
        if kind == "bd":
            # Dolt can finish a HOME config write just after server shutdown.
            stack.callback(time.sleep, 1)
            dolt = shutil.which("dolt")
            db = stack.enter_context(launch([dolt, "sql-server", "--host", HOST, "--port"], sql, env))
            stack.callback(subprocess.run, [binary, "dolt", "stop"], cwd=cwd,
                           env=env, timeout=12, stdout=sys.stderr)
            subprocess.run([binary, "init", "--server", "--external", "--server-host", HOST,
                            "--server-port", str(db), "--prefix", "demo", "--quiet",
                            "--non-interactive", "--skip-hooks", "--skip-agents"],
                           cwd=cwd, env=env, check=True, timeout=40, stdout=sys.stderr)
            cmd = [binary, "serve", "--protocol", "bdp", "--addr"]
        else:
            cmd = [binary, "--scope", "rust:inmem:", "serve", "--bind"]
        port = stack.enter_context(launch(cmd, cwd, env))
        yield port, digest


def run(kind, path):
    from .test_sequences import PIN
    from .sequence_peer import Reader

    with provider(kind, path) as (port, digest):
        conn = http.client.HTTPConnection(HOST, port, timeout=4)
        try:
            conn.request("GET", "/sys/capabilities")
            caps = json.loads(conn.getresponse().read(1048576))
        finally:
            conn.close()
        reader = Reader(port)
        reader.run()
        rows = reader.results
        ok = rows[0].get("revision") == PIN
        populated_rows = populated(port) if ok and kind == "bdp" else []
        print(json.dumps(dict(service=kind, sha256=digest, target=PIN, requests=rows,
                              advertised_call=caps["body"]["core"].get("call"),
                              authority=caps.get("authority"),
                              populated=populated_rows), indent=2))
        return int(not ok or any(r["failures"] for r in rows) or
                   any(not all(r["checks"].values()) for r in populated_rows))


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
