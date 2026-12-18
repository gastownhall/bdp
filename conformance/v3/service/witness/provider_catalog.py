"""Independent HTTP checks. Only disposable providers launched by service_smoke."""
from collections import Counter, defaultdict
import http.client
import json
import re
import sys
from urllib.parse import urlencode

from .service_smoke import provider, HOST
from .test_sequences import SCHEMA, PIN

REFLECT = "/sys/packages/stdlib/reflect/-/call"
TYPES = {"operation": "Operation", "beadtype": "BeadType", "relationshiptype": "RelationshipType"}


def pointer(parts):
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


def error(schema, value, at=""):
    err = next(SCHEMA.validator(schema).iter_errors(value), None)
    if err is None:
        return None
    path = at + pointer(err.absolute_path)
    if err.validator == "additionalProperties":
        extra = sorted(set(err.instance) - set(err.schema.get("properties", {})))
        if extra:
            path += pointer(extra[:1])
    if err.validator == "required":
        path += pointer([next(k for k in err.validator_value if k not in err.instance)])
    return [path, schema, err.validator]


def grade(members):
    groups = defaultdict(Counter)
    first = {}
    ids = {}
    for i, row in enumerate(members):
        at = "/outcome/value/"+str(i)
        body = row.get("body", row)
        name = body.get("memberName")
        authority = body.get("packageAuthority", {}).get("id", "")
        group = ("reflect" if name == "reflect" else "asbuilt" if authority.endswith("openapi.v0.yaml")
                 else "cli" if authority == "urn:beads:cli:reflected" else authority or "other")
        counts = groups[group]
        counts["total"] += 1
        def fail(kind, detail):
            counts[kind] += 1
            first.setdefault(group+"/"+kind, detail)
        shape = all(k in row for k in ("id", "type", "body"))
        counts["whole" if shape else "incomplete"] += 1
        envelope = error("Resource", row, at)
        if envelope:
            fail("resource_invalid", envelope)
        schema = TYPES.get(row.get("type")) if shape else (
            "Operation" if "signature" in body else "BeadType")
        problem = error(schema, body, at + ("/body" if shape else "")) if schema else [at+"/type", "unknown"]
        if problem:
            fail("body_invalid", problem)
        if shape and not problem and not envelope:
            counts["schema_valid_whole"] += 1
        ident = row.get("id", {}).get("id")
        if not shape:
            continue
        if row.get("storageClass") == "intrinsic" and not row["id"].get("rev"):
            fail("missing_validator", [at+"/id/rev", ident])
        if not isinstance(ident, str) or not re.fullmatch(
                r"sys/packages/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)+", ident):
            fail("unprobed_address", [at+"/id/id", ident])
            continue
        if ident.split("/", 3)[3] != name:
            fail("name_disagrees", [at+"/body/memberName", name, ident])
        if ident in ids:
            fail("duplicate", [at+"/id/id", ident])
        ids[ident] = row
    return dict(groups=dict(groups), first=first), ids


class Probe:
    def __init__(self, port):
        self.port = port
        self.n = 0

    def request(self, path, args=None, malformed=False):
        self.n += 1
        if self.n > 640:
            raise RuntimeError("request budget")
        conn = http.client.HTTPConnection(HOST, self.port, timeout=10)
        try:
            payload = None
            if args is not None:
                payload = json.dumps({"arguments": args, "idempotencyKey": "probe-"+str(self.n)})
                if malformed:
                    payload = payload.replace("{}", r'{"memberType":"operation","member\u0054ype":"type"}')
            conn.request("GET" if payload is None else "POST", path, payload,
                         {"Content-Type": "application/json", "Accept": "application/json"})
            r = conn.getresponse()
            data = r.read(8_388_609)
            if r.status == 429 or len(data) > 8_388_608 or r.length:
                raise RuntimeError("throttle, oversize or truncation")
            return r.status, json.loads(data)
        finally:
            conn.close()

    def enumerate(self):
        seen = {}
        path = "/-/enumerate?limit=5"
        for _ in range(100):
            status, page = self.request(path)
            if status != 200 or error("ResourcePage", page):
                return None
            for row in page["items"]:
                ident = row["id"]["id"]
                if ident in seen:
                    raise RuntimeError("duplicate page entry")
                seen[ident] = row
            if "cursor" not in page:
                return seen
            path = "/-/enumerate?" + urlencode(dict(limit=5, after=page["cursor"]))
        raise RuntimeError("page budget")

    def run(self):
        status, discovery = self.request("/")
        out = dict(advertised=discovery.get("revision"),
                   discovery=[status, error("ServiceDescriptor", discovery)])
        status, caps = self.request("/sys/capabilities")
        out["capabilities"] = [status, error("Resource", caps),
                               error("Capabilities", caps.get("body"), "/body")]
        out["call"] = caps.get("body", {}).get("core", {}).get("call")
        before = self.enumerate()
        status, reply = self.request(REFLECT, {})
        out["reflect"] = [status, error("Reply", reply)]
        members = reply["outcome"]["value"]
        report, ids = grade(members)
        out.update(report)
        out["installed"] = sorted(ids)
        lookups = Counter()
        for ident, member in ids.items():
            status, row = self.request("/"+ident)
            result = ("match" if status == 200 and row == member else
                      "different" if status == 200 else str(status))
            lookups[result] += 1
            if result != "match":
                out.setdefault("first_lookup_difference", [ident, status,
                               sorted(k for k in set(row)|set(member) if row.get(k) != member.get(k))])
        out["lookup"] = lookups
        out["enumerated"] = None if before is None else dict(total=len(before),
            shared=len(ids.keys() & before.keys()),
            differing=sum(before[k] != ids[k] for k in ids.keys() & before.keys()))
        cases = []
        def call(path, args, code=None, duplicate=False):
            status, response = self.request(path, args, duplicate)
            schema = "Reply" if "outcome" in response else "Problem"
            outcome = response.get("outcome", {})
            actual = response.get("code") or outcome.get("kind")
            ok = ((status == 400 and actual == code and response.get("status") == status)
                  if code else status == 200 and actual == "success")
            if code:
                ok = ok and schema == "Problem"
            issue = error(schema, response)
            cases.append(dict(path=path, args=args, duplicate=duplicate, expected=code or "success",
                              status=status, actual=actual, schema_error=issue, passed=ok and not issue))
            if args == {"scope": None} and not code:
                problem = outcome.get("problem", {})
                if actual == "fault":
                    cases[-1]["fault_code"] = problem.get("code")
                    cases[-1]["passed"] = (not issue and problem.get("status") == status
                                           and not error("Problem", problem))
                elif actual == "failure":
                    cases[-1]["passed"] = not issue and status == 409
                cases[-1]["binding"] = "accepted" if schema == "Reply" else "rejected"
            if code and status == 400:
                unchanged = before is not None and self.enumerate() == before
                cases[-1]["enumeration_unchanged"] = unchanged
                if not unchanged:
                    cases[-1]["passed"] = False
            return outcome.get("value")
        reflect = next((m.get("body", m) for m in members
                        if m.get("body", m).get("memberName") == "reflect"), {})
        params = {p["name"]: p for p in reflect.get("signature", {}).get("parameters", [])}
        if "memberType" in params:
            subset = call(REFLECT, {"memberType": "operation"})
            out["operation_filter_matches"] = isinstance(subset, list) and sorted(
                json.dumps(m, sort_keys=True) for m in subset) == sorted(
                json.dumps(m, sort_keys=True) for m in members
                if "signature" in m.get("body", m))
            for bad in (None, False, 0):
                call(REFLECT, {"memberType": bad}, "invalid-parameter")
        call(REFLECT, {"unlisted": True}, "invalid-parameter")
        call(REFLECT, [], "malformed-request")
        call(REFLECT, {}, "malformed-request", True)
        for key, field, value in (("list", "limit", 1), ("show", "current", False)):
            ident = "sys/packages/stdlib/"+key
            desc = ids.get(ident, {}).get("body", {})
            pars = {p["name"]: p for p in desc.get("signature", {}).get("parameters", [])}
            if not desc.get("safe") or field not in pars or "scope" not in pars:
                continue
            path = "/"+ident+"/-/call"
            if pars["scope"]["required"]:
                call(path, {}, "invalid-parameter")
                call(path, {"scope": None})
                cases[-1]["expected"] = "scope binding accepted"

            if key == "list":
                result = call(path, {"scope": None, field: value})
                if desc["signature"].get("success", {}).get("kind") == "array":
                    cases[-1]["array_result"] = isinstance(result, list)
                    cases[-1]["passed"] &= isinstance(result, list)
                call(path, {"scope": None, field: False}, "invalid-parameter")
            elif "refs" in pars:
                result = call(path, {"scope": None, "refs": [{"id":ident}], field: value})
                if isinstance(result, dict):
                    cases[-1]["found"] = len(result.get("found", []))
                    cases[-1]["missing"] = len(result.get("missing", []))
                if desc["signature"].get("success", {}).get("kind") == "record":
                    shape = isinstance(result, dict) and all(isinstance(result.get(k), list)
                                                           for k in ("found", "missing"))
                    cases[-1]["record_result"] = shape
                    cases[-1]["passed"] &= shape
        out["cases"] = cases
        out["visible_state_unchanged"] = before is not None and before == self.enumerate()
        return out


if __name__ == "__main__":
    with provider(*sys.argv[1:]) as (port, digest):
        result = Probe(port).run()
        print(json.dumps(dict(target=PIN, sha256=digest, **result), indent=2))
        failed = (result["capabilities"] != [200, None, None] or bool(result["first"])
                  or any(c["passed"] is False for c in result["cases"])
                  or any(k != "match" for k in result["lookup"])
                  or result["discovery"] != [200, None] or result["reflect"] != [200, None]
                  or (result["enumerated"] or {}).get("differing") or not result["visible_state_unchanged"] or not result.get("operation_filter_matches"))
        sys.exit(int(failed))
