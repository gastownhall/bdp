"""Deliberately good and damaged normalized captures. No provider evidence."""

from copy import deepcopy

from cases import HISTORY, NEWER, PINNED, A


def restored(name):
    obs = {
        "sourceReads": HISTORY,
        "externalPin": PINNED,
        "export": {
            "history": True,
            "complete": True,
            "count": 5,
            "records": [
                dict(row, current=current)
                for row, current in zip(
                    HISTORY, [False, True, True, False, True], strict=True
                )
            ],
        },
    }
    if name == "981.unsupported":
        return dict(
            obs,
            problem={"status": 501, "code": "capability-not-supported"},
            destination=[],
            before=[],
        )
    rows = list(HISTORY)
    if name == "981.no-rewind":
        rows.append(NEWER)
    return dict(
        obs,
        status=200,
        before=[]
        if name == "981.restore"
        else rows[:2]
        if name == "981.extend"
        else rows,
        conflicts=[3] if name == "981.conflict" else [],
        destination=rows,
        currentA=rows[5] if len(rows) == 6 else rows[2],
        currentD=410,
        tombstone=rows[4],
        holder=rows[1],
        followed=rows[0],
        externalRead=rows[0],
    )


def replicated(name, fixture):
    start = {"A": "old", "B": "old", "epoch": "e1", "checkpoint": 42, "commits": 0}
    end = {"A": "new", "B": "new", "epoch": "e1", "checkpoint": 49, "commits": 1}
    delivery = fixture["delivery"]
    success = name in ("982.restart", "982.split")
    samples = []
    for i, event in enumerate(delivery):
        state = end if success and i >= len(delivery) - 2 else start
        samples.append({"event": event, "destination": state})
    return {
        "baseline": start,
        "samples": samples,
        "decision": "published" if success else "stopped" if delivery else "decline",
        "final": end if success else start,
        "publications": [end] if success else [],
        "durablePrefix": [],
        "resumeEpoch": "e1",
        "resumeAfter": 42,
        "refetched": [A],
    }


def example(name, fixture):
    if name.startswith("981."):
        return restored(name)
    return replicated(name, fixture)


def mutations(name, obs):
    if name.startswith("981."):
        for key, value in (("complete", False), ("count", 4), ("history", False)):
            yield dict(obs, export=dict(obs["export"], **{key: value}))
        records = obs["export"]["records"]
        yield dict(
            obs,
            export=dict(
                obs["export"], records=[dict(records[0], current=True), *records[1:]]
            ),
        )
        if name == "981.unsupported":
            yield dict(obs, destination=HISTORY[:1])
            yield dict(obs, problem={"status": 400, "code": "invalid-parameter"})
            return
        for key in ("externalRead", "followed", "currentA", "tombstone"):
            yield dict(obs, **{key: HISTORY[3]})
        yield dict(obs, holder=dict(HISTORY[1], body={"target": {"id": "A"}}))
        for key in (
            "rev",
            "inception",
            "transaction",
            "previousRevision",
            "principals",
            "committedAt",
            "stored",
        ):
            rows = list(obs["destination"])
            rows[2] = dict(rows[2], **{key: "changed"})
            yield dict(obs, destination=rows)
        yield dict(obs, destination=obs["destination"][:-1])
        yield dict(obs, conflicts=[] if name == "981.conflict" else [1])
        return
    yield dict(obs, final=dict(obs["final"], epoch="e2"))
    yield dict(obs, baseline={k: v for k, v in obs["baseline"].items() if k != "epoch"})
    if name == "982.reset":
        yield dict(obs, decision="published")
        yield dict(obs, publications=[dict(obs["final"], checkpoint=49)])
    yield dict(obs, decision="decline" if obs["samples"] else "published")
    yield dict(obs, final=dict(obs["final"], checkpoint=45))
    yield dict(obs, publications=[dict(obs["baseline"], A="new"), *obs["publications"]])
    if obs["samples"]:
        yield dict(obs, samples=obs["samples"][:-1])
        for i, sample in enumerate(obs["samples"]):
            for diff in ({"checkpoint": 45}, {"A": "new", "B": "old"}):
                samples = list(obs["samples"])
                samples[i] = dict(
                    sample, destination=dict(sample["destination"], **diff)
                )
                yield dict(obs, samples=samples)
    if name == "982.restart":
        yield dict(obs, refetched=[])
        yield dict(obs, resumeAfter=45)
        yield dict(obs, resumeEpoch="e2")
        yield dict(obs, refetched=[dict(A, epoch="e2")])
    if name in ("982.restart", "982.split"):
        yield dict(obs, final=obs["baseline"])
        yield dict(obs, publications=obs["publications"] * 2)


def controls(rows, grade):
    rejected = 0
    for name, row in rows.items():
        fixture = row["fixture"]
        good = example(name, fixture)
        grade(name, fixture, good)
        if name == "982.restart":
            grade(
                name,
                fixture,
                dict(good, durablePrefix=[A], resumeAfter=45, refetched=[]),
            )
        for bad in mutations(name, good):
            try:
                grade(name, fixture, deepcopy(bad))
            except ValueError:
                rejected += 1
            else:
                raise ValueError("escaped mutation " + name)
    return {"acceptedCases": len(rows), "rejectedMutants": rejected}
