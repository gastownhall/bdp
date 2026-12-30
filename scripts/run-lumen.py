"""Run the pinned Lumen compiler from a local archive or checkout."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "scripts/lumen-toolchain/pin.json"


def verified_archive(tmp):
    pin = json.loads(PIN.read_bytes())
    path = os.environ.get("LUMEN_ARCHIVE")
    source = os.environ.get("LUMEN_CHECKOUT")
    if bool(path) == bool(source):
        raise SystemExit("set exactly one of LUMEN_ARCHIVE or LUMEN_CHECKOUT for " + pin["commit"])
    if source:
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=source)

        if git("rev-parse", "HEAD").decode().strip() != pin["commit"]:
            raise SystemExit("expected Lumen checkout at " + pin["commit"])
        builder = "scripts/package-python.py"
        if (Path(source) / builder).read_bytes() != git("show", pin["commit"] + ":" + builder):
            raise SystemExit("modified Lumen archive builder")
        path = Path(tmp) / "producer.zip"
        subprocess.run([sys.executable, "-I", "-B", builder, path], cwd=source, check=True)
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != pin["sha256"]:
        raise SystemExit("Lumen archive digest mismatch")
    archive = zipfile.ZipFile(io.BytesIO(data))
    manifest = json.loads(archive.read("manifest.json"))
    if manifest["format"] != "lumen.python.v1" or manifest["commit"] != pin["commit"]:
        raise SystemExit("Lumen archive identity mismatch")
    return archive


def main():
    command, *args = sys.argv[1:] or ["check"]
    if command == "check" and not args:
        runs = [["packages", ROOT, ROOT / "specs/generated" / profile,
                 "--profile", profile, "--check"] for profile in ("set1", "combined")]
    elif command in ("packages", "openapi"):
        runs = [[command, *args]]
    else:
        raise SystemExit("usage: scripts/run-lumen.py [check | packages ... | openapi ...]")

    with tempfile.TemporaryDirectory() as tmp:
        with verified_archive(tmp) as archive:
            archive.extractall(tmp)
        # Isolate from the working directory, user site and ambient PYTHONPATH.
        launch = ("import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); "
                  "runpy.run_module(sys.argv.pop(1), run_name='__main__', alter_sys=True)")
        for backend, *params in runs:
            module = "lumen.backends." + ("openapi.bdp" if backend == "openapi" else backend)
            result = subprocess.run([sys.executable, "-I", "-B", "-c", launch, tmp, module, *params])
            if result.returncode:
                raise SystemExit(result.returncode)

        if command == "check":
            replay = ("import runpy,sys,pathlib; sys.path.insert(0,sys.argv[1]); "
                      "check=runpy.run_path(sys.argv[2])['check_dictionary_producer']; "
                      "check(pathlib.Path(sys.argv[3]))")
            for profile in ("set1", "combined"):
                folder = ROOT / "specs/generated" / profile
                subprocess.run([sys.executable, "-I", "-B", "-c", replay, tmp,
                                ROOT / "conformance/v3/model_schema_examples.py", folder], check=True)


if __name__ == "__main__":
    main()
