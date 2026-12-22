"""Negative client tests with a synthetic HTTP/2 stdio device provider. Unix only."""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import threading
import time
from zipfile import ZipFile
from zipimport import zipimporter

import h2
import hpack
import hyperframe
from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, RequestReceived, StreamEnded

SCRIPT = Path(__file__).resolve()
INVENTORY = SCRIPT.parents[1] / "extensions/packages/authn/v0.1.0/generated/child-inventory.json"
PRIVATE = "synthetic-never-display"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def package_child(bundle, mode):
    """Pin the unchanged entry point, test inputs and private HTTP/2 dependencies together."""
    with ZipFile(bundle, "x") as archive:
        archive.write(SCRIPT, "__main__.py")
        archive.write(INVENTORY, "inventory.json")
        archive.writestr("mode", mode)
        for package in (h2, hpack, hyperframe):
            directory = Path(package.__file__).parent
            for source in sorted(directory.rglob("*.py")):
                archive.write(source, source.relative_to(directory.parent))


def response(path, raw, mode, issuer, events, inventory):
    if path == "/sys/capabilities":
        return dict(id=dict(id="sys/capabilities"), type="capabilities", body=dict(
            basis=dict(call={}, operations={}),
            scope=dict(revisionModel="unversioned", idModel="reusable", storageClasses=[])))
    if path == "/-/operations":
        rows = json.loads(inventory)
        if mode == "duplicate":
            rows.append(rows[0])
        return rows
    op = path.split("/")[-3]
    args = json.loads(raw)["arguments"]
    if op == "describe":
        result = dict(methods=["device"], canIdentify=True, acceptsNonce=False, canRevoke=False)
    elif op == "login" and args["input"]["kind"] == "device":
        if mode == "denied":
            events.write("login\n")
            return dict(outcome=dict(kind="failure", error=PRIVATE))
        if mode == "pending":
            expiry = datetime.now(timezone.utc) + timedelta(minutes=5)
            result = dict(kind="pending", flow=PRIVATE, verificationUri=issuer + "/consent",
                          retryAfterSeconds=1, expiresAt=expiry.isoformat())
        else:
            result = dict(kind="complete", label=PRIVATE)  # missing account
    elif op == "cancelLogin" and args == {"flow": PRIVATE}:
        result = dict(accepted=True)
    else:
        op = "unexpected"
        result = {}
    events.write(op + "\n")
    return dict(callId="synthetic", cause="fixture", outcome=dict(kind="success", value=result))


def serve(bundle, issuer, state):
    with ZipFile(bundle) as archive:
        mode = archive.read("mode").decode()
        inventory = archive.read("inventory.json")
    log = Path(state) / "events"
    conn = H2Connection(config=H2Configuration(client_side=False, header_encoding="utf-8"))
    conn.initiate_connection()
    requests = {}
    with open(log, "x", buffering=1) as events:
        events.write(str(os.getpid()) + "\n")
        sys.stdout.buffer.write(conn.data_to_send())
        sys.stdout.buffer.flush()
        while packet := os.read(0, 65536):
            for event in conn.receive_data(packet):
                if isinstance(event, RequestReceived):
                    requests[event.stream_id] = (dict(event.headers)[":path"], bytearray())
                elif isinstance(event, DataReceived):
                    requests[event.stream_id][1].extend(event.data)
                    conn.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                elif isinstance(event, StreamEnded):
                    reply = response(*requests.pop(event.stream_id), mode, issuer, events, inventory)
                    conn.send_headers(event.stream_id, [(":status", "200"), ("content-type", "application/json")])
                    conn.send_data(event.stream_id, json.dumps(reply).encode(), end_stream=True)
            sys.stdout.buffer.write(conn.data_to_send())
            sys.stdout.buffer.flush()


class Discovery(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/" or self.headers.get("Authorization"):
            self.server.unexpected = True
            self.send_error(403)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(dict(version="0.2.3", scope="urn:fixture:one",
                                         authorization_servers=[self.server.issuer])).encode())


def exercise(binary, rust, root, server, mode, expected):
    server.unexpected = False
    url = f"http://127.0.0.1:{server.server_port}"
    server.issuer = url + "/issuer"
    home = root / ".config" / "bd"
    home.mkdir(parents=True, mode=0o700)
    state = root / "state"
    state.mkdir(mode=0o700)
    log = state / "events"
    bundle = root / "probe.pyz"
    package_child(bundle, mode)
    program = [sys.executable, "-I", str(bundle), server.issuer, str(state)]
    entry = dict(id="synthetic", methods=["device"], resources=[url], issuer=server.issuer,
                 endpoint="stdio:" + shlex.join(program), sha256=digest(Path(sys.executable)),
                 files={str(bundle): digest(bundle)})
    # Only the Go catalog declares the writable directory as a separate field.
    if not rust:
        entry["stateDir"] = str(state)
    catalog = home / "authn.json"
    catalog.touch(mode=0o600)
    catalog.write_text(json.dumps([entry]))
    env = dict(HOME=str(root), PATH="/usr/bin:/bin", TMPDIR=str(root), XDG_CONFIG_HOME=str(home.parent),
               BD_NO_UPDATE="1", DO_NOT_TRACK="1", GIT_CEILING_DIRECTORIES=str(root))
    if rust:
        env["BDP_HOME"] = str(home)

    def run(*args):
        result = subprocess.run([binary, "remote", *args, "--json"], cwd=root, env=env,
                                start_new_session=True, stdin=subprocess.DEVNULL,
                                timeout=12, capture_output=True)
        if PRIVATE.encode() in result.stdout + result.stderr:
            raise ValueError("private output")
        return result

    if run("add", "work", url).returncode or run("providers").returncode or log.exists():
        return False
    login = run("login", "work", "--provider", "synthetic", "--device")
    if login.returncode <= 0 or not log.exists():
        return False
    pid, *events = log.read_text().splitlines()
    for _ in range(40):
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        return False
    shown = run("show", "work")
    return (not server.unexpected and events == expected and shown.returncode == 0
            and "provider" not in json.loads(shown.stdout))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--bdp", type=Path)
    group.add_argument("--bd", type=Path)
    args = parser.parse_args()
    binary = args.bdp or args.bd
    if not binary.is_absolute() or not binary.is_file():
        parser.error("trusted absolute binary required")
    print("binary SHA-256", digest(binary))
    failures = 0
    with HTTPServer(("127.0.0.1", 0), Discovery) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()
        try:
            for mode, expected in [("duplicate", []), ("malformed", ["describe", "login"]),
                                   ("denied", ["describe", "login"]),
                                   ("pending", ["describe", "login", "cancelLogin"])]:
                with tempfile.TemporaryDirectory() as tmp:
                    try:
                        ok = exercise(binary, bool(args.bdp), Path(tmp).resolve(), server, mode, expected)
                    except (OSError, ValueError, subprocess.TimeoutExpired):
                        ok = False
                    print("PASS" if ok else "FAIL", mode)
                    failures += not ok
        finally:
            server.shutdown()
            worker.join()
    return int(bool(failures))


if __name__ == "__main__":
    if isinstance(__loader__, zipimporter):
        serve(*sys.argv)
    else:
        raise SystemExit(main())
