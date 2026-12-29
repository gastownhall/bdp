"""Version floor is policy. Every selected wire exchange still uses an exact token."""

import re

from .reflected import VERSION


def revision(value):
    match = re.fullmatch(r"0\.2\.3-rc\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", value)
    if not match or tuple(map(int, match.groups())) < (8, 1, 1):
        raise ValueError("expected 0.2.3-rc.8.1.1 or a later numeric RC")
    return tuple(map(int, match.groups()))


def select(headers, default=VERSION):
    if len(headers) > 1:
        raise ValueError("multiple version selectors")
    value = headers[0] if headers else default
    revision(value)
    return value


FLOOR = "0.2.3-rc.8.1.1"
AUTHORITY_811 = "d28d8d43034e0661cd027cb6e4766da89c0d23d4a86029f7464e1760e6e4a47c"


def paired(value, version):
    """Rebind only the generated fixture references, never application strings."""
    if version != FLOOR:
        return value
    from .reflected import MODEL, CORE

    if isinstance(value, dict):
        return {k: paired(v, version) for k, v in value.items()}
    if isinstance(value, list):
        return [paired(v, version) for v in value]
    if value in (MODEL, CORE):
        return f"urn:bdp:rc7:{AUTHORITY_811}:" + value.split(":")[-1]
    return value
