"""Run single-defect controls on disposable V3 copies. Never edit the live subject."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
# file, test suffix, original, defect, diagnostic required
CASES = [
    ("sequences", "export_storage", 'if r.get("storageClass", "durable") == "durable"', "if True", "Lists differ"),
    ("sequences", "input_and_problem", 'provenancing.validate(req.get("provenance"))', "pass", "200 != 400"),
    ("core023", "selector", "for p in omit or []", "for p in []", " != "),
    ("sequences", "guarded_put", "if row is None or not core023.matches(row, conditions):", "if row is None:", "200 != 412"),
    ("core023", "order", "return (3, value)", "return (3, str(value))", "Lists differ"),
    ("core023", "order", "x[0] == y[0]", "True", "Lists differ"),
    ("store", "state_equality", 'equal(last.get("metadata"), metadata)', "True", " == "),
    ("sequences", "changes", 'position = self.headers["Last-Event-ID"]',
     'position = "0"', "Tuples differ"),
    ("sequences", "export", 'events[-1]["ordinal"] if events else 0', "0", "0 != 3"),
    ("sequences", "pages", "rows[offset:offset + size]", "rows[:size]", "Lists differ"),
    ("sequences", "settlement", "event: reply", "event: message", "missing reply"),
    ("sequences", "reflection_and_negotiation", "return max(matches)", "return 1", "text/event-stream"),
    ("sequences", "discovery", 'self._send(304,', 'self._send(200,', "200 != 304"),
    ("sequences", "export_controls", 'allowed.add("revisions" if export else "sort")',
     'allowed.update(["revisions", "sort"])', "200 != 400"),
    ("sequences", "pins", 'store.at_revision(target[1:], params["revision"])',
     'store.head(target[1:])', " != "),
]
NAMED = [
    ("core023", "bind", "if name in obj:", "if False:", "200 != 400"),
    ("core023", "bind", 'type(args["limit"]) is int', 'isinstance(args["limit"], int)', "200 != 400"),
]


def run():
    with tempfile.TemporaryDirectory() as work:
        for name in ("subject", "witness"):
            shutil.copytree(ROOT/name, Path(work)/name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT/"pin.json", work)
        for profile in ("candidate", "named"):
            for module, test, old, new, expected in CASES + (NAMED if profile == "named" else []):
                target = Path(work)/"subject"/(module+".py")
                source = target.read_text()
                if source.count(old) != 1:
                    raise RuntimeError("stale mutation: "+old)
                target.write_text(source.replace(old, new))
                result = subprocess.run(
                    [sys.executable, "-B", "-m", "unittest", "witness.test_sequences.Wire.test_"+test],
                    cwd=work, capture_output=True, text=True, timeout=20,
                    env=dict(os.environ, V3_BDP_REPO=os.environ.get("V3_BDP_REPO", str(ROOT.parents[2])), V3_CORE_PROFILE=profile, PYTHONPATH=""))
                target.write_text(source)
                if result.returncode != 1 or expected not in result.stderr or "FAILED (" not in result.stderr:
                    raise RuntimeError(old+" did not fail as expected: "+result.stderr)
                print(profile, test, old, "caught", flush=True)


if __name__ == "__main__":
    run()
