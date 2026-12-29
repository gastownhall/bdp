"""Execute ordinary commands with a fresh environment. No shell or inherited target."""

import subprocess


def unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def invocation(binary, argv, home, cwd):
    env = dict(
        PATH="/usr/bin:/bin", HOME=str(home), BD_DISABLE_METRICS="1", BD_DISABLE_EVENT_FLUSH="1"
    )
    return subprocess.run(
        [binary, *argv],
        cwd=cwd,
        env=env,
        timeout=12,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
