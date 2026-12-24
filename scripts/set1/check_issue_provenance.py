"""Compare optional computed Issue properties in a candidate's YAML and native descriptor."""
import argparse
import json
from pathlib import Path

import yaml


def check(directory):
    package = yaml.safe_load((directory / "issue.yaml").read_text(encoding="utf-8"))
    fields = package["beadTypes"]["Issue"]["properties"]
    members = json.loads((directory / "issue.members.json").read_text(encoding="utf-8"))
    issue, = [m["body"] for m in members if m["body"].get("memberName") == "Issue"]
    if issue["packageAuthority"] != package["authority"]:
        raise ValueError("Issue authority mismatch")
    properties = issue["bodySchema"]["properties"]
    errors = []
    for name in ("createdBy", "updatedAt"):
        if fields[name].get("optional") is not True or fields[name].get("access") != "computed":
            errors.append(f"Issue.{name} must be optional and computed in issue.yaml")
        matches = [p for p in properties if p["name"] == name]
        if (len(matches) != 1 or matches[0].get("access") != "computed"
                or matches[0].get("required") is not False):
            errors.append(f"Issue.{name} must be computed with required=false in issue.members.json")
    if errors:
        raise ValueError("\n".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    try:
        check(parser.parse_args().directory)
    except ValueError as error:
        raise SystemExit(str(error)) from error
