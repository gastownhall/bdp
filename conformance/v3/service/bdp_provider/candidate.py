"""Anonymous, bounded C0 reads. No package roster or Call dispatch."""

import hashlib
import http.client
import json
import re
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from . import (
    Check,
    Failure,
    Incomplete,
    JSON,
    LINES,
    decode,
    exchange,
    require,
    service_links,
)

SOURCE = "674abd7983e4d7d422cd6ab0d672c7c174ae4ec3"
SHA = "862795fbb44fce8414b36aad1f38dbc5ff61a01d8ea30b5e6405e2d2ceaae7e2"
VERSION = "0.2.3-rc.7.0"
MD = "text/markdown"
CAP = "-/capabilities"
MEMBERS = {"types": "BeadType", "operations": "Operation"}
MAX_PAGES = 3


class Untested(Exception):
    pass


def same(a, b):
    require(
        json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True),
        "representations differ, repeat against a stable view",
    )


def point_path(identifier):
    parts = identifier.split("/")
    if any(s in ("", ".", "..") or "\\" in s for s in parts):
        raise Untested("cannot safely construct a point URL for this ID")
    return "/".join("%2D" if s == "-" else quote(s, safe="") for s in parts)


def continuation(root, target):
    require(
        isinstance(target, str)
        and target.isascii()
        and not re.search(r"[\x00-\x20\x7f#\\]|%(?![0-9a-fA-F]{2})", target),
        "next must be a complete HTTP(S) URL without fragment",
    )
    try:
        u, base = urlsplit(target), urlsplit(root)

        def origin(x):
            return x.scheme, x.hostname, x.port or (443 if x.scheme == "https" else 80)

        require(
            u.username is None and u.port != 0 and origin(u) == origin(base),
            "next leaves the public origin or contains credentials",
        )
    except ValueError:
        raise Failure("invalid next URL") from None
    prefix = base.path + "-/pages/"
    token = u.path.removeprefix(prefix)
    require(
        u.path.startswith(prefix)
        and token
        and "/" not in token
        and unquote(token) not in (".", ".."),
        "next must use mounted /-/pages/{token}",
    )
    # Keep the connection pinned to the operator's origin. Preserve opaque query bytes.
    return "-/pages/" + token + ("?" + u.query if "?" in target else "")


class Candidate(Check):
    def __init__(self, root):
        self.root = root
        self.results = []
        self.validators = {}
        self.limit = 2
        self.checked_bodies = set()
        self.missing_input = False
        schema = Path(__file__).with_name("c0.schema.json").read_bytes()
        if hashlib.sha256(schema).hexdigest() != SHA:
            raise Incomplete("C0 schema digest mismatch, reinstall the checker")
        self.defs = decode(schema)["$defs"]

    def get(self, path, accept=JSON, media=JSON, point=False, refusal=None):
        # Protocol §3.5 waives missing values only on the four bootstrap
        # routes, including their first pages. A continuation is a new route.
        if self.missing_input and path.partition("?")[0] not in (
            "",
            CAP,
            "-/types",
            "-/operations",
        ):
            raise Untested("required request metadata unavailable without a default")
        status, headers, raw = exchange(self.root, path, accept)
        if path and status in (401, 403):
            if path == CAP:
                require(
                    status == 401 and headers.get("WWW-Authenticate"),
                    "protected capabilities require a 401 challenge",
                )
            raise Untested(f"HTTP {status}, anonymous access denied")
        if status == 410 and path.startswith("-/pages/"):
            raise Incomplete("continuation expired")
        require(status == (refusal or 200), f"unexpected HTTP {status}")
        if refusal:
            require(
                headers.get_content_type() == "application/problem+json",
                "expected Problem",
            )
            problem = decode(raw)
            self.validate("core.Problem", problem)
            code = "invalid-parameter" if refusal == 400 else "not-acceptable"
            require(
                problem["status"] == status
                and problem["code"] == code
                and problem["type"] == "tag:bdp.dev,2026:problem/" + code,
                "wrong Problem",
            )
            return
        vary = ",".join(headers.get_all("Vary", [])).lower().split(",")
        require("accept" in map(str.strip, vary), "missing Vary: Accept")
        require(headers.get_content_type() == media, f"expected {media}")
        if point:
            require(
                service_links(headers, self.root + path) == {self.root},
                "expected Link rel=service to the mounted root",
            )
        if media == MD:
            require(raw.decode("utf8").strip(), "empty Markdown")
            return
        if media == LINES:
            require(not raw or raw.endswith(b"\n"), "expected final JSONL LF")
            return [decode(line) for line in raw.split(b"\n")[:-1]]
        return decode(raw)

    def sample(self, label, fn, *args):
        try:
            result = fn(*args)
        except Untested as exc:
            self.record("untested", label, str(exc))
        except Failure as exc:
            self.record("fail", label, str(exc))
        except UnicodeError:
            self.record("fail", label, "invalid text encoding")
        else:
            self.record("pass", label, "checked")
            return result

    def bootstrap(self, path):
        doc = self.get(path, point=bool(path))
        if not path:
            self.validate("core.ServiceDescriptor", doc)
            require(
                doc["version"] == VERSION, f"expected {VERSION}, check selected profile"
            )
            require(
                doc["links"]["serviceMeta"] == self.root + CAP, "wrong serviceMeta URL"
            )
        else:
            self.validate("core.Capabilities", doc)
            # Defaults apply on the service. Never synthesize BDP-Meta headers.
            self.missing_input = any(
                param.get("required", False) and "default" not in param
                for param in doc.get("requestMetadata", [])
            )
            basis = doc["basis"]
            scope = doc["scope"]
            self.versioned = scope["revisionModel"] == "versioned"
            if self.versioned:
                require(
                    scope["idModel"] == "permanent", "versioned IDs must be permanent"
                )
            else:
                require("revisions" not in basis, "revisions requires versioning")
            for name in ("list", "revisions"):
                require(
                    basis.get(name, {}).get("maxLimit", 1) > 0, "nonpositive maxLimit"
                )
            self.limit = min(2, int(basis["list"].get("maxLimit", 2)))
            for name in ("call", "revisions", "changes", "import", "export"):
                if name not in basis:
                    self.record("unsupported", name, "absent from basis")
                else:
                    self.record("untested", name, "advertised, outside this sample")
        return doc

    def rows(self, kind, items):
        require(isinstance(items, list), "expected array")
        by_id = {}
        for i, row in enumerate(items):
            self.validate("core.Resource", row, f"/{i}")
            key = row["id"]["id"]
            require(
                key and key not in by_id and not row.get("retired"),
                f"/{i} invalid live ID or duplicate",
            )
            if kind in MEMBERS:
                name = MEMBERS[kind]
                require(row["type"] == name, f"/{i} expected Model {name}")
                # Model [member-address] applies to installed representations.
                # A declaration may omit its authority before installation.
                body = row["body"]
                require(isinstance(body, dict), f"/{i}/body expected descriptor")
                for field in ("packageAuthority", "memberName"):
                    require(
                        isinstance(body.get(field), str) and body[field].strip(),
                        f"/{i}/body/{field} required on installed {name}",
                    )
                # Reuse validation only for byte-equivalent parsed bodies in this run.
                token = (
                    name,
                    hashlib.sha256(
                        json.dumps(row["body"], sort_keys=True).encode()
                    ).digest(),
                )
                if token not in self.checked_bodies:
                    self.validate("model." + name, row["body"], f"/{i}/body")
                    self.checked_bodies.add(token)
            by_id[key] = row
        if kind == "list":
            require(
                len(items) <= self.limit and list(by_id) == sorted(by_id),
                "List exceeds limit or is out of ID order",
            )
        return by_id

    def collection(self, kind, path, accept=JSON):
        return self.rows(kind, self.get(path, accept, accept or JSON))

    def pages(self, kind, path, expected):
        path += ("&" if "?" in path else "?") + "pageSize=1"
        items, seen = [], set()
        for i in range(MAX_PAGES):
            require(path not in seen, "repeated continuation")
            seen.add(path)
            page = self.get(path, JSON if not i else None)
            require(
                isinstance(page, dict)
                and isinstance(page.get("items"), list)
                and len(page["items"]) <= 1,
                "expected Page with at most one item",
            )
            if i == 1:
                same(page, self.get(path, None))
            if kind != "list":
                for key, item in self.rows(kind, page["items"]).items():
                    require(key in expected, "page contains unexpected descriptor")
                    same(expected[key], item)
            items.extend(page["items"])
            rows = self.rows(kind, items)
            if "next" not in page:
                if kind == "list":
                    # The unpaged window may end early.
                    same(list(rows.items())[: len(expected)], list(expected.items()))
                else:
                    same(rows, expected)
                if not i:
                    self.record("untested", kind + " continuation", "no next link")
                return
            path = continuation(self.root, page["next"])
            if self.missing_input:
                self.record(
                    "untested",
                    kind + " continuation",
                    "required request metadata unavailable without a default",
                )
                return
        self.record("untested", kind + " remaining pages", "three-page budget reached")

    def point(self, kind, key, row):
        path = point_path(key)
        for accept in (JSON, "*/*"):
            actual = self.get(path, accept, JSON, True)
            if kind in MEMBERS:
                self.rows(kind, [actual])
            same(actual, row)
            if self.versioned:
                require(
                    actual["id"].get("rev"), "missing resolved revision on versioned Show"
                )

    def after(self, rows):
        key = next(iter(rows))
        path = "-/list?limit=1&after=" + quote(key, safe="")
        items = self.rows("list", self.get(path))
        require(
            len(items) <= 1 and all(k > key for k in items),
            "expected exclusive after bound and limit=1",
        )
        if len(rows) > 1:
            same(list(items.items()), list(rows.items())[1:2])

    def run(self):
        for path in ("", CAP):
            label = "GET /" + path
            doc = self.sample(label + " JSON", self.bootstrap, path)
            if doc is None:
                self.record("untested", "dependent checks", "bootstrap unavailable")
                return
            self.sample(
                label + " wildcard",
                lambda: same(self.get(path, "*/*", JSON, bool(path)), doc),
            )
            for accept in (None, MD):
                self.sample(
                    label + " " + (accept or "default"),
                    self.get,
                    path,
                    accept,
                    MD,
                    bool(path),
                )
            self.sample(
                label + " JSONL refusal", self.get, path, LINES, None, False, 406
            )
        for kind in ("types", "operations", "list"):
            path = "-/" + kind
            label = "GET /" + path
            if kind == "list":
                path += f"?limit={self.limit}"
            rows = self.sample(label + " JSON", self.collection, kind, path)
            if rows is None:
                self.record(
                    "untested", kind + " dependent checks", "collection unavailable"
                )
                continue
            for accept in (LINES, "*/*", None):
                if accept is None and kind != "list":
                    self.sample(label + " default", self.get, path, None, MD)
                else:
                    self.sample(
                        label + " " + (accept or "default"),
                        lambda: same(
                            self.rows(
                                kind,
                                self.get(
                                    path, accept, LINES if accept == LINES else JSON
                                ),
                            ),
                            rows,
                        ),
                    )
            if kind != "list":
                self.sample(label + " Markdown", self.get, path, MD, MD)
            self.sample(label + " pages", self.pages, kind, path, rows)
            self.sample(
                label + " zero pageSize",
                self.get,
                "-/" + kind + "?pageSize=0",
                JSON,
                None,
                False,
                400,
            )
            if kind == "list" and rows:
                self.sample(label + " after", self.after, rows)
            if not rows:
                self.record("untested", kind + " point", "no visible entries")
            for i, (key, row) in enumerate(list(rows.items())[:2]):
                self.sample(
                    f"{label} item {i} point GET", self.point, kind, key, row
                )
        self.record(
            "untested",
            "outside sample",
            "visibility completeness, custom body semantics, package authority closure, Markdown content, remaining points, authentication and writes",
        )


def report(root, as_json):
    try:
        check = Candidate(root)
        check.run()
        results = check.results
    except (Incomplete, OSError, http.client.HTTPException, RecursionError) as exc:
        results = check.results if "check" in locals() else []
        detail = (
            str(exc)
            if isinstance(exc, Incomplete)
            else "check connectivity, TLS and response framing"
        )
        results.append(dict(status="incomplete", case="C0", detail=detail))
    statuses = {r["status"] for r in results}
    code = 2 if "incomplete" in statuses else int("fail" in statuses)
    if as_json:
        print(
            json.dumps(
                dict(
                    profile="c0",
                    source=SOURCE,
                    schema=SHA,
                    readCalls=False,
                    results=results,
                    exit=code,
                )
            )
        )
    else:
        print(f"BDP C0 anonymous GET sample ({SOURCE[:8]})")
        for r in results:
            print(f"{r['status'].upper():11} {r['case']}  {r['detail']}")
    return code
