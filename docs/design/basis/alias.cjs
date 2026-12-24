// Resolution is explicit. It is independent of the target operation.
const assert = require("node:assert/strict");

module.exports = (validate) => {
  const scope = "https://example.org/blog/";
  const rows = new Map();
  const heads = new Map();
  function add(id, rev, target) {
    const value = {
      id: { id, rev },
      type: target ? "Alias" : "Post",
      body: target ? { target } : {},
    };
    if (target) assert.ok(validate("Alias")(value.body));
    rows.set(JSON.stringify([id, rev]), value);
    heads.set(id, rev);
  }
  add("posts/8", "p3");
  add("posts/8", "p4");
  add("posts/9", "q1");
  add("today", "a1", { id: "posts/8", rev: "p3" });
  add("today", "a2", { id: "posts/9" });
  add("chain", "x1", { id: "today" });
  add("cycle", "c1", { id: "cycle" });
  add("gone", "g1", { id: "missing" });
  add("unavailable", "p1", { id: "posts/8", rev: "missing" });
  add("foreign", "f1", { id: "posts/8", scope: "https://example.org/other/" });
  const before = structuredClone(rows);
  const reads = [];
  const denied = new Set();
  const show = ({ id, rev, scope: remote }) => {
    if (remote != null && remote !== scope) throw new Error("foreign scope");
    reads.push(id);
    if (denied.has(id)) throw new Error("denied");
    const value = rows.get(JSON.stringify([id, rev ?? heads.get(id)]));
    if (!value) throw new Error("missing");
    return value;
  };
  function resolve(ref) {
    const source = show(ref);
    if (source.type !== "Alias") return source.id;
    const target = show(source.body.target);
    if (target.type === "Alias") throw new Error("second alias");
    return target.id;
  }
  const old = { id: "today", rev: "a1" };
  assert.deepEqual(show(old).id, old);
  assert.deepEqual(reads, ["today"]);
  assert.deepEqual(resolve(old), { id: "posts/8", rev: "p3" });
  assert.deepEqual(resolve({ id: "today" }), { id: "posts/9", rev: "q1" });
  assert.deepEqual(resolve({ id: "posts/8" }), { id: "posts/8", rev: "p4" });
  for (const [id, error, path] of [
    ["chain", /second alias/, ["chain", "today"]],
    ["cycle", /second alias/, ["cycle", "cycle"]],
    ["gone", /missing/, ["gone", "missing"]],
    ["unavailable", /missing/, ["unavailable", "posts/8"]],
    ["foreign", /foreign scope/, ["foreign"]],
  ]) {
    reads.length = 0;
    assert.throws(() => resolve({ id }), error);
    assert.deepEqual(reads, path);
  }
  denied.add("posts/8");
  assert.deepEqual(show(old).id, old);
  assert.throws(() => resolve(old), /denied/);
  assert.deepEqual(rows, before);
};
