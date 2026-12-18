"""Run the five documented inputs on a disposable loopback operation installation."""
import argparse
from http.client import HTTPConnection
import json
from pathlib import Path
import re
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "sys/packages/operation/"


def expect(actual, expected):
    # Python considers False equal to 0. These have different JSON types.
    if json.dumps(actual, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise AssertionError((actual, expected))


def exercise(port):
    def request(path, data=None):
        conn = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("GET" if data is None else "POST", "/" + path,
                         None if data is None else json.dumps(data),
                         {"Accept": "application/json", "Content-Type": "application/json"})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def call(name, args, key=None, reject=False):
        target = PREFIX + name if name in inputs else name
        code, reply = request(target + "/-/call", {
            "arguments": args, "idempotencyKey": key or uuid4().hex,
        })
        if reject:
            if code == 400:
                expect(reply["code"], "invalid-parameter")
            else:
                expect(reply["outcome"]["kind"], "fault")
            return
        expect(code, 200)
        expect(reply["outcome"]["kind"], "success")
        return reply["outcome"]["value"]

    def installed(*private_ids):
        code, rows = request("-/operations")
        if code in (404, 501):
            # Earlier experimental services expose the catalog through reflect.
            rows = call("sys/packages/stdlib/reflect", {})
        else:
            expect(code, 200)
        ids = [row["id"]["id"] for row in rows]
        expect(len(ids), len(set(ids)))
        expect(sorted(set(ids).intersection(private_ids)), [])
        return {row["id"]["id"]: row for row in rows if row["id"]["id"].startswith(PREFIX)}

    doc = (ROOT / "specs/src/packages/operation/examples.lumen.md").read_text()
    inputs = {name: json.loads(data) for name, data in re.findall(
        r"^## (\w+)\n[^#]*?```json\n([\s\S]*?)\n```", doc, re.M)}
    expect(sorted(inputs), ["cond", "eval", "exec", "lambda", "map"])
    before = installed()
    expect(sorted(before), sorted(PREFIX + name for name in inputs))
    for path, row in before.items():
        expect(request(path), (200, row))
    expect(call("eval", inputs["eval"]), True)
    expect(call("exec", inputs["exec"]), {"seen": [False, None]})
    expect(call("cond", inputs["cond"]), None)
    for value in (True, 1):
        call("cond", dict(inputs["cond"], test={"kind": "literal", "value": value}), reject=True)
    expect(call("map", inputs["map"]), inputs["map"]["items"]["value"])
    expect(call("map", dict(inputs["map"], items={"kind": "literal", "value": []})), [])
    key = uuid4().hex
    ref = call("lambda", inputs["lambda"], key)
    expect(call("lambda", inputs["lambda"], key), ref)
    code, descriptor = request(ref["id"])
    expect(code, 200)
    expect(descriptor["body"]["signature"], inputs["lambda"]["signature"])
    expect(call(ref["id"], {"x": 2}), True)
    call(ref["id"], {"x": False}, reject=True)
    expect(call("map", {"items": {"kind": "literal", "value": [4, 2, 2]}, "item": "x",
                        "apply": {"kind": "operation", "op": ref}}), [False, True, True])
    # A block lambda has the same result as executing its body immediately.
    block_ref = call("lambda", {
        "signature": {"parameters": []},
        "body": {"kind": "block", "body": inputs["exec"]["body"]},
    })
    expect(call(block_ref["id"], {}), {"seen": [False, None]})
    expect(installed(ref["id"], block_ref["id"]), before)
    # Three labelled steps in a selected branch. The other branch must
    # never dereference a missing key, even with the same initial bindings.
    steps = [{"label": label, "call": {"op": ref, "arguments": {
        "x": {"kind": "literal", "value": number}}}}
        for label, number in zip("abc", (1, 5, 2))]
    aggregate = {"kind": "list", "items": [
        {"kind": "bindingRef", "name": name} for name in "abc"]}
    branch = {"kind": "block", "body": {"steps": steps, "result": aggregate}}
    expect(call("cond", {"test": inputs["eval"]["expr"], "then": branch,
                         "else": inputs["cond"]["then"],
                         "args": {"values": [4, 2], "row": {}}}), [True, False, True])
    print("PASS five examples, installed GETs, selected path failure, strict boolean, "
          "ordered map, typed lambda, replay and unchanged installation")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", type=int)
    exercise(parser.parse_args().port)
