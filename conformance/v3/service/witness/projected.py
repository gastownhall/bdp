"""Observe projected command generation and named Call requests on loopback."""
import hashlib
import http.client
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from .test_sequences import NAMED, PIN, valid

REFLECT = "/sys/packages/stdlib/reflect/-/call"
CONTEXT = "/sys/packages/asbuilt/getContext/-/call"


def unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate request key")
    return dict(pairs)


def invocation(binary, argv, home, cwd, url=None):
    env = dict(PATH="/usr/bin:/bin", HOME=str(home), BD_DISABLE_METRICS="1",
               BD_DISABLE_EVENT_FLUSH="1")
    if url:
        env["BDP_SCOPE"] = url
    return subprocess.run([binary, *argv], cwd=cwd, env=env, timeout=6,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True)


def exercise(kind, binary, binding, operation, word, parameter, flag):
    body = dict(memberName=operation, safe=True, about="Measure a sample.",
                signature=dict(parameters=[
                    dict(name=parameter, required=True, type=dict(kind="scalar", of="string")),
                    dict(name="sealed", required=False, type=dict(kind="scalar", of="bool"))],
                    success=dict(kind="scalar", of="string")))
    address = "/sys/packages/" + binding + "/" + operation
    bd = kind == "bd"
    prefix = ["package", binding, operation] if bd else ["reflected", word]
    base = ["--"+(parameter if bd else flag), "rose quartz"]
    expected = {parameter: "rose quartz"}
    cases = [
        ("help", ["--help"], None),
        ("omitted", base, expected),
        ("false", base + ["--sealed=false"], dict(expected, sealed=False)),
        ("true", base + ["--sealed=true"], dict(expected, sealed=True)),
        ("missing", [], None),
        ("unknown", base + ["--bogus"], None),
    ]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        home, cwd = Path(tmp)/"home", Path(tmp)/"client"
        home.mkdir()
        cwd.mkdir()
        trace = Path(tmp)/"wire"
        with trace.open("wb") as log, trace.open() as events:
            server = subprocess.Popen(
                [sys.executable, "-m", "subject.projected", PIN, binding, json.dumps(body)],
                stdout=subprocess.PIPE, stderr=log, text=True)
            try:
                port = int(server.stdout.readline())
                url = "http://127.0.0.1:"+str(port)
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                conn.request("GET", address)
                member = valid("Resource", json.loads(conn.getresponse().read()))
                valid("Operation", member["body"])
                conn.close()
                events.read()
                if bd:
                    r = invocation(binary, ["connect", url, "--protocol", "bdp"], home, cwd)
                    if r.returncode or PIN not in r.stdout+r.stderr:
                        raise RuntimeError("connect did not confirm pin: "+r.stderr[:300])
                    setup = [json.loads(line) for line in events]
                    if any(e[0] == "POST" and e[1] not in (CONTEXT, REFLECT) for e in setup):
                        raise RuntimeError("unexpected call during connect")
                for name, args, want in cases:
                    argv = prefix + args + (["--json"] if bd and name != "help" else [])
                    result = invocation(binary, argv, home, cwd, None if bd else url)
                    seen = [json.loads(line) for line in events]
                    calls = [e for e in seen if e[0] == "POST" and e[1] != REFLECT]
                    errors = []
                    actual = []
                    for _, route, raw in calls:
                        req = json.loads(raw, object_pairs_hook=unique)
                        actual.append([route, req.get("arguments")])
                        if not valid_request(req):
                            errors.append("invalid Core Request")
                    if want is None:
                        if calls:
                            errors.append("unexpected dispatch")
                        if name == "help":
                            if result.returncode or not all(s in result.stdout for s in
                                                           [prefix[-1], base[0], "--sealed"]):
                                errors.append("incomplete help")
                        elif result.returncode <= 0:
                            errors.append("missing refusal")
                    else:
                        if json.dumps(actual, sort_keys=True) != json.dumps(
                                [[address+"/-/call", want]], sort_keys=True):
                            errors.append("wrong dispatch or arguments")
                        if result.returncode or "violet" not in result.stdout:
                            errors.append("missing success")
                    rows.append(dict(case=name, argv=argv, exit=result.returncode, calls=actual,
                                     reflected=any(e[1] == REFLECT for e in seen), errors=errors,
                                     diagnostic=result.stderr[:180] if errors else ""))
                if not any(row["reflected"] for row in rows):
                    raise RuntimeError("no reflection observed")
            finally:
                server.terminate()
                server.wait(timeout=3)
                server.stdout.close()
    return rows


def valid_request(req):
    from jsonschema import ValidationError
    try:
        valid("Request", req)
        return True
    except ValidationError:
        return False


if __name__ == "__main__":
    kind, path = sys.argv[1:]
    if not NAMED or kind not in ("bd", "bdp"):
        raise SystemExit("use named profile and bd or bdp")
    binary = str(Path(path).resolve(strict=True))
    with open(binary, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    rows = []
    for package in [("flora", "findPetal", "find-petal", "colorName", "color-name"),
                    ("kiln", "inspectTile", "inspect-tile", "glazeCode", "glaze-code")]:
        rows.extend(exercise(kind, binary, *package))
    print(json.dumps(dict(pin=PIN, client=kind, sha256=digest, rows=rows), indent=2))
    sys.exit(int(any(r["errors"] for r in rows)))
