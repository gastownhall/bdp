// Syntax checks against the actual projected descriptors, followed by a small
// semantic oracle over pre-resolved local fixtures. No service or persistence.
const assert = require("node:assert/strict");
const Ajv = require("ajv/dist/2020.js");
const doc = require(`${process.argv[2]}/schema.json`);
doc.$id = "urn:experiment:references";
const ajv = new Ajv({ strict: false, validateFormats: false });
ajv.addSchema(doc);
const check = (name) => ajv.getSchema(`${doc.$id}#/$defs/${name}`);
for (const name of Object.keys(doc.$defs)) assert.ok(check(name), name);
const schema = check("model.BeadSchema");
const positive = {
  kind: "constrained",
  base: { kind: "scalar", of: "integer" },
  predicate: {
    kind: "compare",
    op: "gt",
    left: { kind: "value" },
    right: { kind: "literal", value: 0 },
  },
};
assert.ok(schema(positive), JSON.stringify(schema.errors));
const via = {
  kind: "via",
  property: { owner: { type: "Dependency" }, path: ["source"] },
  direction: "in",
};
assert.ok(check("model.GraphExpression")(via));
assert.ok(!schema({ ...positive, predicate: via }));
assert.ok(
  !check("model.GraphExpression")({ kind: "via", edge: { type: "Blocks" }, direction: "in" }),
);
assert.ok(schema({ kind: "ref", onDelete: "cascade" }));
const valid = check("model.TypeConstraint");
const key = { kind: "unique", fields: ["source", "target"] };
const dag = {
  kind: "acyclic",
  from: "source",
  to: "target",
  types: ["Blocks", "ConditionalBlocks", "ParentChild"].map((type) => ({ type })),
};
assert.ok(valid(key) && valid(dag), JSON.stringify(valid.errors));
assert.ok(!valid({ kind: "acyclic" }));
assert.ok(!valid({ kind: "unique", fields: "source" }));

// Each input already belongs to one declaring extent. All refs are resolved.
const identity = (ref) => JSON.stringify([ref.scope ?? "local", ref.id]);
function accepts(rows, rules) {
  for (const rule of rules) {
    assert.ok(valid(rule));
    if (rule.kind === "unique") {
      const keys = rows.map((row) => JSON.stringify(rule.fields.map((f) => identity(row[f]))));
      if (new Set(keys).size !== keys.length) return false;
      continue;
    }
    const adjacency = new Map();
    for (const row of rows) {
      if (rule.types && !rule.types.some((t) => t.type === row.type)) continue;
      const src = row[rule.from ?? "owner"];
      const dst = row[rule.to];
      if (!src || !dst) continue;
      if ([src, dst].some((r) => (r.scope ?? "local") !== "local")) return false;
      const a = identity(src);
      if (!adjacency.has(a)) adjacency.set(a, []);
      adjacency.get(a).push(identity(dst));
    }
    const active = new Set(),
      done = new Set();
    const cycle = (node) => {
      if (done.has(node)) return false;
      if (active.has(node)) return true;
      active.add(node);
      if ((adjacency.get(node) ?? []).some(cycle)) return true;
      active.delete(node);
      done.add(node);
      return false;
    };
    if ([...adjacency.keys()].some(cycle)) return false;
  }
  return true;
}
const edge = (type, a, b, rev) => ({ type, source: { id: a }, target: { id: b, rev } });
const ab = edge("Blocks", "a", "b", "1");
const bc = edge("ParentChild", "b", "c");
const rules = [key, dag];
assert.ok(accepts([ab, bc, edge("WaitsFor", "c", "a")], rules));
assert.ok(!accepts([ab, bc, edge("ConditionalBlocks", "c", "a")], rules));
assert.ok(!accepts([ab, edge("WaitsFor", "a", "b", "2")], rules));
assert.ok(!accepts([edge("Blocks", "a", "a", "prior")], rules));
assert.ok(accepts([ab, { ...ab, target: { id: "b", scope: "remote" } }], [key]));
assert.ok(
  !accepts(
    [edge("Subrequirement", "a", "b"), edge("Subrequirement", "c", "b")],
    [{ kind: "unique", fields: ["target"] }],
  ),
);
assert.ok(
  !accepts([{ owner: { id: "a" }, parent: { id: "a" } }], [{ kind: "acyclic", to: "parent" }]),
);
console.log(Object.keys(doc.$defs).length, "schemas compiled, constraint examples passed");
