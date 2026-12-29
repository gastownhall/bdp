#!/usr/bin/env bash
# Installed SDK smoke and current synthetic peer controls, no historical checkout.
set -eu
cd "$(dirname "$0")/.."
out=${1:-$(mktemp -d)}
mkdir -p "$out/run"
bdp-python --help > "$out/run/help.txt"
./bdp-conformance client --inventory --seed 812 > "$out/run/inventory.json"
(cd conformance/v3/client && python -B -m unittest -v witness.test_qualify witness.test_generated) > "$out/run/controls.log" 2>&1 || {
  cat "$out/run/controls.log"
  exit 1
}
cat "$out/run/controls.log"
