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

from beads import concurrent_calls, connect_http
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
def disposable(binary):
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
            scope = f"rust:pg:host={root} port=54781 dbname=postgres user=postgres"
            with launch(
                [str(binary.resolve()), "--scope", scope, "serve", "--rc7", "--bind"],
                Path(root),
                env,
                verify=True,
            ) as port:
                yield connect_http(port)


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
        keys, saved, answers = {}, {}, []
        for step in case["steps"]:
            if "parallel" in step:
                response = concurrent_calls(
                    request,
                    resolve(step["parallel"], saved),
                    lambda attempt: {
                        "idempotencyKey": str(uuid4()),
                        "provenance": {
                            "principals": [
                                {"id": "urn:demo:" + attempt.get("actor", "alice")}
                            ]
                        },
                    },
                )
            elif "get" in step:
                response = request(step["get"])
                if "save" in step:
                    saved[step["save"]] = response["body"]
            else:
                key = str(uuid4())
                if "key" in step:
                    key = keys.setdefault(step["key"], key)
                response = request(
                    "sys/packages/" + step["op"],
                    resolve(step["arguments"], saved),
                    idempotencyKey=key,
                    provenance={"principals": [{"id": "urn:demo:" + step["actor"]}]},
                )
            answers.append(response)
        observations[name] = answers
    return {"observations": observations, "skipped": skipped}


def live(binary, rows):
    with disposable(binary) as request:
        # Retain the installed signature so a rejected unknown parameter
        # cannot masquerade as evidence for argument compatibility rules.
        descriptor = request("sys/packages/core/update")
        return {"updateDescriptor": descriptor, **execute(request, rows)}
