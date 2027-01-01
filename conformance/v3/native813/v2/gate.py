"""RC8.1.3 native client and loopback discovery checks."""
import base64
import hashlib
import json
import sys
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator, FormatChecker

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "conformance/v3" / d) for d in ("client", "service/witness")]
from selected_discovery import VERSION, bootstrap, check_vary, fields, require, selected, selector_refusal
from witness import qualify
from witness.process import unique

PINS = {"full":"9b7ebde308aa96d5585be463926e7d4e927b4e984c10af96a2a02501a38cb357",
        "stress":"1dfe17b243581f094b2b99e5c591be4c9bfda019acc80cf2e9592f452ccf4d0e"}
BUNDLES = ROOT / "specs/generated"


def decode(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=lambda x: require(False, "nonfinite JSON"))


def client(profile, exe, output):
    raw = (HERE / (profile + ".json")).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == PINS[profile], "inventory digest")
    planned = decode(raw)
    require(qualify.inventory(812, profile) == planned, "inventory drift")
    binary = Path(exe).resolve(strict=True)
    sha = qualify.digest(binary)
    sys.argv = ["client", "--profile", profile, "--seed", "812", "--executable", str(binary),
                "--default-version", VERSION, "--expect-version", VERSION, "--output", output]
    status = qualify.main()
    return verify(profile,binary,output,status,sha)


def verify(profile,binary,output,status,sha):
    binary=Path(binary).resolve(strict=True)
    folder=Path(output)
    raw=(HERE/(profile+".json")).read_bytes()
    require(hashlib.sha256(raw).hexdigest()==PINS[profile],"pin")
    planned=decode(raw)
    require(qualify.same(decode((folder/"inventory.json").read_bytes()),planned),"inventory")
    config=dict(case=None,expected=VERSION,seed=812,profile=profile,default=VERSION,
                binary=str(binary),sha256=sha)
    require(qualify.same(decode((folder/"replay.json").read_bytes()),config),"replay")
    r = decode((folder / "report.json").read_bytes())
    require(qualify.same({k:r[k] for k in config},config),"configuration")
    from collections import Counter
    counts=Counter(r['results'].values())
    require(not counts.keys()-{'PASS','FAIL','BLOCKED'} and
            qualify.same(dict(counts),r["counts"]), "counts")
    require(type(status) is int and status==(1 if counts["FAIL"] else 2 if counts["BLOCKED"] else 0),"exit")
    require(r["sha256"] == sha == qualify.digest(binary), "binary drift")
    require(sorted(r["results"]) == planned["ids"], "missing result")
    require(r["versions"] == {"0-root": VERSION, "0-mounted": VERSION}, "version drift")
    for mount in r["versions"]:
        rows = decode((folder / mount / "observations.json").read_bytes())
        require(sorted(mount+"/"+k for k in rows) ==
                [k for k in planned["ids"] if k.startswith(mount+"/")], "missing evidence")
        for key,row in rows.items():
            result="BLOCKED" if row.get("blocked") or row.get("exit",0) is None else "FAIL" if row.get("errors") else "PASS"
            require(r["results"][mount+"/"+key] == result, "result mismatch")
            if result=="PASS":
                require(row["errors"] == [] and not row.get("blocked") and
                        type(row["exit"]) is int, "false credit")
    return status


def get(port, path, versions):
    headers = [("Accept", "application/json")] + [("BDP-Version", v) for v in versions]
    row = dict(method="GET", path=path, request=[list(h) for h in headers])
    c = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        c.putrequest("GET", path)
        for k,v in headers:
            c.putheader(k,v)
        c.endheaders()
        reply = c.getresponse()
        row.update(status=reply.status, response=reply.getheaders())
        raw = reply.read(4194305)
        row["body64"] = base64.b64encode(raw).decode()
        require(len(raw) <= 4194304 and reply.length in (None,0), "oversize or incomplete")
        row["body"] = decode(raw)
    except Exception as exc:
        row["error"] = type(exc).__name__
    finally:
        c.close()
    return row


def grade(rows, mount, bundle):
    schema = decode((bundle / "set1.schema.json").read_bytes())
    pins = decode((bundle / "manifest.json").read_bytes())["authorities"]
    require(len(rows)==8, "incomplete")
    require(mount in ("/","/v-bdp/"),"mount")
    for i,row in enumerate(rows):
        require(type(row["status"]) is int,"status")
        suffix=("", "", "-/capabilities", "", "", "", "-/types", "-/operations")[i]
        selectors={0:[],3:["invalid"],4:[VERSION,VERSION],5:["99.0.0"]}.get(i,[VERSION])
        headers=[["Accept","application/json"]]+[["BDP-Version",v] for v in selectors]
        require(row["method"]=="GET" and row["path"]==mount+suffix and row["request"]==headers,"request")
        actual=base64.b64decode(row["body64"],validate=True)
        require(len(actual)<=4194304 and qualify.same(decode(actual),row["body"]),"raw mismatch")
        if i in (3,4,5):
            require(not fields(row["response"],"BDP-Version"),"unexpected selection")
        require("error" not in row, row.get("error"))
        media = fields(row["response"], "Content-Type")
        expect = "application/problem+json" if row["status"]>=400 else "application/json"
        require(len(media)==1 and media[0].split(";")[0].strip().lower()==expect, "media")
    bootstrap(schema, mount, rows[:2])
    cap = rows[2]
    require(cap["status"]==200, "capabilities")
    selected(schema, mount, cap["path"], cap["request"], cap["response"], cap["body"])
    for r in rows[3:6]:
        selector_refusal(schema, r["request"], r["status"], r["body"], unavailable=["99.0.0"])
    for kind,r in zip(("types","operations"),rows[6:]):
        require(r["status"]==200 and r["path"]==mount+"-/"+kind, kind)
        require(fields(r["response"],"BDP-Version")==[VERSION], "version")
        check_vary(r["response"])
        require(not fields(r["response"],"Link") or
                not any("next" in v.lower() for v in fields(r["response"],"Link")), "more pages")
        Draft202012Validator(schema,format_checker=FormatChecker()).evolve(
            schema={"$ref":"#/$defs/core."+kind+".success"}).validate(r["body"])
        ids = set()
        for item in r["body"]:
            key = item["id"]["id"]
            require(key not in ids and item["authority"]==pins["model"],"duplicate or stale model")
            ids.add(key)


def service(role, base, output):
    require(role in {p+m for p in ("PG","DOLT","CEDAR","INDIGO") for m in ("","_M")}, "role")
    mount = "/v-bdp/" if role.endswith("_M") else "/"
    port = urlsplit(base).port
    require(port and base==f"http://127.0.0.1:{port}{mount}", "private origin")
    plan=[("",()),("",(VERSION,)),("-/capabilities",(VERSION,)),("",("invalid",)),
          ("",(VERSION,VERSION)),("",("99.0.0",)),("-/types",(VERSION,)),("-/operations",(VERSION,))]
    with open(output,"x") as stream:
        rows = [get(port,mount+path,vs) for path,vs in plan]
        json.dump(rows,stream,indent=2)
    for profile in ("set1","combined"):
        grade(rows,mount,BUNDLES/profile)
    print("PASS discovery and inventory", role, VERSION)
    return 0


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    run = commands.add_parser("client")
    run.add_argument("profile", choices=("full", "stress"))
    run.add_argument("executable")
    run.add_argument("output")
    observe = commands.add_parser("service")
    observe.add_argument("role")
    observe.add_argument("base")
    observe.add_argument("output")
    args = parser.parse_args()
    try:
        require(qualify.VERSION == VERSION == "0.2.3-rc.8.1.3", "wrong profile")
        if args.mode == "client":
            return client(args.profile, args.executable, args.output)
        return service(args.role, args.base, args.output)
    except Exception as exc:
        print(f"HOLD {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
