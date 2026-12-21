"""One serialized test peer for the public Issue sync fixture. No external I/O."""

import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent
URI = "urn:bdp:issue-sync:fixture:5f099ada"
SCOPE = "urn:github:repository:77"
VERSION = "0.2.3"
READS = {"fetchIssue", "fetchIssues"}
WRITES = {"createIssue", "updateIssue"}


def load(name):
    return json.loads((FIXTURES / (name + ".json")).read_text())


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def bound(stamp):
    try:
        parsed = datetime.fromisoformat(stamp)
        require(
            parsed.isoformat(timespec="seconds").replace("+00:00", "Z") == stamp
            and stamp.endswith("Z")
        )
        return parsed
    except (TypeError, ValueError) as error:
        raise Refused(400) from error


class Refused(Exception):
    """Synthetic pre-dispatch refusal or unresolved outcome, carrying its status."""


def require(ok, status=400):
    if not ok:
        raise Refused(status)


def links(args):
    for action in ("addDependencies", "removeDependencies"):
        for edge in args.get(action, []):
            yield action == "addDependencies", edge


def supported(name, args, limits):
    if "since" in args:
        bound(args["since"])
        require(limits.get("since") is not False, 501)
    if name not in WRITES:
        return
    require("ifRevision" not in args, 501)
    fields = args.get("fields", {})
    edits = list(links(args))
    require(fields or edits)
    require(not args.get("dependencies"), 501)
    require(set(fields) <= set(limits["fields"]), 501)
    require("status" not in fields or fields["status"] in limits["statuses"], 501)
    require(
        all(label.lower() != "status::blocked" for label in fields.get("labels", []))
    )
    require(len(edits) <= limits["maxDependencyEdits"], 501)
    require(not (fields and edits) or limits["mixedEdits"], 501)
    if name == "createIssue":
        require(fields.get("title"))
    for ref in ([args["target"]] if name == "updateIssue" else []) + [
        e["peer"] for _, e in edits
    ]:
        require(set(ref) == {"id"} and ref["id"])
    for _, edge in edits:
        require(edge["kind"] in limits["dependencyKinds"], 501)
        require(
            edge["peer"] != args["target"]
            and edge["direction"] in ("incoming", "outgoing")
        )


def discover(catalog, scope):
    require(catalog["descriptor"]["scope"] == scope)
    routes = {}
    for op in catalog["operations"]:
        body = op["body"]
        if body.get("packageAuthority") != URI:
            continue
        name = body["memberName"].removeprefix("sync/")
        if name not in READS | WRITES:
            continue
        require(body["memberName"] == "sync/" + name and name not in routes)
        require(body["limitsFor"] == VERSION and body["safe"] is (name in READS))
        routes[name] = (op["id"]["id"], body)
    require(set(routes) == READS | WRITES)
    ids = [route for route, _ in routes.values()]
    require(all(ids) and len(set(ids)) == 4)
    return routes


class Provider:
    """Fixed GitHub-shaped native inventory. Failures are injected at named boundaries."""

    def __init__(self, db, catalog, captures):
        self.db, self.captures = db, captures
        self.routes = {
            route: (name, body)
            for name, (route, body) in discover(
                catalog, catalog["descriptor"]["scope"]
            ).items()
        }
        db.executescript("""
            CREATE TABLE IF NOT EXISTS native(id PRIMARY KEY, row);
            CREATE TABLE IF NOT EXISTS journal(key PRIMARY KEY, request, reply);
            CREATE TABLE IF NOT EXISTS attempts(key);
        """)
        if not db.execute("SELECT 1 FROM native").fetchone():
            with db:
                for row in load("fetchIssues")["reply"]["outcome"]["value"]:
                    self.save(row)
        self.fail = None
        self.lag = {}
        self.hidden = set()
        self.lookups = 0
        self.denied = False
        self.routes_called = []

    def save(self, row):
        self.db.execute(
            "INSERT OR REPLACE INTO native VALUES(?,?)", (row["ref"]["id"], encode(row))
        )

    def row(self, ident):
        result = self.db.execute(
            "SELECT row FROM native WHERE id=?", (ident,)
        ).fetchone()
        require(result and ident not in self.hidden, 404)
        return json.loads(result[0])

    def point(self, ident, inventory=False):
        doc = self.lag[ident] if inventory and ident in self.lag else self.row(ident)
        require("description" in doc["fields"], 503)
        # Count the four serial upstream projections for a visible issue.
        for kind in ("blocking", "blocked-by", "parent", "children"):
            self.lookups += 1
            require(self.fail != (ident, kind), 503)
        return deepcopy(doc)

    def walk(self, args):
        since = args.get("since", "")
        rows = []
        # One native record per page. Number 44 is a synthetic pull request.
        ids = [r[0] for r in self.db.execute("SELECT id FROM native ORDER BY id")]
        for page, ident in enumerate(sorted([*ids, "44"]), 1):
            require(self.fail != ("page", page), 503)
            if ident == "44" or ident in self.hidden:
                continue
            stamp = self.row(ident)["updatedAt"]
            bound(stamp)
            if stamp >= since:
                rows.append(self.point(ident, True))
        return rows

    def apply(self, name, args):
        if name == "createIssue":
            (largest,) = self.db.execute(
                "SELECT max(CAST(id AS INTEGER)) FROM native"
            ).fetchone()
            number = str(max(44, largest or 0) + 1)
            row = {
                "ref": {"id": number},
                "identifier": str(4000 + int(number)),
                "fields": {
                    "status": "open",
                    "blocked": False,
                    "labels": ["preserved"],
                    "description": None,
                },
                "dependencies": [],
                "updatedAt": "2026-01-01T00:00:00Z",
                "url": "https://example.invalid/org/original/issues/" + number,
            }
        else:
            row = self.row(args["target"]["id"])
        row["fields"].update(args.get("fields", {}))
        for add, edge in links(args):
            peer = self.row(edge["peer"]["id"])
            reverse = dict(
                edge,
                peer=row["ref"],
                direction="incoming" if edge["direction"] == "outgoing" else "outgoing",
            )
            for doc, link in ((row, edge), (peer, reverse)):
                adjacent = doc["dependencies"]
                if add and link not in adjacent:
                    if (
                        link["kind"] == "ParentChild"
                        and link["direction"] == "incoming"
                    ):
                        require(
                            not any(
                                e["kind"] == "ParentChild"
                                and e["direction"] == "incoming"
                                for e in adjacent
                            )
                        )
                    adjacent.append(link)
                if not add and link in adjacent:
                    adjacent.remove(link)
            self.save(peer)
        self.save(row)
        return self.row(row["ref"]["id"])

    def call(self, address, request):
        self.routes_called.append(address)
        require(not self.denied, 403)
        name, body = self.routes[address]
        args = request["arguments"]
        key = request.get("idempotencyKey")
        require(self.fail != "refuse")
        if name in WRITES:
            require(body.get("idempotency") is True and key, 501)
            encoded = encode([address, request])
            prior = self.db.execute(
                "SELECT request,reply FROM journal WHERE key=?", (key,)
            ).fetchone()
            if prior:
                require(prior[0] == encoded)
                require(prior[1] is not None, 503)
                reply = json.loads(prior[1])
                self.capture(name, address, request, reply)
                return reply
            supported(name, args, body["limits"])
            with self.db:
                self.db.execute("INSERT INTO journal VALUES (?,?,NULL)", (key, encoded))
            with self.db:
                self.db.execute("INSERT INTO attempts VALUES (?)", (key,))
                value = self.apply(name, args)
            require(self.fail != "upstream-loss", 503)
        else:
            require(key is None)
            supported(name, args, body["limits"])
            value = (
                self.walk(args)
                if name == "fetchIssues"
                else self.point(args["target"]["id"])
            )
        tag = f"sync-{len(self.captures) + 1}"
        reply = {
            "callId": tag,
            "cause": tag,
            "outcome": {"kind": "success", "value": value},
        }
        if key:
            with self.db:
                self.db.execute(
                    "UPDATE journal SET reply=? WHERE key=?", (encode(reply), key)
                )
        self.capture(name, address, request, reply)
        return reply

    def capture(self, name, address, request, reply):
        self.captures.append(
            deepcopy(
                {"name": name, "address": address, "request": request, "reply": reply}
            )
        )
