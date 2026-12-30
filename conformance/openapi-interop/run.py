"""Generate an unmodified Fetch SDK from Lumen, compile it, and test loopback HTTP."""
import argparse
import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry

HERE = Path(__file__).resolve().parent
BUNDLE = HERE.parents[1] / "specs/generated/combined"


def validate(document, route, rows):
    schema = document["paths"][route]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
    # Resolve the generated document's local refs without retrieving remote schemas.
    root = {"components": document["components"], "allOf": [schema]}
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(root, registry=Registry())
    error = next(validator.iter_errors(rows), None)
    if error:
        raise ValueError(f"{route} {error.json_path} violates {error.validator} at {error.schema_path}")


VERSION = "0.2.3-rc.8.1.3"


def verify(document):
    if document["info"]["version"] != VERSION:
        raise ValueError("document version drift")
    for path in document["paths"].values():
        for verb in ("get", "post"):
            if verb in path:
                headers = [p for p in path[verb].get("parameters", [])
                           if p.get("in") == "header" and p["name"] == "BDP-Version"]
                if len(headers) != 1 or headers[0]["schema"].get("const") != VERSION:
                    raise ValueError("header version drift")


def probe(base, negative, profile):
    locks = HERE.parent / "v3"
    pin = ((locks / "set1.sha256").read_text().strip() if profile == "set1" else
           json.loads((locks / "combined-identities.json").read_text())["manifest"])
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}(/v-bdp)?", base):
        raise ValueError("expected a loopback URL with port and root or /v-bdp mount")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        authority = json.loads((BUNDLE.parent / profile / "manifest.json").read_bytes())["authorities"]["core"]
        bindings = json.dumps({"core/list": {"id": "actions/42", "authority": authority}})
        (work / "bindings.json").write_text(bindings)
        (work / "target.ts").write_text("export const base = " + json.dumps(base) + ";")
        shutil.copy(HERE / "probe.ts", work)
        shutil.copy(HERE / "segments.ts", work)
        shutil.copy(HERE / "structured.ts", work)
        src = HERE.parents[1] / "specs/src"
        example, = re.findall(r"`\?(bdp-args=[^`]+)`", (src / "protocol.lumen.md").read_text())
        windows = re.findall(r"^GET (/(?:blog/)?actions/42/-/call\?bdp-args=\S+) HTTP",
                             (src / "packages/core/core.lumen.md").read_text(), re.M)
        (work / "examples.ts").write_text(
            f"export const example = {json.dumps(example)};\nexport const windows = {json.dumps(windows)};")
        emit = [
            sys.executable, "-B", HERE.parents[1] / "scripts/run-lumen.py", "openapi", BUNDLE.parent / profile,
            "--rc813-manifest", pin, "--protocol", HERE.parents[1] / "specs/src/protocol.lumen.md",
            "--bindings", "bindings.json", "--server", base, "-o", "service.json",
        ]
        if negative:
            prior = emit.copy()
            prior[prior.index("--rc813-manifest")] = "--rc812-manifest"
            bad = subprocess.run(prior, cwd=work, capture_output=True, text=True)
            if not bad.returncode or "unexpected Protocol wire version" not in bad.stderr:
                raise RuntimeError("expected previous selector to reject current Protocol")
            stale = emit.copy()
            stale[stale.index("--rc813-manifest") + 1] = "0" * 64
            bad = subprocess.run(stale, cwd=work, capture_output=True, text=True)
            if not bad.returncode or "digest mismatch" not in bad.stderr:
                raise RuntimeError("expected stale manifest refusal")
            for name in ("core/show", "core/invoke"):
                row = {"id": "actions/42", "authority": authority if name == "core/invoke" else "urn:example:stale"}
                (work / "bindings.json").write_text(json.dumps({name: row}))
                bad = subprocess.run(emit, cwd=work, capture_output=True, text=True)
                if not bad.returncode or "wrong transport or authority: " + name not in bad.stderr:
                    raise RuntimeError("expected binding refusal for " + name)
            (work / "bindings.json").write_text(bindings)
        subprocess.run(emit, cwd=work, check=True)
        doc = work / "service.json"
        document = json.loads(doc.read_bytes())
        verify(document)
        if negative:
            old = json.loads(doc.read_bytes())
            header, = [p for p in old["paths"]["/-/list"]["get"]["parameters"]
                       if p["name"] == "BDP-Version"]
            header["schema"]["const"] = "0.2.3-rc.8.1.2"
            try:
                verify(old)
            except ValueError as error:
                if str(error) != "header version drift":
                    raise
            else:
                raise RuntimeError("stale version accepted")
            print("Detected stale manifest and header before dispatch", flush=True)
        print(profile, "OpenAPI SHA256", hashlib.sha256(doc.read_bytes()).hexdigest(), flush=True)
        tools = HERE / "node_modules/.bin"

        def build():
            subprocess.run([tools / "openapi-ts", "-i", doc, "-o", "client"], cwd=work, check=True)
            subprocess.run([tools / "tsc", "--strict", "--target", "es2022", "--module",
                            "commonjs", "--outDir", "out", "probe.ts"], cwd=work, check=True)

        build()
        cmd = ["node", "out/probe.js"]
        result = subprocess.run(cmd, cwd=work, check=True, stdout=subprocess.PIPE, timeout=45)
        payloads = json.loads(result.stdout)
        routes = ["/-/list", "/-/list", "/-/operations", "/-/types"]
        for route, rows in zip(routes, payloads, strict=True):
            validate(document, route, rows)
        counts = dict(zip(["ordinary", "inclusive", "operations", "types"], map(len, payloads)))
        print(json.dumps({"base": base, **counts}), flush=True)
        if negative:
            invalid = dict(payloads[1][0], id=123)
            try:
                validate(document, "/-/list", [invalid])
            except ValueError as error:
                if "violates type" not in str(error):
                    raise
                print("Detected malformed List resource", flush=True)
            else:
                raise RuntimeError("List schema accepted a numeric resource identifier")
            paths_doc = document
            paths = paths_doc["paths"]
            paths["/-/enumerate"] = paths.pop("/-/list")
            doc.write_text(json.dumps(paths_doc))
            shutil.rmtree(work / "client")
            shutil.rmtree(work / "out")
            build()
            result = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=45)
            if not result.returncode or "route drift: " + base + "/-/enumerate" not in result.stderr:
                raise RuntimeError("stale List route was not detected\n" + result.stderr)
            print("Detected stale List route before dispatch", flush=True)


def fixture(mount, negative, profile):
    """A static loopback peer for SDK checks only. No service behavior is graded."""
    rows = json.loads((BUNDLE / "issue.members.json").read_bytes())
    op, kind = (next(row for row in rows if row["type"] == name)
                for name in ("Operation", "BeadType"))
    routes = {
        mount + "/-/list": [],
        mount + "/-/list?includeSystem=true": [op, kind],
        mount + "/-/operations": [op],
        mount + "/-/types": [kind],
    }
    seen = []

    class Peer(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            if self.path not in routes or self.headers.get("BDP-Version") != VERSION:
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("BDP-Version", VERSION)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(routes[self.path]).encode())

    with HTTPServer(("127.0.0.1", 0), Peer) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            probe(f"http://127.0.0.1:{server.server_port}{mount}", negative, profile)
        finally:
            server.shutdown()
            worker.join()
    if seen != list(routes):
        raise RuntimeError("unexpected requests: " + repr(seen))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--negative", action="store_true")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--base")
    target.add_argument("--fixture", action="store_true")
    args = parser.parse_args()
    if args.base:
        probe(args.base.removesuffix("/"), args.negative, "combined")
    else:
        for mount in ("", "/v-bdp"):
            for profile in ("set1", "combined"):
                fixture(mount, args.negative, profile)


if __name__ == "__main__":
    main()
