"""Synthetic addressing example only. Signatures are deliberately minimal."""
from build import IMPORTS, Lower, Projection, bind, encode, read_package
from member_paths import resolve

SOURCE = {
    "core": """module settings {
operation set(id: string) -> string
}""",
    "stdlib": """fn graph(id: string) -> string
module archive {
---bdp.path: stdlib/archive/create
---extern.cli.name: "archive create"
operation create(id: string) -> string
operation update(id: string) -> string
operation delete(id: string) -> string
fn show(id: string) -> string
fn list(id: string) -> string
fn graph(id: string) -> string
}""",
}


def example(stdlib=SOURCE["stdlib"]):
    packages = {}
    for package, source in {**SOURCE, "stdlib": stdlib}.items():
        text = "---\nextern.cli.mount: /\n---\n\n```lumen!\n" + source + "\n```\n"
        bound = bind(read_package(text), package=package)
        if bound.diagnostics:
            raise ValueError(str(bound.diagnostics))
        packages[package] = bound
    authorities = {k: {"scope": "uri", "id": "urn:example:" + k, "rev": "demo"} for k in IMPORTS}
    lower = Lower(packages, legacy=True)
    docs = {k: lower.package_doc(k, v, authorities) for k, v in packages.items()}
    _, ops, _, _ = Projection(docs).compile()
    bindings = {"core": {}, "stdlib": {}}
    for i, (path, op) in enumerate(ops.items(), 40):
        package, name = path.split("/", 1)
        bindings[package][name] = {"id": f"actions/{i}"}
    targets = {p: resolve(bindings[p.split("/")[0]], op["memberName"]) for p, op in ops.items()}
    return {"packages": docs, "operations": ops, "members": bindings, "targets": targets}


if __name__ == "__main__":
    print(encode(example()), end="")
