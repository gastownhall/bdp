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
