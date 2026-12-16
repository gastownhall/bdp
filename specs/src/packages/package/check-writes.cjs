// From the repo root, run after node docs/design/basis/check.cjs.
// Exercise the contract at the CLI boundary, after flag parsing and type lookup.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020.js");

const verbs = ["create", "update", "delete"];
const { parseArgs } = require("node:util");
const read = (file) => readFileSync(file, "utf8");
const run = (name, ...args) =>
  execFileSync("python3", ["-B", `scripts/${name}.py`, ...args], { stdio: "pipe" });

function contracts(dir) {
  const parts = [];
  const catalog = join(dir, "catalog.json");
  for (const pkg of ["package", "core"]) {
    const root = join("specs/src/packages", pkg);
    const manifest = `${pkg}.lumen.md`;
    const header = read(join(root, manifest)).split("---")[1];
    const files = [...header.matchAll(/^ {2}- ([\w-]+\.lumen\.md)$/gm)].map((m) => m[1]);
    for (const file of [...files, manifest]) {
      const input = join(dir, `${file}.lumen`);
      run("lumen-md-extract", "--attrs", "--markers", join(root, file), input);
      parts.push(read(input).replace(/^using \w+$/gm, ""));
      if (file === "core.lumen.md") run("lumen-to-callables", input, catalog);
    }
  }
  // Derive the closed argument records from the actual public signatures.
  const { callables } = JSON.parse(read(catalog));
  for (const verb of verbs) {
    const op = callables.find((v) => v.path === `core/${verb}`);
    assert.ok(op, verb);
    const fields = op.parameters.map((p) => `${p.name + (p.required ? "" : "?")}: ${p.type}`);
    parts.push(`type Args_${verb} { ${fields.join(", ")} }`);
  }
  const source = join(dir, "combined.lumen");
  const output = join(dir, "schema.json");
  writeFileSync(source, parts.join("\n"));
  run("lumen-to-jsonschema", source, output);
  const ajv = new Ajv({ strict: false, validateFormats: false });
  ajv.addSchema({ $defs: JSON.parse(read(output)).$defs }, "urn:bdp:cli");
  return (name) => {
    const validate = ajv.getSchema(`urn:bdp:cli#/$defs/${name}`);
    assert.ok(validate, name);
    return validate;
  };
}

// Input is a single resolved target. Product commands and plural writes
// require their own operation. Never turn one plural command into N requests.
function project(verb, flags, idempotencyKey) {
  const { force, dryRun, cascade, ...args } = flags;
  if (verb === "delete") {
    args.dryRun = dryRun === true || force !== true;
    args.cascade = cascade === true;
  } else {
    assert.equal(force ?? dryRun ?? cascade, undefined);
  }
  return JSON.parse(JSON.stringify({ arguments: args, idempotencyKey }));
}

// A small reference adapter for the illustrated flags, independent of
// the installed product's (different) issue/create and issue/update calls.
function command(verb, args) {
  const string = { type: "string" };
  const boolean = { type: "boolean" };
  const options = {
    create: { type: string, title: string, id: string, metadata: string },
    update: { priority: string, "unset-metadata": string, "if-revision": string },
    delete: { force: boolean, cascade: boolean, "dry-run": boolean },
  };
  const { values, positionals } = parseArgs({
    args,
    options: options[verb],
    allowPositionals: true,
  });
  assert.equal(positionals.length, verb === "create" ? 0 : 1);
  const target = { id: positionals[0] };
  if (verb === "create") {
    return project(
      verb,
      {
        scope: null,
        type: values.type,
        body: { title: values.title },
        requestedId: values.id && { kind: "exact", value: values.id },
        metadata: values.metadata && JSON.parse(values.metadata),
      },
      "retry-1",
    );
  }
  if (verb === "delete") {
    return project(
      verb,
      { target, force: values.force, cascade: values.cascade, dryRun: values["dry-run"] },
      "retry-1",
    );
  }
  const change = { target, ifRevision: values["if-revision"] };
  if (values.priority !== undefined) {
    assert.match(values.priority, /^[0-4]$/);
    change.body = { kind: "merge", value: { priority: Number(values.priority) } };
  }
  if (values["unset-metadata"] !== undefined) {
    const key = values["unset-metadata"].replaceAll("~", "~0").replaceAll("/", "~1");
    change.metadata = { kind: "jsonpatch", operations: [{ op: "remove", path: `/${key}` }] };
  }
  return project(verb, change, "retry-1");
}

function exercise(schema) {
  let count = 0;
  function check(verb, args, expected = true) {
    const wire = JSON.parse(JSON.stringify({ arguments: args, idempotencyKey: "retry-1" }));
    const input = wire.arguments;
    // The draft schema backend erases unpinned<T> and Edit<T> arguments.
    // Enforce those two additional constraints explicitly at this boundary.
    let valid = schema("Request")(wire) && schema(`Args_${verb}`)(input);
    if (valid && verb !== "create") valid = !Object.hasOwn(input.target, "rev");
    if (valid && verb === "update") {
      for (const edit of [input.body, input.metadata]) {
        if (edit && !["merge", "replace", "jsonpatch"].includes(edit.kind)) valid = false;
      }
      if (input.metadata?.kind === "replace") valid &&= schema("Metadata")(input.metadata.value);
    }
    assert.equal(valid, expected, `${verb} ${JSON.stringify(input)}`);
    count++;
  }

  const target = { id: "work/42" };
  const create = { scope: null, type: "issue/task" };
  const authority = { id: "pkg/issue", rev: "7" };
  const full = {
    ...create,
    body: { title: "A", priority: 0 },
    metadata: { source: "cli" },
    requestedId: { kind: "exact", value: target.id },
  };
  const made = command("create", [
    "--type",
    create.type,
    "--title",
    "A",
    "--id",
    target.id,
    "--metadata",
    '{"source":"cli"}',
  ]);
  assert.deepEqual(made.arguments, { ...full, body: { title: "A" } });
  check("create", made.arguments);
  const example = read(join(__dirname, "package.lumen.md")).split("### CLI examples")[1];
  const expectedUpdate = JSON.parse(example.split("```json\n")[1].split("```")[0]);
  const changed = command("update", [
    target.id,
    "--priority",
    "0",
    "--if-revision",
    "007",
    "--unset-metadata",
    "a/b",
  ]);
  assert.deepEqual(changed, expectedUpdate);
  check("update", changed.arguments);
  assert.throws(() => command("delete", [target.id, "work/43", "--force"]));
  check("create", full);
  check("create", { ...create, requestedId: { kind: "prefix", value: "work/" } });
  check("create", { ...create, idempotencyKey: "inner" }, false);
  check("create", { ...create, title: "misplaced" }, false);
  check("create", { scope: null }, false);
  check("create", { ...create, metadata: null }, false);
  for (const verb of ["create", "update"]) {
    for (const qualification of [{}, { authority: null }, { authority }]) {
      const flags = { ...(verb === "create" ? create : { target }), ...qualification };
      const wire = project(verb, flags, "retry-1");
      assert.deepEqual(wire, { arguments: flags, idempotencyKey: "retry-1" });
      check(verb, wire.arguments);
    }
  }

  const patch = {
    kind: "jsonpatch",
    operations: [
      { op: "add", path: "/a~1b", value: false },
      { op: "remove", path: "/old~0key" },
    ],
  };
  const merge = { kind: "merge", value: { priority: 1, owner: null } };
  const guard = { kind: "compare", field: ["body", "status"], op: "eq", value: "open" };
  const update = { target, body: merge, metadata: patch, ifRevision: "007", precondition: [guard] };
  assert.deepEqual(project("update", update, "retry-1").arguments, update);
  check("update", update);
  check("update", { target, body: patch, metadata: { kind: "replace", value: {} } });
  check("update", { target, type: "issue/task", upsert: true, body: merge });
  check("update", { target, body: { kind: "replace", value: null } });
  check("update", { target, metadata: { kind: "replace", value: null } }, false);
  check("update", { target, body: { kind: "merge", value: [] } }, false);
  check("update", { target, body: { kind: "unknown" } }, false);
  check("update", { target, set: {}, unset: [] }, false);
  check("update", { target, ifRevision: 7 }, false);

  for (const verb of ["update", "delete"]) {
    check(verb, { refs: [target] }, false);
    check(verb, { target: authority }, false);
  }
  for (const cascade of [false, true]) {
    for (const [flags, expected] of [
      [{}, true],
      [{ force: true }, false],
      [{ dryRun: true }, true],
      [{ force: true, dryRun: true }, true],
    ]) {
      const argv = [target.id];
      if (flags.force) argv.push("--force");
      if (flags.dryRun) argv.push("--dry-run");
      if (cascade) argv.push("--cascade");
      const wire = command("delete", argv);
      assert.deepEqual(wire.arguments, { target, cascade, dryRun: expected });
      check("delete", wire.arguments);
    }
  }
  check("delete", { target, force: true }, false);
  check("delete", { target, ifRevision: "007", precondition: [guard], dryRun: true });
  const receipt = { affected: [target], cascadeRequired: false, dryRun: true };
  assert.ok(schema("DeleteResult")(receipt));
  assert.ok(!schema("DeleteResult")([{ ref: target, status: "would-delete" }]));
  console.log(`${count} CLI argument cases and both delete receipt shapes checked`);
}

const dir = mkdtempSync(join(tmpdir(), "package-writes-"));
try {
  exercise(contracts(dir));
} finally {
  rmSync(dir, { recursive: true, force: true });
}
