"""The v1 HTTP surface. Hand-written from prose; reads NO spec artifact.

Routes implemented in this skeleton (v1's seeding path plus the point read):
    POST /-/create   -> 201 + Location, BODILESS
    GET  /{id}       -> 200 ProjectedResource

The action fence: a bare `-` segment separates an id from a protocol action, matched
on the RAW path BEFORE percent-decoding, and it is the LAST `/-/` in the path.
"""
import datetime
import json
import urllib.parse
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import capabilities as caps
from . import filtering
from . import aliasing, changes, exporting, filtering as _f  # noqa: F401
from . import paths, projecting, provenancing, sorting

# Distinguishes "body not read yet" from a body that legitimately parsed
# to `None`, which `if request is None` would conflate.
_UNREAD = object()


def _unquote(v):
    import urllib.parse
    return urllib.parse.unquote_plus(v)
from . import operations as ops, envelope, reads
from .patching import (PatchError, apply_patch, contract_violation,
                       names_protected_path)
from .store import Conflict, Retired, Store

# `## ProblemCode` — the closed set, transcribed from the prose reading. Kept here so
# a typo'd code is a local error rather than a silent unvalidated string.
PROBLEM_CODES = {
    "malformed-request", "invalid-parameter", "unauthenticated", "forbidden",
    "resource-not-found", "resource-erased", "revision-mismatch",
    "precondition-failed", "identity-taken", "referential-integrity",
    "validation-failed", "cursor-expired", "request-too-large", "limit-exceeded",
    "rate-limited", "capability-not-supported", "channel-not-pullable",
    "channel-not-pushable",
}

# `retry` ("never" | "after-state-change" | "after-delay") says whether a retry can
# help. The prose defines the vocabulary but not the per-code mapping, so this is the
# subject's own judgement and is recorded as such: a malformed or refused input cannot
# succeed unchanged; an absent or occupied identity can, once the state moves.
RETRY = {
    "malformed-request": "never",
    "invalid-parameter": "never",
    "validation-failed": "never",
    "unauthenticated": "after-state-change",
    "forbidden": "after-state-change",
    "resource-not-found": "after-state-change",
    "resource-erased": "never",
    "revision-mismatch": "after-state-change",
    "precondition-failed": "after-state-change",
    "identity-taken": "after-state-change",
    "referential-integrity": "after-state-change",
    "cursor-expired": "never",
    "request-too-large": "never",
    "limit-exceeded": "after-delay",
    "rate-limited": "after-delay",
    "capability-not-supported": "never",
    "channel-not-pullable": "never",
    "channel-not-pushable": "never",
}

FENCE = "/-/"


def split_fence(raw_path):
    """Return (left, action) on the LAST `/-/`, matched before percent-decoding."""
    idx = raw_path.rfind(FENCE)
    if idx < 0:
        return raw_path, None
    return raw_path[:idx], raw_path[idx + len(FENCE):]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "bdp-v3-subject"

    # -- wire helpers ------------------------------------------------------

    # `## Transport` (l.757/l.758): a response whose representation depends on a
    # request header MUST name that header in `Vary` — at least `format` and `Accept`
    # on a content-negotiated read. Omitting it where the representation varies is
    # NON-CONFORMANT (RFC 9110 section 12.5.5). The current gate has this WAIVED
    # (gastownhall/bdp#709) because its subject is an in-process loopback with no HTTP
    # response headers; a real socket is what makes it discharge-able here.
    VARY = "Accept, format"

    def _send(self, status, payload=None, content_type="application/json",
              extra_headers=()):
        raw = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        for name, value in extra_headers:
            self.send_header(name, value)
        if raw:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        if raw:
            self.wfile.write(raw)

    def _pull(self, channel):
        """`## pull` — the changefeed read. THE ONE READ WHERE `from` AND `sse` ARE
        LEGAL: every other read rejects `from` as changefeed-only and refuses `sse` as
        live-source-only, so this is the positive side of two rules the rest of the suite
        only ever asserts negatively."""
        import urllib.parse as _u
        q = _u.parse_qs(self._query(), keep_blank_values=True)

        def one(name):
            v = q.get(name)
            return v[0] if v else None

        try:
            changes.check_pullable(channel)
            changes.check_cursor(channel, one("after"))
        except changes.ChannelFault as e:
            return self._problem(e.status, e.code, e.detail)

        advertised = self._advertised()["core"].get("pull") or {}
        offered = ["page"] + [t for t in ("jsonl", "sse") if advertised.get(t)]
        declined = [t for t in ("jsonl", "sse") if not advertised.get(t)]
        # Page is the common baseline when no transport is selected.
        selected = self.headers.get("format") or one("format")
        fmt = selected or ("page" if "page" in offered else offered[0])
        if selected is not None and fmt in declined:
            # DECLINED, not silently answered in another transport -- the distinction
            # that makes the refusal informative. Answering a declined transport with
            # a 200 in a different one is the exact non-conformance I scored against a
            # foreign host this morning.
            return self._problem(400, "invalid-parameter",
                                 "format: this scope advertises `%s: false` on pull, "
                                 "and an advertised capability value GOVERNS "
                                 "behaviour" % fmt)
        if fmt not in offered:
            return self._problem(400, "invalid-parameter",
                                 "format: `%s` is not a Transport" % fmt)
        if one("after") is not None and one("from") is not None:
            return self._problem(400, "malformed-request",
                                 "`after` and `from` are two ways to say where to "
                                 "resume; supplying both is malformed")

        events = self.server.feed.events(channel)
        start = one("from")
        if start is not None:
            try:
                # `from` is an ORDINAL — a position in a monotonic stream, and legal
                # HERE and nowhere else.
                ordinal = int(start)
            except ValueError:
                return self._problem(400, "invalid-parameter",
                                     "from: an Ordinal is an integer position in the "
                                     "stream")
            events = [e for e in events if e["ordinal"] >= ordinal]
        after = one("after")
        if after is not None:
            try:
                cut = int(reads.decode_cursor(after, "pull"))
            except Exception:
                return self._problem(400, "invalid-parameter",
                                     "after: not a valid cursor for this stream")
            events = [e for e in events if e["ordinal"] > cut]
        limit = one("limit")
        if limit is not None:
            try:
                events = events[:int(limit)]
            except ValueError:
                return self._problem(400, "invalid-parameter",
                                     "limit: not an integer")

        if fmt == "page":
            # THE WINDOWED FLOOR, served on the changefeed like any other read: one
            # request, one Page, nothing held open. `application/json`, per the
            # transport table. The cursor is the last ordinal, so a page-transport
            # caller resumes with `after` exactly as a `list` caller does -- which is
            # the point of page being the floor: a client that speaks only page can
            # still consume a changefeed.
            page = {"items": events}
            if events:
                page["cursor"] = reads.encode_cursor(str(events[-1]["ordinal"]), "pull")
            else:
                page["head"] = True
            return self._send(200, page, extra_headers=(("Vary", self.VARY),))

        if fmt == "sse":
            # SSE carries the resume position as the EVENT ID, which is why `sse` needs
            # no cursor in the body and why `list` could not use it.
            body = "".join(
                "id: %d\ndata: %s\n\n" % (e["ordinal"], json.dumps(e, separators=(",", ":")))
                for e in events)
            return self._send_raw(200, body, "text/event-stream",
                                  extra_headers=(("Vary", self.VARY),))
        body = "".join(json.dumps(e, separators=(",", ":")) + "\n" for e in events)
        return self._send_raw(200, body, "application/jsonl",
                              extra_headers=(("Vary", self.VARY),))

    def _advertised(self):
        """THE capabilities document -- the one `/sys/capabilities` serves. Every
        handler that must act on an advertised value reads it from here, so the
        advertisement and the behaviour are one fact rather than two copies."""
        return caps.capabilities(reads.MAX_LIMIT, self.server.profile,
                                 pull_transports=self.server.pull_transports,
                                 advertise=self.server.advertise)

    def _condition_kinds(self):
        """The condition kinds this scope ADVERTISES (`ListCaps.conditions`), which are
        the only ones a filter may use -- on `list`'s `where`, `export`'s `where`, and a
        write's `precondition` alike, since "the same grammar and roots govern" all
        three and the precondition operator set is a subset of these."""
        return (self._advertised()["core"].get("list") or {}).get("conditions")

    def _send_raw(self, status, text, content_type, extra_headers=()):
        """A body that is NOT one JSON document. `export` is jsonl, so json.dumps-ing
        the payload would have produced a quoted string -- valid JSON, wrong stream."""
        raw = text.encode("utf-8")
        self.send_response(status)
        for name, value in extra_headers:
            self.send_header(name, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _guarded_export(self, fn):
        try:
            return fn()
        except exporting.BadExport as e:
            return self._problem(400, e.code, e.detail)

    def _export(self):
        """`## export` — the bulk jsonl backup stream. NOT windowed, so `format` other
        than jsonl faults 400 (including `page`, the default everywhere else)."""
        import json as _json
        import urllib.parse as _u
        q = _u.parse_qs(self._query(), keep_blank_values=True)

        def one(name):
            v = q.get(name)
            return v[0] if v else None

        fmt = (self.headers.get("format") or one("format"))
        rejected = [n for n in exporting.REJECTED_REQUEST if n in q]
        where_raw, select_raw = one("where"), one("select")
        revisions = (one("revisions") or "").lower() in ("1", "true", "yes")
        exporting.validate(where_raw, select_raw, revisions, fmt, rejected)

        # `select` IS HONOURED IFF THE SCOPE ADVERTISES IT (`## export`, read off
        # `ExportCaps.selector`): advertised false => the request FAULTS 400
        # `invalid-parameter`; advertised true => the projection is APPLIED.
        #
        # Neither half was true here. This handler passed `project=lambda sel, rep: rep`
        # -- an identity function -- so a `select` export answered 200, labelled itself
        # `partial: true`, and carried every member of every resource. The label was
        # the only thing the selector changed: a stream that says "I am a projection"
        # and is not one. And the value was never parsed, so `?select=id` (not a
        # selector) was accepted. Advertise-then-ignore, in the one read where the
        # result is a file somebody keeps.
        select = None
        if select_raw is not None:
            if not (self._advertised()["core"].get("export") or {}).get("selector"):
                raise exporting.BadExport(
                    "invalid-parameter",
                    "select: this scope advertises `selector: false` on export — read "
                    "the capability and omit `select`")
            try:
                select = projecting.parse_select(select_raw)
            except projecting.BadSelector as e:
                raise exporting.BadExport(e.code, e.detail)

        def project(sel, rep):
            try:
                return projecting.project(rep, sel[0], sel[1])
            except projecting.BadSelector as e:
                raise exporting.BadExport(e.code, e.detail)

        where = None
        if where_raw is not None:
            try:
                where = filtering.parse(_json.loads(where_raw),
                                        self._condition_kinds())
            except (ValueError, filtering.BadFilter) as e:
                raise exporting.BadExport("invalid-parameter", "where: %s" % e)

        limit = None
        if one("limit") is not None:
            try:
                limit = int(one("limit"))
            except ValueError:
                raise exporting.BadExport("invalid-parameter", "limit: not an integer")
            if limit < 1:
                # A cut of zero lines has no last line to resume after: the chunk would
                # carry neither a terminator nor a cursor, and the walk could not go on.
                raise exporting.BadExport("invalid-parameter", "limit: must be positive")

        # THE RESUME POINT IS A `Cursor`, bound to the selection it was cut from like any
        # other. It was a bare resource id on the query string: my witness read the last
        # line's id and sent it back as `after`, my subject compared ids, and the two
        # agreed on a resume protocol the spec does not describe.
        fingerprint = reads.selection_fingerprint(
            op="export", where=where_raw, select=select_raw, revisions=revisions)
        after = None
        if one("after") is not None:
            try:
                after = reads.decode_cursor(one("after"), fingerprint)
            except reads.BadRequest as e:
                raise exporting.BadExport(e.code, "after: %s" % e.detail)
            if not isinstance(after, list):
                raise exporting.BadExport("invalid-parameter",
                                          "after: not a cursor for this export")

        recs, resume = exporting.records(
            self.server.store, self._base(), cursor=reads.encode_cursor("export", ""),
            where=where, select=select, revisions=revisions,
            after=after, limit=limit,
            satisfies=filtering.satisfies,
            project=project)
        body = "".join(_json.dumps(r, separators=(",", ":")) + "\n" for r in recs)
        extra = [("Vary", self.VARY)]
        if resume is not None:
            # A jsonl stream has no envelope to hold a cursor, so a NON-FINAL chunk
            # hands its resume point over in the `BDP-Cursor` response header -- the
            # jsonl analogue of the `Page` body's `cursor`. ABSENT on the final chunk,
            # which carries `ExportEnd` instead.
            extra.append(("BDP-Cursor", reads.encode_cursor(fingerprint, resume)))
        return self._send_raw(200, body, exporting.CONTENT_TYPE,
                              extra_headers=tuple(extra))

    def _media_type_fault(self):
        """415 is the one declared status with NO code in the closed set."""
        body = {
            "type": "about:blank",
            "title": "Unsupported Media Type",
            "status": 415,
            "detail": "a direct patch body is %s" % self.PATCH_CONTENT_TYPE,
        }
        raw = json.dumps(body).encode("utf-8")
        self.send_response(415)
        self.send_header("Content-Type", "application/problem+json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _problem(self, status, code, detail=None):
        assert code in PROBLEM_CODES, "unregistered problem code: %r" % code
        # `## Problem` (core.lumen:994): an RFC 9457 document. `type`, `title`, `status`,
        # `detail`, `instance` are the RFC standard members; `code` and `retry` are BDP
        # EXTENSION members. Required: type, title, status, code, retry. Optional:
        # detail, instance. The document is OPEN (`...: any`).
        #
        # `type` is `about:blank` here, which RFC 9457 specifies for a problem with no
        # semantics beyond its status — BDP carries the machine-readable discriminator
        # in `code`, so inventing a URI namespace is not this subject's to do.
        body = {
            "type": "about:blank",
            "title": code.replace("-", " "),
            # The HTTP status line is the NORMATIVE status; `status` is a COPY that MUST
            # equal it. Passing one value to both is how that is kept true by
            # construction rather than by discipline.
            "status": status,
            "code": code,
            "retry": RETRY[code],
        }
        if detail:
            body["detail"] = detail
        self._send(status, body, content_type="application/problem+json")

    def _base(self):
        host = self.headers.get("Host") or "%s:%d" % self.server.server_address
        return "http://%s" % host

    def log_message(self, fmt, *args):
        pass

    # -- routing -----------------------------------------------------------

    def do_POST(self):
        left, action = split_fence(self.path.split("?", 1)[0])
        if action == "create" and left in ("", "/"):
            return self._create()
        # NO `POST /{id}/-/delete` HERE. That route is the OPTIONAL body-form SPILL
        # (`ScopeCapabilities.bodyFormSpill`), which this scope does not advertise.
        # Until 2026-12-10 it was this subject's ONLY delete, and the witness's only
        # delete too -- so the pair agreed with each other on a route the spec makes
        # optional, and the direct verb (`DELETE /{id}`) answered 501.
        if action == "call":
            return self._call(left.lstrip("/"))
        self._problem(404, "resource-not-found", "no such route")

    def _call(self, op_path):
        """`POST /{opPath}/-/call`.

        The op path is an ELEMENT PATH and carries a slash (`demo/echo`), which is why
        the fence must be taken at the LAST `/-/` and the operation addressed
        path-from-root. A naive split on the FIRST `/-/` would address `demo` and lose
        `echo`.
        """
        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        mode = (query.get("mode") or ["sync"])[0]
        if mode not in ("sync", "async"):
            return self._problem(400, "invalid-parameter", "mode is sync|async")

        length = int(self.headers.get("Content-Length") or 0)
        try:
            request = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except (ValueError, UnicodeDecodeError):
            # PRE-dispatch: a malformed request. A bare Problem, NO Outcome.
            return self._problem(400, "malformed-request", "unparseable request")
        if not isinstance(request, dict):
            return self._problem(400, "malformed-request", "a Request is an object")

        op = ops.INTRINSIC.get(op_path)
        if op is None:
            # PRE-dispatch: an unresolvable operation. The operation NEVER RAN and
            # nothing is recorded, so this is a bare Problem with NO Outcome -- the
            # discriminator against a post-dispatch `fault`, which may answer the very
            # same status.
            return self._problem(404, "resource-not-found",
                                 "no such operation: %s" % op_path)

        # CALLER PROVENANCE IS VALIDATED PRE-DISPATCH, like the operation's own
        # resolution: a caller asserting a service-only field has made a malformed
        # REQUEST, so the operation must not run and nothing is recorded. Validating it
        # after dispatch would answer the same 400 while having already performed the
        # call -- the status would look right and the effect would be wrong.
        try:
            provenancing.validate(request.get("provenance"))
        except provenancing.BadProvenance as e:
            return self._problem(e.status, e.code, e.detail)

        cause = request.get("causedBy") or "cause-root"
        if mode == "async":
            # 202 + the AsyncResult at Location. The DECLARED 202 body is
            # `AsyncResult`, which is UNSATISFIABLE at this pin (#757): its `Bead` arm
            # is a vacuous marker lowered as a CLOSED record, so it forbids the five
            # members `AsyncResult` requires. There is no conformant body to send, so
            # the subject sends the Location and an EMPTY body rather than inventing
            # one, and the witness reports the catalog defect.
            ident = self.server.store.mint_id()
            self.send_response(202)
            self.send_header("Location", "%s/%s" % (self._base(), ident))
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        outcome = op["run"](request.get("arguments") or [])
        body = ops.reply(outcome, cause)
        status = ops.status_for(outcome, op["creates"])
        headers = ()
        if status == 201:
            headers = (("Location", "%s/%s" % (self._base(),
                                               self.server.store.mint_id())),)
        self._send(status, body, extra_headers=headers)

    def do_PUT(self):
        raw = self.path.split("?", 1)[0]
        _, action = split_fence(raw)
        if action is not None:
            return self._problem(404, "resource-not-found", "no such route")
        ident = raw.lstrip("/")
        if not ident:
            return self._problem(404, "resource-not-found", "no id")
        return self._put(ident)

    def _precondition(self, ident):
        """`precondition` -> `?precondition=<Filter>`, a STATE guard. The write applies
        only if the current resource satisfies the Filter, else faults
        `precondition-failed` (412).

        A MALFORMED filter is 400 `invalid-parameter`, which is a different thing from
        an UNSATISFIED one -- the distinction the listCondition obligations spend most
        of their words on.
        """
        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        raw = (query.get("precondition") or [None])[0]
        if raw is None:
            return None
        try:
            conditions = filtering.parse(json.loads(raw), self._condition_kinds())
        except (ValueError, UnicodeDecodeError):
            return (400, "invalid-parameter", "`precondition` is a JSON Filter")
        except filtering.BadFilter as exc:
            return (400, "invalid-parameter", str(exc))
        head = self.server.store.head(ident)
        if head is None or not filtering.satisfies(head, conditions):
            return (412, "precondition-failed",
                    "the resource does not satisfy the guard")
        return None

    def _guards(self, ident, if_absent=True, if_revision=True):
        """WRITE GUARDS ARE PRECONDITIONS, NEVER BODY. A guard rides the REQUEST LINE
        -- a header or the query string -- so a `put` body stays exactly the resource
        representation.

        (1) `ifRevision` -> `If-Match: "<Rev>"`, the Rev as a DOUBLE-QUOTED strong
            entity-tag (RFC 9110 8.8.3). A stale value makes NO CHANGE and faults
            `revision-mismatch` (412).
        (2) `ifAbsent` -> `If-None-Match: *`, create-if-absent. The write applies only
            if nothing is there, else faults `identity-taken` (409) -- the SAME status
            as a create collision, so a client has ONE id-taken handler.

        Returns a (status, code, detail) triple to fault with, or None to proceed.

        `if_absent` is false for the verbs that do not carry the second guard (only
        `put` does). `if_revision` is the verb's ADVERTISED `ifRevision`: where it is
        false, an `If-Match` is DECLINED 400 rather than dropped. A guard the scope
        says it does not honour, silently ignored, is an UNGUARDED write the client
        believes was guarded -- the worst outcome a guard can have.
        """
        head = self.server.store.head(ident)

        if if_absent and self.headers.get("If-None-Match") == "*":
            if head is not None and not head.get("retired"):
                return (409, "identity-taken", "something is already there")

        fault = self._precondition(ident)
        if fault:
            return fault

        if_match = self.headers.get("If-Match")
        if if_match is not None and not if_revision:
            return (400, "invalid-parameter",
                    "this scope advertises `ifRevision: false` for this verb")
        if if_match is not None:
            if not (if_match.startswith('"') and if_match.endswith('"')):
                # The carrier is a double-quoted strong entity-tag. A bare Rev is a
                # malformed guard value, not a stale one.
                return (400, "invalid-parameter",
                        "If-Match must be a double-quoted entity-tag")
            want = if_match[1:-1]
            have = (head or {}).get("id", {}).get("rev")
            if head is None or want != have:
                return (412, "revision-mismatch", "stale revision guard")
        return None

    def do_DELETE(self):
        """`delete` is declared `method = "DELETE"`, `pathItem = "resource"`: the
        direct verb at the resource's own URL, no fence."""
        raw = self.path.split("?", 1)[0]
        _, action = split_fence(raw)
        if action is not None:
            return self._problem(404, "resource-not-found", "no such route")
        ident = raw.lstrip("/")
        if not ident:
            return self._problem(404, "resource-not-found", "no id")
        return self._delete(ident)

    def do_PATCH(self):
        raw = self.path.split("?", 1)[0]
        _, action = split_fence(raw)
        if action is not None:
            return self._problem(404, "resource-not-found", "no such route")
        ident = raw.lstrip("/")
        if not ident:
            return self._problem(404, "resource-not-found", "no id")
        return self._patch(ident)

    def do_GET(self):
        raw = self.path.split("?", 1)[0]
        left, action = split_fence(raw)
        # Reserved first segments: `bdp` (the protocol's own fixed routes) and `sys`
        # (in-band system resources). These are NOT fence actions.
        if raw == "/sys/capabilities":
            # Passes `pull_transports` TOO. The document a client reads must be the
            # same document `_pull` derives its behaviour from -- publishing one set
            # of transports while enforcing another is precisely the defect this
            # change exists to remove.
            return self._send(200, self._advertised(),
                              extra_headers=(("Vary", self.VARY),))
        if raw in ("", "/"):
            # `GET /` is the ServiceDescriptor -- NOT the scope's resource collection,
            # which moved to `/-/list`.
            base = self._base()
            return self._send(200, caps.service_descriptor(base),
                              extra_headers=(("Link", caps.link_header(base)),
                                             ("Vary", self.VARY)))
        if action is not None:
            if action == "list" and left in ("", "/"):
                return self._guarded(self._list)
            if action == "revisions" and not self.server.store.versioned:
                # `revisions` is offered ONLY by a `versioned` scope, and an
                # un-offered PRIMITIVE is `capability-not-supported`.
                # D.8: 405 carries `capability-not-supported` -- "an un-offered
                # primitive is declined HERE, NEVER 501". I had 501, and the witness
                # asserted only the CODE, so it passed. Asserting the code and not the
                # status is not enough where `## Problem` makes the HTTP status line
                # the NORMATIVE status of a fault.
                return self._problem(405, "capability-not-supported",
                                     "this scope is `unversioned`")
            if action == "revisions":
                ident = left.lstrip("/")
                if not ident:
                    return self._problem(404, "resource-not-found", "no id")
                return self._guarded(lambda: self._revisions(ident))
            if action == "pull":
                return self._pull(left.lstrip("/"))
            if action == "export" and left in ("", "/"):
                return self._guarded_export(self._export)
            if action in caps.ALL_PRIMITIVES:
                # A primitive is supported IFF its capability field is present. A
                # request needing an UN-OFFERED primitive is refused
                # `capability-not-supported` -- distinct from the
                # advertised-false-guard, which is `invalid-parameter` on an OPTION.
                # 405, NEVER 501. D.8 puts `capability-not-supported` on 405. I had
                # fixed exactly this in the `revisions` branch above and left it wrong
                # HERE -- the witness's claim checked the code alone, so it passed.
                return self._problem(405, "capability-not-supported",
                                     "this scope does not offer `%s`" % action)
            # The fence's right side is a CLOSED, fence-free action set; an unknown
            # action is 404, not 400.
            return self._problem(404, "resource-not-found", "unknown action")
        ident = raw.lstrip("/")
        if not ident:
            return self._problem(404, "resource-not-found", "no id")
        return self._get(ident)

    def _guarded(self, fn):
        try:
            return fn()
        except reads.BadRequest as e:
            return self._problem(400, e.code, e.detail)

    def _query(self):
        return self.path.split("?", 1)[1] if "?" in self.path else ""

    def _where(self, parameter="where"):
        """`?where=` — the URL-encoded JSON `Filter` that EVERY SCOPE ACCEPTS.

        Not a capability. `core.lumen#listCondition`'s wire-encoding normative makes
        this the baseline floor "every scope accepts ... for both `?where=` (list) and
        `?precondition=` (the write state guard)". `ListCaps.conditions` says which
        condition KINDS the filter supports; it does not gate whether the parameter is
        READ. So ignoring it is not a narrow advertisement, it is a wrong answer.

        AND IT WAS A WRONG ANSWER HERE, found by pointing my own FOREIGN witness at my
        own subject: `list` never read the parameter, so a well-formed filter returned
        the UNFILTERED set at 200. A client filters, gets everything, and has no way to
        learn it was not filtered -- the worst failure class a read has, because a
        fault is recoverable and a wrong answer is not.

        What makes it worth a long comment is HOW it survived. 995 local claims test
        these very listCondition rules, thoroughly, and ENTIRELY THROUGH
        `?precondition=`. Not one asked whether `list` filters. So the subject
        implemented the rule on the carrier the suite probed and not on the carrier it
        didn't, both ends of mine agreed, and the suite went green 983 times. THE SAME
        RULE ON TWO CARRIERS, ENFORCED ON ONE.

        Worse: `reads.py` SAID SO. Its comment read "my subject never implemented list
        filtering" -- I wrote the gap down in a comment instead of writing it down as a
        claim. A comment is a note to me; a claim is a note to the suite, and only one
        of those fails.
        """
        params = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        raw = (params.get(parameter) or [None])[-1]
        if raw is None:
            return None, None
        try:
            doc = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise reads.BadRequest("invalid-parameter",
                                   "`where` is a URL-encoded JSON Filter")
        try:
            return filtering.parse(doc, self._condition_kinds()), raw
        except filtering.BadFilter as exc:
            # MALFORMED, not unsatisfied -- the distinction the listCondition
            # obligations spend most of their words on, and the same 400 the
            # `?precondition=` carrier has always raised.
            raise reads.BadRequest("invalid-parameter", str(exc))

    def _read_selector(self, op, lowered):
        """The selector a windowed read was asked for -> (include, omit, raw-for-the-
        fingerprint), or raise BadRequest.

        `list` declares the lowered `?include=` / `?omit=` / `?expand=` AND `?select=`;
        `revisions` declares `?select=` ONLY (`lowered=False`), so there the lowered
        params are not in the read's vocabulary and are ignored as any unknown param is.

        BOTH READS ADVERTISED `selector: false` AND IGNORED A SELECTOR: a projected
        request answered 200 with full representations. The advertisement promised a
        400. Now the advertisement decides: false declines (`ListCaps` /
        `RevisionsCaps`, and the governs-behaviour rule), true projects every item."""
        params = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query, keep_blank_values=True)

        def one(name):
            return (params.get(name) or [None])[-1]

        include = one("include") if lowered else None
        omit = one("omit") if lowered else None
        expand_raw = one("expand") if lowered else None
        select_raw = one("select")
        if all(v is None for v in (include, omit, expand_raw, select_raw)):
            return None, None, None
        if not (self._advertised()["core"].get(op) or {}).get("selector"):
            raise reads.BadRequest("invalid-parameter",
                                   "selector: this scope advertises `selector: false` "
                                   "on %s" % op)
        try:
            projecting.check_expand([n for n in (expand_raw or "").split(",") if n])
            if select_raw is not None:
                # The complete form's members win; the lowered ones fill the rest (the
                # same choice as `get`, unstated, no claim rests on it).
                sel_include, sel_omit = projecting.parse_select(select_raw)
                include = sel_include if sel_include is not None else include
                omit = sel_omit if sel_omit is not None else omit
            # Validate NOW, without a resource, so a malformed selector faults even on
            # an empty page rather than only when an item exists to project.
            projecting.validate(include, omit)
        except projecting.BadSelector as e:
            raise reads.BadRequest(e.code, e.detail)
        return include, omit, json.dumps([include, omit, select_raw, expand_raw])

    def _project_page(self, body, include, omit):
        if include is None and omit is None:
            return body
        try:
            body["items"] = [projecting.project(rep, include, omit) for rep in body["items"]]
        except projecting.BadSelector as e:
            raise reads.BadRequest(e.code, e.detail)
        return body

    def _sort(self):
        """`?sort=` -> ([(path, descending)], raw). The carrier is URL-encoded JSON of
        the `[SortKey]` array -- CHOSEN by analogy with `?where=`, since the prose does
        not state it (see `subject/sorting.py`)."""
        params = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        raw = (params.get("sort") or [None])[-1]
        try:
            return sorting.parse(raw), raw
        except sorting.BadSort as exc:
            raise reads.BadRequest("invalid-parameter", str(exc))

    def _list(self):
        """`## list` — a snapshot<Resource>, returning a ResourcePage. PAGE-ONLY:
        jsonl and sse fault 400."""
        sort_offered = bool((self._advertised()["core"].get("list") or {}).get("sort"))
        rq = reads.parse_read_request(self._query(), self.headers,
                                      reads.PAGE_ONLY, is_snapshot=True,
                                      sort_offered=sort_offered)
        conditions, where_raw = self._where()
        keys, sort_raw = self._sort() if rq["sort"] is not None else (None, None)
        include, omit, selection_raw = self._read_selector("list", lowered=True)
        items = [self.server.store.head(i) for i in sorted(self.server.store.live_ids())]
        if conditions is not None:
            items = [rep for rep in items if filtering.satisfies(rep, conditions)]
        # THE FILTER IS PART OF THE SELECTION, so it belongs in the fingerprint the
        # cursor is bound to. Without it an unfiltered walk's cursor would be accepted
        # on a filtered one and silently resume at the wrong offset -- the same class of
        # silent wrong answer as ignoring the parameter, just one page further in.
        # The ORDER is part of the selection for the same reason: a cursor from one
        # order resumed under another would skip and repeat items.
        fingerprint = reads.selection_fingerprint(op="list", select=selection_raw,
                                                  where=where_raw, sort=sort_raw)
        after = (reads.decode_cursor(rq["after"], fingerprint)
                 if rq["after"] else None)
        if keys is None:
            body = reads.page(items, after, rq["limit"], fingerprint,
                              key_of=lambda rep: rep["id"]["id"])
        else:
            # A KEYSET over the sort tuple (id last, so the order is total): the
            # cursor carries the last item's position, not its id alone.
            body = reads.page(
                sorting.order(items, keys), after, rq["limit"], fingerprint,
                key_of=lambda rep: sorting.key_of(rep, keys),
                follows=lambda rep, k: sorting.compare(sorting.key_of(rep, keys),
                                                       k, keys) > 0)
        # PROJECT AFTER PAGING: the order and the cursor key read the FULL rep, so a
        # selector that omits the sorted field must not change the order it is served in.
        body = self._project_page(body, include, omit)
        self._send(200, body, extra_headers=(("Vary", self.VARY),))

    def _revisions(self, ident):
        """`## revisions` — id-targeted like get, list-shaped like list. PAGE-ONLY.
        Faults 400, 404. Offered only by a `versioned` scope, which this profile is.
        Tombstones appear here."""
        rq = reads.parse_read_request(self._query(), self.headers,
                                      reads.PAGE_ONLY, is_snapshot=True)
        if not self.server.store.known(ident):
            return self._problem(404, "resource-not-found", "no such resource")
        include, omit, selection_raw = self._read_selector("revisions", lowered=False)
        items = self.server.store.revisions(ident)
        fingerprint = reads.selection_fingerprint(op="revisions", id=ident,
                                                  select=selection_raw)
        after = (reads.decode_cursor(rq["after"], fingerprint)
                 if rq["after"] else None)
        body = reads.page(items, after, rq["limit"], fingerprint,
                          key_of=lambda rep: rep["id"]["rev"])
        body = self._project_page(body, include, omit)
        self._send(200, body, extra_headers=(("Vary", self.VARY),))

    # -- operations --------------------------------------------------------

    def _create(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            request = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            return self._problem(400, "malformed-request", "unparseable JSON")
        if not isinstance(request, dict):
            return self._problem(400, "malformed-request", "body is not an object")

        # `create` input is CLOSED: an envelope member Core does not define is REFUSED,
        # not ignored. This does NOT reach inside `body` / `metadata`, which Core does
        # not interpret.
        unknown = [k for k in request if k not in envelope.WRITE_MEMBERS]
        if unknown:
            return self._problem(400, "invalid-parameter",
                                 "unknown envelope member: %s" % ", ".join(sorted(unknown)))

        # A writer forges no identity or service value at birth: these are REFUSED on
        # create (and merely IGNORED on put — the same member set, split by op).
        refused = [k for k in request if k in envelope.CREATE_REFUSED]
        if refused:
            return self._problem(400, "invalid-parameter",
                                 "refused on create: %s" % ", ".join(sorted(refused)))

        type_path = request.get("type")
        if not isinstance(type_path, str) or not type_path:
            return self._problem(400, "validation-failed", "`type` is required")
        if "body" not in request:
            return self._problem(400, "validation-failed", "`body` is required")

        try:
            # UNIQUENESS, claim path one. A scope-root name is held by AT MOST ONE
            # claimant, and the guarantee spans BOTH paths: a `create` at a live alias
            # name is refused `identity-taken`, the same code a resource-vs-resource
            # collision uses, because it is the same guarantee.
            requested = request.get("requestedId")
            if requested is not None:
                try:
                    paths.check_mintable(requested)
                except paths.PathRefused as e:
                    return self._problem(e.status, e.code, e.detail)
                try:
                    aliasing.check_claim(self.server.store, requested)
                except aliasing.AliasError as e:
                    return self._problem(e.status, e.code, e.detail)
            ident = self.server.store.mint_id(
                requested, avoid=aliasing.avoids(self.server.store))
            rep = self.server.store.create(
                ident, type_path, request["body"],
                metadata=request.get("metadata"),
                created_at=datetime.datetime.now(datetime.timezone.utc)
                .strftime("%Y-%m-%dT%H:%M:%SZ"))
        except Conflict:
            # `identity-taken` WITHOUT disclosing whether the occupant is visible or
            # hidden — the same status a visible occupant yields.
            return self._problem(409, "identity-taken", "identity in use")

        # 201, Location, and NO BODY.
        location = "%s/%s" % (self._base(), rep["id"]["id"])
        # ONE COMMIT PRODUCES EXACTLY ONE EVENT PER RESOURCE CHANGED.
        tx = self.server.feed.commit([("created", rep["id"]["id"], rep["id"].get("rev"),
                                       {"representation": rep})])
        self._send(201, None, extra_headers=(("Location", location),
                                             ("BDP-Transaction", tx)))

    def _delete(self, ident):
        # THE OVERLAY: `delete` on an alias name acts on the TARGET. The primitives are
        # unchanged -- only resolution gains a step.
        _target = aliasing.resolve(self.server.store, ident)
        if _target is not None:
            ident = _target

        """`## delete` -> `DeleteResult { rev?, cascaded, dryRun }`.

        A bare `Rev` return lowers to a self-describing object, never a raw JSON
        string; `DeleteResult` carries it as `rev`.
        """
        # "Direct `DELETE` has no body and carries its guard on the request line."
        # `cascade` and `dryRun` are declared `in = "query"`. Until 2026-12-10 this
        # handler read BOTH from a JSON body -- so a client following the spec and
        # sending `?dryRun=true` would have had its preview COMMITTED.
        #
        # A body on a direct DELETE is REFUSED rather than drained. That is my reading,
        # not a stated rule: the prose says the direct verb has no body and does not
        # say what one that arrives gets. Refusing is the choice that cannot turn a
        # misplaced `{"dryRun": true}` into a real delete.
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
            return self._problem(400, "malformed-request",
                                 "a direct DELETE carries no body")

        query = urllib.parse.parse_qs(
            urllib.parse.urlparse(self.path).query, keep_blank_values=True)
        flags = {}
        for name in ("cascade", "dryRun"):
            value = (query.get(name) or ["false"])[0]
            if value not in ("true", "false"):
                return self._problem(400, "invalid-parameter",
                                     "`%s` is a bool: true|false" % name)
            flags[name] = value == "true"

        caps = self._advertised()["core"]["delete"]
        if flags["cascade"] and not caps.get("cascade"):
            # An advertised-false OPTION is refused `invalid-parameter`, NOT
            # `capability-not-supported` -- the latter is reserved for a primitive not
            # offered at all.
            return self._problem(400, "invalid-parameter",
                                 "this scope advertises `cascade: false`")
        if flags["dryRun"] and not caps.get("dryRun"):
            return self._problem(400, "invalid-parameter",
                                 "this scope does not advertise `dryRun`")

        dry_run = flags["dryRun"]
        # EXISTENCE BEFORE THE GUARDS, on a `permanent` scope. "A `permanent` scope ...
        # MUST fault `404` for an id that never existed" carries no exception for a
        # guarded request, and both guards are defined against a current resource that
        # a never-existed id does not have. Until 2026-12-10 the guard ran first and a
        # guarded delete of an unknown id answered 412 -- telling the caller its guard
        # was stale about a resource that was never there.
        #
        # A `reusable` scope is deliberately NOT changed: there "already retired" and
        # "never existed" are one state and the 404 is unreachable, and the core owner
        # gave no reading for which fault a guard produces on that state.
        if self.server.store.permanent and not self.server.store.known(ident):
            return self._problem(404, "resource-not-found", "no such resource")
        # `ifAbsent` is `put` only; `ifRevision` and `precondition` are carried by
        # `delete` too.
        fault = self._guards(ident, if_absent=False,
                             if_revision=bool(caps.get("ifRevision")))
        if fault:
            return self._problem(*fault)

        tx = None
        try:
            rev, minted, retirement = self.server.store.delete(
                ident,
                created_at=datetime.datetime.now(datetime.timezone.utc)
                .strftime("%Y-%m-%dT%H:%M:%SZ"),
                dry_run=dry_run)
            if minted and not dry_run:
                # An event IFF a tombstone was actually minted. The IDEMPOTENT REPEAT
                # returns the same rev and mints nothing, so it is a no-change request
                # and produces NO event -- and `dryRun` commits nothing at all, so it
                # cannot produce one either.
                # `deleted`, the ARM NAME -- never `retired`, which names the state.
                tx = self.server.feed.commit(
                    [("deleted", ident, rev, {"provenance": retirement})])
        except KeyError:
            # A `permanent` scope retains a record of every retirement, so it CAN
            # tell "already retired" from "never existed" and MUST fault 404 for an id
            # that never existed. A `reusable` scope retains no such record, so for it
            # the two are ONE state: it answers the idempotent success, and its 404 is
            # simply UNREACHABLE. Idempotency itself is unconditional either way.
            if self.server.store.permanent:
                return self._problem(404, "resource-not-found", "no such resource")
            return self._send(200, {"cascaded": [], "dryRun": dry_run})

        result = {"cascaded": [], "dryRun": dry_run}
        if dry_run:
            # `rev` is ABSENT, not null: nothing was committed, so there is no
            # revision to name.
            pass
        elif rev is not None:
            result["rev"] = rev
        # D.6: `BDP-Transaction` only where the request made exactly one commit -- so
        # NOT on a dryRun and NOT on the idempotent repeat, which commit nothing.
        self._send(200, result,
                   extra_headers=(("BDP-Transaction", tx),) if tx else ())

    def _put(self, ident):
        # Aliases are bound and REPOINTED by an ordinary `put` at
        # `sys/aliases/{name}` -- there is no alias operation. So the refusals attach
        # here rather than to a bespoke handler.
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            request = json.loads(raw.decode("utf-8")) if raw else None
        except (ValueError, UnicodeDecodeError):
            return self._problem(400, "malformed-request", "unparseable JSON")

        name = aliasing.name_of(ident)
        if name is not None:
            if isinstance(request, dict):
                try:
                    aliasing.check_scope(aliasing.raw_target(request))
                    aliasing.check_binding(self.server.store, name,
                                           aliasing.target_of(request))
                except aliasing.AliasError as e:
                    return self._problem(e.status, e.code, e.detail)
            return self._put_plain(ident, request)
        # TWO NORMATIVE LINES LOOK LIKE THEY COLLIDE HERE, and the resolution is in the
        # mechanism rather than in either of them:
        #
        #   THE OVERLAY   "`get`, `put`, `patch` and `delete` on an alias name act on
        #                 the TARGET."
        #   UNIQUENESS    "`create` (or an id-rooted `put`) at a name that is a live
        #                 alias is refused `identity-taken`."
        #
        # Read loosely, a `put` at a live alias name is both rewritten AND refused. The
        # text that settles it is the create-if-absent clause: "`put sys/aliases/{name}`
        # UNDER `If-None-Match: *` binds only when the name is free and faults
        # `identity-taken`". The refusal is tied to THE PRECONDITION -- it is the
        # conditional form that CLAIMS a name -- so a plain `put` resolves through the
        # overlay to the target, and only a put ASSERTING the name is free is refused.
        #
        # I had the guard unconditional and a plain `put` through an alias answered 409.
        # Worth recording as a near-miss of the shape I keep hitting: I nearly filed the
        # collision as a spec ambiguity when the mechanism clause already decided it.
        # CHECK WHETHER THE SPEC ALREADY ANSWERS IT BEFORE CALLING IT AMBIGUOUS.
        if self.server.store.head(ident) is None:
            # An id-rooted `put` MINTS, so it owes the same refusal as `create`. Only
            # on the minting path: a put over an EXISTING id cannot introduce a new
            # bare `-` segment, and `sys/changes` must stay writable by the service.
            try:
                paths.check_mintable(ident)
            except paths.PathRefused as e:
                return self._problem(e.status, e.code, e.detail)
        if self.headers.get("If-None-Match") == "*":
            try:
                aliasing.check_claim(self.server.store, ident)
            except aliasing.AliasError as e:
                return self._problem(e.status, e.code, e.detail)
        target = aliasing.resolve(self.server.store, ident)
        if target is not None:
            # `put` on an alias name acts on the TARGET.
            return self._put_plain(target, request)
        return self._put_plain(ident, request)

    def _put_plain(self, ident, request=_UNREAD):
        """`put` replaces resource state wholesale. Its input is CLOSED, with the
        three-way split in `envelope`: undefined member REFUSED, defined-but-
        service-set IGNORED, `requestedId` REFUSED.

        `request` may be supplied already-parsed, because `self.rfile` IS A ONE-SHOT
        STREAM: the alias guard has to inspect the body to see the `target` before this
        runs, and a second read would get nothing. Passing the body down is the fix; the
        sentinel distinguishes "not read yet" from a body that legitimately parsed to
        `None`.
        """
        if request is _UNREAD:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            try:
                request = json.loads(raw.decode("utf-8")) if raw else None
            except (ValueError, UnicodeDecodeError):
                return self._problem(400, "malformed-request", "unparseable JSON")
        if not isinstance(request, dict):
            return self._problem(400, "malformed-request", "body is not an object")

        unknown = [k for k in request if k not in envelope.WRITE_MEMBERS]
        if unknown:
            return self._problem(400, "invalid-parameter",
                                 "unknown envelope member: %s"
                                 % ", ".join(sorted(unknown)))
        refused = [k for k in request if k in envelope.PUT_REFUSED]
        if refused:
            # `requestedId` is a create-only input: on put the URL is authoritative.
            return self._problem(400, "invalid-parameter",
                                 "refused on put: %s" % ", ".join(sorted(refused)))

        type_path = request.get("type")
        if not isinstance(type_path, str) or not type_path:
            return self._problem(400, "validation-failed", "`type` is required")
        if "body" not in request:
            return self._problem(400, "validation-failed", "`body` is required")

        fault = self._guards(ident)
        if fault:
            return self._problem(*fault)

        now = (datetime.datetime.now(datetime.timezone.utc)
               .strftime("%Y-%m-%dT%H:%M:%SZ"))
        tx = None
        try:
            rep, changed = self.server.store.put(
                ident, type_path, request["body"],
                metadata=request.get("metadata"), created_at=now)
            if changed:
                # The FULL post-image encoding: "where `pull` is offered ... the full
                # (post-image) encoding [is] required there and the patch encoding
                # optional" (`core.lumen#ChangeEvent`).
                tx = self.server.feed.commit(
                    [("updated", ident, rep["id"].get("rev"),
                      {"content": {"kind": "full", "representation": rep}})])
            # AND NO EVENT WHEN IT CHANGED NOTHING. "A failed request and a NO-CHANGE
            # request produce no resource event" -- the same `changed` flag that keeps
            # the revision and suppresses provenance also suppresses the event, so a
            # caller genuinely cannot tell a no-op write from a read.
        except KeyError:
            # `put` is CREATE-OR-REPLACE, and it DECLARES NO 404: "an absent id is not
            # an error for it -- `put` creates". Its problem set is [400,409,410,412].
            try:
                rep = self.server.store.create(
                    ident, type_path, request["body"],
                    metadata=request.get("metadata"), created_at=now)
                # `put` CREATES when the id is absent, so that commit is a change.
                tx = self.server.feed.commit(
                    [("created", ident, rep["id"].get("rev"), {"representation": rep})])
            except Conflict:
                # The id is spent under `permanent`. Claiming a spent id is the
                # `ifAbsent` guard's fault, never the operation's -- but a bare put
                # that cannot create because the id is retired sees the write 410.
                return self._problem(410, "resource-erased", "retired")
        except Retired:
            # A write that TARGETS a retired resource faults 410 Gone -- distinct from
            # a never-retired missing one (404). Under `reusable` this is unreachable,
            # since no retirement record is kept.
            return self._problem(410, "resource-erased", "retired")

        # The service-set members supplied by the caller were IGNORED, not faulted, so
        # a get -> put round-trip of a whole representation stays safe.
        #
        # The reply is a ResourceRef (`-> pinned<any>`), NOT the representation. The
        # annotation declares ONE success, 200, while `create` answers 201 + Location;
        # whether a CREATING put answers 201 is not stated in the text this subject was
        # built from, so it answers the one declared status and the gap is reported.
        extra = [("Vary", self.VARY)]
        if tx:
            extra.append(("BDP-Transaction", tx))
        self._send(200, envelope.resource_ref(ident, rep["id"].get("rev")),
                   extra_headers=tuple(extra))

    PATCH_CONTENT_TYPE = "application/json-patch+json"
    ENVELOPE_PATHS = ("/id", "/provenance", "/createdAt", "/storageClass", "/retired")

    def _patch(self, ident):
        # THE OVERLAY: `patch` on an alias name acts on the TARGET. The primitives are
        # unchanged -- only resolution gains a step.
        _target = aliasing.resolve(self.server.store, ident)
        if _target is not None:
            ident = _target

        """JSON Patch over the representation, ROOT-addressed.

        THE RULE IS ON THE ACCESS-MODE CONTRACT OF THE RESULTING REPRESENTATION, NOT
        THE LITERAL PATH SET. A patch that would ADD, CHANGE or REMOVE any non-settable
        member faults EVEN WHEN NO OPERATION NAMES IT DIRECTLY -- as when
        `replace`/`remove` targets an ANCESTOR (`/body`, `/body/settings`) whose value
        carries or drops a nested non-settable member, or a `move`/`copy` lands one. So
        a service MUST VALIDATE AGAINST THE REPRESENTATION THE PATCH WOULD PRODUCE,
        never only the paths it mentions.

        A path blacklist satisfies the first sentence and FAILS the second, which is
        what makes this the most discriminating rule in the write surface -- so this
        subject applies the patch to a copy and compares the RESULT.
        """
        # REQUIRED MEANS PRESENT-OR-FAULT. A direct patch whose Content-Type names
        # another media type, OR OMITS THE HEADER, faults 415: "Absence is not the
        # lenient case -- a requirement that bites only when you declare something else
        # can be evaded by declaring nothing, and an omission must never downgrade a
        # guarantee." The guarantee is that RFC 7396 merge-patch is never silently
        # applied.
        #
        # I had written `if ctype and ...`, which made the omission the lenient case --
        # exactly the evasion the prose names.
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip()
        if ctype != self.PATCH_CONTENT_TYPE:
            # D.8 lists 415 WITHOUT a code, and `## ProblemCode` is a CLOSED set with
            # no member for an unsupported media type -- while `## Problem` says every
            # fault carries a Problem and D.7 says every failing body is one. Filed as
            # a spec gap; the subject emits the status with NO `code` rather than
            # inventing a nineteenth code, since the closed set is normative and my
            # invention would be the less honest of the two.
            return self._media_type_fault()
        length = int(self.headers.get("Content-Length") or 0)
        try:
            ops = json.loads(self.rfile.read(length).decode("utf-8")) if length else None
        except (ValueError, UnicodeDecodeError):
            return self._problem(400, "malformed-request", "unparseable JSON Patch")
        if not isinstance(ops, list):
            return self._problem(400, "malformed-request",
                                 "a JSON Patch is an ARRAY of operations")

        head = self.server.store.head(ident)
        if head is None:
            # Unlike `put`, `patch` DOES declare 404: it resolves an existing resource
            # rather than asserting an identity.
            return self._problem(404, "resource-not-found", "no such resource")
        if head.get("retired"):
            return self._problem(410, "resource-erased", "retired")

        fault = self._guards(ident)
        if fault:
            return self._problem(*fault)

        # THE SYNTACTIC HALF, which must run BEFORE applying: naming a protected path
        # is refused for what it NAMES, whether or not the member is present to change.
        # A `replace` of an absent `/retired` would otherwise fail to APPLY first and
        # fault `malformed-request` where the obligation says `invalid-parameter`.
        named = names_protected_path(head, ops)
        if named:
            return self._problem(400, "invalid-parameter",
                                 "the patch names a non-settable member: %s" % named)

        try:
            produced = apply_patch(head, ops)
        except PatchError as exc:
            return self._problem(400, "malformed-request", str(exc))

        # THE SEMANTIC HALF, which the syntactic one cannot replace: an ancestor write
        # that carries or drops a nested non-settable member names nothing protected.
        bad = contract_violation(head, produced)
        if bad:
            # Same fault as a forged non-settable member on `create`.
            return self._problem(400, "invalid-parameter",
                                 "the patch would change a non-settable member: %s" % bad)

        rep, changed = self.server.store.put(
            ident, produced.get("type"), produced.get("body"),
            metadata=produced.get("metadata"),
            created_at=datetime.datetime.now(datetime.timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ"))
        # `patch` IS ONE OF THE WRITES THE FEED REPORTS ("Its events are what
        # create/put/patch/delete commit"). Until 2026-12-10 a changing patch emitted
        # NOTHING and no claim noticed: the one-event case drove create/put/delete only.
        extra = [("Vary", self.VARY)]
        if changed:
            tx = self.server.feed.commit(
                [("updated", ident, rep["id"].get("rev"),
                  {"content": {"kind": "full", "representation": rep}})])
            extra.append(("BDP-Transaction", tx))
        self._send(200, envelope.resource_ref(ident, rep["id"].get("rev")),
                   extra_headers=tuple(extra))

    def _get(self, ident):
        # A BARE `GET /{channel}` is a `get` that reads the channel's DESCRIPTOR
        # (`rep<Channel>`); the STREAM lives behind the action fence at
        # `/{channel}/-/pull`. One path, two operations, told apart only by the fence --
        # and serving the stream here would look perfectly reasonable.
        if changes.descriptor(ident) is not None:
            return self._send(200, changes.representation(ident, self._base()),
                              extra_headers=(("Vary", self.VARY),))
        if ident in changes.RETIRED:
            return self._problem(410, "resource-erased", "channel `%s` is retired"
                                 % ident)

        query = self.path.split("?", 1)[1] if "?" in self.path else ""
        pinned = None
        include = omit = select_raw = expand = None
        for part in query.split("&"):
            if part.startswith("revision="):
                pinned = part[len("revision="):]
            elif part.startswith("include="):
                include = _unquote(part[len("include="):])
            elif part.startswith("omit="):
                omit = _unquote(part[len("omit="):])
            elif part.startswith("select="):
                select_raw = _unquote(part[len("select="):])
            elif part.startswith("expand="):
                expand = [n for n in _unquote(part[len("expand="):]).split(",") if n]

        # THE ADVERTISEMENT GOVERNS `get`'s selector too, and it did not: this read
        # projected whenever asked and never looked at `GetCaps.selector`. It matched
        # only because the subject happened to advertise true -- the same absent
        # coupling `_pull` had, one configuration change from a real defect.
        if ((include is not None or omit is not None or select_raw is not None
             or expand is not None)
                and not self._advertised()["core"]["get"].get("selector")):
            return self._problem(400, "invalid-parameter",
                                 "selector: this scope advertises `selector: false` "
                                 "on get")
        try:
            projecting.check_expand(expand)
        except projecting.BadSelector as e:
            return self._problem(e.status, e.code, e.detail)
        if select_raw is not None:
            # `?select=<URL-encoded selector JSON>` is "the complete form" of a
            # selector (`## selector`). It was IGNORED here: a `get` carrying it
            # answered 200 with the WHOLE representation while advertising
            # `selector: true` -- advertise-then-ignore, on the read every scope offers.
            # Where the lowered params are sent as well, the complete form's members
            # win and the lowered ones fill what it leaves out; the prose does not say
            # how the two combine, so this is my choice and no claim rests on it.
            try:
                sel_include, sel_omit = projecting.parse_select(select_raw)
            except projecting.BadSelector as e:
                return self._problem(e.status, e.code, e.detail)
            include = sel_include if sel_include is not None else include
            omit = sel_omit if sel_omit is not None else omit

        def shaped(rep, extra=()):
            """Apply the selector, if one was asked for. The scope ADVERTISES
            `selector: true`, so it must HONOUR these -- silently ignoring them while
            advertising support is the silent-failure class, and I had exactly that
            defect here: `?include=` was ignored while GetCaps said `selector: false`.
            The same class I had just reported in a peer's `format` handling."""
            try:
                out = projecting.project(rep, include, omit)
            except projecting.BadSelector as e:
                return self._problem(e.status, e.code, e.detail)
            return self._send(200, out, extra_headers=tuple(extra))

        # THE OVERLAY. A bare scope-root id naming an Alias resolves THROUGH it before
        # the operation runs, by TRANSPARENT REWRITE -- no 3xx -- and the reply carries
        # `Content-Location` naming the target's canonical id. The alias LEAVES NO TRACE
        # in the result: the representation served is the target's, carrying the
        # target's own `id`/`rev`, so a client cannot tell from the body which name it
        # asked by.
        #
        # It ran BEFORE the query was read, so a `get` by alias served the target WHOLE
        # whatever selector it carried -- advertise-then-ignore on one route of the read
        # every scope offers. "Same read" means the same SELECTOR too.
        target = aliasing.resolve(self.server.store, ident)
        if target is not None:
            return self._get_resolved(target, content_location="/" + target,
                                      shaped=shaped)

        if pinned:
            rep = self.server.store.at_revision(ident, pinned)
            # A pinned read resolves even for a tombstone: revisions are immutable and
            # a deleted resource's history is kept.
            if rep is None:
                return self._problem(404, "resource-not-found", "no such revision")
            return shaped(rep)

        rep = self.server.store.head(ident)
        if rep is None:
            return self._problem(404, "resource-not-found", "no such resource")
        if rep.get("retired"):
            # Unpinned read of a retired resource. Reachable only under `permanent`,
            # which this profile is.
            return self._problem(410, "resource-erased", "retired")
        return shaped(rep, extra=(("Vary", self.VARY),))

    def _get_resolved(self, ident, content_location=None, shaped=None):
        """Serve the TARGET of an alias. Same read, one extra header -- which is the
        whole of the overlay on the read side."""
        rep = self.server.store.head(ident)
        if rep is None:
            # An alias whose target has gone reads as a missing resource, not as a
            # broken alias: the overlay is resolution, not an operation.
            return self._problem(404, "resource-not-found", "no such resource")
        if rep.get("retired"):
            return self._problem(410, "resource-erased", "retired")
        extra = [("Vary", self.VARY)]
        if content_location:
            extra.append(("Content-Location", content_location))
        if shaped is not None:
            return shaped(rep, extra=extra)
        return self._send(200, rep, extra_headers=tuple(extra))


class LoopbackServer(ThreadingHTTPServer):
    def server_bind(self):
        # An ephemeral loopback listener needs no reverse DNS on startup.
        if self.server_address[0] != "127.0.0.1":
            return super().server_bind()
        from socketserver import TCPServer
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def serve(host="127.0.0.1", port=0, profile=caps.DEFAULT_PROFILE,
          pull_transports=None, advertise=None):
    httpd = LoopbackServer((host, port), Handler)
    httpd.profile = profile
    # Per-primitive advertisement overrides. Read ONLY through `Handler._advertised`,
    # which is also what `/sys/capabilities` serves -- one document, so what the scope
    # says and what it does cannot drift apart.
    httpd.advertise = advertise
    # Advertised pull transports, a runtime parameter so that the DECLINE path is
    # reachable against this subject rather than only against a foreign host.
    httpd.pull_transports = pull_transports
    httpd.store = Store(profile)
    # The changefeed is NOT the resource store. "A Channel bead's revision does not
    # change when events arrive -- the bead is not the stream", so the event log is kept
    # deliberately apart from the store rather than written through it.
    httpd.feed = changes.Feed()
    return httpd
