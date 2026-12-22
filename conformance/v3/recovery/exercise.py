"""Produce observations from disposable SQLite fixtures. No external endpoints."""

import json
import sqlite3
import tempfile
from pathlib import Path

from cases import cases
from fixture import initialize, inspect, mounted, request, seed
from jsonschema import Draft202012Validator, FormatChecker
from run import check, encode, grade, inventory, unique

ROOT = Path(__file__).resolve().parents[3]


def validators():
    import hashlib

    folder = ROOT / "specs/generated/set1"
    data = (folder / "set1.schema.json").read_bytes()
    expected = json.loads((folder / "manifest.json").read_bytes())["sha256"]
    check(
        hashlib.sha256(data).hexdigest(), expected["set1.schema.json"], "public schema"
    )
    defs = json.loads(data)["$defs"]
    return {
        kind: Draft202012Validator(
            {"$defs": defs, "$ref": "#/$defs/core." + kind},
            format_checker=FormatChecker(),
        )
        for kind in (
            "Resource",
            "ExportRecord",
            "ImportReport",
            "Problem",
            "ChangeEvent",
        )
    }


def project(doc):
    p = doc["provenance"]
    return {
        **doc["id"],
        "transaction": doc["transaction"],
        "body": doc["body"],
        "previousRevision": p.get("previousRevision"),
        "retired": doc["retired"],
        "inception": p["inception"],
        "committedAt": "time-T" + str(int(p["committedAt"][17:19])),
        "principals": [
            person["id"].removeprefix("urn:test:") for person in p["principals"]
        ],
        "stored": doc["metadata"]["stamp"],
    }


def framed(lines):
    return b"".join(encode(line).encode() + b"\n" for line in lines)


def history(directory, name, schemas):
    src, dst = directory / "source.db", directory / "destination.db"
    initialize(src)
    initialize(dst)
    with mounted({"src": src, "dst": dst}, name != "981.unsupported") as port:

        def read(mount, ref):
            path = f"/{mount}/{ref['id']}"
            if "rev" in ref:
                path += "?revision=" + ref["rev"]
            status, doc = request(port, path)
            check(status, 200, path)
            schemas["Resource"].validate(doc)
            return doc

        def transfer(replace=False):
            status, raw = request(port, "/src/-/export?history=true")
            check(status, 200, "export")
            lines = [
                json.loads(line, object_pairs_hook=unique) for line in raw.splitlines()
            ]
            for line in lines:
                schemas["ExportRecord"].validate(line)
            start, *records, end = lines
            check(start["kind"], "export-begin", "header")
            check(end["kind"], "export-end", "footer")
            check(end["count"], len(records), "resource count")
            # A relay can tag each boundary independently. Reuse the existing
            # pin, conflict, count and destination comparisons without changes.
            if name == "981.extend":
                for frame in (start, end):
                    for bad in (None, [], 0, False, "tag"):
                        frame["metadata"] = bad
                        check(schemas["ExportRecord"].is_valid(frame), False, "invalid bag")
                        before = inspect(dst)
                        status, problem = request(port, "/dst/-/import", framed(lines))
                        check(status, 400, "malformed framing")
                        schemas["Problem"].validate(problem)
                        check(inspect(dst), before, "unchanged destination")
                        del frame["metadata"]
                start["metadata"] = {"trace": [None, False, 0], "history": False}
                end["metadata"] = {"trace": {"ms": 7}, "count": -1}
                for frame in (start, end):
                    schemas["ExportRecord"].validate(frame)
                raw = framed(lines)
            result = {
                "history": start["history"],
                "complete": True,
                "count": end["count"],
                "records": [
                    dict(project(doc), current=doc["current"]) for doc in records
                ],
            }
            if replace:
                lines[3]["body"] = {"value": "changed"}
                raw = framed(lines)
            path = "/dst/-/import" + ("?conflict=replace" if replace else "")
            status, reply = request(port, path, raw)
            schemas["ImportReport" if status == 200 else "Problem"].validate(reply)
            if status == 200:
                # T1–T2 cover two IDs. T3–T4 add a revision, a new ID and its tombstone.
                expected = (0, 0) if replace else (2, 2) if len(records) == 2 else (3, 5)
                check((reply["identities"], reply["revisions"]), expected, "history coverage")
            return result, status, reply

        seed(src, "T1", ("A", "a1", {"value": "old"}))
        saved = read("src", {"id": "A"})
        seed(src, "T2", ("H", "h1", {"target": saved["id"]}))
        if name == "981.extend":
            check(transfer()[1], 200, "prefix")
        seed(src, "T3", ("A", "a2", {"value": "new"}), ("D", "d1", {"value": "live"}))
        seed(src, "T4", ("D", "d2", None))
        originals = [read("src", doc["id"]) for doc in inspect(src)]
        if name in ("981.repeat", "981.no-rewind", "981.conflict"):
            check(transfer()[1], 200, "first restore")
        if name == "981.no-rewind":
            seed(dst, "T5", ("A", "a3", {"value": "destination"}))
        before = inspect(dst)
        backup, status, reply = transfer(name == "981.conflict")
        after = inspect(dst)
        obs = {
            "sourceReads": list(map(project, originals)),
            "externalPin": saved["id"],
            "before": list(map(project, before)),
            "destination": list(map(project, after)),
            "export": backup,
            "status": status,
        }
        if status != 200:
            check(reply["status"], status, "refusal")
            return dict(obs, problem={"status": status, "code": reply["code"]})
        check(after[: len(originals)], originals, "raw stored revisions")
        for doc in originals:
            check(read("dst", doc["id"]), doc, "restored pinned read")
        holder = read("dst", {"id": "H"})
        followed = read("dst", holder["body"]["target"])
        external = read("dst", saved["id"])
        check(followed, saved, "followed pin")
        check(external, saved, "external pin")
        return dict(
            obs,
            conflicts=[row["ordinal"] for row in reply["conflicts"]],
            currentA=project(read("dst", {"id": "A"})),
            currentD=request(port, "/dst/D")[0],
            tombstone=project(read("dst", {"id": "D", "rev": "d2"})),
            holder=project(holder),
            followed=project(followed),
            externalRead=project(external),
        )


def main():
    from replica import check_observer, replicate

    rows = dict(cases())
    report = inventory(rows)
    schemas = validators()
    observations = {}
    with tempfile.TemporaryDirectory() as tmp:
        check_observer(Path(tmp) / "negative.db")
    for name, row in rows.items():
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            fixture = row["fixture"]
            if name.startswith("981."):
                observed = history(directory, name, schemas)
            else:
                observed = replicate(directory, fixture, schemas)
            grade(name, fixture, observed)
            observations[name] = observed
    print(
        json.dumps(
            dict(
                report,
                profile="sqlite-reference",
                sqlite=sqlite3.sqlite_version,
                observations=observations,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
