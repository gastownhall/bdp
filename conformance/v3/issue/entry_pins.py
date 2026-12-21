"""Check Issue dependency entry source revisions against observed owners."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from cases import corpus
from grade import check, grade, loads, need
from whole_reads import audit as check_capture

READS = {"issue/dep/edges", "issue/blocking-annotations"}
SAFE = READS | {
    "issue/dep/list",
    "issue/dep/count",
    "issue/ready",
    "issue/ready-count",
    "issue/blocked",
}


CANDIDATE_READS = {"issue/dep/edges", "issue/listBlockingDependencies"}
CANDIDATE_SAFE = (SAFE - READS) | CANDIDATE_READS


def owner(steps, answers, index, resource, *, safe=SAFE):
    """Use a current GET or the immediate successful edit, never a validator."""
    for i in reversed(range(index)):
        step = steps[i]
        if step.get("actor") != steps[index]["actor"]:
            break
        if "get" in step:
            if step["get"] != resource or "revision" in step:
                continue
            rep = answers[i]["body"]
            via = "get"
        elif step.get("op") in safe:
            continue
        elif (
            i == index - 1
            and step.get("op") == "core/update"
            and step["arguments"]["target"]["id"] == resource
            and "replay" not in step
            and "key" not in step
        ):
            outcome = answers[i]["body"]["outcome"]
            need(outcome["kind"] == "success", "unsuccessful edit")
            rep = outcome["value"]
            via = "edit"
        else:
            break
        need(answers[i]["status"] == 200, "unsuccessful owner read")
        need(answers[i]["media"] == "application/json", "owner media type")
        check(rep, {"id": {"id": resource}, "body": {}})
        return via, rep["id"]
    return None, None


def inspect(steps, answers, i, model, *, safe=SAFE):
    step = steps[i]
    # Preserve the original expectations, including the guarded-entry pin.
    saved = {
        prev["save"]: result["body"]
        for prev, result in zip(steps[:i], answers[:i])
        if "get" in prev and "save" in prev
    }
    need(isinstance(answers[i]["body"], dict), "expected Reply object")
    grade(step, answers[i], saved)
    entries = answers[i]["body"]["outcome"]["value"]
    witnesses = Counter()
    complete = True
    for j, entry in enumerate(entries):
        ref = entry["source"]
        if model == "unversioned":
            need("rev" not in ref, f"/{j}/source/rev must be omitted")
        via, observed = owner(steps, answers, i, ref["id"], safe=safe)
        if observed is None:
            # Missing evidence excludes the read, but must not hide a bad sibling.
            if model == "versioned":
                need(isinstance(ref.get("rev"), str), f"/{j}/source/rev must be present")
            complete = False
            continue
        if model == "unversioned":
            need(observed.get("rev") is None, "owner contradicts unversioned model")
        else:
            rev = observed.get("rev")
            need(isinstance(rev, str) and rev, "missing owner revision")
            need(ref.get("rev") == rev, f"/{j}/source/rev differs from owner")
        witnesses[via] += 1
    return witnesses if complete else None


def audit(rows, capture, model):
    need(model in ("versioned", "unversioned"), "unknown revision model")
    evidence = check_capture(rows, capture)
    if "capabilities" in capture:
        cap = capture["capabilities"]
        need(cap["status"] == 200, "missing capabilities")
        declared = cap["body"]["body"]["scope"]["revisionModel"]
        need(declared == model, "revision model differs from discovery")
    return compare(rows, capture, model, evidence, READS, SAFE)


def candidate(capture, model, suite):
    """Verify C0 capture identity before comparing the selected owner reads."""
    import candidate_pg
    from candidate_admission import INDEX, VERSION, profile
    from candidate_cases import selection
    from graph_profile import read
    from identities import ROOT, reviewed_index
    from run import pin, report

    owners, _ = profile()
    index, _ = reviewed_index(ROOT / "conformance/v3/combined-identities.json", INDEX)
    rows = selection()["suites"][suite]
    lock = dict(pin(rows), specHashes=index["sources"], suite=suite, candidateIndex=INDEX)
    if capture.get("executionProfile") == candidate_pg.PROFILE:
        need(model == "versioned", "wrong PG revision model")
        lock["executionProfile"] = candidate_pg.PROFILE
        evidence = candidate_pg.grade(rows, owners, lock, capture)
    else:
        # Portable projection of a capture. This does not certify execution policy.
        fields = {"providerSha256", "service", "capabilities", "observations", "skipped"}
        need(capture.keys() == lock.keys() | fields, "unexpected evidence fields")
        for key, value in lock.items():
            need(capture[key] == value, "wrong " + key)
        need(re.fullmatch("[0-9a-f]{64}", capture["providerSha256"]), "bad provider digest")
        service = read(capture["service"], "service")
        caps = read(capture["capabilities"], "capabilities")
        need(service["version"] == VERSION, "wrong candidate version")
        need(
            model in ("versioned", "unversioned")
            and caps["scope"]["revisionModel"] == model,
            "wrong revision model",
        )
        evidence = report(rows, capture, spec_hashes=index["sources"])
    result = compare(rows, capture, model, evidence, CANDIDATE_READS, CANDIDATE_SAFE)
    return dict(result, candidateIndex=INDEX, suite=suite)


def compare(rows, capture, model, evidence, reads, safe):
    counts = Counter()
    witnesses = Counter()
    failures = []
    by_operation = Counter()
    for case in rows:
        name = case["id"]
        answers = capture["observations"].get(name)
        for i, step in enumerate(case["steps"]):
            if step.get("op") not in reads or "value" not in step["expect"]:
                continue
            if answers is None:
                counts["skipped"] += 1
                continue
            if i >= len(answers):
                counts["notReached"] += 1
                continue
            try:
                matches = inspect(case["steps"], answers, i, model, safe=safe)
            except (KeyError, ValueError, TypeError, IndexError) as exc:
                failures.append({"case": name, "step": i + 1, "error": str(exc)})
                continue
            if matches is None:
                counts["noWitness"] += 1
            elif not matches:
                counts["empty"] += 1
            else:
                witnesses.update(matches)
                by_operation[step["op"]] += sum(matches.values())
    return {
        "providerSha256": evidence["providerSha256"],
        "corpus": evidence["corpus"],
        "revisionModel": model,
        "matchedEntries": sum(witnesses.values()),
        "witnesses": dict(witnesses),
        "byOperation": dict(by_operation),
        "excludedReads": dict(counts),
        "failedReads": len(failures),
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--model", choices=["versioned", "unversioned"], required=True)
    parser.add_argument("--candidate", choices=("default", "views", "dep"))
    args = parser.parse_args()
    capture = loads(args.capture.read_bytes())
    if args.candidate:
        result = candidate(capture, args.model, args.candidate)
    else:
        result = audit(list(corpus()), capture, args.model)
    print(json.dumps(result, indent=2))
    if result["failedReads"]:
        return 1
    excluded = result["excludedReads"]
    if not result["matchedEntries"] or any(k != "empty" for k in excluded):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
