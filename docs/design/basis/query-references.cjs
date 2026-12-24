// Protocol §1.2 [ref-local-text]. The binding supplies the resolved type
// and separates array elements before this example binds individual values.
const assert = require("node:assert/strict");

module.exports = (protocol, validate) => {
  const rule = protocol.split("###### [ref-local-text]")[1].split("\n## ")[0];
  const invalid = [400, "invalid-parameter"];
  function bind(type, raw) {
    let value;
    try {
      value = decodeURIComponent(raw.replaceAll("+", " "));
    } catch {
      return invalid;
    }
    if (type === "string") return value;
    const at = value.indexOf("@");
    const id = at < 0 ? value : value.slice(0, at);
    if (id.split("/").some((part) => ["", ".", "..", "-"].includes(part))) return invalid;
    const ref = at < 0 ? { id } : { id, rev: value.slice(at + 1) };
    return validate(type)(ref) ? ref : invalid;
  }

  const types = { source: "ref", target: "ref", label: "string" };
  const query = rule.match(/`\?([^`]+)`/)[1];
  const args = Object.fromEntries(
    query.split("&").map((pair) => {
      const [, key, raw] = pair.match(/^([^=]+)=(.*)$/);
      return [key, bind(types[key], raw)];
    }),
  );
  assert.deepEqual(args, JSON.parse(rule.split("```json\n")[1].split("```")[0]));
  const [, raw, result] = rule.match(/`target=([^`]+)` binds\s+`([^`]+)`/);
  assert.deepEqual(bind("ref", raw), JSON.parse(result));
  assert.equal(bind("string", "issues/42@r7"), "issues/42@r7");
  const encoded = "x%2F%252D%40r+1%2B%40a%252B";
  assert.deepEqual(bind("pinned", encoded), { id: "x/%2D", rev: "r 1+@a%2B" });
  assert.equal(bind("string", encoded), "x/%2D@r 1+@a%2B");
  assert.deepEqual(bind("pinned", "x@r%2540%40b"), { id: "x", rev: "r%40@b" });
  assert.deepEqual(bind("pinned", "x@"), { id: "x", rev: "" });
  assert.deepEqual(bind("unpinned", "x%2540y"), { id: "x%40y" });
  assert.deepEqual(bind("unpinned", "x@r"), invalid);
  assert.deepEqual(bind("pinned", "x"), invalid);
  for (const bad of [
    "",
    "@r",
    "x/",
    "x//y",
    "x/.",
    "x/%2e./y",
    "x/%2D",
    "x%",
    "//remote/x",
    "%2F%2Fr%2Fx@r",
  ])
    assert.deepEqual(bind("ref", bad), invalid, bad);

  function array(values) {
    const refs = values.map((raw) => bind("ref", raw));
    return refs.includes(invalid) ? invalid : refs;
  }
  assert.deepEqual(array(["x", "y%40r@2", "x"]), [
    { id: "x" },
    { id: "y", rev: "r@2" },
    { id: "x" },
  ]);
  assert.deepEqual(array(["x", "//remote/y"]), invalid);
};
