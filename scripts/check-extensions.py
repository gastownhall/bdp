"""Check draft extension indexes offline. Never execute corpus inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "scripts/lumen-md-extract.py"


def require(condition, context):
    if not condition:
        raise ValueError(context)


def local(base, path):
    target = (base / path).resolve()
    require(not Path(path).is_absolute() and target.is_relative_to(base.resolve()), path)
    return target


def check(file, ids, write):
    base = file.parent
    data = json.loads(file.read_bytes())
    name = data["id"]
    require(name == base.parent.name and base.name == "v" + data["version"], file)
    source, = data["sources"]
    src = local(base, source)
    for path in data["informative"]:
        require(local(base, path).is_file(), path)
    corpus = local(base, data["corpus"])
    index = json.loads(corpus.read_bytes())
    require(index["schemaVersion"] == 1 and index["cases"], corpus)
    headings = {line[3:].lower().replace(" ", "-") for line in src.read_text().splitlines()
                if line.startswith("## ")}
    for case in index["cases"]:
        key = case["id"]
        require(key.startswith(f"{name}@{data['version']}/") and key not in ids, key)
        ids.add(key)
        heading = case["clause"].split("#")[-1]
        require(case["clause"] == source + "#" + heading and
                heading in headings, key)
        raw = local(corpus.parent, case["path"]).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == case["sha256"], key)
        payload = json.loads(raw)
        require(set(payload) == {"scenario", "expected"}, key)
        steps, results = payload["scenario"], payload["expected"]
        if case["wireProfile"] == "bd-v0-loopback":
            require(name == "remote" and isinstance(steps, list) and steps and
                    all(isinstance(step, str) and step.isalpha() for step in steps) and
                    isinstance(results, list) and len(steps) == len(results), key)
            for result in results:
                require(isinstance(result, dict) and set(result) <= {"ok", "json"} and
                        isinstance(result.get("ok"), bool), key)
        else:
            require(isinstance(steps, str) and isinstance(results, str), key)
    if file.is_relative_to(ROOT / "extensions/packages"):
        outputs = project(name, src)
        require(data["generated"] == list(outputs), file)
        for path, output in outputs.items():
            dest = local(base, path)
            if write:
                dest.parent.mkdir(exist_ok=True)
                dest.write_bytes(output)
            require(dest.read_bytes() == output, dest)


def project(name, src):
    """Use the package pipeline, including signature and CLI hint validation."""
    with tempfile.TemporaryDirectory() as tmp:
        plain = Path(tmp) / (name + ".lumen")
        catalog = Path(tmp) / "callables.json"
        code = subprocess.check_output([sys.executable, EXTRACT, "--lower", src])
        plain.write_bytes(code)
        subprocess.run([sys.executable, ROOT / "scripts/lumen-to-callables.py",
                        plain, catalog, src], check=True)
        ops = json.loads(catalog.read_bytes())["callables"]
        paths = [op["path"] for op in ops]
        require(paths and len(set(paths)) == len(paths) and
                paths == [name + "/" + op["operation"] for op in ops], src)
        outputs = {
            "generated/operations.json": (json.dumps({"paths": paths}, indent=2) + "\n").encode(),
            "generated/callables.json": catalog.read_bytes(),
        }
        require(all(op.get("about") and op.get("returns") for op in ops), src)
        if name == "authn":
            by_name = {op["operation"]: op for op in ops}
            order = ["describe", "login", "authorize", "identity", "logout",
                     "continueLogin", "cancelLogin"]
            require(set(by_name) == {*order, "feedback"}, src)
            inventory = []
            for key in order:
                op = by_name[key]
                params = [p["name"] + ("" if p["required"] else "?") for p in op["parameters"]]
                inventory.append({
                    "id": {"id": "sys/packages/" + op["path"]},
                    "body": {
                        "packageAuthority": {"id": name, "rev": src.parents[1].name[1:]},
                        "signature": {"parameters": params, "result": op["returns"]},
                    },
                })
            outputs["generated/child-inventory.json"] = (json.dumps(inventory, indent=2) + "\n").encode()
        if name == "remote":
            outputs["generated/cli.md"] = appendix(ops, code.decode()).encode()
        return outputs


def appendix(ops, code):
    require([op["operation"] for op in ops] ==
            "add list show remove default providers login logout whoami".split(),
            "unexpected remote command surface")
    # Literal unions supply the choices in the synopsis. Do not repeat them in help code.
    choices = {}
    for alias, body in re.findall(r'^type (\w+) is (".*")$', code, re.M):
        choices[alias] = "|".join(json.loads(item.strip()) for item in body.split("|"))
    lines = ["# Remote CLI appendix", "",
             "Generated from the draft package. Use either `bd` or `bdp`.",
             "Brackets mark optional arguments. Output formatting and help are client options.",
             "See [qualified targets and typed references](../src/remote.lumen.md#qualified-operands) outside this mount.",
             "See [selection and failure rules](../src/remote.lumen.md#target-selection).", ""]
    for op in ops:
        cli = op["metadata"]["extern"]["cli"]
        require(cli == {"mount": "/remote", "name": op["operation"]}, op["path"])
        require(op["errors"] == ["RemoteError"] and op["returnsAbout"], op["path"])
        command = cli["mount"].lstrip("/") + " " + cli["name"]
        args, help_lines = [], []
        for p in op["parameters"]:
            hint = p["metadata"]["extern"]["cli"]
            name, typ = p["name"], p["type"]
            require(p.get("about"), name)
            if "positional" in hint:
                require(hint == {"positional": len(args)}, name)
                arg = "NAME..." if typ == "[string]" else name.upper()
            else:
                require(set(hint) <= {"flag", "default"}, name)
                arg = "--" + hint["flag"]
                if typ != "bool":
                    metavar = {"provider": "ID", "tokenEnv": "VARIABLE"}.get(name, typ.upper())
                    arg += " " + choices.get(typ, metavar)
            args.append(arg if p["required"] else "[" + arg + "]")
            help_text = f"- `{arg}` — {p['about']}"
            if "default" in hint:
                value = json.dumps(hint["default"])
                help_text += f" Default is `{value}`."
            help_lines.append(help_text)
        lines.extend([f"## {command}", "", op["about"], "", "```text",
                      *[" ".join([client, command, *args]) for client in ("bd", "bdp")],
                      "```", "", *help_lines])
        if help_lines:
            lines.append("")
        lines.extend([f"Returns `{op['returns']}`. {op['returnsAbout']}", ""])
    # The shared catalog omits signature defaults. Require exact agreement with CLI hints.
    actual = re.findall(r'^ +([a-zA-Z]+): \w+ = ([^,\n]+)', code, re.M)
    expected = [(p["name"], json.dumps(h["default"])) for op in ops for p in op["parameters"]
                for h in [p["metadata"]["extern"]["cli"]] if "default" in h]
    require(actual == expected, "remote signature and CLI defaults disagree")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    ids = set()
    args = parser.parse_args()
    for file in sorted((ROOT / "extensions").rglob("manifest.json")):
        check(file, ids, args.write)
    for extension in ("remote", "authn", "local-transports"):
        require(any(key.startswith(extension + "@0.1.0/") for key in ids), extension)
    print(f"Checked {len(ids)} pilot cases")
