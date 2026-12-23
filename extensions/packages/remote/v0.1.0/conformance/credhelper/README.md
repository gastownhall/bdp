# Upstream credential messages

The 83 examples in this directory are byte-for-byte copies of
[Beads #8839 at fac8f9107897d8bd51cd23bc1197f2767b5c70a8](https://github.com/gastownhall/beads/tree/fac8f9107897d8bd51cd23bc1197f2767b5c70a8/internal/creds/testdata/credhelper)
under the [upstream MIT license](LICENSE). The added .fixture suffix
preserves deliberately invalid JSON, duplicate names, a byte-order mark
and invalid UTF-8 through formatting checks. Never execute these inputs.

The checker verifies each decision and one digest over the entire corpus.
For each file in relative path order, append its original UTF-8 relative
path with slash separators, a zero byte and the binary SHA-256 of the
original bytes. Compute SHA-256 over that concatenation. Updates require
reviewing the upstream commit, examples, license and pinned digest together.
To compare an upstream checkout, pass its original directory to
`python3 scripts/check-credential-helper.py --fixtures`.
