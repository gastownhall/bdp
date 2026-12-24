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
  const before = structuredClone([heads, rows]);
  const reads = [];
  const requests = [];
  const denied = new Set();
  const show = ({ id, rev, scope: remote }) => {
    if (remote != null && remote !== scope) throw new Error("foreign scope");
    reads.push(id);
    requests.push([id, rev]);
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
  function trace(action, ...expected) {
    requests.length = 0;
    reads.length = 0;
    const result = action();
    assert.deepEqual(requests, expected);
    assert.deepEqual([heads, rows], before);
    return result;
  }
  const current = ["today", undefined];
  const pinned = ["today", "a1"];
  const target = ["posts/8", "p3"];
  assert.deepEqual(
    trace(() => show(old).id, pinned),
    old,
  );
  assert.deepEqual(
    trace(() => resolve(old), pinned, target),
    { id: "posts/8", rev: "p3" },
  );
  assert.deepEqual(
    trace(() => resolve({ id: "today" }), current, ["posts/9", undefined]),
    { id: "posts/9", rev: "q1" },
  );
  assert.deepEqual(
    trace(() => resolve({ id: "posts/8" }), ["posts/8", undefined]),
    { id: "posts/8", rev: "p4" },
  );
  for (const [id, error, path] of [
    ["chain", /second alias/, ["chain", "today"]],
    ["cycle", /second alias/, ["cycle", "cycle"]],
    ["gone", /missing/, ["gone", "missing"]],
    ["unavailable", /missing/, ["unavailable", "posts/8"]],
    ["foreign", /foreign scope/, ["foreign"]],
  ]) {
    reads.length = 0;
    unchanged(() => resolve({ id }), error);
    assert.deepEqual(reads, path);
  }
  denied.add("posts/8");
  assert.deepEqual(
    trace(() => show(old).id, pinned),
    old,
  );
  trace(() => unchanged(() => resolve(old), /denied/), pinned, target);
  denied.add("today");
  trace(() => unchanged(() => resolve(old), /denied/), pinned);
  assert.deepEqual([heads, rows], before);
  denied.clear();

  function unchanged(action, error) {
    const before = structuredClone([heads, rows]);
    assert.throws(action, error);
    assert.deepEqual([heads, rows], before);
  }

  // Only the addressed row is written. Check both directions before commit.
  const writable = new Set(["shortcut", "posts/new", "new-alias"]);
  function write(id, rev, target, expected) {
    if (!writable.has(id)) throw new Error("write denied");
    if (heads.get(id) !== expected) throw new Error("stale");
    if (target) {
      if (target.id === id && target.rev == null) throw new Error("cycle");
      if (show(target).type === "Alias") throw new Error("chain");
      for (const [key, head] of heads) {
        const ref = rows.get(JSON.stringify([key, head])).body.target;
        if (ref?.id === id && ref.rev == null) throw new Error("incoming alias");
      }
    }
    add(id, rev, target);
  }
  write("posts/new", "n1");
  add("posts/next", "q1");
  write("shortcut", "s1", { id: "posts/new" });
  const remote = { id: "posts/9", scope: "https://example.org/other/" };
  for (const [id, expected] of [
    ["new-alias", undefined],
    ["shortcut", "s1"],
  ]) {
    for (const [target, error] of [
      [remote, /foreign scope/],
      [{ id: "today" }, /chain/],
      [{ id }, /cycle/],
    ]) {
      unchanged(() => write(id, "bad", target, expected), error);
    }
  }
  unchanged(() => write("posts/new", "bad", { id: "posts/9" }, "n1"), /incoming alias/);
  unchanged(() => write("posts/new", "bad", { id: "shortcut" }, "n1"), /chain/);
  write("shortcut", "s2", { id: "posts/next" }, "s1");
  assert.equal(heads.get("posts/new"), "n1");
  const resolved = resolve({ id: "shortcut" });
  assert.deepEqual(resolved, { id: "posts/next", rev: "q1" });
  const edit = () => write(resolved.id, "q2", undefined, resolved.rev);
  unchanged(edit, /write denied/);
  writable.add(resolved.id);
  edit();
  assert.equal(heads.get("posts/next"), "q2");
  assert.equal(heads.get("shortcut"), "s2");
  unchanged(edit, /stale/);
};
