"""Declarative local cases, no client adapters or provider-owned fixtures."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import http.client
import json
import re
import sys
from urllib.parse import urlencode
from uuid import uuid4

from jsonschema import ValidationError

from .frozen import Contracts, PIN, ROOT, canonical, digest
from .service_smoke import provider, HOST

SAFE = re.compile(r"[A-Za-z0-9_-]+(?:[.][A-Za-z0-9_-]+)*(?:/[A-Za-z0-9_-]+)*")


def at(obj, pointer):
    if not pointer:
        return obj
    if not pointer.startswith("/"):
        raise ValueError(pointer)
    for part in pointer[1:].split("/"):
        k = part.replace("~1", "/").replace("~0", "~")
        obj = obj[int(k)] if isinstance(obj, list) else obj[k]
    return obj


def expand(value, saved):
    if isinstance(value, str) and value.startswith("$"):
        key, _, tail = value[1:].partition("/")
        return at(saved[key], "/"+tail if tail else "")
    if isinstance(value, list):
        return [expand(v, saved) for v in value]
    if isinstance(value, dict):
        return {k: expand(v, saved) for k, v in value.items()}
    return value


def check(value, step, contracts):
    issues = []
    for kind in ("eq", "ne", "size", "schema"):
        for path, want in step.get(kind, {}).items():
            try:
                got = at(value, path)
                if kind == "schema":
                    contracts.validate(want, got)
                elif kind == "size":
                    if not isinstance(got, list) or len(got) != want:
                        issues.append([path, kind, want])
                elif (canonical(got) == canonical(want)) != (kind == "eq"):
                    issues.append([path, kind, want, got])
            except ValidationError as exc:
                issues.append([path, want, list(exc.absolute_path), exc.validator])
            except (KeyError, IndexError, TypeError):
                issues.append([path, "missing"])
    for path in step.get("absent", []):
        try:
            at(value, path)
        except (KeyError, IndexError):
            continue
        issues.append([path, "expected absent"])
    return issues


class Runner:
    def __init__(self, port, contracts):
        self.port = port
        self.contracts = contracts
        self.paths = {c["path"] for c in contracts.calls}
        self.keys = {}
        self.saved = {}
        self.rows = []
        self.catalog = {}

    decode = staticmethod(json.loads)

    def exchange(self, path, method="GET", payload=None, drop=False):
        c = http.client.HTTPConnection(HOST, self.port, timeout=8)
        try:
            c.request(method, path, None if payload is None else canonical(payload),
                      {"Content-Type": "application/json", "Accept": "application/json"})
            r = c.getresponse()
            if drop:
                return r.status, None
            data = r.read(8_388_609)
            if r.status == 429 or len(data) > 8_388_608 or r.length:
                raise RuntimeError("stopped on throttle, oversize or truncation")
            return r.status, self.decode(data)
        finally:
            c.close()

    def setup(self):
        code, desc = self.exchange("/")
        self.contracts.validate("core.ServiceDescriptor", desc)
        if code != 200 or desc["revision"] not in (
                PIN, "4b47af726718a00be9849a635da90a55fabd6d26"):
            raise ValueError("unreviewed target")
        _, caps = self.exchange("/sys/capabilities")
        self.model = caps["body"]["scope"]["revisionModel"]
        self.revision = desc["revision"]
        code, reflection = self.exchange("/sys/packages/stdlib/reflect/-/call", "POST",
                                         dict(arguments={}, idempotencyKey=uuid4().hex))
        if code != 200:
            raise ValueError("no reflection")
        for row in reflection["outcome"]["value"]:
            ident = row.get("id", {}).get("id", "")
            if row.get("type") == "operation" and ident.startswith("sys/packages/"):
                path = ident.removeprefix("sys/packages/")
                if path in self.catalog:
                    raise ValueError("duplicate installed operation")
                self.catalog[path] = ident

    def execute(self, raw):
        step = expand(raw, self.saved)
        allowed = {"id", "key", "call", "args", "get", "put", "data", "status", "revision",
                   "stop", "drop", "eq", "ne", "schema", "size", "absent", "race"}
        if set(step) - allowed or sum(k in step for k in ("call", "get", "put")) != 1:
            raise ValueError("unknown case directive or ambiguous action")
        name = step["id"]
        if name in self.saved:
            raise ValueError("duplicate step")
        call = step.get("call")
        op = call or step.get("get") or step.get("put")
        if not SAFE.fullmatch(op) or "-" in op.split("/"):
            raise ValueError("unsafe local identifier")
        record = dict(id=name)
        if call:
            # Frozen profile uses identity bindings. Fail closed on missing or rebound paths.
            if call not in self.paths:
                raise ValueError("operation outside frozen inventory")
            path = "/"+self.catalog[call]+"/-/call"
            label = step.get("key", name)
            key = self.keys.setdefault(label, uuid4().hex)
            payload = dict(arguments=step["args"], idempotencyKey=key,
                           provenance={"principals": [{"id": "urn:v3:runner"}]})
            self.contracts.validate("core.Request", payload)
            record.update(key=label, args=step["args"])
            if step.get("drop"):
                status, _ = self.exchange(path, "POST", payload, drop=True)
                record.update(path=path, status=status, result="body discarded",
                              errors=[] if status == 200 else [["http", status]])
                self.rows.append(record)
                self.saved[name] = None
                return
            if "race" in step:
                barrier = Barrier(2, timeout=5)

                def invoke(i):
                    request = dict(payload, idempotencyKey=key+"-"+str(i))
                    barrier.wait()
                    return self.exchange(path, "POST", request)

                with ThreadPoolExecutor(max_workers=2) as pool:
                    responses = list(pool.map(invoke, range(2)))
                issues = []
                values = []
                for status, reply in responses:
                    issues.extend(check(reply, {"schema": {"": "core.Reply"},
                                                "eq": {"/outcome/kind": "success"}}, self.contracts))
                    if status != 200:
                        issues.append(["http", status])
                    value = reply.get("outcome", {}).get("value")
                    issues.extend(check(value, step, self.contracts))
                    values.append(value)
                rule = step["race"]
                states = [at(v, rule["path"]) for v in values]
                if states.count(rule["winner"]) != 1 or any(
                        st != rule["winner"] and st not in rule["losers"] for st in states):
                    issues.append(["race", states])
                record.update(path=path, results=states, errors=issues)
                self.rows.append(record)
                if issues:
                    raise ValueError("race outcome")
                self.saved[name] = values[states.index(rule["winner"])]
                return
            status, reply = self.exchange(path, "POST", payload)
            issues = check(reply, {"schema": {"": "core.Reply"},
                                   "eq": {"/outcome/kind": "success"}}, self.contracts)
            value = reply.get("outcome", {}).get("value")
            if isinstance(value, list) and value and isinstance(value[0], dict):
                record["observed"] = [v.get("status") for v in value if isinstance(v, dict)]
        else:
            path = "/"+op
            if "revision" in step:
                path += "?"+urlencode({"revision": step["revision"]})
            status, value = self.exchange(path, "PUT" if "put" in step else "GET", step.get("data"))
            issues = []
            if "get" in step:
                issues = check(value, {"schema": {"": "core.Resource" if status == 200 else "core.Problem"}},
                               self.contracts)
        if status != step.get("status", 200):
            issues.append(["http", status])
        issues.extend(check(value, step, self.contracts))
        if isinstance(value, dict) and isinstance(value.get("id"), dict):
            record["identity"] = value["id"]
        record.update(path=path, status=status, errors=issues)
        self.rows.append(record)
        self.saved[name] = value
        if issues and step.get("stop"):
            raise ValueError("fixture or guard precondition failed at "+name)


def run(kind, binary):
    contracts = Contracts()
    manifest = json.loads((ROOT/"cases"/"profiles.json").read_text())[kind]
    evidence = dict(target=PIN, provider=kind, cases={}, skips=manifest["skips"],
                    profile_sha256=digest((ROOT/"cases"/"profiles.json").read_bytes()))
    with provider(kind, binary) as (port, sha):
        runner = Runner(port, contracts)
        runner.setup()
        evidence.update(binary=sha, advertised=runner.revision, model=runner.model)
        if manifest["model"] != runner.model:
            raise ValueError("unreviewed store profile")
        for name in manifest["cases"]:
            data = (ROOT/"cases"/(name+".json")).read_bytes()
            steps = json.loads(data)
            if not steps or name in evidence["cases"]:
                raise ValueError("empty or duplicate case")
            start = len(runner.rows)
            try:
                for step in steps:
                    runner.execute(step)
            except (KeyError, ValueError, ValidationError, TypeError, IndexError) as exc:
                evidence["blocked"] = [name, type(exc).__name__, str(exc)[:160]]
            evidence["cases"][name] = dict(sha256=digest(data), planned=len(steps),
                                           steps=runner.rows[start:])
            if "blocked" in evidence:
                break
    print(json.dumps(evidence, indent=2))
    return int("blocked" in evidence or not runner.rows or any(r["errors"] for r in runner.rows))


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
