"""Exercise the harvested cases in a disposable Rust RC7 PostgreSQL store."""

import os
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from beads import Intrinsic, concurrent_calls, connect_http
from checkpoint import plan
from grade import need, resolve
from harvest import expansion


@contextmanager
def cluster(data, root, env):
    """Own the postmaster directly, including during startup and cancellation."""
    with subprocess.Popen(
        ["postgres", "-D", data, "-k", root, "-h", "", "-p", "54781"],
        cwd=root,
        env=env,
        stdout=sys.stderr,
        start_new_session=True,
    ) as proc:
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError("disposable PostgreSQL exited")
                probe = subprocess.run(
                    [
                        "pg_isready",
                        "-q",
                        "-h",
                        root,
                        "-p",
                        "54781",
                        "-U",
                        "postgres",
                        "-d",
                        "postgres",
                    ],
                    env=env,
                    cwd=root,
                    timeout=5,
                    check=False,
                )
                if probe.returncode == 0:
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("PostgreSQL startup timeout")
            yield
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.send_signal(signal.SIGQUIT)
                    proc.wait(timeout=10)


@contextmanager
def databases(binary):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "service"))
    from witness.service_smoke import launch

    # A short, private socket directory avoids the Unix socket path length limit.
    with tempfile.TemporaryDirectory(dir="/tmp") as root:
        data = root + "/db"
        env = {"PATH": os.environ["PATH"], "HOME": root, "LC_ALL": "C"}

        def run(*cmd):
            subprocess.run(cmd, cwd=root, env=env, check=True, stdout=sys.stderr)

        run(
            "initdb",
            "-D",
            data,
            "-U",
            "postgres",
            "--auth-local=trust",
            "--auth-host=reject",
            "--no-sync",
            "--locale=C",
            "-E",
            "UTF8",
        )
        with cluster(data, root, env):

            @contextmanager
            def fresh():
                name = "v3_" + uuid4().hex
                run("createdb", "-h", root, "-p", "54781", "-U", "postgres", name)
                scope = f"rust:pg:host={root} port=54781 dbname={name} user=postgres"
                with launch(
                    [
                        str(binary.resolve()),
                        "--scope",
                        scope,
                        "serve",
                        "--rc7",
                        "--bind",
                    ],
                    Path(root),
                    env,
                    verify=True,
                ) as port:
                    yield connect_http(port)

            yield fresh


@contextmanager
def disposable(binary):
    with databases(binary) as fresh, fresh() as request:
        yield request


def execute(request, rows):
    # The pilot also checks the global scheduling-cycle inventory. Run it
    # before the remaining harvest, after the empty ready scenario.
    names = [case.name for case in expansion()]
    names[1:1] = plan(rows)["http"]
    by_name = {case["id"]: case for case in rows}
    need(names and len(names) == len(set(names)), "bad expansion")
    skipped = {
        name: ["outside PostgreSQL harvest profile"]
        for name in by_name
        if name not in names
    }
    observations = {}
    for i, name in enumerate(names):
        case = by_name[name]
        need(i == 0 or "empty" not in case["requires"], "requires a fresh store")
        observations[name] = scenario(request, case)
    return {"observations": observations, "skipped": skipped}


def live(binary, rows):
    with disposable(binary) as request:
        # Retain the installed signature so a rejected unknown parameter
        # cannot masquerade as evidence for argument compatibility rules.
        descriptor = request("sys/packages/core/update")
        return {"updateDescriptor": descriptor, **execute(request, rows)}


def scenario(request, case, *, key_context=None):
    keys, saved, answers = {}, {}, []
    for step in case["steps"]:
        if "parallel" in step:
            response = concurrent_calls(
                request,
                resolve(step["parallel"], saved),
                lambda attempt: {
                    **(key_context(attempt) if key_context else {"idempotencyKey": str(uuid4())}),
                    "provenance": {
                        "principals": [
                            {"id": "urn:demo:" + attempt.get("actor", "alice")}
                        ]
                    },
                },
            )
        elif "get" in step:
            if "revision" in step:
                response = request(
                    step["get"], revision=resolve({"$rev": step["revision"]}, saved)
                )
            else:
                response = request(step["get"])
            if "save" in step:
                if response["status"] != 200:
                    # Never substitute an absent binding or issue a dependent
                    # mutation after failed setup. Retain the original response.
                    return [*answers, response]
                saved[step["save"]] = response["body"]
        else:
            if key_context:
                context = key_context(step)
            else:
                key = str(uuid4())
                if "key" in step:
                    key = keys.setdefault(step["key"], key)
                context = {"idempotencyKey": key}
            response = request(
                "sys/packages/" + step["op"],
                resolve(step["arguments"], saved),
                **context,
                provenance={"principals": [{"id": "urn:demo:" + step["actor"]}]},
            )
        answers.append(response)
    return answers


# Cases using a global result set must not see the dependency pilot or
# other cases. Keep additional point operations on a separate shared store.
GLOBAL = {
    "core/list",
    "issue/ready",
    "issue/ready-count",
    "issue/claim-next",
    "issue/blocked",
    "issue/stats",
    "issue/context",
    "issue/reclaim",
    "issue/sweepIssues",
    "issue/advance",
}


def expand_profile(fresh, rows, result):
    with fresh() as shared:
        for case in rows:
            name = case["id"]
            if name not in result["skipped"]:
                continue
            missing = sorted(
                set(case["requires"])
                - {"workflow", "versioned", "retirement", "annotation"}
            )
            if missing:
                result["skipped"][name] = missing
                continue
            if any(s.get("op") in GLOBAL for s in case["steps"]):
                with fresh() as isolated:
                    answers = scenario(isolated, case)
            else:
                answers = scenario(shared, case)
            result["observations"][name] = answers
            del result["skipped"][name]


def extended(binary, rows):
    with databases(binary) as fresh:
        with fresh() as request:
            result = {
                "updateDescriptor": request("sys/packages/core/update"),
                **execute(request, rows),
            }
        expand_profile(fresh, rows, result)
        return result


def supplement(binary, rows):
    """Run point controls with disjoint IDs and record unavailable operations."""
    with disposable(binary) as request:
        ops = request(Intrinsic.OPERATIONS)
        need(ops["status"] == 200, "operation discovery failed")
        installed = {op["id"]["id"] for op in ops["body"]}
        result = {"operations": sorted(installed), "observations": {}, "skipped": {}}
        supported = set()
        if any("versioned" in c["requires"] for c in rows):
            cap = request("sys/capabilities")
            need(cap["status"] == 200, "capabilities discovery failed")
            result["capabilities"] = cap
            if cap["body"]["body"]["scope"]["revisionModel"] == "versioned":
                supported.add("versioned")
        for case in rows:
            missing = {
                "sys/packages/" + s["op"] for s in case["steps"] if "op" in s
            } - installed
            missing.update(set(case["requires"]) - supported)
            if missing:
                result["skipped"][case["id"]] = sorted(missing)
            else:
                result["observations"][case["id"]] = scenario(request, case)
        return result
