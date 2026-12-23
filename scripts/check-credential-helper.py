#!/usr/bin/env python3
"""Offline beads.credential/v1 message checks. No program is selected from a fixture."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.parse import urlsplit

VERSION = "beads.credential/v1"
CORPUS = Path(__file__).resolve().parents[1] / "extensions/packages/remote/v0.1.0/conformance"


def require(condition):
    if not condition:
        raise ValueError("invalid helper message")


def unique(pairs):
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def fields(obj, names):
    require(isinstance(obj, dict))
    known = names.split()
    folded = {key.lower() for key in known}
    require(all(key in known or key.lower() not in folded for key in obj))


def request(doc):
    fields(doc, "apiVersion kind resource origin action interactive refresh refused_token_sha256 challenge config client")
    require(doc["apiVersion"] == VERSION and doc["kind"] == "CredentialRequest")
    action = doc["action"]
    require(action in ("get", "login", "logout") and doc["interactive"] is (action == "login"))
    url = urlsplit(doc["resource"])
    require(url.scheme in ("http", "https") and url.hostname and url.username is None)
    require(not any(x in doc["resource"] for x in "?#"))
    host = url.hostname.encode("idna").decode().lower()
    if ":" in host:
        host = "[" + host + "]"
    port = url.port if url.port is not None else (443 if url.scheme == "https" else 80)
    prefix = f"{url.scheme}://{host}"
    if port != (443 if url.scheme == "https" else 80):
        prefix += f":{port}"
    require(doc["resource"] == prefix + url.path)
    require(doc["origin"] == f"{url.scheme}://{host}:{port}")
    fields(doc["client"], "name version")
    require(all(isinstance(doc["client"][k], str) and doc["client"][k] for k in ("name", "version")))
    config = doc.get("config", {})
    require(isinstance(config, dict) and all(isinstance(v, str) for v in config.values()))
    require(doc["refresh"] is ("refused_token_sha256" in doc))
    if doc["refresh"]:
        require(action == "get" and re.fullmatch("[a-f0-9]{64}", doc["refused_token_sha256"]))
    if "challenge" in doc:
        c = doc["challenge"]
        require(doc["refresh"] and isinstance(c, dict) and c["scheme"].lower() == "bearer")
        require(set(c) <= {"scheme", "realm", "scope", "error", "resource_metadata"})
        require(all(re.fullmatch("[ -~]{0,256}", v) for v in c.values()) and sum(map(len, c.values())) <= 1024)


def response(doc):
    kind = doc["kind"]
    require(not {"token", "username"} & {k.lower() for k in doc})
    envelope = "apiVersion kind "
    if kind == "CredentialError":
        fields(doc, envelope + "error error_description supported")
        code = doc["error"]
        require(code in ("interaction_required", "access_denied", "invalid_request",
                         "temporarily_unavailable", "unsupported_version", "unsupported_action"))
        require(isinstance(doc.get("error_description", ""), str))
        require(("supported" in doc) == (code == "unsupported_version"))
        if code == "unsupported_version":
            versions = doc["supported"]
            require(isinstance(versions, list) and versions and doc["apiVersion"] in versions
                    and all(isinstance(v, str) and v for v in versions))
            return
    else:
        require(kind in ("Status", "Credential"))
        names = envelope + "subject expirationTimestamp"
        require(isinstance(doc.get("subject", ""), str))
        if kind == "Credential":
            names += " access_token token_type scope expires_in"
            token = doc["access_token"]
            require(isinstance(token, str) and token and not any(
                c.isspace() or unicodedata.category(c) == "Cc" for c in token))
            require(doc.get("token_type", "Bearer").lower() == "bearer")
            require(isinstance(doc.get("scope", ""), str))
            if "expirationTimestamp" not in doc:
                seconds = doc.get("expires_in", 60)
                require(type(seconds) is int and 1 <= seconds <= 31536000)
        else:
            require("access_token" not in {k.lower() for k in doc})
        fields(doc, names)
        if "expirationTimestamp" in doc:
            ts = doc["expirationTimestamp"]
            require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", ts, re.ASCII))
            datetime.fromisoformat(ts)
    require(doc["apiVersion"] == VERSION)


def accepts(raw, incoming):
    try:
        require(len(raw) <= (8192 if incoming else 65536))
        doc = json.loads(raw.decode("utf8"), object_pairs_hook=unique, parse_constant=lambda _: require(False))
        require(isinstance(doc, dict))
        (request if incoming else response)(doc)
        return True
    except (ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError):
        return False


def check_cases():
    count = 0
    for case in json.loads((CORPUS / "index.json").read_bytes())["cases"]:
        if case["wireProfile"] != VERSION:
            continue
        raw = (CORPUS / case["path"]).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == case["sha256"])
        payload = json.loads(raw)
        scenario = payload["scenario"]
        require(scenario["direction"] in ("request", "response"))
        require(accepts(scenario["message"].encode(), scenario["direction"] == "request") is payload["expected"])
        count += 1
    require(count)
    print("PASS", count, "helper messages")


def upstream(directory, suffix):
    digest = hashlib.sha256()
    for group, expected, count in [("invalid", False, 65), ("valid", True, 18)]:
        paths = sorted((directory / group).glob("*.json" + suffix))
        require(len(paths) == count)
        for path in paths:
            data = path.read_bytes()
            name = path.relative_to(directory).as_posix().removesuffix(suffix)
            digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
            if accepts(data, path.name.startswith("request-")) != expected:
                raise SystemExit("FAIL " + name)
    require(digest.hexdigest() == "f5e1d200979b52ad8c6c8722fd871f5d5f3d7c23ac1ea59f720d715b1c7d3b31")
    print("PASS pinned helper fixtures (18 valid, 65 invalid)")


def synthetic(action):
    """Run only as the disposable executable next to its synthetic inputs."""
    def reply(kind, **values):
        print(json.dumps(dict(apiVersion=VERSION, kind=kind, **values)))
        raise SystemExit(int(kind == "CredentialError"))

    root = Path(__file__).resolve().parent
    raw = os.environ.get("BEADS_CREDENTIAL_REQUEST", "").encode()
    try:
        version = json.loads(raw.decode("utf8"), object_pairs_hook=unique)["apiVersion"]
    except (ValueError, KeyError, TypeError, RecursionError):
        reply("CredentialError", error="invalid_request")
    if version != VERSION:
        reply("CredentialError", error="unsupported_version", supported=[VERSION])
    if not accepts(raw, True):
        reply("CredentialError", error="invalid_request")
    doc = json.loads(raw)
    if doc["action"] != action or any(
            k.startswith(("BEADS_", "BD_")) and k != "BEADS_CREDENTIAL_REQUEST" for k in os.environ):
        reply("CredentialError", error="invalid_request")
    account = doc.get("config", {}).get("account")
    key = json.dumps([account, doc["resource"]])
    tokens = json.loads((root / "synthetic.json").read_bytes())
    if key not in tokens:
        reply("CredentialError", error="access_denied")
    with (root / "events").open("a") as events:
        print(account, action, file=events)
    control = root / "control.json"
    if control.exists():
        mode = json.loads(control.read_text()).get(account, "")
        if mode == "environment" and os.environ.get("FOO_PROFILE") != "fixture-profile":
            reply("CredentialError", error="invalid_request")
        # Store only synthetic identifiers, never a token or raw request.
        with (root / "calls").open("a") as calls:
            print(json.dumps([account, action, doc["resource"], doc["refresh"]]), file=calls)
        if mode == "wait-" + action:
            (root / "waiting").touch()
            time.sleep(10)
            reply("CredentialError", error="temporarily_unavailable")
        if mode == "record":
            reply("CredentialError", error="access_denied")
        if mode == "interaction":
            reply("CredentialError", error="interaction_required")
        if mode == "diagnostics":
            print("probe-diagnostic" + " test " * 800 + "discard-this-tail", file=sys.stderr)
            raise SystemExit(1)
        if mode == "bad-action":
            reply("CredentialError", error="unsupported_action", supported=None)
        if mode == "missing-version":
            reply("CredentialError", error="unsupported_version")
        if mode == "bad-version":
            reply("CredentialError", error="unsupported_version", supported=["beads.credential/v2"])
        if doc["refresh"]:
            expected = json.loads((root / "refresh.json").read_text())
            if (doc.get("challenge") != expected["challenge"] or
                    doc["refused_token_sha256"] != hashlib.sha256(tokens[key].encode()).hexdigest()):
                reply("CredentialError", error="invalid_request")
            (root / "refresh-validated").touch()
            reply("Credential", access_token=expected["token"], expires_in=5)
        # A second mutating login overwrites the existing fixture session.
        slot = root / hashlib.sha256(key.encode()).hexdigest()
        if action == "login" and account != "robot":
            slot.write_text("changed" if slot.exists() and slot.read_text() != "removed" else "active")
        if action == "logout" and slot.exists():
            slot.write_text("removed")
        if action == "get" and account != "robot":
            if not slot.exists() or slot.read_text() != "active":
                reply("CredentialError", error="interaction_required")
    if account == "denied":
        reply("CredentialError", error="access_denied")
    if account == "malformed" or (control.exists() and mode == "malformed"):
        reply("Status", access_token=tokens[key])
    if action == "get":
        reply("Credential", access_token=tokens[key], subject=account)
    if account == "robot":
        reply("CredentialError", error="unsupported_action")
    reply("Status", subject=account)


def install(root, home, bindings):
    """Product-specific fixture setup. Nothing here prescribes a registry format."""
    helper = root / "bd-credential-synthetic"
    helper.write_bytes(Path(__file__).read_bytes())
    helper.chmod(0o700)
    tokens = {}
    entries = []
    for name, account, resource, token in bindings:
        require(urlsplit(resource).hostname == "127.0.0.1")
        tokens[json.dumps([account, resource])] = token
        entries.append(dict(id=name, helper=str(helper), resources=[resource], config=dict(account=account)))
    home.mkdir(parents=True, mode=0o700, exist_ok=True)
    for path, data in [(root / "synthetic.json", tokens), (home / "authn.json", entries)]:
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(json.dumps(data))
    return helper


def exercise():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        origin = "http://127.0.0.1:8181"
        bindings = [("one", "person", origin + "/a", "first"),
                    ("two", "robot", origin + "/a", "second"),
                    ("three", "person", origin + "/b", "third")]
        program = install(root, root / "config", bindings)
        for _, account, resource, token in bindings:
            for action in ("login", "get", "logout"):
                doc = dict(apiVersion=VERSION, kind="CredentialRequest", resource=resource, origin=origin,
                           action=action, interactive=action == "login", refresh=False,
                           config=dict(account=account), client=dict(name="fixture", version="1"))
                result = subprocess.run([program, action], cwd=root, timeout=5, capture_output=True,
                                        stdin=subprocess.DEVNULL, env=dict(PATH=str(Path(sys.executable).parent)
                                        + os.pathsep + "/usr/bin:/bin", BEADS_CREDENTIAL_REQUEST=json.dumps(doc)))
                require(not result.stderr and accepts(result.stdout, False))
                value = json.loads(result.stdout)
                if action == "get":
                    require(result.returncode == 0 and value["kind"] == "Credential" and value["access_token"] == token)
                elif account == "robot":
                    require(result.returncode > 0 and value["error"] == "unsupported_action")
                else:
                    require(result.returncode == 0 and value["kind"] == "Status")
        print("PASS synthetic helper actions, two accounts, two mounts")


if __name__ == "__main__" and Path(__file__).name == "bd-credential-synthetic":
    if len(sys.argv) != 2:
        raise SystemExit(1)
    synthetic(sys.argv[1])
elif __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, help="pinned #8839 credhelper directory")
    parser.add_argument("--exercise", action="store_true", help="run the synthetic helper directly")
    args = parser.parse_args()
    upstream(CORPUS / "credhelper", ".fixture")
    if args.fixtures:
        upstream(args.fixtures, "")
    check_cases()
    if args.exercise:
        exercise()
