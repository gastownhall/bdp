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
