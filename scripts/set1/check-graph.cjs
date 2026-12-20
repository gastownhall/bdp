// Run with the output directory of rc7.py to check the projected wire independently.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020");
const ajv = new Ajv({ strict: false, validateFormats: false });
ajv.addSchema(JSON.parse(readFileSync(join(process.argv[2], "set1.schema.json"))), "urn:bdp:g");
const valid = (name) => ajv.getSchema(`urn:bdp:g#/$defs/stdlib.${name}`);
const root = { resource: { id: "a" }, depth: 0 };
const representation = { id: root.resource, type: "item", body: { title: "A" } };
assert.ok(valid("GraphNode")(root));
assert.ok(valid("GraphNode")({ ...root, representation }));
assert.ok(!valid("GraphNode")({ ...root, representation: { body: {} } }));
assert.ok(valid("GraphLimits")({ maxNodes: 0, maxEdges: 1 }));
assert.ok(!valid("GraphLimits")({ maxNodes: -1 }));
assert.ok(!valid("GraphLimits")({ maxEdges: 1.5 }));
assert.ok(valid("graph.arguments")({ roots: [root.resource], direction: "both", depth: 1 }));
assert.ok(!valid("Subgraph")({ nodes: [root], edges: [], continuation: "more" }));
const request = { roots: [root.resource], select: { include: ["/body/title"] } };
const accepts = valid("graph.arguments");
assert.ok(accepts(request));
assert.ok(accepts({ ...request, rootSelect: {}, neighborSelect: { omit: ["/body/detail"] } }));
for (const name of ["rootSelect", "neighborSelect"]) {
  assert.ok(accepts({ roots: request.roots, [name]: {} }));
  assert.ok(!accepts({ ...request, [name]: null }));
  assert.ok(!accepts({ ...request, [name]: { include: "title" } }));
}
