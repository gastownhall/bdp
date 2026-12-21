"""Synchronous, anonymous BDP client. No implicit retries or redirects."""

import http.client
import re
import uuid
from urllib.parse import quote, unquote, urlencode, urlsplit

from .metadata import MEDIA, Metadata, decode, encode, validate
from .sequence import candidate_sequence, sequence


# Private CLI preference. An explicit SDK mode always selects a single offer.
_PREFER_MARKDOWN = object()


class ProtocolError(Exception):
    """An invalid or incomplete exchange."""


class Settlement(Exception):
    """A non-success Outcome or bare HTTP Problem."""

    def __init__(self, status, body):
        super().__init__(status, body)
        self.status = status
        self.body = body


def route(identifier):
    if not isinstance(identifier, str) or any(
        part in ("", ".", "..") or "\\" in part for part in identifier.split("/")
    ):
        raise ValueError("expected a local resource ID")
    # quote leaves hyphens unescaped. Only a whole raw "-" segment is an action fence.
    return "/".join(
        "%2D" if part == "-" else quote(part, safe="") for part in identifier.split("/")
    )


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
        self._candidate = False
        self._base = u
        self.policy = None
        self.last_reply = None
        self.last_metadata = {}
        self.last_transfer = None
        self.last_media = None
        self.timeout = timeout

    @property
    def base(self):
        return self._base

    def _exchange(self, path, payload=None, *, metadata=None, mode="json"):
        prefer_markdown = mode is _PREFER_MARKDOWN
        if prefer_markdown:
            mode = "markdown"
        if mode != "json" and metadata is None:
            metadata = {}
        if metadata is not None and self.policy is None:
            self.bootstrap()
        self.last_reply = None
        self.last_metadata = {}
        self.last_transfer = None
        self.last_media = None
        u = self.base
        connection = (
            http.client.HTTPSConnection
            if u.scheme == "https"
            else http.client.HTTPConnection
        )
        conn = connection(u.hostname, u.port, timeout=self.timeout)
        headers = {"Accept": MEDIA["json"]}
        if metadata is not None:
            headers = self.policy.headers(
                metadata,
                mode=mode,
                read=payload is None,
                bootstrap=path.partition("?")[0]
                in ("", "-/capabilities", "sys/capabilities", "-/types", "-/operations"),
            )
            if payload is not None and metadata:
                payload["metadata"] = metadata
        if prefer_markdown:
            headers["Accept"] = "text/markdown, application/json;q=0.5"
        stream = False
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
            media = response.headers.get_content_type()
            self.last_media = media
            if prefer_markdown and media == MEDIA["json"]:
                mode = "json"
            # A pre-stream cancellation still arrives as a settled JSON Reply.
            fallback = (
                status == 200
                and payload is not None
                and mode != "json"
                and media == MEDIA["json"]
            )
            if (
                300 <= status < 400
                or (status == 200 and not fallback and media != MEDIA[mode])
                or (
                    status != 200
                    and media not in (MEDIA["json"], "application/problem+json")
                )
            ):
                raise ProtocolError(
                    f"HTTP {status}: unexpected response format {media}"
                )
            stream = status == 200 and not fallback and mode in ("sse", "jsonl")
            if (
                stream
                and (mode == "jsonl" or self._candidate)
                and not response.chunked
                and response.length is None
            ):
                raise ProtocolError(f"{mode.upper()} requires explicit HTTP completion")
            size = response.length
            raw = response.read(16 * 1024 * 1024 + 1)
            if len(raw) > 16 * 1024 * 1024 or (size is not None and size != len(raw)):
                raise ProtocolError("oversized or incomplete reply")
            text = raw.decode("utf-8")
            if payload is not None and status == 200 and media == MEDIA["markdown"]:
                return text
            if status == 200 and payload is None:
                if self.policy:
                    self.last_metadata = self.policy.read_fields(
                        response.headers.raw_items()
                    )
                if mode == "markdown":
                    return text
                if mode == "jsonl":
                    if text and not text.endswith("\n"):
                        raise ProtocolError("incomplete GET collection")
                    self.last_transfer = raw
                    return [decode(line) for line in text.split("\n")[:-1]]
                if mode != "json":
                    raise ProtocolError("unsupported GET representation")
            if stream and self._candidate:
                items, data = candidate_sequence(text, mode)
                if data is None:
                    self.last_transfer = raw
                    return items
            elif stream:
                items, data = sequence(text, mode)
            else:
                data = decode(text)
            if payload is not None and isinstance(data, dict) and "outcome" in data:
                fields = data.get("metadata", {})
                if self.policy:
                    validate(self.policy.reply, fields)
                self.last_reply = data
                self.last_metadata = fields
                if stream:
                    self.last_transfer = raw
        except (OSError, TypeError, ValueError, http.client.HTTPException) as exc:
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
        if (fallback and outcome["kind"] != "canceled") or (
            outcome["kind"] == "canceled" and status != 200 and not self.legacy
        ):
            raise ProtocolError("invalid settlement status or format")
        if outcome["kind"] != "success":
            raise Settlement(status, outcome)
        if status != 200 or "value" not in outcome:
            raise ProtocolError("invalid success")
        if stream:
            if outcome["value"] is not None:
                raise ProtocolError("expected null terminal marker")
            return items
        return outcome["value"]

    def discover(self, *, metadata=None, mode="json"):
        return self._exchange("", metadata=metadata, mode=mode)

    def show(
        self, identifier, *, revision=None, select=None, metadata=None, mode="json"
    ):
        query = {}
        if revision is not None:
            query["revision"] = revision
        if select is not None:
            query["select"] = encode(select)
        return self._exchange(
            route(identifier) + ("?" + urlencode(query) if query else ""),
            metadata=metadata,
            mode=mode,
        )

    def operations(self, *, metadata=None, mode="json"):
        return self._exchange("-/operations", metadata=metadata, mode=mode)

    def types(self, *, metadata=None, mode="json"):
        return self._exchange("-/types", metadata=metadata, mode=mode)

    def call(self, operation, arguments, *, key=None, metadata=None, mode="json"):
        if key is not None and (not isinstance(key, str) or not key):
            raise ValueError("expected a nonempty key")
        if not isinstance(arguments, dict):
            raise TypeError("expected named arguments")
        request = {"arguments": arguments}
        if key is not None:
            request["idempotencyKey"] = key
        return self._exchange(
            route(operation) + "/-/call", request, metadata=metadata, mode=mode
        )

    def _capabilities(self, *, metadata=None, mode="json"):
        return self._exchange(self._caps_path, metadata=metadata, mode=mode)

    def bootstrap(self):
        self.policy = None
        root = self.discover()
        version = root.get("version") if isinstance(root, dict) else None
        if version == "0.2.3-rc.7.0":
            self._caps_path = "-/capabilities"
            expected = self.base.geturl().rstrip("/") + "/" + self._caps_path
            links = root.get("links")
            if not isinstance(links, dict) or links.get("serviceMeta") != expected:
                raise ProtocolError("expected mounted capabilities link")
            caps = self._capabilities()
            if (not isinstance(caps, dict) or "body" in caps or
                    not all(isinstance(caps.get(k), dict) for k in ("scope", "basis"))):
                raise ProtocolError("expected direct Capabilities document")
        elif version == "0.2.3":
            self._caps_path = "sys/capabilities"
            caps = self._capabilities()["body"]
        else:
            raise ProtocolError("unsupported BDP version")
        self._candidate = version == "0.2.3-rc.7.0"
        self.legacy = "basis" not in caps
        self.policy = Metadata(caps)
        return caps

    def catalog(self, *, allow_legacy=True):
        return self._catalog(self.bootstrap(), allow_legacy)

    def _catalog(self, caps, allow_legacy):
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
