"""Opt-in historical wire probes for #1146, #1151 and #1154."""

import argparse
from copy import deepcopy
from pathlib import Path
import tempfile

from .contract import FLOOR, VERSION
from .core_peer import Core, resource
from .generated import Case, JSON
from .loopback import empty_get, json_query, parse, serve
from .qualify import digest, exercise, same, write
from .rc8_exits import problem


class Peer(Core):
    def prepare(self, case):
        self.state = {"item": resource("item", {"title": "Initial"})}
        super().prepare(case)

    def route(self, route, event):
        if route in ("item", "missing", "retired") and event["method"] == "GET":
            event["application"] = True
            rev = json_query(event["query"]).get("revision", ["r7"])[0]
            if route == "retired":
                return 410, problem(410, "resource-erased", "after-state-change")
            if route == "missing" or rev not in ("r6", "r7"):
                return 404, problem(404, "resource-not-found", "after-state-change")
            return 200, resource("item", {"title": "Initial" if rev == "r7" else "Earlier"}, rev)
        return super().route(route, event)


def cases():
    for verb in ("show", "update", "delete"):
        target = "item" if verb == "show" else "sys/packages/core/" + verb
        profile = "modifiers" if verb == "update" else "writes"
        flags, args = [], {}
        if verb == "update":
            flags = ["--properties", '{"title":"Changed"}']
            args["body"] = {"kind": "merge", "value": {"title": "Changed"}}
        elif verb == "delete":
            args["dryRun"] = True
        for mode, operands in (("slot", ["item"]), ("named", ["--target", "item"]),
                               ("both", ["item", "--target", "item"])):
            valid = mode != "both"
            yield Case(verb + "." + mode, JSON + [verb] + operands + flags,
                       target if valid else "", dict(target={"id": "item"}, **args),
                       exit=0 if valid else 1, method="GET" if verb == "show" else "POST",
                       profile=profile)
        if verb == "show":
            continue
        for label, bad in (("pinned", ["item@r7"]), ("multiple", ["item", "item"])):
            yield Case(verb + "." + label, JSON + [verb] + bad + flags, exit=1, profile=profile)
        if verb == "delete":
            yield Case("delete.no-consent", JSON + ["delete", "item", "--dry-run=false"],
                       target, dict(target={"id": "item"}, dryRun=False),
                       exit=4, status=409, profile="unguarded")
            yield Case("delete.preview", JSON + ["delete", "item", "--dry-run=true"],
                       target, dict(target={"id": "item"}, dryRun=True), profile=profile)
            flags = ["--dry-run=false"]
            args["dryRun"] = False
        for mode, revisions in (("commit", ()), ("current", ("r7",)), ("stale", ("r6",)),
                                ("same", ("r7", "r7")), ("old-new", ("r6", "r7")),
                                ("new-old", ("r7", "r6"))):
            if verb == "update" and not revisions:
                continue
            guards = [token for rev in revisions for token in ("--if-revision", rev)]
            arguments = dict(target={"id": "item"}, **args)
            if len(revisions) == 1:
                arguments["ifRevision"] = revisions[0]
            duplicate = len(revisions) > 1
            yield Case(verb + "." + mode, JSON + [verb, "item"] + flags + guards,
                       "" if duplicate else target, arguments,
                       exit=1 if duplicate else 4 if mode == "stale" else 0,
                       status=412 if mode == "stale" else 200, profile=profile)


MIXED = ["item@r6", "missing", "item@r7", "item@absent", "retired", "item@r6"]


def ordered(obs, mount, version):
    apps = [r for r in obs["requests"] if r["application"]]
    expected = [("item", "r6", 200), ("missing", None, 404), ("item", "r7", 200),
                ("item", "absent", 404), ("retired", None, 410), ("item", "r6", 200)]
    if len(apps) != len(expected) or obs["exit"] is None or obs["exit"] < 0:
        return ["incomplete multi-ID Show"]
    if any(r.get("invalid") or r["status"] != 200 or r["version"] != [version]
           and not (r["path"] == mount and not r["version"])
           for r in obs["requests"] if not r["application"]):
        return ["Show discovery"]
    try:
        for r, (key, rev, status) in zip(apps, expected):
            if (r["method"] != "GET" or not empty_get(r) or r["version"] != [version]
                    or r["path"].split("?")[0] != mount + key or r["status"] != status
                    or json_query(r["query"]) != ({"revision": [rev]} if rev else {})):
                return ["Show operand"]
        # Compare the ordered sequence independently of array vs JSON lines.
        try:
            values = parse(obs["stdout"], exact=True)
        except ValueError:
            values = [parse(line, exact=True) for line in obs["stdout"].splitlines()]
        if not same(values, [r["response"] for r in apps]):
            return ["Show results"]
    except ValueError:
        return ["Show decoding"]
    return []


def run(binary, mount, version):
    peer = Peer(mount, version, 812)
    rows = {}
    with tempfile.TemporaryDirectory() as tmp, serve(peer) as base:
        home, work = Path(tmp) / "home", Path(tmp) / "work"
        home.mkdir()
        work.mkdir()
        bootstrap = Case("core-connect", ["connect", base], profile="writes")
        mixed = Case("show.mixed", JSON + ["show", *MIXED], profile="writes")
        for c in (bootstrap, *cases(), mixed):
            peer.prepare(c)
            before = deepcopy(peer.state)
            start = len(peer.effects)
            obs = rows[c.name] = exercise(peer, binary, c, home, work)
            obs.update(before=before, after=deepcopy(peer.state), effects=peer.effects[start:])
            if c is mixed:
                obs["errors"] = ordered(obs, mount, version)
            if c.status in (409, 412):
                code = "revision-mismatch" if c.status == 412 else "referential-integrity"
                apps = [r for r in obs["requests"] if r["application"]]
                if not apps or apps[0]["response"].get("outcome", {}).get("problem", {}).get("code") != code:
                    obs["errors"].append("refusal")
            expected = deepcopy(before)
            if c.exit == 0 and c.name.startswith("update."):
                expected["item"]["id"]["rev"] = "r8"
                expected["item"]["body"]["title"] = "Changed"
            if c.exit == 0 and c.arguments.get("dryRun") is False:
                expected["item"] = dict(resource("item", None, "r9-item"), retired=True)
            if not same(peer.state, expected) or obs["effects"] != ([] if expected == before else ["item"]):
                obs["errors"].append("state or effects")
            if c is bootstrap and obs["errors"]:
                break
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("version", choices=(FLOOR, VERSION))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    args.output.mkdir()
    stamp = digest(binary)
    failed = False
    for mount, label in (("/", "root"), ("/v-bdp/", "mounted")):
        rows = run(binary, mount, args.version)
        write(args.output / (label + ".json"), dict(binary=stamp, version=args.version, rows=rows))
        bad = [k for k, v in rows.items() if v["errors"]]
        print(label, len(rows), bad, flush=True)
        failed |= bool(bad)
    return int(failed or stamp != digest(binary))


if __name__ == "__main__":
    raise SystemExit(main())
