"""Offline checks for selected JSON discovery observations. No network or peer verdict."""
import re

from jsonschema import Draft202012Validator, FormatChecker

VERSION = "0.2.3-rc.8.1.1"


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def fields(headers, key):
    # Keep repeated HTTP field lines visible. Do not coalesce the version selector.
    return [value.strip(" \t") for name, value in headers if name.lower() == key.lower()]


# The generated model.SemVer schema checks only the string type.
NUMBER = r"(?:0|[1-9][0-9]*)"
PRE = rf"(?:{NUMBER}|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
SEMVER = re.compile(rf"{NUMBER}\.{NUMBER}\.{NUMBER}(?:-{PRE}(?:\.{PRE})*)?"
                    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def check_vary(headers):
    vary = {token.strip().lower() for line in fields(headers, "Vary")
            for token in line.split(",")}
    require({"accept", "bdp-version"} <= vary, "selection dimensions")


def bootstrap(schema, mount, trace):
    """Check two JSON discovery GETs at a stable mount. No application dispatch."""
    require(len(trace) == 2, "expected default and explicit root reads")
    first, second = trace
    for row in trace:
        require(row["method"] == "GET" and row["path"] == mount and row["status"] == 200,
                "expected successful root GET")
    require(not fields(first["request"], "BDP-Version"), "expected unselected startup")
    floor = first["body"]
    default = floor["version"]
    require(isinstance(default, str) and SEMVER.fullmatch(default), "default version")
    require(fields(first["response"], "BDP-Version") == [default], "default confirmation")
    check_vary(first["response"])

    # Read only the shared floor before applying the selected closed schema.
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    inventory = validator.evolve(schema={"$ref": "#/$defs/core.ServiceDescriptor"})
    for body in (floor, second["body"]):
        common = {k: body[k] for k in ("version", "supportedVersions") if k in body}
        inventory.validate(common)
        versions = [entry["version"] for entry in common.get("supportedVersions", [common])]
        require({default, VERSION} <= set(versions) and len(versions) == len(set(versions)),
                "incomplete discovery inventory")
    selected(schema, mount, second["path"], second["request"], second["response"], second["body"])


def selected(schema, mount, path, request_headers, response_headers, body):
    """Check a successful explicit-version GET at the root or public capabilities path.

    Paths are raw origin-form paths without query. The caller independently
    supplies the trusted mount and checks method, status, media and access.
    """
    require(mount.startswith("/") and mount.endswith("/"), "mount")
    require(path in (mount, mount + "-/capabilities"), "discovery route")
    for headers in (request_headers, response_headers):
        require(fields(headers, "BDP-Version") == [VERSION], "selected version")
    check_vary(response_headers)

    name = "ServiceDescriptor" if path == mount else "Capabilities"
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.evolve(schema={"$ref": "#/$defs/core." + name}).validate(body)
    if name == "ServiceDescriptor":
        require(body["version"] == VERSION, "root confirmation")
        if "supportedVersions" in body:
            versions = [entry["version"] for entry in body["supportedVersions"]]
            require(VERSION in versions and len(versions) == len(set(versions)), "advertised versions")
    else:
        scope = body["scope"]
        if scope["revisionModel"] == "versioned":
            require(scope["idModel"] == "permanent" and scope["provenance"] is True,
                    "versioned scope")
        else:
            require("revisions" not in body["intrinsics"], "unversioned revisions")


def selector_refusal(schema, request_headers, status, body, *, unavailable=()):
    """Check a bare selector Problem. Supply known unavailable versions independently."""
    values = fields(request_headers, "BDP-Version")
    if len(values) > 1 or (values and not SEMVER.fullmatch(values[0])):
        expected = 400, "invalid-parameter"
    elif len(values) == 1 and values[0] in unavailable:
        expected = 406, "unsupported-version"
    else:
        raise ValueError("expected repeated, malformed or known unavailable selector")
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.evolve(schema={"$ref": "#/$defs/core.Problem"}).validate(body)
    require((status, body["code"]) == expected and body["status"] == status and body["retry"] == "never",
            "selector refusal")
