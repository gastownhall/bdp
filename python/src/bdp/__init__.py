"""Synchronous, anonymous BDP client. No implicit retries or redirects."""

import http.client
import json
import re
import uuid
from urllib.parse import quote, unquote, urlencode, urlsplit


class ProtocolError(Exception):
    """An invalid or incomplete exchange."""


class Settlement(Exception):
    """A non-success Outcome or bare HTTP Problem."""

    def __init__(self, status, body):
        super().__init__(status, body)
        self.status = status
        self.body = body


def encode(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def route(identifier):
    if not isinstance(identifier, str) or any(
        part in ("", ".", "..", "-") or "\\" in part for part in identifier.split("/")
    ):
        raise ValueError("expected a local resource ID")
    return quote(identifier, safe="/")


class Client:
    def __init__(self, base, *, timeout=10):
        u = urlsplit(base)
        if (
            u.scheme not in ("http", "https")
            or u.port == 0
            or not u.hostname
            or u.username is not None
            or re.search(r"[?#\\\x00-\x20]", base)
            or any(x in (".", "..") for x in unquote(u.path).split("/"))
        ):
            raise ValueError(
                "expected an HTTP(S) scope root without credentials or query"
            )
        self.legacy = False
        self.base = u
        self.timeout = timeout

    def _exchange(self, path, payload=None):
        u = self.base
        connection = (
            http.client.HTTPSConnection
            if u.scheme == "https"
            else http.client.HTTPConnection
        )
        conn = connection(u.hostname, u.port, timeout=self.timeout)
        headers = {"Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        try:
            conn.request(
                "GET" if payload is None else "POST",
                u.path.rstrip("/") + "/" + path,
                None if payload is None else encode(payload).encode(),
                headers,
            )
            response = conn.getresponse()
            status = response.status
            if 300 <= status < 400 or response.headers.get_content_type() not in (
                "application/json",
                "application/problem+json",
            ):
                raise ProtocolError(f"HTTP {status}: expected JSON")
            size = response.length
            raw = response.read(16 * 1024 * 1024 + 1)
            if len(raw) > 16 * 1024 * 1024 or (size is not None and size != len(raw)):
                raise ProtocolError("oversized or incomplete reply")
            data = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError, http.client.HTTPException) as exc:
            raise ProtocolError(str(exc)) from exc
        finally:
            conn.close()
        if (
            isinstance(data, dict)
            and "code" in data
            and "status" in data
            and status >= 400
        ):
            raise Settlement(status, data)
        if payload is None:
            if status != 200:
                raise ProtocolError(f"unexpected HTTP {status}")
            return data
        outcome = data.get("outcome") if isinstance(data, dict) else None
        if not isinstance(outcome, dict) or "kind" not in outcome:
            raise ProtocolError("missing Outcome")
        if outcome["kind"] != "success":
            raise Settlement(status, outcome)
        if status != 200 or "value" not in outcome:
            raise ProtocolError("invalid success")
        return outcome["value"]

    def discover(self):
        return self._exchange("")

    def show(self, identifier, *, revision=None, select=None):
        query = {}
        if revision is not None:
            query["revision"] = revision
        if select is not None:
            query["select"] = encode(select)
        return self._exchange(
            route(identifier) + ("?" + urlencode(query) if query else "")
        )

    def operations(self):
        return self._exchange("-/operations")

    def types(self):
        return self._exchange("-/types")

    def call(self, operation, arguments, *, key=None):
        if key is not None and (not isinstance(key, str) or not key):
            raise ValueError("expected a nonempty key")
        if not isinstance(arguments, dict):
            raise TypeError("expected named arguments")
        request = {"arguments": arguments}
        if key is not None:
            request["idempotencyKey"] = key
        return self._exchange(route(operation) + "/-/call", request)

    def catalog(self, *, allow_legacy=True):
        if self.discover().get("version") != "0.2.3":
            raise ProtocolError("expected BDP 0.2.3")
        caps = self.show("sys/capabilities")["body"]
        self.legacy = "basis" not in caps
        if not self.legacy:
            if "operations" not in caps["basis"]:
                raise ProtocolError("operation discovery unavailable")
            return self.operations()
        if not allow_legacy:
            raise ProtocolError(
                "root commands require GET discovery. Try reflected --help"
            )
        if "call" in caps.get("core", {}):
            return self.call("sys/packages/stdlib/reflect", {}, key=uuid.uuid4().hex)
        raise ProtocolError("unknown capabilities profile")
