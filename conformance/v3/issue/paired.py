"""Run a small Issue corpus twice on separate disposable stores."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from beads import connect_http, execute
from cases import corpus
from grade import check, evaluate, grade, loads, need
from run import digest, inventory, pin

PILOT = ("default-kind", "kind-blocks", "kind-relates-to", "tree-none", "soft-related")


def bd_args(step):
    if "get" in step:
        return ["package", "core", "show", step["get"], "--json"]
    result = ["package", *step["op"].split("/")]
    for key, value in step["arguments"].items():
        if key in ("source", "target", "root"):
            need(set(value) == {"id"}, "requires a local unpinned ID")
            value = value["id"]
        result.extend(
            ["--" + key, value if isinstance(value, str) else json.dumps(value)]
        )
    return [*result, "--json"]


def projected(case, invoke, read):
    """Grade CLI values without synthesizing an HTTP success or Reply."""
    errors = []
    for i, step in enumerate(case["steps"], 1):
        need(
            "value" in step["expect"]
            and not ({"save", "same", "revision"} & step.keys()),
            "pilot requires plain successes",
        )
        try:
            status, out, err = invoke({k: v for k, v in step.items() if k != "expect"})
            need(status == 0, f"CLI exit {status} {err[:160]}")
            check(loads(out), step["expect"]["value"], "/stdout")
        except (ValueError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{i} CLI {exc}")
        if "get" in step:
            try:
                grade(step, read(step["get"]), {})
            except (KeyError, TypeError, ValueError, AttributeError) as exc:
                errors.append(f"{i} independent GET {exc}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bd", required=True, type=Path)
    binary = parser.parse_args().bd.resolve()
    rows = list(corpus())
    inventory(rows)
    selected = {c["id"]: c for c in rows if c["id"] in PILOT}
    need(set(selected) == set(PILOT), "missing paired case")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
    from witness.five import disposable

    results = {
        **pin(rows),
        "binary": digest(binary.read_bytes()),
        "http": {},
        "cli": {},
    }
    with disposable(str(binary), issue_snapshot=True) as (_, _, _, port):
        evidence = execute(port, selected.values())
        for name, c in selected.items():
            results["http"][name] = evidence["skipped"].get(name) or evaluate(
                c, evidence["observations"][name]
            )
    with disposable(str(binary), issue_snapshot=True) as (_, root, env, port):
        results["snapshotSha256"] = env.get("BD_EXPERIMENTAL_GENERIC_SHA256")

        def call(args):
            p = subprocess.run(
                [str(binary), *args],
                check=False,
                cwd=root / "client",
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=20,
            )
            return p.returncode, p.stdout, p.stderr

        status, _, err = call(
            ["connect", f"http://127.0.0.1:{port}", "--protocol", "bdp"]
        )
        need(status == 0, err)
        for name, c in selected.items():
            results["cli"][name] = projected(
                c, lambda step: call(bd_args(step)), connect_http(port)
            )
    print(json.dumps(results, indent=2))
    return int(
        any(errors for mode in ("http", "cli") for errors in results[mode].values())
    )


if __name__ == "__main__":
    from beads import handle_termination

    handle_termination()
    sys.exit(main())
