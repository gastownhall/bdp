"""THE PASS->SKIP ALARM: a claim that passed before and is no longer judged says so.

A FAIL is already loud. The quiet regressions are the three ways a claim can stop
being judged while the run still looks fine:

  N/A      the precondition went missing, so the claim has no verdict;
  BLOCKED  the claim became unanswerable (mixed in with the known BLOCKED rows);
  GONE     no row at all -- a case returned early, threw, or the claim was reworded.

The baseline records, per claim, how many rows have PASSED. It only grows on its own.
It shrinks only when someone says so with `--accept-lost`, so the alarm keeps firing on
every run until the claim passes again or the loss is accepted. A baseline rewritten
each run would raise the alarm once and then agree with the regression.

A claim that now FAILS is not counted as lost (the report already shows it), and stays
in the baseline, so FAIL-then-skip still alarms.
"""
import collections
import json
import os
import re

ACCEPT = "--accept-lost"
EXIT_LOST = 3

# Claim text carries run-time values: counts, ids, timestamps, ports.
_STAMP = re.compile(r"\d{4}-\d\d-\d\dT[\d:.]+(?:Z|[+-]\d\d:\d\d)?")
_NUMBER = re.compile(r"\d+")


def key(case, claim):
    return "%s :: %s" % (case, _NUMBER.sub("#", _STAMP.sub("<time>", claim)))


def compare(rows, passed_before):
    """-> (lost, passed_now). `lost` maps key -> where the missing passes went."""
    now = collections.defaultdict(collections.Counter)
    for case, claim, ok, _ in rows:
        state = ("pass" if ok is True else "fail" if ok is False
                 else "BLOCKED" if ok == "blocked" else "N/A")
        now[key(case, claim)][state] += 1
    lost = {}
    for k, before in passed_before.items():
        seen = now.get(k, collections.Counter())
        missing = before - seen["pass"] - seen["fail"]
        if missing <= 0:
            continue
        where = collections.Counter()
        for state in ("N/A", "BLOCKED"):
            took = min(missing, seen[state])
            if took:
                where[state] = took
                missing -= took
        if missing:
            where["GONE"] = missing
        lost[k] = where
    return lost, {k: c["pass"] for k, c in now.items() if c["pass"]}


def check(rows, path, accept=False):
    """Compare against the baseline at `path`, update it, return the alarm text
    ("" when nothing was lost) and a one-line summary."""
    before = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            before = json.load(fh)["passed"]
    lost, passed = compare(rows, before or {})

    if before is None or accept:
        baseline = passed
    else:
        baseline = {k: max(before.get(k, 0), passed.get(k, 0))
                    for k in set(before) | set(passed)}
    if baseline != before:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"passed": baseline}, fh, indent=1, sort_keys=True)
            fh.write("\n")

    name = os.path.basename(path)
    if before is None:
        return "", ("pass->skip alarm: NO PREVIOUS RUN, nothing compared. Baseline "
                    "seeded in %s." % name)
    if not lost:
        return "", ("pass->skip alarm: quiet -- all %d previously passing rows were "
                    "judged again (%s)." % (sum(before.values()), name))

    total = collections.Counter()
    for where in lost.values():
        total.update(where)
    bar = "!" * 78
    out = ["", bar,
           "PASS->SKIP ALARM%s: %d row(s) that PASSED before were not judged this run"
           % (" (ACCEPTED)" if accept else "", sum(total.values())),
           "  " + ", ".join("%d now %s" % (n, s) for s, n in sorted(total.items())),
           bar]
    by_case = collections.defaultdict(list)
    for k in sorted(lost):
        case, claim = k.split(" :: ", 1)
        by_case[case].append((claim, lost[k]))
    for case, claims in sorted(by_case.items()):
        out.append("  %s" % case)
        for claim, where in claims:
            out.append("      %s: %s" % (", ".join(
                "%d %s" % (n, s) for s, n in sorted(where.items())), claim))
        # A skip usually carries DIFFERENT wording from the pass it replaced, so the
        # old claim reads GONE. What the case says now is the reason.
        for seen_case, claim, ok, why in rows:
            if seen_case == case and ok in ("n/a", "blocked"):
                out.append("      this case now says %s: %s%s"
                           % ("N/A" if ok == "n/a" else "BLOCKED", claim,
                              " -- " + why.splitlines()[0] if why else ""))
    out.append(bar)
    if accept:
        out.append("Accepted: %s now records this run. Say why in the commit." % name)
        return "", "\n".join(out)
    out.append("This keeps firing until the claims pass again. If the loss is intended "
               "(a reworded\nor removed claim), rerun with %s and say why in the commit."
               % ACCEPT)
    out.append(bar)
    return "\n".join(out), ""
