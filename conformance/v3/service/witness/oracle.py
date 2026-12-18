"""The oracle: the PINNED generated catalogs, and nothing else.

The witness validates responses against these. The subject was written from prose by
a different route, so agreement is informative. This module is the only place the
witness learns anything about the protocol's shapes.

Read via `git show <pin>:<path>` — an explicit pin (D3), never the live tree, so the
numbers do not float and a spec change cannot redden V3 behind an author's back.
"""
import json
import os
import subprocess

import jsonschema

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_PATH = os.path.join(os.path.dirname(HERE), "pin.json")


def pin():
    with open(PIN_PATH, encoding="utf-8") as fh:
        data = json.load(fh)
    data["repo"] = os.path.abspath(os.path.join(HERE, "../../../.."))
    if os.environ.get("V3_BDP_REPO"):
        data["repo"] = os.path.abspath(os.environ["V3_BDP_REPO"])
    return data


def _catalog(which, commit=None):
    p = pin()
    path = p["catalogs"][which]
    out = subprocess.run(
        ["git", "-C", p["repo"], "show", "%s:%s" % (commit or p["commit"], path)],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def schema_catalog(commit=None):
    return _catalog("schema", commit)


def openapi_catalog(commit=None):
    return _catalog("openapi", commit)


class Oracle:
    """Validates a payload against a named `$defs` entry of the pinned schema."""

    def __init__(self, *, commit=None):
        self._doc = schema_catalog(commit)
        self._cache = {}

    def validator(self, name):
        if name not in self._cache:
            if name not in self._doc.get("$defs", {}):
                raise KeyError("the pinned catalog declares no $defs/%s" % name)
            schema = {
                "$schema": self._doc.get("$schema",
                                         "https://json-schema.org/draft/2020-12/schema"),
                "$defs": self._doc["$defs"],
                "$ref": "#/$defs/%s" % name,
            }
            # Formats are ANNOTATION-ONLY by default in this validator. A validator
            # that silently declines to check is worse than no validator, so the
            # format checker is turned on explicitly.
            cls = jsonschema.validators.validator_for(schema)
            self._cache[name] = cls(schema, format_checker=cls.FORMAT_CHECKER)
        return self._cache[name]
