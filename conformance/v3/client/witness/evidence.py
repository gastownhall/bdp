"""Requirement ledger, coverage and non-executable single-case reproduction records."""

from collections import Counter, defaultdict
from pathlib import Path
import json
import shlex

ROOT = Path(__file__).resolve().parents[4]
SOURCE = "specs/src/bdp-cli.lumen.md"
LEDGER = Path(__file__).resolve().parents[1] / "requirements.json"


def requirements():
    return json.loads(LEDGER.read_text())


def dimensions(row):
    groups = {
        "command": {
            "exit",
            "help",
            "missing conflict names",
            "saved target",
            "invalid connection form",
            "local clear",
        },
        "dispatch": {
            "application count",
            "contract",
            "discovery",
            "binding",
            "single bound POST",
            "single bound Call",
            "missing live discovery",
            "bootstrap",
            "accept",
            "HTTP guard",
            "correlation",
            "version",
            "unexpected request",
            "missing binding discovery",
            "unexpected wire version",
        },
        "input": {"request", "arguments", "explicit JSON", "JSON Accept"},
        "output": {
            "JSON value",
            "JSON document",
            "stderr",
            "unexpected settlement",
            "settlement",
            "outcome",
            "JSON Reply",
        },
        "effects": {"effects", "state drift", "edit", "retirement", "unexpected effect"},
    }
    errors = set(row.get("errors", []))
    result = {k: sorted(v & errors) for k, v in groups.items() if v & errors}
    other = errors - set().union(*groups.values())
    if other:
        result["other"] = sorted(other)
    return result


def covered(label, rule):
    return any(label.startswith(prefix) for prefix in rule["cases"])


def summarize(out, config, summary, problems, write):
    ledger = requirements()
    rules = ledger["rules"]
    by_clause = {}
    grouped = defaultdict(Counter)
    for name, status in summary.items():
        label = name.split("/", 1)[1]
        grouped[label.partition(".")[0]][status] += 1
    for rule in rules:
        ids = [k for k in summary if covered(k.split("/", 1)[1], rule)]
        by_clause[rule["id"]] = dict(
            rule, observations=ids, counts=Counter(summary[k] for k in ids)
        )
    write(out / "coverage.json", dict(source=SOURCE, requirements=by_clause))
    sites = {}
    flags = defaultdict(lambda: defaultdict(list))
    for group in sorted({name.split("/")[0] for name in summary}):
        rows = json.loads((out / group / "observations.json").read_text())
        for label, row in rows.items():
            key = group + "/" + label
            if key not in summary:
                continue
            case = row.get("case", {})
            argv = case.get("argv", row.get("argv", []))
            if label.startswith("sweep-"):
                pair, kind = key.rsplit(".", 1)
                entry = sites.setdefault(pair, {})
                entry[kind] = dict(id=key, status=summary[key])
                entry.update(case["site"])
            names = {a.split("=", 1)[0] for a in argv if a.startswith("--") or a == "-d"}
            # Unknown/malformed usage and wire refusals are separate from success.
            bucket = "refusal" if case.get("exit") else "success"
            if not case:
                bucket = "reflected"
            for flag in names:
                flags[flag][bucket].append([key, summary[key]])
    cited = {flag for rule in rules for flag in rule["flags"]}
    write(
        out / "flags.json",
        dict(
            occurrences=flags,
            sites=sites,
            refusalOnly=ledger["refusalOnly"],
            absent=sorted(cited - set(flags)),
        ),
    )
    failures = out / "failures"
    failures.mkdir()
    lines = [
        "Client conformance",
        f"Seed {config['seed']}   SHA256 {config['sha256']}",
        f"{'Family':30}    PASS    FAIL BLOCKED",
    ]
    for k, v in sorted(grouped.items()):
        lines.append(f"{k:30} {v['PASS']:7} {v['FAIL']:7} {v['BLOCKED']:7}")
    lines.append("Individual discrepancies")
    for key, item in problems.items():
        mount, label = key.split("/", 1)
        path = failures / (mount + "-" + label + ".json")
        clauses = [
            dict(id=r["id"], citation=f"{SOURCE}#L{r['start']}-L{r['end']}")
            for r in rules
            if covered(label, r)
        ]
        command = shlex.join(
            [
                "./bdp-conformance",
                "client",
                "--executable",
                config["binary"],
                "--replay",
                str(path.resolve()),
            ]
        )
        item.update(clauses=clauses, reproduce=command)
        write(path, dict(config, case=key, details=item))
        lines.append(f"{item['status']} {key} {item['reason']}\n  {command}")
    with (out / "summary.txt").open("x", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
