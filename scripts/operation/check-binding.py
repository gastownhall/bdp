"""Load the operation manifest with the same Lumen binder as Set 1."""
from pathlib import Path
from lumen.bind import load_package

PACKAGES = Path(__file__).resolve().parents[2] / "specs/src/packages"


def resolve(_, key, requirement):
    if key not in ("model", "core") or key != requirement.package:
        raise ValueError(f"unexpected dependency {key}")
    return PACKAGES / key / (key + ".lumen.md")


package = load_package(PACKAGES / "operation/operation.lumen.md", resolve=resolve)
expected = {"eval", "exec", "lambda", "cond", "map", "Bindings", "Expression",
            "Block", "Step", "CallExpression", "OperationBody", "LambdaBody"}
if package.diagnostics or set(package.root.exports) != expected:
    raise ValueError((package.diagnostics, set(package.root.exports) ^ expected))
print("PASS operation manifest, Model and Core imports, five operations and seven types")
