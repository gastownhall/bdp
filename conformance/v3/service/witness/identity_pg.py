"""Disposable launcher for portable identity cases. No private database reads."""

import json
import os
import sys
import tempfile
from pathlib import Path

from .frozen import digest
from .identity_cases import exercise
from .operation_probe import postgres
from .rc6_reads import run as verify
from .service_cases import require
from .service_smoke import launch

SHA = "42d2e7a4eb6a57961a711d26b455031663d21b6bd534bd98528a773b0fec4407"
SOURCE = "cf0726f5e5c4e9419cd41555df39a68c193fbb0a"


def run(binary, folder):
    require(digest(Path(binary).read_bytes()) == SHA, "binary")
    lock = verify(folder)
    require(
        lock["manifest"]
        == "ffe88c925bb27c6fea20246383f27ad609c5f91cc6bb3601a130467fcef00679",
        "manifest",
    )
    with (
        tempfile.TemporaryDirectory() as home,
        postgres() as db,
        launch(
            [binary, "--scope", "rust:pg:" + db, "serve", "--rc6", "--bind"],
            home,
            {"HOME": home, "PATH": os.environ["PATH"]},
        ) as port,
    ):
        result = exercise(port)
    print(
        json.dumps(
            dict(
                binary=SHA,
                provider=SOURCE,
                spec=lock["source"],
                wire=lock["wireAuthority"],
                manifest=lock["manifest"],
                **result,
            ),
            indent=2,
        )
    )
    return int(not all(result["checks"].values()))


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
