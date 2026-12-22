"""Exercise the synthetic 02bc076 authn fixture over two private H2 channels."""
import argparse
import copy
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time

from h2.config import H2Configuration
from h2.connection import H2Connection
from h2.events import DataReceived, ResponseReceived, StreamEnded

PACKAGE = Path(__file__).resolve().parents[1] / "extensions/packages/authn/v0.1.0"
INVENTORY = json.loads((PACKAGE / "generated/child-inventory.json").read_bytes())
BASE = "http://127.0.0.1:1"
RESOURCES = [BASE + "/alpha", BASE + "/beta"]


def require(ok):
    if not ok:
        raise ValueError("profile mismatch")


class Channel:
    def __init__(self, sock, authority):
        self.sock = sock
        self.authority = authority
        self.conn = H2Connection(config=H2Configuration(header_encoding="utf-8"))
        self.conn.initiate_connection()
        self.sock.settimeout(5)

    def exchange(self, path, args=None):
        stream = self.conn.get_next_available_stream_id()
        headers = [(":method", "GET" if args is None else "POST"), (":scheme", "http"),
                   (":authority", self.authority), (":path", path)]
        if args is not None:
            headers.append(("content-type", "application/json"))
        self.conn.send_headers(stream, headers, end_stream=args is None)
        if args is not None:
            self.conn.send_data(stream, json.dumps({"arguments": args}).encode(), end_stream=True)
        buf = bytearray()
        valid = False
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            self.sock.sendall(self.conn.data_to_send())
            packet = self.sock.recv(65536)
            require(packet)
            for event in self.conn.receive_data(packet):
                if getattr(event, "stream_id", stream) != stream:
                    continue
                if isinstance(event, ResponseReceived):
                    fields = dict(event.headers)
                    valid = fields.get(":status") == "200" and fields.get("content-type") == "application/json"
                elif isinstance(event, DataReceived):
                    buf.extend(event.data)
                    require(len(buf) <= 65536)
                    self.conn.acknowledge_received_data(event.flow_controlled_length, stream)
                elif isinstance(event, StreamEnded):
                    require(valid)
                    return json.loads(buf)
        raise TimeoutError

    def call(self, op, *, refused=False, **args):
        reply = self.exchange("/sys/packages/authn/" + op + "/-/call", args)
        outcome = reply["outcome"]
        if refused:
            require(outcome["kind"] == "failure" and "value" not in outcome)
            return
        require(outcome["kind"] == "success" and isinstance(outcome["value"], dict))
        return outcome["value"]


@contextmanager
def child(fixture, root, binding):
    # A stream socket pair also supplies the child's fd 0/1 for the stdio case.
    parent, endpoint = socket.socketpair()
    with parent, endpoint, tempfile.TemporaryFile() as diagnostics:
        pipe = binding == "pipe"
        fd = endpoint.fileno()
        env = {"BDP_USP_FD": str(fd)} if pipe else {}
        io = subprocess.DEVNULL if pipe else fd
        proc = subprocess.Popen(
            [sys.executable, "-I", fixture, root / "accounts", json.dumps(RESOURCES), '["provision"]', ""],
            stdin=io, stdout=diagnostics if pipe else io, stderr=diagnostics,
            cwd=root, env=env, pass_fds=(fd,) if pipe else ())
        endpoint.close()
        try:
            yield Channel(parent, "usp.invalid" if pipe else "stdio.invalid")
        finally:
            parent.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            require(proc.returncode == 0 and diagnostics.tell() == 0)


def verify_inventory(rows):
    ids = [row["id"]["id"] for row in rows]
    for expected in INVENTORY:
        path = expected["id"]["id"]
        require(ids.count(path) == 1)
        body = rows[ids.index(path)]["body"]
        for key in ("packageAuthority", "signature"):
            require(body[key] == expected["body"][key])


def inventory_controls():
    verify_inventory(list(reversed(INVENTORY)))
    wrong = copy.deepcopy(INVENTORY)
    wrong[1]["body"]["signature"]["parameters"].reverse()
    for rows in (INVENTORY[1:], INVENTORY + INVENTORY[:1], wrong):
        try:
            verify_inventory(rows)
        except ValueError:
            continue
        raise ValueError("accepted incompatible inventory")


def open_provider(channel):
    basis = channel.exchange("/sys/capabilities")["body"]["basis"]
    require(basis["call"] == {} and "operations" in basis)
    verify_inventory(channel.exchange("/-/operations"))
    offer = channel.call("describe", resource=RESOURCES[0])
    require(offer == dict(methods=["provision"], canIdentify=True, canRevoke=False, acceptsNonce=False))


def replay(fixture, root, binding):
    resource, other = RESOURCES
    tokens = [secrets.token_hex(24) for _ in range(2)]
    targets = []
    # A deliberately absent fixture directory makes the synthetic save fail.
    store = root / "accounts"
    with child(fixture, root, binding) as channel:
        open_provider(channel)
        channel.call("login", resource=resource, input=dict(kind="provision", token=tokens[0]),
                     refused=True)
        store.mkdir(mode=0o700)
        for token in tokens:
            login = channel.call("login", resource=resource, input=dict(kind="provision", token=token))
            require(login["kind"] == "complete" and login["account"] and token not in str(login))
            targets.append(dict(resource=resource, account=login["account"]))
        require(targets[0] != targets[1])

    with child(fixture, root, binding) as channel:
        open_provider(channel)
        def authorize(target, base, refused=False):
            return channel.call("authorize", target=target, method="GET", proofUri=base + "/note",
                                refused=refused)
        for target, token in zip(targets, tokens):
            require(channel.call("identity", target=target) == {"kind": "unknown"})
            value = authorize(target, resource)
            require(value["attempt"] and value["presentation"] == dict(kind="bearer", token=token))
        authorize(targets[0], other, refused=True)
        authorize(dict(targets[0], resource=other), other, refused=True)
        for target, token in zip(targets, tokens):
            require(authorize(target, resource)["presentation"]["token"] == token)
            require(channel.call("logout", target=target, revoke=False) ==
                    dict(removed=True, revocation="notRequested"))
            require(channel.call("identity", target=target) == {"kind": "signedOut"})
            authorize(target, resource, refused=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", required=True, type=Path)
    args = parser.parse_args()
    if not args.fixture.is_absolute() or not args.fixture.is_file():
        parser.error("supply a trusted absolute fixture path")
    print("fixture SHA-256", hashlib.sha256(args.fixture.read_bytes()).hexdigest())
    inventory_controls()
    for binding in ("pipe", "stdio"):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                replay(args.fixture, Path(tmp).resolve(), binding)
        except Exception as exc:
            print("FAIL", binding, type(exc).__name__)
            return 1
        print("PASS", binding, "inventory controls, failed save, two accounts, restart, private calls, refusal, logout, cleanup")
    print("UNSUPPORTED bearer fixture: pending flows, consent, cancellation, nonce feedback")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
