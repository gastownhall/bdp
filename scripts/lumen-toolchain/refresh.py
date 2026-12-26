"""Maintainers only. Refresh from a reviewed Lumen checkout and its Python CI run."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("run", type=int, help="upstream Python workflow run ID")
    args = parser.parse_args()
    source = args.checkout.resolve()
    info = json.loads(subprocess.check_output(
        ["gh", "api", f"repos/donnabox/lumen/actions/runs/{args.run}"]))
    if info["path"] != ".github/workflows/python.yml" or info["status"] != "completed":
        raise SystemExit("expected a completed upstream Python run")
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=source):
        raise SystemExit("use a clean Lumen checkout")
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "producer.zip"
        subprocess.run([sys.executable, "-B", "scripts/package-python.py", target],
                       cwd=source, check=True)
        with zipfile.ZipFile(target) as archive:
            manifest = json.loads(archive.read("manifest.json"))
        if manifest["commit"] != info["head_sha"] or manifest["format"] != "lumen.python.v1":
            raise SystemExit("archive does not match upstream run")
        data = target.read_bytes()
    pin = {"commit": manifest["commit"], "sha256": hashlib.sha256(data).hexdigest(),
           "pythonCI": {"url": info["html_url"], "result": info["conclusion"]}}
    Path(__file__).with_name("pin.json").write_text(json.dumps(pin, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
