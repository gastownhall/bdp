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


def sequence(text, mode):
    if mode == "jsonl":
        *lines, tail = text.split("\n")
        if not tail:
            raise ValueError("missing JSONL settlement")
        return [decode(line) for line in lines], decode(tail)
    items = []
    terminal = None
    for kind, data in events(text):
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
    return items, terminal
