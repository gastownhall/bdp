"""CLI §3. Exercise the specialized binding and a deliberately empty data cut."""

from .generated import Case, JSON, compact

REPORT = dict(imported=0, created=0, updated=0, unchanged=0, skipped=0, conflicts=[])
BACKUP = "empty data.jsonl"


def data(origin):
    opening = dict(kind="data-export-begin", scope=origin, cursor="cut-a", requirements=[])
    # Deliberate insignificant whitespace catches an import reserialization.
    return compact(opening) + '\n{"kind": "export-end", "count": 0}\n'


def vectors():
    for prefix in ([], ["core"]):
        tag = "transfer." + ("core." if prefix else "")
        cmd = ["--output-format", "jsonl", *prefix, "export"]
        for name, flags in [
            ("bare", ["--data-only"]),
            ("explicit", ["--data-only=true"]),
            ("history", ["--history=false", "--data-only=true"]),
        ]:
            q = {"dataOnly": ["true"]}
            if name == "history":
                q["history"] = ["false"]
            yield Case(
                tag + "export." + name,
                cmd + flags,
                "-/export",
                query=q,
                method="GET",
                profile="transfer",
            )
        for i, flags in enumerate(
            [
                ["--history=true", "--data-only"],
                ["--data-only", "--history=true"],
                ["--data-only", "--data-only=false"],
                ["--data-only=true", "--data-only=true"],
            ]
        ):
            yield Case(tag + "export.invalid" + str(i), cmd + flags, exit=1, profile="transfer")
        cmd = JSON + prefix + ["import", "--file", BACKUP]
        for policy in ("fail", "skip", "replace"):
            for dry in ("true", "false"):
                yield Case(
                    tag + "import." + policy + dry,
                    cmd + ["--conflict=" + policy, "--dry-run=" + dry],
                    "-/import",
                    query={"dryRun": [dry], "conflict": [policy]},
                    value=REPORT,
                    profile="transfer",
                )
        for i, flags in enumerate([["--data-only"], ["--conflict=unknown"], ["--conflict"]]):
            yield Case(tag + "import.invalid" + str(i), cmd + flags, exit=1, profile="transfer")

        cmd = JSON + prefix + ["import", "--dry-run=true"]
        yield Case(
            tag + "import.stdin",
            cmd,
            "-/import",
            query={"dryRun": ["true"]},
            value=REPORT,
            profile="transfer",
        )
        yield Case(
            tag + "import.unterminated", cmd, exit=5, profile="transfer", fault="unterminated"
        )
