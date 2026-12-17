// Offline contract checks for the review bundle. No network or live handlers.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020.js");
const bytes = name => readFileSync(join(process.argv[2], name));
const digest = data => createHash("sha256").update(data).digest("hex");
const manifest = JSON.parse(bytes("manifest.json"));
assert.equal(digest(readFileSync(join(__dirname, manifest.source))), manifest.authority.rev);
for (const [name, hash] of Object.entries(manifest.sha256)) assert.equal(digest(bytes(name)), hash);

const doc = JSON.parse(bytes("schema.json"));
const ops = JSON.parse(bytes("operations.json"));
const ajv = new Ajv({ strict: false, validateFormats: false });
ajv.addSchema(doc, "bundle");
const bodies = JSON.parse(bytes("operation-bodies.json"));
const model = ajv.compile(JSON.parse(bytes("operation-model.json")));
assert.equal(Object.keys(bodies).length, Object.keys(ops).length);
const validators = new Map();
for (const name of Object.keys(doc.$defs)) {
  const ref = "#/$defs/" + name;
  validators.set(ref, ajv.compile({ $ref: "bundle" + ref }));
}
const event = { id: "ev-1", issue_id: "bd-1", kind: "commit", source: "hook",
  created_at: "2026-12-17T12:00:00Z", ref: "abc" };
const record = { issue: "bd-1", kind: "commit", source: "hook", ref: "abc" };
const receipt = { id: "ev-1", inserted: true, issue_id: "bd-1", kind: "commit" };
const rows = { rows_corrected: 1, rows_abstained: 0 };
const emptyStats = { pulled: 0, pushed: 0, created: 0, updated: 0, skipped: 0, errors: 0, conflicts: 0 };
const examples = {
  "mergeSlot/acquire": [[{}, { holder: "worker", wait: false }], [{ wait: "false" }],
    [{ id: "bd-merge-slot", acquired: false, holder: "other", waiting: true, position: 2 }],
    [{ id: "bd-merge-slot", acquired: false }]],
  "todo/done": [[{ ids: ["a", "b"] }], [{ ids: "a" }, { ids: [] }],
    [{ closed: ["a", "b"], reason: "completed" }], [{ closed: "a" }]],
  "admin/compact": [[{ id: "bd-1", apply: true, summaryText: "result" }], [{ summary: "/tmp/file" }],
    [{ success: true, issue_id: "bd-1", saved_bytes: 100 }], [{ success: 1 }]],
  "human/respond": [[{ issueId: "bd-1", response: "yes" }], [{ issueId: "bd-1", file: "/tmp/file" }],
    [null], ["yes"]],
  "synchronization/linear/sync": [[{ updateRefs: false, team: ["BDP"], dryRun: true }], [{ team: "BDP" }],
    [{ success: true, stats: emptyStats }, { is_fresh: true, skipped: true }], [{ success: true }]],
  "synchronization/github/pull": [[{}, { refs: ["1", "2"] }], [{ token: "secret" }], [{ success: true, stats: emptyStats }], [null]],
  "events/prune": [[{ before: 1 }], [{ before: 0 }, { before: 0.5 }, {}], [{ pruned: 0 }], [{ pruned: -1 }]],
  "federation/addPeer": [[{ name: "p", url: "https://example.invalid" }],
    [{ name: "p", url: "https://example.invalid", password: "secret" }],
    [{ added: "p", url: "https://example.invalid", has_auth: false, sovereignty: "local" }], [{}]],
  "state/list": [[{ issueId: "bd-1" }], [{}], [{ issue_id: "bd-1", states: { key: "set" } }],
    [{ issue_id: "bd-1", states: { count: 2 } }]],
  "migrate/issues": [[{ fromRepo: "a", toRepo: "b", id: ["x"], dryRun: true }],
    [{ fromRepo: "a", toRepo: "b", idsFile: "/tmp/file" }, { fromRepo: "a" }], [{ message: "No matches" }], [{}]],
  "provenance/byRef": [[{ ref: "abc" }], [{}], [[], [event]], [null, [record]]],
  "provenance/log": [[{ issue: "bd-1", kind: "commit" }], [{ kind: "commit" }], [[], [event]], [event]],
  "provenance/record": [[record, { ...record, payload: "{}" }],
    [{ ...record, kind: "other" }, { ...record, refKind: "unknown" }, { ...record, payload: {} }],
    [receipt, { ...receipt, inserted: false }], [event, { ...receipt, inserted: 1 }]],
  orphans: [[{}, { label: ["x"], labelAny: ["y"], details: true }],
    [{ fix: true }, { label: "x" }], [[], [{ issue_id: "bd-1", title: "T", status: "open" }]], [[{}]]],
  recomputeBlocked: [[{}], [{ force: true }], [rows, { ...rows, rows_corrected: 0, maintained_by: "server" }],
    [{ ...rows, rows_corrected: -1 }, { ...rows, rows_abstained: 0.5 }]],
};
assert.equal(Object.keys(ops).length, 119);
let cases = 0;
for (const [name, [args, badArgs, results, badResults]] of Object.entries(examples)) {
  const op = ops["beads-oss/" + name];
  assert.equal(op.memberName, name);
  assert.deepEqual(op.packageAuthority, manifest.authority);
  assert.equal(op.transport, "Call");
  assert.equal(op.memberPointer, "/body/members/" + name.replaceAll("/", "~1"));
  for (const [key, expected, values] of [
    ["arguments", true, args], ["arguments", false, [...badArgs, { ...args[0], scope: null }]],
    ["success", true, results], ["success", false, badResults],
  ]) {
    for (const value of values) {
      const validate = validators.get(op[key]);
      assert.equal(validate(value), expected, name + " " + key + " " + JSON.stringify(value));
      cases++;
    }
  }
}
// Generated structural probes exercise every declaration, independent of the
// selected native examples above. They say nothing about provider behavior.
function example(node, full = false) {
  if (node.$ref) return example(doc.$defs[node.$ref.slice("#/$defs/".length)], full);
  if ("const" in node) return node.const;
  if (node.anyOf) return example(node.anyOf[0], full);
  switch (node.type) {
    case "object": {
      const keys = full ? Object.keys(node.properties ?? {}) : (node.required ?? []);
      return Object.fromEntries(keys.map(k => [k, example(node.properties[k], full)]));
    }
    case "array": return [example(node.items, full)];
    case "string": return node.format === "date-time" ? event.created_at : "abc";
    case "number": return 1;
    case "boolean": return false;
    case "null": return null;
    default: throw new Error("unsupported example type " + JSON.stringify(node));
  }
}

let probes = 0;
let parameters = 0;
const commands = new Set();
function inline(shape) {
  assert.equal(shape.kind, "json-type");
  assert.equal(shape.jsonSchema.kind, "inline");
  const schema = JSON.parse(shape.jsonSchema.text);
  const { $defs, ...base } = schema;
  for (const [key, value] of Object.entries($defs ?? {})) assert.deepEqual(value, doc.$defs[key]);
  return { validate: ajv.compile(schema), base };
}
for (const [path, op] of Object.entries(ops)) {
  assert.equal(path, "beads-oss/" + op.memberName);
  assert.deepEqual(op.packageAuthority, manifest.authority);
  assert.equal(op.transport, "Call");
  assert.deepEqual(op.responseFormat, ["json"]);
  assert.equal(op.memberPointer, "/body/members/" + op.memberName.replaceAll("/", "~1"));
  const schema = ref => doc.$defs[ref.slice("#/$defs/".length)];
  const args = schema(op.arguments);
  const { body, metadata } = bodies[op.memberName];
  assert.equal(model(body), true, path + " " + JSON.stringify(model.errors));
  assert.equal(body.memberName, op.memberName);
  assert.deepEqual(body.packageAuthority, op.packageAuthority);
  assert.deepEqual(body.responseFormat, op.responseFormat);
  const command = metadata.extern.cli.name;
  assert.ok(command && !commands.has(command), path);
  commands.add(command);
  const signature = body.signature;
  assert.deepEqual(signature.parameters.map(p => p.name), Object.keys(args.properties));
  for (const param of signature.parameters) {
    parameters++;
    const { validate, base } = inline(param.type);
    assert.deepEqual(base, args.properties[param.name]);
    assert.equal(param.required, (args.required ?? []).includes(param.name));
    const hints = param.metadata?.extern.cli;
    if (hints && Object.hasOwn(hints, "default")) {
      assert.equal(validate(hints.default), true, path + " invalid default for " + param.name);
    }
  }
  const result = inline(signature.success);
  assert.deepEqual(result.base, { $ref: op.success });
  assert.equal(args.additionalProperties, false);
  assert.equal(args.type, "object");
  for (const field of ["scope", "argv", "password", "token"]) assert.ok(!(field in args.properties));
  function probe(ref, value, expected) {
    const validate = validators.get(ref);
    assert.equal(validate(value), expected, path + " " + ref + " " + JSON.stringify(validate.errors));
    probes++;
  }
  const required = example(args);
  const full = example(args, true);
  probe(op.arguments, required, true);
  probe(op.arguments, full, true);
  probe(op.arguments, { ...full, scope: null }, false);
  probe(op.arguments, { ...full, argv: [] }, false);
  for (const key of args.required ?? []) {
    const changed = { ...required };
    delete changed[key];
    probe(op.arguments, changed, false);
  }
  for (const key of Object.keys(args.properties)) probe(op.arguments, { ...full, [key]: null }, false);
  assert.equal(result.validate(example(schema(op.success), true)), true, path);
  probe(op.success, example(schema(op.success)), true);
  probe(op.success, example(schema(op.success), true), true);
}
console.log(parameters, "named parameters,", validators.size, "schemas,", cases, "examples,", probes, "structural probes across", Object.keys(ops).length, "members");
