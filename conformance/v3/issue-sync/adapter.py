"""A serialized reference adapter. Only normalized Issue values cross this boundary."""

import json
from copy import deepcopy
from datetime import timedelta

from provider import (
    URI,
    VERSION,
    Refused,
    bound,
    discover,
    encode,
    links,
    require,
    supported,
)


class Conflict(Exception):
    pass


def reconcile(base, local, remote, policy, local_time, comparable):
    """Resolve only observed fields against the last confirmed values."""
    fields = remote["fields"]
    pending = {}
    merged = dict(local)
    for k, value in fields.items():
        edited = local.get(k) != base.get(k)
        if edited and local[k] != value:
            choice = policy
            if value == base.get(k):
                choice = "local"
            elif policy == "newer":
                other_time = remote.get("updatedAt")
                if (
                    comparable
                    and local_time
                    and other_time
                    and local_time != other_time
                ):
                    choice = (
                        "local" if bound(local_time) > bound(other_time) else "remote"
                    )
            if choice == "local":
                pending[k] = local[k]
                continue
            if choice != "remote":
                raise Conflict(k)
        merged[k] = value
    return merged, pending


class Adapter:
    def __init__(
        self, db, transport, catalog, binding, scope, generation, *, single_writer=False
    ):
        self.db, self.transport = db, transport
        self.routes = discover(catalog, scope)
        self.binding = binding
        self.generation = generation
        self.scope = scope
        self.single_writer = single_writer
        db.executescript("""
            CREATE TABLE IF NOT EXISTS bindings(name PRIMARY KEY,scope);
            CREATE TABLE IF NOT EXISTS local(binding,id,native,slot,baseline,fields,
                PRIMARY KEY(binding,id), UNIQUE(binding,native), UNIQUE(binding,slot));
            CREATE TABLE IF NOT EXISTS edges(binding,kind,source,target,
                PRIMARY KEY(binding,kind,source,target));
            CREATE TABLE IF NOT EXISTS marks(binding,view,stamp,PRIMARY KEY(binding,view));
            CREATE TABLE IF NOT EXISTS pending(binding PRIMARY KEY,intent,receipt);
        """)
        existing = db.execute(
            "SELECT scope FROM bindings WHERE name=?", (binding,)
        ).fetchone()
        if existing:
            require(existing[0] == scope)
        else:
            with db:
                db.execute("INSERT INTO bindings VALUES(?,?)", (binding, scope))

    def read(self, name, args):
        reply = self.transport(self.routes[name][0], {"arguments": args})
        require(reply["outcome"]["kind"] == "success")
        return reply["outcome"]["value"]

    def anchor(self, ident):
        found = self.db.execute(
            "SELECT native,slot FROM local WHERE binding=? AND id=?",
            (self.binding, ident),
        ).fetchone()
        require(found)
        return list(found)

    def point(self, ident):
        row = self.read("fetchIssue", {"target": {"id": ident}})
        require(
            row["ref"]["id"] == ident and self.anchor(ident)[0] == row["identifier"]
        )
        return row

    def saved(self, ident):
        row = self.db.execute(
            "SELECT baseline,fields FROM local WHERE binding=? AND id=?",
            (self.binding, ident),
        ).fetchone()
        return tuple(map(json.loads, row)) if row else None

    def store(self, row, fields=None):
        ident = row["ref"]["id"]
        prior = self.saved(ident)
        if prior:
            base, local = prior
            require(self.anchor(ident)[0] == row["identifier"])
            base = dict(row, fields={**base["fields"], **row["fields"]})
            current = fields if fields is not None else {**local, **row["fields"]}
            if prior != (base, current):
                self.db.execute(
                    "UPDATE local SET baseline=?,fields=? WHERE binding=? AND id=?",
                    (encode(base), encode(current), self.binding, ident),
                )
        else:
            require(row["identifier"])
            self.db.execute(
                "INSERT INTO local VALUES (?,?,?,?,?,?)",
                (
                    self.binding,
                    ident,
                    row["identifier"],
                    "local/" + ident,
                    encode(row),
                    encode(row["fields"]),
                ),
            )

    def edge(self, ident, link, add):
        peer = link["peer"]["id"]
        if not self.saved(peer):
            return
        src, dst = (ident, peer) if link["direction"] == "outgoing" else (peer, ident)
        if link["kind"] == "ParentChild":
            src, dst = dst, src
        args = (self.binding, link["kind"], self.anchor(src)[1], self.anchor(dst)[1])
        if add:
            self.db.execute("INSERT OR IGNORE INTO edges VALUES (?,?,?,?)", args)
        else:
            self.db.execute(
                "DELETE FROM edges WHERE binding=? AND kind=? AND source=? AND target=?",
                args,
            )

    def checkpoint(self, view):
        row = self.db.execute(
            "SELECT stamp FROM marks WHERE binding=? AND view=?", (self.binding, view)
        ).fetchone()
        return row[0] if row else None

    def pull(self, view="default", *, full=False, interrupt=False):
        require(not self.pending())
        old = self.checkpoint(view)
        args = {}
        if (
            old
            and not full
            and self.routes["fetchIssues"][1]["limits"].get("since") is True
        ):
            stamp = bound(old)
            if stamp.year > 1:
                args["since"] = (
                    (stamp - timedelta(seconds=1)).isoformat().replace("+00:00", "Z")
                )
        inventory = self.read("fetchIssues", args)
        latest = old
        observed = []
        for row in inventory:
            ident = row["ref"]["id"]
            prior = self.saved(ident)
            if prior and prior[0] != row:
                row = self.point(ident)
            stamp = row.get("updatedAt")
            if stamp:
                bound(stamp)
                latest = max(latest or stamp, stamp)
            fields = None
            if prior:
                fields, _ = reconcile(
                    prior[0]["fields"], prior[1], row, None, None, False
                )
            observed.append((row, fields))
        with self.db:
            for row, fields in observed:
                self.store(row, fields)
                if interrupt:
                    raise InterruptedError()
            for row, _ in observed:
                for link in row.get("dependencies", []):
                    self.edge(row["ref"]["id"], link, True)
            if old != latest:
                self.db.execute(
                    "INSERT OR REPLACE INTO marks VALUES (?,?,?)",
                    (self.binding, view, latest),
                )
        return len(observed)

    def resolve(self, ident, key, policy=None, local_time=None, comparable=False):
        require(not self.pending())
        base, local = self.saved(ident)
        remote = self.point(ident)
        merged, delta = reconcile(
            base["fields"], local, remote, policy, local_time, comparable
        )
        if delta:
            return self.write(
                "updateIssue",
                {
                    "arguments": {"target": {"id": ident}, "fields": delta},
                    "idempotencyKey": key,
                },
            )
        with self.db:
            self.store(remote, merged)

    def pending(self):
        return self.db.execute(
            "SELECT intent,receipt FROM pending WHERE binding=?", (self.binding,)
        ).fetchone()

    def write(self, name, request, *, lose=False, interrupt=False):
        require(not self.pending())
        return self._apply(name, request, None, lose, interrupt)

    def recover(self):
        prior = self.pending()
        require(prior)
        info = json.loads(prior[0])
        return self._apply(info["name"], info["request"], prior, False, False)

    def _apply(self, name, request, prior, lose, interrupt):
        route, body = self.routes[name]
        require(
            self.single_writer and self.generation and body.get("idempotency") is True,
            501,
        )
        require(request.get("idempotencyKey"))
        args = request["arguments"]
        supported(name, args, body["limits"])
        endpoints = []
        if name == "updateIssue":
            endpoints = [
                args["target"]["id"],
                *(edge["peer"]["id"] for _, edge in links(args)),
            ]
        intent = encode(
            {
                "scope": self.scope,
                "generation": self.generation,
                "route": route,
                "name": name,
                "authority": URI,
                "version": VERSION,
                "request": request,
                "anchors": {ident: self.anchor(ident) for ident in endpoints},
            }
        )
        if prior:
            require(prior[0] == intent)
        for ident in endpoints:
            self.point(ident)
        if not prior:
            with self.db:
                self.db.execute(
                    "INSERT INTO pending VALUES (?,?,NULL)", (self.binding, intent)
                )
        if prior and prior[1]:
            reply = json.loads(prior[1])
        else:
            try:
                reply = self.transport(route, deepcopy(request))
            except Refused as exc:
                if not prior and exc.args[0] in (400, 403, 501):
                    with self.db:
                        self.db.execute(
                            "DELETE FROM pending WHERE binding=?", (self.binding,)
                        )
                raise
            if lose:
                raise ConnectionError("synthetic lost response")
            require(reply["outcome"]["kind"] == "success")
            with self.db:
                self.db.execute(
                    "UPDATE pending SET receipt=? WHERE binding=?",
                    (encode(reply), self.binding),
                )
        with self.db:
            row = reply["outcome"]["value"]
            if endpoints:
                require(row["ref"]["id"] == endpoints[0])
            self.store(row)
            if interrupt:
                raise InterruptedError()
            for add, edge in links(args):
                self.edge(row["ref"]["id"], edge, add)
            self.db.execute("DELETE FROM pending WHERE binding=?", (self.binding,))
        return reply
