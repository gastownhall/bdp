// Run from the repository root. Optional output is a fresh, offline schema file.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020.js");
const source = join(__dirname, "../../specs/src/packages/operation");
const dir = fs.mkdtempSync(join(tmpdir(), "operation-"));
const read = (p) => fs.readFileSync(p, "utf8");
const run = (tool, ...args) => execFileSync("python3", ["-B", `scripts/${tool}.py`, ...args]);
function extract(file) {
  const input = join(dir, file.split("/").pop().slice(0, -3));
  run("lumen-md-extract", "--attrs", "--markers", file, input);
  return input;
}

function compile() {
  const base = join(source, "../model");
  const manifest = read(join(base, "model.lumen.md")).split("---\n")[1];
  const files = Array.from(manifest.matchAll(/^ {2}- (\w+\.lumen\.md)$/gm), (m) => m[1]);
  assert.ok(files.includes("values.lumen.md"));
  const sources = [...files, "model.lumen.md"].map((f) => read(extract(join(base, f))));
  const input = extract(join(source, "operation.lumen.md"));
  const catalog = join(dir, "catalog.json");
  run("lumen-to-callables", input, catalog);
  const { callables } = JSON.parse(read(catalog));
  assert.deepEqual(
    callables.map((op) => op.path).sort(),
    ["cond", "eval", "exec", "lambda", "map"].map((op) => `operation/${op}`),
  );
  // The legacy extractor lowers ref<T> directly to Model.ResourceRef.
  // Verify the imported Core alias before relying on that equivalence.
  assert.match(
    read(extract(join(source, "../core/wire.lumen.md"))),
    /^type ref<T> is ResourceRef$/m,
  );
  assert.match(read(join(source, "operation.lumen.md")), /^using model\nusing core$/m);
  sources.push(read(input));
  const signatures = {
    eval: ["expr", "args?"],
    exec: ["body", "args?"],
    lambda: ["signature", "body"],
    cond: ["test", "then", "else?", "args?"],
    map: ["items", "apply", "item?", "args?"],
  };
  for (const op of callables) {
    const name = op.operation;
    assert.deepEqual(
      op.parameters.map((p) => p.name + (p.required ? "" : "?")),
      signatures[name],
    );
    assert.equal(op.safe, name === "eval");
    const fields = op.parameters.map((p) => `${p.name + (p.required ? "" : "?")}: ${p.type}`);
    sources.push(`type Args_${name} { ${fields.join(", ")} }`);
    sources.push(`type Success_${name} is ${op.returns}`);
  }
  const combined = join(dir, "combined.lumen");
  const out = join(dir, "schema.json");
  fs.writeFileSync(combined, sources.join("\n"));
  run("lumen-to-jsonschema", combined, out);
  const defs = JSON.parse(read(out)).$defs;
  assert.doesNotMatch(JSON.stringify(defs), /UNLOWERED:/);
  // The release generator folds camel-case tags and erases typed open
  // fields. Restore only the draft's explicit spellings and value types.
  const arms = Object.fromEntries(
    defs.Expression.oneOf.map((arm) => [arm.properties.kind.const, arm.properties]),
  );
  for (const tag of ["bindingRef", "lessThan"]) {
    const folded = tag.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`);
    (arms[tag] ?? arms[folded]).kind.const = tag;
  }
  const child = { $ref: "#/$defs/Expression" };
  for (const map of [
    arms.record.fields,
    arms.call.arguments,
    defs.CallExpression.properties.arguments,
  ]) {
    assert.ok(map.additionalProperties);
    map.additionalProperties = child;
  }
  defs.Bindings.propertyNames = { $ref: "#/$defs/LocalName" };
  return { $schema: "https://json-schema.org/draft/2020-12/schema", $defs: defs };
}

function check(bundle) {
  const examples = read(join(source, "examples.lumen.md"));
  const inputs = new Map();
  for (const [, name, sample] of examples.matchAll(/^## (\w+)\n[^#]*?```json\n([\s\S]*?)\n```/gm)) {
    inputs.set(name, JSON.parse(sample));
  }
  assert.equal(inputs.size, 5);
  const ajv = new Ajv({ strict: false, validateFormats: false });
  ajv.addSchema(bundle, "urn:bdp:operation");
  for (const key of Object.keys(bundle.$defs)) {
    assert.ok(ajv.getSchema(`urn:bdp:operation#/$defs/${key}`), key);
  }
  const validate = (name, value, valid = true) => {
    const test = ajv.getSchema(`urn:bdp:operation#/$defs/${name}`);
    assert.equal(test(value), valid, `${name} ${JSON.stringify(test.errors)}`);
  };
  for (const [name, input] of inputs) {
    validate(`Args_${name}`, input);
    validate(`Args_${name}`, { ...input, scope: null }, false);
    validate(`Args_${name}`, {}, false);
  }
  validate("Success_eval", false);
  validate("Success_exec", { seen: [false, null] });
  validate("Success_lambda", { id: "transient/17" });
  validate("Success_cond", null);
  validate("Success_map", inputs.get("map").items.value);
  validate("Success_map", null, false);
  validate("Args_lambda", { signature: {}, body: { kind: "block", body: { steps: [] } } });
  validate("Args_lambda", { ...inputs.get("lambda"), memberName: "publish" }, false);
  validate("Args_map", {
    ...inputs.get("map"),
    apply: { kind: "operation", op: { id: "local/f" } },
  });
  validate("Args_map", { ...inputs.get("map"), item: "1" }, false);
  // Caller provenance belongs to the outer request, never a nested operation.
  const request = {
    arguments: {
      body: {
        steps: [
          {
            call: {
              op: { id: "work/close" },
              arguments: { issue: { kind: "literal", value: { id: "work/42" } } },
            },
          },
        ],
      },
    },
    provenance: { message: "Cleaning up backlog" },
  };
  const { message } = request.provenance;
  validate("Args_exec", request.arguments);
  validate("Args_exec", { ...request.arguments, message }, false);
  validate("Args_exec", { ...request.arguments, provenance: request.provenance }, false);
  const step = request.arguments.body.steps[0].call;
  assert.deepEqual(Object.keys(step.arguments), ["issue"]);
  validate("CallExpression", { ...step, message }, false);
  validate("Args_exec", { body: { steps: [], result: null } }, false);
  validate("Expression", { kind: "binding-ref", name: "x" }, false);
  validate("Expression", { kind: "bindingRef", name: "x", path: [0] }, false);
  validate("Expression", { kind: "record", fields: { x: false } }, false);
  validate("Expression", { kind: "call", op: { id: "f" }, arguments: { x: false } }, false);
  validate("CallExpression", { op: { id: "f" }, arguments: { x: null } }, false);
  validate("Expression", { kind: "literal", value: { kind: "bindingRef" } });
  validate("Args_lambda", { ...inputs.get("lambda"), memberName: "publish" }, false);
  validate("Args_lambda", { ...inputs.get("lambda"), packageAuthority: { id: "x" } }, false);
  validate("Args_lambda", { ...inputs.get("lambda"), body: inputs.get("map").apply });
  validate("Args_cond", { ...inputs.get("cond"), test: false }, false);
  validate("Args_map", { ...inputs.get("map"), items: [] }, false);
  validate("Args_eval", { ...inputs.get("eval"), args: { "not a name": true } }, false);
  console.log(
    "operation passed five named input and result pairs, examples and structural controls",
  );
}
try {
  const bundle = compile();
  check(bundle);
  if (process.argv[2])
    fs.writeFileSync(process.argv[2], `${JSON.stringify(bundle, null, 2)}\n`, { flag: "wx" });
} finally {
  fs.rmSync(dir, { recursive: true, force: true });
}
