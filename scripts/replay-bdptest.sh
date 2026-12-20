#!/usr/bin/env bash
# Replay the frozen bdptest cases with their original v0.1 dependencies.
# Keep the temporary repository isolated from local builds and product data.
set -euo pipefail
cd "$(dirname "$0")/.."
pin=f08e13b474abb4eeb5da9989e4cec24809aa7ae3
if ! git cat-file -e "$pin^{commit}" 2>/dev/null; then
  echo "The pinned v0.1 harness is missing. Fetch history for $pin first." >&2
  exit 1
fi
# Select only an exact original filename, including the four Git-only cases.
if (( $# )); then
  if (( $# != 1 )) || [[ ! "$1" =~ ^[a-z0-9-]+\.test\.ts$ ]] ||
    ! git cat-file -e "$pin:apps/bdptest/src/$1" 2>/dev/null; then
    echo "Usage: bash scripts/replay-bdptest.sh [NAME.test.ts]" >&2
    exit 2
  fi
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# These tests check Git identity and cleanliness in the installed fixture.
git init -q "$work"
git -C "$work" fetch -q --depth=1 "$PWD" "$pin"
git -C "$work" checkout --detach -q "$pin"
# Never substitute the historical test for a different remaining case.
for file in apps/bdptest/src/*.test.ts; do
  cmp "$file" "$work/$file"
done
cd "$work"
pnpm install --frozen-lockfile
pnpm build
export BDP_SPEC_REVISION
BDP_SPEC_REVISION=$(node scripts/canonical-spec-revision.mjs)
if [[ $# -eq 1 ]]; then
  pnpm exec vitest run "apps/bdptest/src/$1"
else
  pnpm exec vitest run apps/bdptest/src
fi
