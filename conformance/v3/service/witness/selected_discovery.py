"""Offline checks for selected JSON discovery observations. No network or peer verdict."""
from jsonschema import Draft202012Validator, FormatChecker

VERSION = "0.2.3-rc.8.1.1"


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def fields(headers, key):
    # Keep repeated HTTP field lines visible. Do not coalesce the version selector.
    return [value.strip(" \t") for name, value in headers if name.lower() == key.lower()]


def selected(schema, mount, path, request_headers, response_headers, body):
    """Check a successful explicit-version GET at the root or public capabilities path.

    Paths are raw origin-form paths without query. The caller independently
    supplies the trusted mount and checks method, status, media and access.
    """
    require(mount.startswith("/") and mount.endswith("/"), "mount")
    require(path in (mount, mount + "-/capabilities"), "discovery route")
    for headers in (request_headers, response_headers):
        require(fields(headers, "BDP-Version") == [VERSION], "selected version")
    vary = {token.strip().lower() for line in fields(response_headers, "Vary")
            for token in line.split(",")}
    require({"accept", "bdp-version"} <= vary, "selection dimensions")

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
    if len(values) > 1 or values == [""]:
        expected = 400, "invalid-parameter"
    elif len(values) == 1 and values[0] in unavailable:
        expected = 406, "unsupported-version"
    else:
        raise ValueError("expected repeated, empty or known unavailable selector")
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    validator.evolve(schema={"$ref": "#/$defs/core.Problem"}).validate(body)
    require((status, body["code"]) == expected and body["status"] == status and body["retry"] == "never",
            "selector refusal")
