// The RC7 fixture has seven operations. Check the exact additional declarations
// before replaying its original surface. The current gates consume all twelve
// directly, including Changes as a stream and Invoke as target dispatch.
const assert = require("node:assert/strict");

module.exports = function finiteCore(source) {
  const expected = [
    "readonly operation types() -> seq<rep<GraphType>>",
    "readonly operation operations() -> seq<rep<Operation>>",
    "readonly operation revisions(target: unpinned<any>, after?: Cursor, limit?: integer) -> seq<Resource>",
    "readonly operation changes(epoch?: Epoch, after?: Ordinal, limit?: integer) -> stream<ChangeEvent>",
    "operation invoke(target: unpinned<Operation>, request: Request) -> Reply",
  ];
  const added =
    /^((?:\/\/\/ .*\n)*)((?:readonly )?operation (types|operations|revisions|changes|invoke)\([^)]*\) -> .+)$/gm;
  const rows = [...source.matchAll(added)];
  assert.deepEqual(
    rows.map((row) =>
      row[2]
        .replace(/^ +\/\/\/ description: .+\n/gm, "")
        .replace(/\(\s+/g, "(")
        .replace(/,\s+/g, ", "),
    ),
    expected,
  );
  for (const [, comments, , name] of rows) {
    assert.ok(comments.split("\n").includes(`/// bdp.path: core/${name}`));
  }
  return source.replace(added, "").replace(/\bseq<(ProjectedResource|ExportRecord)>/g, "[$1]");
};
