"""Bounded anonymous reads against one BDP scope. Never follow peer links."""

import argparse
import hashlib
import http.client
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from jsonschema import Draft202012Validator, FormatChecker

SOURCE = "5ffb4b3988f983227403384d6caabd2306300be2"
SHA = "e8b37be2afa8559ef7ab5d0684919f2a387927104e5f5a535647732dd3788709"
INDEX = "e5981be6c227fd56ff784e7fddbedd8e314ed8c23b4368b31b286e96dd05d000"
JSON = "application/json"
LINES = "application/jsonl"
MAX_BYTES = 2 * 1024 * 1024


class Failure(Exception):
    """A checked response contradicted the profile."""


class Incomplete(Exception):
    """The checker could not obtain enough evidence."""


def require(condition, message):
    if not condition:
        raise Failure(message)


def scope(text):
    try:
        url = urlsplit(text)
        if (
            not text.isascii()
            or re.search(r"[\x00-\x20\x7f?#\\]", text)
            or url.scheme not in ("http", "https")
            or not url.hostname
            or url.username is not None
            or url.port == 0
            or re.search(r"%(?![0-9a-fA-F]{2})", url.path)
            or any(part in (".", "..") for part in unquote(url.path).split("/"))
        ):
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError(
            "use an absolute HTTP(S) scope URL without credentials, query, fragment or dot segments"
        ) from None
    return text if text.endswith("/") else text + "/"


def artifact(name, digest):
    here = Path(__file__).parent
    folder = here / "artifacts"
    if not folder.exists():
        folder = here.parent / "fixtures/rc6"
    data = (folder / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise Incomplete(f"RC6 {name} digest mismatch. Reinstall the pinned checker.")
    return json.loads(data)


def decode(data):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items), "duplicate JSON property")
        return obj

    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
        json.dumps(value, allow_nan=False, ensure_ascii=False).encode()
        return value
    except (ValueError, RecursionError):
        raise Failure("expected UTF-8 JSON with finite numbers") from None


def exchange(root, path, accept, request=None):
    url = urlsplit(root)
    cls = (
        http.client.HTTPSConnection
        if url.scheme == "https"
        else http.client.HTTPConnection
    )
    conn = cls(url.hostname, url.port, timeout=8)
    try:
        headers = {} if accept is None else {"Accept": accept}
        if request is None:
            conn.request("GET", url.path + path, headers=headers)
        else:
            headers["Content-Type"] = JSON
            conn.request("POST", url.path + path, json.dumps(request).encode(), headers)
        response = conn.getresponse()
        if response.status == 429:
            raise Incomplete("HTTP 429, retry later")
        if 300 <= response.status < 400:
            raise Failure(
                f"HTTP {response.status}, supply the final scope URL directly"
            )
        if response.status == 200 and accept == LINES:
            require(
                response.chunked or response.length is not None,
                "JSONL needs explicit completion framing",
            )
        size = response.length
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise Incomplete("response exceeds the 2 MiB checker limit")
        require(size is None or len(body) == size, "truncated response")
        return response.status, response.headers, body
    finally:
        conn.close()


def service_links(headers, resource):
    # Protect commas inside targets and quoted extension parameters.
    targets = set()
    for line in headers.get_all("Link", []):
        for part in re.findall(r'(?:<[^>]*>|"[^"]*"|[^,<"])+', line):
            target = re.match(r"\s*<([^>]*)>", part)
            if not target:
                continue
            params = part[target.end() :]
            for name, quoted, bare in re.findall(
                r';\s*([\w-]+)\s*=\s*(?:"([^"]*)"|([^;\s]+))', params
            ):
                if (
                    name.lower() == "rel"
                    and "service" in (quoted or bare).lower().split()
                ):
                    try:
                        targets.add(urljoin(resource, target[1]))
                    except ValueError:
                        raise Failure("malformed Link service target") from None
    return targets


class Check:
    def __init__(self, root):
        self.root = root
        self.defs = artifact("set1.schema.json", SHA)["$defs"]
        self.index = artifact("operations.json", INDEX)
        self.inventory = None
        self.cap_resource = None
        self.discovered = False
        self.validators = {}
        self.results = []
        self.basis = None
        self.limit = 2

    def record(self, status, case, detail):
        self.results.append({"status": status, "case": case, "detail": detail})

    def validate(self, name, value, prefix=""):
        if name not in self.validators:
            self.validators[name] = Draft202012Validator(
                {"$defs": self.defs, "$ref": "#/$defs/" + name},
                format_checker=FormatChecker(),
            )
        error = next(self.validators[name].iter_errors(value), None)
        if error:
            pointer = prefix + "".join(
                "/" + str(key).replace("~", "~0").replace("/", "~1")
                for key in error.absolute_path
            )
            why = error.validator
            if why == "required":
                why = "missing " + ", ".join(
                    k for k in error.validator_value if k not in error.instance
                )
            raise Failure(f"{name} at {pointer or '/'}: {why}")

    def discovery(self, doc):
        self.validate("core.ServiceDescriptor", doc)
        require(
            doc["links"]["serviceMeta"] == self.root + "sys/capabilities",
            "/links/serviceMeta must point to sys/capabilities under this mount",
        )
        # Grade slash spelling independently from same-mount Call eligibility.
        self.discovered = doc.get("base", self.root) in (self.root, self.root[:-1])
        require(
            doc.get("base", self.root) == self.root,
            "/base must identify the supplied root, including the mount and trailing slash",
        )
        return "RC6 service descriptor"

    def capabilities(self, doc, headers):
        self.validate("core.Resource", doc)
        require(
            doc["id"]["id"] == "sys/capabilities" and not doc.get("retired"),
            "expected live sys/capabilities representation",
        )
        caps = doc["body"]
        self.validate("core.Capabilities", caps, "/body")
        traits = caps["scope"]
        basis = caps["basis"]
        versioned = traits["revisionModel"] == "versioned"
        require(
            not versioned or traits["idModel"] == "permanent",
            "/body/scope versioned IDs must be permanent",
        )
        require(
            versioned or "revisions" not in basis,
            "/body/basis/revisions requires versioned state",
        )
        for k in ("list", "revisions"):
            require(
                basis.get(k, {}).get("maxLimit", 1) > 0,
                f"/body/basis/{k}/maxLimit must be positive",
            )
        self.cap_resource = doc
        self.basis = basis
        self.limit = min(self.limit, basis["list"].get("maxLimit", self.limit))
        require(
            service_links(headers, self.root + "sys/capabilities") == {self.root},
            'Link rel="service" must resolve to just the mounted root with trailing slash',
        )
        return "capabilities and service link"

    def collection(self, kind, items):
        require(isinstance(items, list), "expected a collection array")
        seen = set()
        previous = None
        for i, row in enumerate(items):
            self.validate("core.Resource", row, f"/{i}")
            ident = row["id"]["id"]
            require(
                not row.get("retired") and row["body"] is not None,
                f"/{i}: expected live resource",
            )
            require(ident not in seen, f"/{i}/id/id: duplicate local ID")
            seen.add(ident)
            if kind == "list":
                require(
                    previous is None or previous < ident,
                    f"/{i}/id/id: expected ascending UTF-8 order",
                )
                previous = ident
            else:
                name = "model.Operation" if kind == "operations" else "model.BeadType"
                if kind == "types" and row["type"].split("/")[-1] == "RelationshipType":
                    name = "core.RelationshipType"
                self.validate(name, row["body"], f"/{i}/body")
        if kind == "list":
            require(
                0 < len(items) <= self.limit,
                "expected a bounded first window including visible system resources when eligible",
            )
        return f"{len(items)} visible items"

    def probe(self, path, accept, kind):
        case = "GET /" + path + " " + accept.split("/")[-1]
        try:
            status, headers, raw = exchange(self.root, path, accept)
            media = headers.get_content_type()
            optional = kind in ("types", "operations")
            absent = optional and self.basis is not None and kind not in self.basis
            if status != 200:
                require(
                    media == "application/problem+json",
                    f"HTTP {status}: expected application/problem+json",
                )
                problem = decode(raw)
                self.validate("core.Problem", problem)
                code = problem["code"]
                require(
                    problem["status"] == status
                    and problem["type"] == "tag:bdp.dev,2026:problem/" + code,
                    "Problem status or type disagrees with HTTP status or code",
                )
                if status in (401, 403):
                    expected = "unauthenticated" if status == 401 else "forbidden"
                    require(code == expected, f"HTTP {status} requires {expected}")
                if absent and status == 501 and code == "capability-not-supported":
                    self.record(
                        "unsupported", case, "absent from basis, confirmed by HTTP 501"
                    )
                    return True
                if (
                    status in (401, 403)
                    and kind in ("list", "types", "operations")
                    and not absent
                ):
                    self.record(
                        "untested", case, f"HTTP {status}, anonymous access denied"
                    )
                    return True
                raise Failure(f"unexpected HTTP {status} {code}")
            require(
                not absent, "returned 200 but capability is absent from /body/basis"
            )
            require(media == accept, f"expected Content-Type {accept}")
            if accept == LINES:
                require(
                    not raw or raw.endswith(b"\n"),
                    "terminate each JSONL record with LF",
                )
                rows = [decode(line) for line in raw.split(b"\n")[:-1]]
            else:
                rows = decode(raw)
            if kind == "root":
                if isinstance(rows, dict) and isinstance(rows.get("version"), str) and rows["version"] != "0.2.3":
                    self.record("fail", case, "/version must be 0.2.3 for this RC6 profile, unsupported wire version")
                    return False
                detail = self.discovery(rows)
            elif kind == "caps":
                detail = self.capabilities(rows, headers)
            else:
                detail = self.collection(kind, rows)
                if kind == "operations" and accept == JSON:
                    self.inventory = rows
                vary = ",".join(headers.get_all("Vary", [])).lower().split(",")
                require(
                    "accept" in map(str.strip, vary),
                    "negotiated collection needs Vary: Accept",
                )
                if not rows:
                    self.record(
                        "untested",
                        case + " members",
                        "empty inventory, no member schemas exercised",
                    )
            self.record("pass", case, detail)
        except Failure as error:
            self.record("fail", case, str(error))
        except Incomplete as error:
            self.record("incomplete", case, str(error))
            return False
        except (OSError, http.client.HTTPException, RecursionError) as error:
            self.record(
                "incomplete",
                case,
                f"{type(error).__name__}, check connectivity, TLS and response framing",
            )
            return False
        return True

    def run(self, read_calls=False):
        if not self.probe("", JSON, "root"):
            return
        if not self.probe("sys/capabilities", JSON, "caps"):
            return
        for kind in ("list", "types", "operations"):
            path = "-/" + kind
            if kind == "list":
                path += f"?limit={self.limit}"
            for accept in (JSON, LINES):
                if not self.probe(path, accept, kind):
                    return
        from .packages import sample

        sample(self, read_calls)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check a BDP scope with anonymous GET requests by default."
    )
    parser.add_argument("url", type=scope, help="scope root, including any mount path")
    parser.add_argument(
        "--json", action="store_true", help="emit a machine-readable report"
    )
    parser.add_argument(
        "--read-calls",
        action="store_true",
        help="also POST up to five advertised Core and Stdlib read Calls",
    )
    parser.add_argument(
        "--profile",
        choices=("rc6", "c0"),
        default="rc6",
        help="contract to check (default rc6, c0 is GET only)",
    )
    args = parser.parse_args(argv)
    if args.profile == "c0":
        if args.read_calls:
            parser.error("--read-calls is unavailable for the GET-only C0 profile")
        from .candidate import report

        return report(args.url, args.json)
    try:
        check = Check(args.url)
        check.run(args.read_calls)
    except (Incomplete, OSError) as error:
        print(f"Cannot load pinned artifacts: {error}", file=sys.stderr)
        return 2
    check.record(
        "untested",
        "outside sample",
        "later pages, member GET parity, authorization, history, sync, full package behavior and writes",
    )
    statuses = {r["status"] for r in check.results}
    code = 2 if "incomplete" in statuses else int("fail" in statuses)
    if args.json:
        print(
            json.dumps(
                {
                    "source": SOURCE,
                    "schema": SHA,
                    "operations": INDEX,
                    "readCalls": args.read_calls,
                    "results": check.results,
                    "exit": code,
                }
            )
        )
    else:
        mode = "GET + read Calls" if args.read_calls else "GET"
        print(f"BDP RC6 {mode} sample ({SOURCE[:8]})")
        for r in check.results:
            print(f"{r['status'].upper():11} {r['case']}  {r['detail']}")
            if r["case"] == "GET / json" and r["status"] == "fail":
                print(
                    "Check the provider's intended profile. A failure against "
                    "frozen RC6 alone cannot determine validity under another profile."
                )
    return code
