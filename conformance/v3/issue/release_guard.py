"""Check unclaim ownership and ifAssignee on one disposable Task."""

import json

from beads import Intrinsic, asserted_actor, handle_termination
from cases import ABSENT, Case, failure, refuse
from computed_guards import preflight, run_profile
from grade import evaluate, need
from run import report

MEMBERS = {
    "core/create": "create",
    "issue/claim": "claimIssue",
    "issue/unclaim": "releaseIssue",
}


def cases():
    alice, bob = "urn:demo:alice", "urn:demo:bob"
    clear = dict(
        assignee={"$clear": True},
        leaseExpiresAt=ABSENT,
        heartbeatAt=ABSENT,
        leaseGrantedNode=ABSENT,
    )
    c = Case("release-guard", "call-atomic-guard", ["workflow", "two-actors"])
    c.create("a").get("a", **clear)
    c.action("claim").get("a", assignee=alice, leaseExpiresAt={"$time": True})
    c.action("unclaim", ifAssignee=alice).get("a", **clear)
    c.action("claim", actor="bob").get(
        "a", save="held", assignee=bob, leaseExpiresAt={"$time": True}
    )
    c.action("unclaim", ifAssignee=bob, expect=failure("not-owner"))
    c.get("a", same="held")
    c.action(
        "unclaim", actor="bob", ifAssignee=alice, expect=refuse("precondition-failed")
    )
    c.get("a", same="held")
    c.action("unclaim", actor="bob", ifAssignee=bob).get("a", **clear)
    yield c.export()


def calls(case, bindings):
    for step in case["steps"]:
        if "op" in step:
            yield dict(
                path=bindings[step["op"]],
                arguments=step["arguments"],
                **asserted_actor(step),
            )


def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def evaluate_handoff(case, answers):
    errors = evaluate(case, answers)
    for i in range(0, len(answers) - 1, 2):
        body = answers[i]["body"]
        if isinstance(body, dict) and isinstance(body.get("outcome"), dict):
            outcome = body["outcome"]
            if outcome.get("kind") == "success" and not same(
                outcome.get("value"), answers[i + 1]["body"]
            ):
                errors.append(f"step {i + 1}: receipt differs from whole GET")
    return errors


def execute(request, rows):
    (case,) = rows
    inventory = request(Intrinsic.OPERATIONS)
    points = {}

    def point(path):
        points[path] = request(path)
        return points[path]

    bindings, skipped = preflight(rows, inventory, point, MEMBERS)
    seen, sent = {}, []
    if not skipped:
        answers = seen[case["id"]] = []
        steps = case["steps"]
        for i, call in enumerate(calls(case, bindings)):
            start = 2 * i
            sent.append(call)
            response = request(
                call["path"], call["arguments"], provenance=call["provenance"]
            )
            read = request(steps[start + 1]["get"])
            answers.extend([response, read])
            # Continue after a misclassified refusal only if the entire
            # current owner snapshot is intact. Never write past failed setup.
            if "value" in steps[start]["expect"]:
                if evaluate_handoff({**case, "steps": steps[: len(answers)]}, answers):
                    break
            elif not same(read, answers[-3]):
                break
    return dict(
        inventory=inventory,
        points=points,
        bindings=bindings,
        calls=sent,
        observations=seen,
        skipped=skipped,
    )


def guard_report(rows, data):
    (case,) = rows
    points = data["points"]
    bindings, skipped = preflight(rows, data["inventory"], points.get, MEMBERS)
    need(
        bindings == data["bindings"] and set(points) == set(bindings.values()),
        "inconsistent handoff discovery",
    )
    need(skipped == data["skipped"], "inconsistent handoff selection")
    answers = data["observations"].get(case["id"], [])
    expected = [] if skipped else list(calls(case, bindings))
    need(
        len(answers) % 2 == 0 and same(data["calls"], expected[: len(answers) // 2]),
        "incorrect handoff calls or fixture principals",
    )
    return report(rows, data, evaluator=evaluate_handoff)


if __name__ == "__main__":
    handle_termination()
    raise SystemExit(run_profile(__doc__, cases, execute, guard_report))
