"""Required evidence comparison for the current pull request snapshot."""
import os
import sys
from pathlib import Path

import shadow


def inspect(commit):
    # Only fixed paths and case names may reach workflow commands.
    try:
        blobs = shadow.read_blobs(commit)
        stale = {}
        for profile in shadow.PROFILES:
            prefix = f"specs/generated/{profile}/"
            manifest = shadow.parse(blobs[prefix + "manifest.json"])
            sources, files = shadow.roster(profile)
            for group, paths in (("sources", sources), ("sha256", files)):
                for name in sorted(paths):
                    path = name if group == "sources" else prefix + name
                    expected = manifest[group][name]
                    actual = shadow.digest(blobs[path])
                    if actual != expected:
                        stale[profile, path] = (actual, expected)
        if stale:
            return stale, None
        _, cases = shadow.replay(commit)
        return {}, {k for k, (want, got) in cases.items() if want != got}
    except Exception as error:
        # Never emit raw exception strings from untrusted files.
        print("Snapshot unavailable:", type(error).__name__, file=sys.stderr)
        return None, None


def compare(base, head):
    old, prior = base
    current, failed = head
    if current is None or (old is None and not current and not failed):
        yield "error", "", "Comparison incomplete. Check checkout, manifests and schema inputs, then rerun."
        return
    if current:
        for path in sorted({path for _, path in current}):
            keys = [k for k in current if k[1] == path]
            inherited = old is not None and all(old.get(k) == current[k] for k in keys)
            kind = "Inherited" if inherited else "Unattributed" if old is None else "New or changed"
            profiles = ", ".join(sorted(k[0] for k in keys))
            yield ("notice" if inherited else "error", path,
                   f"{kind} stale inputs ({profiles}). Regenerate the profiles and locks. Schema comparison pending.")
        return
    if not failed:
        yield "notice", "", "Inputs match and all 56 revision cases agree. No product verdict."
        return
    for key in sorted(failed):
        inherited = prior is not None and key in prior
        kind = "Inherited" if inherited else "Unattributed" if prior is None else "New"
        profile = key.split("-")[1]
        yield ("notice" if inherited else "error", f"specs/generated/{profile}/set1.schema.json",
               f"{kind} mismatch in {key}. Check target.rev and ifRevision against #1329, then regenerate.")


def render(base, head, summary):
    print("### Required revision comparison", file=summary)
    failed = False
    for level, path, message in compare(base, head):
        failed |= level == "error"
        location = f"file={path}," if path else ""
        print(f"::{level} {location}title=Revision evidence::{message}")
        print(f"- **{level}** {path} {message}", file=summary)
    return int(failed)


if __name__ == "__main__":
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as out:
        sys.exit(render(inspect(sys.argv[1]), inspect(sys.argv[2]), out))
