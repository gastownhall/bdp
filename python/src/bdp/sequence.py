"""Decode bounded, completed JSONL and SSE Call responses."""

from .metadata import decode


def events(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.endswith("\n\n"):
        raise ValueError("incomplete SSE event")
    kind = "message"
    data = []
    for line in text.split("\n"):
        if not line:
            if data:
                yield kind, decode("\n".join(data))
            kind, data = "message", []
            continue
        name, _, value = line.partition(":")
        if name == "event":
            kind = value.removeprefix(" ") or "message"
        elif name == "data":
            data.append(value.removeprefix(" "))


def records(text, mode):
    if mode == "jsonl":
        *lines, tail = text.split("\n")
        if not tail:
            raise ValueError("missing JSONL settlement")
        if not lines:
            raise ValueError("missing JSONL opening")
        return decode(lines[0]), [decode(line) for line in lines[1:]], decode(tail)
    items = []
    terminal = None
    iterator = events(text)
    first, start = next(iterator, (None, None))
    if first != "start":
        raise ValueError("missing SSE opening")
    for kind, data in iterator:
        if terminal is not None:
            raise ValueError("event after terminal Reply")
        if kind == "message":
            items.append(data)
        elif kind == "reply" and isinstance(data, dict):
            terminal = data
        else:
            raise ValueError("invalid Call event")
    if terminal is None:
        raise ValueError("missing SSE settlement")
    return start, items, terminal


def sequence(text, mode):
    start, items, terminal = records(text, mode)
    if not isinstance(start, dict) or not isinstance(terminal, dict):
        raise TypeError("invalid stream control record")
    for key in ("cause", "callId"):
        if not isinstance(start.get(key), str) or start[key] != terminal.get(key):
            raise ValueError("stream identity mismatch")
    if start.get("outcome") != {"kind": "success", "value": None}:
        raise ValueError("expected direct sequence opening")
    return items, terminal


def _error_reply(record):
    reply = record.copy()
    del reply["$bdp"]
    if reply.keys() - {"callId", "cause", "outcome", "transaction", "metadata"}:
        raise ValueError("unexpected terminal Reply field")
    for name in ("callId", "cause"):
        if not isinstance(reply.get(name), str) or not reply[name]:
            raise ValueError("missing terminal Reply identity")
    if "transaction" in reply and not isinstance(reply["transaction"], str):
        raise ValueError("invalid transaction")
    outcome = reply.get("outcome")
    if not isinstance(outcome, dict):
        raise ValueError("missing terminal Outcome")
    kind = outcome.get("kind")
    if kind == "fault" and set(outcome) == {"kind", "problem"}:
        problem = outcome["problem"]
        if (isinstance(problem, dict) and type(problem.get("status")) is int
                and all(isinstance(problem.get(k), str) for k in ("title", "type", "code"))
                and problem.get("retry") in ("never", "after-state-change", "after-delay")):
            return reply
    if kind == "failure" and set(outcome) == {"kind", "error"}:
        return reply
    if (kind == "canceled" and not outcome.keys() - {"kind", "reason"}
            and isinstance(outcome.get("reason", ""), str)):
        return reply
    raise ValueError("invalid terminal Outcome")


def candidate_sequence(text, mode):
    """A complete transfer needs no success envelope, even for zero items."""
    if not text:
        return [], None
    if mode == "jsonl":
        if not text.endswith("\n"):
            raise ValueError("incomplete JSONL record")
        rows = ((None, decode(line)) for line in text[:-1].split("\n"))
    else:
        rows = events(text)
    items = []
    terminal = None
    for event, item in rows:
        if terminal is not None:
            raise ValueError("data after terminal error")
        marked = isinstance(item, dict) and item.get("$bdp") == "urn:bdp:stream:error"
        if event is not None and event != ("failure" if marked else "message"):
            raise ValueError("unexpected SSE event")
        if marked:
            terminal = _error_reply(item)
        else:
            items.append(item)
    return items, terminal
