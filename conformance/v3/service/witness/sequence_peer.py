"""Read-only checks against a freshly launched, local in-memory bdp-rs.

No arbitrary origin, redirects, retries after throttling, or discovery link
following. Bound request count, response size and duration. No client CLI.
"""
import hashlib
import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.parse import urlencode

from jsonschema import ValidationError

from .test_sequences import NAMED, PIN, PATHS, valid

PEERS = {
    "45caac9dacaf8726bd64150b088617267d24facbc28e20c8e66d3b65953dfb7b":
        "0959a9026e85b05169d140fb56520b6c3829d099",
    "8675cf4f82936d9cc48764009ca568b80a5a5c46d21d0e59c667eb5248de12ba":
        "369c2cf21a2551de9bc9fcb5e2eba23b97314d9e",
}


class Reader:
    def __init__(self, port):
        self.port = port
        self.results = []

    def get(self, path, status=200, schema=None, code=None, headers=None):
        if len(self.results) >= 24:
            raise RuntimeError("request budget exhausted")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            conn.request("GET", path, headers=headers or {})
            r = conn.getresponse()
            if r.status == 429:
                raise RuntimeError("stopped on 429")
            framed = r.length is not None or r.chunked
            data = r.read(1_048_577)
            if len(data) > 1_048_576 or r.length:
                raise RuntimeError("oversize or incomplete response")
        finally:
            conn.close()
        row = dict(path=path, status=r.status, checks=[], failures=[])
        self.results.append(row)

        def check(ok, label):
            row["checks" if ok else "failures"].append(label)
        check(r.status == status, "status "+str(status))
        if status == 304:
            check(not data, "no body")
            return None
        route = path.partition("?")[0]
        if route.endswith("/-/revisions"):
            route = "/{id}/-/revisions"
        elif not route.startswith("/-/"):
            route = "/{id}" if route != "/" else None
        mime = r.headers.get_content_type()
        row["media"] = mime
        if route:
            allowed = PATHS[route]["get"]["responses"].get(str(r.status), {}).get("content", {})
            check(mime in allowed, "OpenAPI status/media")
        else:
            check(mime == "application/json", "discovery JSON")
        if r.status != status:
            row["unexpected"] = data[:350].decode(errors="replace")
            return None
        try:
            if schema == "ExportRecord":
                check(framed and data.endswith(b"\n"), "framed LF export")
                rows = [json.loads(line) for line in data.splitlines()]
                check(len(rows) == 2, "empty disposable export")
                if len(rows) >= 2:
                    valid("ExportBegin", rows[0])
                    valid("ExportEnd", rows[-1])
                    row["changeOrdinal"] = rows[0].get("changeOrdinal", "<omitted>")
                    check(row["changeOrdinal"] == 0, "zero cut")
                    check(rows[-1]["count"] == 0, "zero records")
                return None
            if schema == "ChangeEvent":
                check(framed, "explicit completion")
                check(not data or data.endswith(b"\n"), "LF")
                check("accept" in r.getheader("Vary", "").lower(), "Vary Accept")
                check("no-store" in r.getheader("Cache-Control", ""), "no-store")
                check(not data, "empty in-memory feed")
                for line in data.splitlines():
                    valid(schema, json.loads(line))
                return None
            body = json.loads(data)
            valid(schema, body)
            if schema == "Problem":
                if code:
                    check(body["code"] == code, "code "+code)
                check(body["status"] == status, "Problem.status")
            if schema == "ResourcePage":
                check("no-store" in r.getheader("Cache-Control", ""), "no-store")
                check(len(body["items"]) <= 1, "limit")
            if path == "/sys/capabilities":
                valid("Capabilities", body["body"])
                check(body["type"] == "capabilities", "reserved type")
                check(body["id"]["id"] == "sys/capabilities", "identity")
                row["storageClass"] = body.get("storageClass", "<omitted>")
                if "storageClass" in body:
                    check(body["storageClass"] == "intrinsic", "intrinsic")
                row["authority"] = body.get("authority")
                if row["authority"]:
                    check(body["authority"] == {"scope":"uri", "rev":PIN,
                          "id":"https://github.com/gastownhall/bdp/blob/main/specs/generated/core.md"},
                          "core authority")
                row["offered"] = sorted(body["body"]["core"])
            if path == "/":
                row["version"] = body["version"]
                row["revision"] = body.get("revision")
                check(body.get("revision") == PIN, "peer target pin")
            return body
        except (KeyError, ValueError, TypeError, ValidationError) as exc:
            row["failures"].append(str(exc)[:300])
            return None

    def run(self):
        self.get("/", schema="ServiceDescriptor")
        caps = self.get("/sys/capabilities", schema="Resource")
        if caps is None:
            return
        core = caps["body"]["core"]
        rev = caps["id"].get("rev")
        if rev:
            self.get("/sys/capabilities", 304, headers={"If-None-Match": '"'+rev+'"'})
            self.get("/sys/capabilities?"+urlencode({"revision": rev}), 400, "Problem",
                     "invalid-parameter")
        else:
            self.results[-1]["failures"].append("missing intrinsic validator")
        if "revisions" in core:
            self.get("/sys/capabilities/-/revisions", 400, "Problem", "invalid-parameter")
        self.get("/v3-probe-absent", 404, "Problem", "resource-not-found")
        if "enumerate" in core:
            self.get("/-/enumerate?limit=1", schema="ResourcePage")
            for query in ["limit=0", "limit=-1", "sort=broken"]:
                self.get("/-/enumerate?"+query, 400, "Problem", "invalid-parameter")
        if "export" in core and "changes" in core:
            self.get("/-/export", schema="ExportRecord")
            for query in ("filter=%5B%5D", "sort=%5B%5D", "request=%7B%7D"):
                self.get("/-/export?"+query, 400, "Problem")
        if "changes" in core:
            self.get("/-/changes?limit=1", schema="ChangeEvent")
            for query in ["limit=0", "after=-1"]:
                self.get("/-/changes?"+query, 400, "Problem", "invalid-parameter")
            self.get("/-/changes", 406, "Problem", "not-acceptable",
                     headers={"Accept": "application/json"})


def main(binary):
    with Path(binary).open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
        if not NAMED or digest not in PEERS:
            raise RuntimeError("expected the named profile and designated local binary")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen([binary, "--scope", "rust:inmem:", "serve", "--bind",
                             "127.0.0.1:"+str(port)], stdout=sys.stderr)
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError("server exited")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.2):
                    break
            except ConnectionRefusedError:
                time.sleep(.05)
        else:
            raise RuntimeError("server did not start")
        reader = Reader(port)
        reader.run()
        print(json.dumps(dict(pin=PIN, peer=PEERS[digest], sha256=digest,
                              requests=reader.results), indent=2))
        return int(any(row["failures"] for row in reader.results))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
