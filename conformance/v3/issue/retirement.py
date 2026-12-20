"""Issue retirement for a scope with reusable IDs and no revisions."""

from cases import ABSENT, corpus
from grade import check, need


def require_scope(response):
    check(
        response,
        {
            "status": 200,
            "media": "application/json",
            "body": {
                "id": {"id": "sys/capabilities"},
                "body": {
                    "scope": {"revisionModel": "unversioned", "idModel": "reusable"}
                },
            },
        },
    )


def reusable_cases():
    """Keep the original wire requests. Pin a distinct set of expectations."""
    rows = [c for c in corpus() if c["requires"] == ["retirement"]]
    expected = {"retire-blocks", "retire-parent-child"} | {
        "unlink-" + kind + suffix
        for kind in ("blocks", "parent-child", "related", "relates-to")
        for suffix in ("", "-cascade")
    }
    need(
        len(rows) == len(expected) and {c["id"] for c in rows} == expected,
        "review retirement selection",
    )
    for case in rows:
        case["requires"] = ["reusable-retirement"]
        steps = case["steps"]
        last = steps[-1]
        target = last["get"]
        need(last["expect"] == {"missing": 410}, "review retirement readback")
        last["expect"] = {"missing": 404}
        for step in steps:
            if step.get("op") != "core/delete" or "value" not in step["expect"]:
                continue
            args = step["arguments"]
            need(args["target"] == {"id": target}, "wrong retirement target")
            step["expect"]["value"] = {
                "affected": [{"id": target, "rev": ABSENT}],
                "dryRun": args["dryRun"],
                "cascadeRequired": False,
            }
        yield case
