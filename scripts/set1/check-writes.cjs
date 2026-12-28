// From the repo root, run after node docs/design/basis/check.cjs.
// Exercise the contract at the CLI boundary, after flag parsing and type lookup.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const Ajv = require("ajv/dist/2020.js");

const { createHash } = require("node:crypto");
const verbs = ["show", "list", "create", "update", "delete", "export", "import"];
const hash = (bytes) => createHash("sha256").update(bytes).digest("hex");
const json = (value) => `${JSON.stringify(value, null, 2)}\n`;
const { parseArgs } = require("node:util");
const read = (file) => readFileSync(file, "utf8");
const run = (name, ...args) =>
  execFileSync("python3", ["-B", `scripts/${name}.py`, ...args], { stdio: "pipe" });

// Strict subset for these two manifests. Reject unrecognized composition
// rather than quietly dropping a dependency or a listed source.
function inputs(pkg) {
  const root = join("specs/src/packages", pkg);
  const manifest = `${pkg}.lumen.md`;
  const header = read(join(root, manifest)).split("---\n", 2)[1];
  const prefix =
    "distribution: BDP\n" +
    (pkg === "core" ? "status: candidate\n" : "status: draft\n") +
    "implementation: partial\n" +
    "package: " +
    pkg +
    "\nversion: 0.2.3\n" +
    (pkg === "core" ? 'imports:\n  model: "^0.2"\n' : "") +
    "files:\n";
  assert.ok(header.startsWith(prefix), `review split manifest ${pkg}`);
  const listed = header
    .slice(prefix.length)
    .trimEnd()
    .split("\n")
    .map((line) => {
      assert.match(line, /^ {2}- [\w-]+\.lumen\.md$/);
      return line.slice(4);
    });
  const names = [...listed, manifest];
  assert.equal(new Set(names).size, names.length);
  return names.map((name) => join(root, name));
}

// Exercise the real bundle linker against the draft vocabulary. Give it a
// private repository layout so it cannot replace release artifacts.
function checkDownstream(dir, combined) {
  for (const path of ["scripts", "specs/src/packages"]) {
    cpSync(path, join(dir, path), { recursive: true });
  }
  const generated = join(dir, "specs/generated");
  mkdirSync(generated);
  // Only the legacy Issue and Memory sources still import rel. Supply the
  // frozen declaration in this disposable linker input, never in Set 1.
  const legacy = read("specs/generated/core.lumen").match(/^type rel<.*$/gm);
  assert.equal(legacy.length, 1);
  assert.doesNotMatch(combined, /^type rel</m);
  writeFileSync(join(generated, "core.lumen"), combined + "\n" + legacy[0] + "\n");
  const log = execFileSync("python3", ["-B", "scripts/generate-schema-bundles.py"], {
    cwd: dir,
    env: { ...process.env, TMPDIR: dir },
    encoding: "utf8",
  });
  assert.doesNotMatch(log, /DANGLING/);
  const schemas = join(generated, "schema");
  const load = (name) => JSON.parse(read(join(schemas, `${name}.schema.json`))).$defs;
  const published = JSON.parse(read("specs/generated/schema/core.schema.json")).$defs;
  assert.deepEqual(load("core").Duration, published.Duration);
  assert.equal(load("issue").Gate.properties.timeout.$ref, "core.schema.json#/$defs/Duration");
  execFileSync(process.execPath, ["scripts/compile-generated-schemas.mjs", schemas], {
    stdio: "inherit",
  });
}

function contracts(dir, downstream) {
  const parts = [];
  const catalog = join(dir, "catalog.json");
  const sources = [...inputs("model"), ...inputs("core")];
  const declarations = new Set();
  // Never stamp this fixture authority onto different contract inputs.
  const sourceDigest = "3389e68d3af3cb205caf3dc934db1f0a7231c16760bf76bf11b636662b6bbcc4";
  const packageAuthority = `urn:bdp:rc7:${sourceDigest}:core`;
  const sourceHashes = sources.map((path) => ({ path, sha256: hash(read(path)) }));
  assert.equal(
    hash(JSON.stringify(sourceHashes.map((entry) => entry.sha256))),
    sourceDigest,
    "review fixture revision against changed sources",
  );
  const attributes = new Map();
  for (const [index, file] of sources.entries()) {
    const input = join(dir, `${index}.lumen`);
    run("lumen-md-extract", "--attrs", "--markers", file, input);
    const plain = read(input).replace(/^using model$/gm, "");
    assert.doesNotMatch(plain, /^using /m);
    for (const [, name] of plain.matchAll(/^type (\w+)/gm)) {
      assert.ok(!declarations.has(name), `duplicate type ${name}`);
      declarations.add(name);
    }
    parts.push(plain);
    if (file.endsWith("/core.lumen.md")) {
      // The frozen catalog reader does not project draft attributes.
      for (const [, comments, name] of plain.matchAll(
        /^((?:\/\/\/ .*\n)*)(?:fn|(?:readonly )?operation) (\w+)\(/gm,
      )) {
        const hints = {};
        for (const [, key, value] of comments.matchAll(/^\/\/\/ extern\.bdp\.(\w+): (.+)$/gm)) {
          assert.ok(["limits"].includes(key), key);
          assert.ok(!Object.hasOwn(hints, key), key);
          hints[key] = value.trim();
        }
        attributes.set(name, hints);
      }
      writeFileSync(input, require("./finite-core.cjs")(read(input)));
      run("lumen-to-callables", input, catalog);
    }
  }
  if (downstream) checkDownstream(dir, parts.join("\n"));
  // Derive the closed argument records from the actual public signatures.
  const { callables } = JSON.parse(read(catalog));
  assert.deepEqual(callables.map((op) => op.path).sort(), verbs.map((v) => `core/${v}`).sort());
  const operations = {};
  for (const verb of verbs) {
    const op = callables.find((v) => v.path === `core/${verb}`);
    assert.ok(op, verb);
    const fields = op.parameters.map((p) => `${p.name + (p.required ? "" : "?")}: ${p.type}`);
    parts.push(`type Args_${verb} { ${fields.join(", ")} }`);
    parts.push(`type Success_${verb} is ${op.returns}`);
    const hints = attributes.get(verb);
    assert.ok(hints && !op.parameters.some((p) => p.name === "scope"), verb);
    if (hints.limits) assert.ok(declarations.has(hints.limits), hints.limits);
    operations[op.path] = {
      transport: { show: "GET", export: "GET", import: "POST" }[verb] ?? "Call",
      responseFormat: {
        show: ["markdown", "json"],
        export: ["jsonl"],
        import: ["json"],
        list: ["json", "markdown", "jsonl", "sse"],
      }[verb] ?? ["json", "markdown"],
      ...(verb === "import" ? { requestFormat: ["jsonl"] } : {}),
      ...(hints.limits ? { limits: `#/$defs/${hints.limits}` } : {}),
      arguments: `#/$defs/Args_${verb}`,
      success: `#/$defs/Success_${verb}`,
      parameters: op.parameters,
      returns: op.returns,
    };
  }
  const source = join(dir, "combined.lumen");
  const output = join(dir, "schema.json");
  writeFileSync(source, parts.join("\n"));
  // Replay the RC7 split fixture's Boolean rest encoding only. It already
  // uses concrete record closure, so --legacy-inherit-rest would change it.
  run("lumen-to-jsonschema", source, output, "--legacy-untyped-rest");
  const ajv = new Ajv({ strict: false, validateFormats: false });
  const defs = JSON.parse(read(output)).$defs;
  assert.doesNotMatch(JSON.stringify(defs), /UNLOWERED:/);
  // Format is annotation-only for many 2020-12 consumers. Keep the "uri"
  // scope sentinel disjoint from absolute URIs even without format checks.
  assert.equal(defs.AbsoluteUri.format, "uri");
  defs.AbsoluteUri.pattern = "^[A-Za-z][A-Za-z0-9+.-]*:";
  // Preserve these constraints on the emitted inputs even for clients
  // without our CLI. The generic release backend erases the arguments.
  for (const verb of ["update", "delete"]) {
    const fields = defs[`Args_${verb}`].properties;
    assert.equal(
      operations[`core/${verb}`].parameters.find((p) => p.name === "target").type,
      "unpinned<any>",
    );
    fields.target = { $ref: "#/$defs/unpinned" };
  }
  const edits = defs.Args_update.properties;
  for (const [field, arg] of [
    ["body", "any"],
    ["metadata", "Metadata"],
  ]) {
    assert.equal(
      operations["core/update"].parameters.find((p) => p.name === field).type,
      `Edit<${arg}>`,
    );
    const edit = structuredClone(defs.Edit);
    // Keep open decoding in Edit, but reject unsupported commands before sending.
    edit.oneOf = edit.oneOf.filter((arm) =>
      ["replace", "merge", "jsonpatch"].includes(arm.properties.kind.const),
    );
    assert.equal(edit.oneOf.length, 3);
    if (field === "metadata") {
      edit.oneOf.find((arm) => arm.properties.kind.const === "replace").properties.value = {
        $ref: "#/$defs/Metadata",
      };
    }
    edits[field] = edit;
  }
  const lock = JSON.parse(read("scripts/set1/rc7-split.json"));
  const document = {
    $schema: "https://json-schema.org/draft/2020-12/schema",
    $id: "urn:bdp:cli",
    $defs: defs,
  };
  ajv.addSchema(document);
  for (const key of Object.keys(defs)) assert.ok(ajv.getSchema(`urn:bdp:cli#/$defs/${key}`), key);
  console.log(
    Object.keys(defs).length,
    "definitions compiled, including seven argument and seven result schemas",
  );
  const files = { "split.schema.json": json(document), "operations.json": json(operations) };
  const schema = (name) => ajv.getSchema(`urn:bdp:cli#/$defs/${name}`);
  files["adapter-cases.json"] = json(
    require("./adapter-cases.cjs")(schema, operations, packageAuthority),
  );
  for (const [name, expected] of Object.entries(lock.split)) {
    assert.equal(hash(files[name]), expected, `RC7 wire artifact drift: ${name}`);
  }
  files["manifest.json"] = json({
    profile: "rc7-model-experiment",
    packageAuthority,
    sources: sourceHashes,
    sha256: Object.fromEntries(Object.entries(files).map(([name, bytes]) => [name, hash(bytes)])),
  });
  return { schema, files };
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

// project() above models a product adapter with a native force switch.
// A projected Core command has its own delete preview contract.
// A small reference adapter for the illustrated flags, independent of
// the installed product's (different) issue/create and issue/update calls.
function command(verb, args) {
  const string = { type: "string" };
  const boolean = { type: "boolean" };
  const options = {
    create: {
      type: string,
      title: string,
      id: string,
      "id-prefix": string,
      metadata: string,
      authority: string,
    },
    update: {
      target: string,
      priority: string,
      "unset-metadata": { ...string, multiple: true },
      "if-revision": string,
    },
    delete: {
      target: string,
      "if-affected": string,
      "if-revision": string,
      cascade: boolean,
      "dry-run": string,
    },
  };
  const { values, positionals, tokens } = parseArgs({
    tokens: true,
    args,
    options: options[verb],
    allowPositionals: true,
  });
  for (const [key, option] of Object.entries(options[verb])) {
    if (option.multiple) continue;
    assert.ok(
      tokens.filter((t) => t.kind === "option" && t.name === key).length <= 1,
      "repeated option",
    );
  }
  // The fixture receives decoded local IDs only. Remote binding belongs
  // before this step. Never reinterpret a failed remote lookup locally.
  function localId(id) {
    assert.ok(
      !id.includes("@") && id.split("/").every((part) => !["", ".", "..", "-"].includes(part)),
      "invalid local ID",
    );
    return id;
  }
  const ids = values.target === undefined ? positionals : [...positionals, values.target];
  assert.equal(ids.length, verb === "create" ? 0 : 1, "target count");
  if (verb === "create") {
    const prefix = values["id-prefix"];
    assert.ok(prefix === undefined || values.id === undefined, "--id conflicts with --id-prefix");
    assert.notEqual(prefix, "", "empty prefix");
    let requestedId;
    if (values.id !== undefined) requestedId = { kind: "exact", value: localId(values.id) };
    if (prefix !== undefined) requestedId = { kind: "prefix", value: prefix };
    return project(
      verb,
      {
        type: values.type,
        authority: values.authority,
        body: { title: values.title },
        requestedId,
        metadata: values.metadata && JSON.parse(values.metadata),
      },
      "retry-1",
    );
  }
  const target = { id: localId(ids[0]) };
  const change = { target };
  if (values["if-revision"] !== undefined) change.ifRevision = values["if-revision"];
  if (verb === "delete") {
    if (values["if-affected"] !== undefined) change.ifAffected = values["if-affected"];
    const dryRun = values["dry-run"] ?? "true";
    assert.ok(["true", "false"].includes(dryRun), "invalid preview value");
    return {
      arguments: { ...change, cascade: values.cascade === true, dryRun: dryRun === "true" },
      idempotencyKey: "retry-1",
    };
  }
  if (values.priority !== undefined) {
    assert.match(values.priority, /^[0-4]$/);
    change.body = { kind: "merge", value: { priority: Number(values.priority) } };
  }
  if (values["unset-metadata"] !== undefined) {
    const keys = values["unset-metadata"];
    assert.equal(new Set(keys).size, keys.length, "duplicate removal");
    const operations = keys.map((key) => ({
      op: "remove",
      path: "/" + key.replaceAll("~", "~0").replaceAll("/", "~1"),
    }));
    change.metadata = { kind: "jsonpatch", operations };
  }
  return project(verb, change, "retry-1");
}

function checkResourceIds(validate) {
  // Validate decoded IDs at each ingestion boundary. No second URL
  // decode here. Ordinary JSON data and opaque revisions keep their text.
  function admit({ id, scope }) {
    if (scope === "uri") return;
    if (id.includes("@") || id.split("/").some((part) => ["", ".", "..", "-"].includes(part))) {
      throw new Error("invalid-parameter");
    }
  }
  const used = [];
  const examples = (id) => [
    ["RequestedId", { kind: "exact", value: id }, (v) => ({ id: v.value })],
    ["ResourceId", { id }, (v) => v],
    ["ResourceRef", { scope: "https://example.org/blog/", id, rev: "v@2" }, (v) => v],
    ["Resource", { id: { id }, type: "Operation", body: {} }, (r) => r.id],
    [
      "ExportRecord",
      { id: { id, rev: "v@2" }, type: "note", body: { text: "alice@example.org" } },
      (r) => r.id,
    ],
  ];
  function bind([name, record, extract]) {
    assert.ok(validate(name)(record), name);
    const ref = extract(record);
    admit(ref);
    used.push(ref);
  }
  for (const id of [
    "",
    "x/",
    "/x",
    "a//b",
    ".",
    "..",
    "x/.",
    "x/..",
    "./x",
    "../x",
    "-",
    "-/call",
    "x/-",
    "x/-/y",
    "x@y",
  ]) {
    for (const input of examples(id)) assert.throws(() => bind(input), /invalid-parameter/);
  }
  assert.deepEqual(used, []);
  for (const id of ["a-b", "--", "a/%40", "a/%2F", "a/%2D"]) {
    for (const input of examples(id)) bind(input);
    assert.deepEqual(used.slice(-5), [
      { id },
      { id },
      { scope: "https://example.org/blog/", id, rev: "v@2" },
      { id },
      { id, rev: "v@2" },
    ]);
  }
  const external = { scope: "uri", id: "mailto:alice@example.org" };
  bind(["ResourceRef", external, (v) => v]);
  assert.deepEqual(used.at(-1), external);
}

function exercise(schema) {
  checkResourceIds(schema);
  require("./selection.cjs")(schema);
  require("./affected.cjs")(schema);
  const cliExample = read("specs/src/bdp-cli.lumen.md").split("### Example · Core Create")[1];
  const createRequest = JSON.parse(cliExample.split("```json\n")[1].split("```")[0]);
  assert.ok(schema("Request")(createRequest));
  assert.ok(schema("Args_create")(createRequest.arguments));
  assert.deepEqual(createRequest.arguments, { type: "Note", body: { title: "First note" } });
  assert.equal(createRequest.outputFormat, "json");

  const message = "First note";
  const request = { ...createRequest, provenance: { message } };
  assert.deepEqual(request.provenance, { message });
  assert.equal(request.metadata, undefined);
  assert.ok(schema("Request")(request));
  assert.ok(schema("Request")({ arguments: request.arguments }));
  for (const bad of [{ comment: message }, { message: 1 }, { committedAt: message }]) {
    assert.ok(!schema("Request")({ ...request, provenance: bad }));
  }

  let count = 0;
  function check(verb, args, expected = true) {
    const wire = JSON.parse(JSON.stringify({ arguments: args, idempotencyKey: "retry-1" }));
    const input = wire.arguments;
    const valid = schema("Request")(wire) && schema(`Args_${verb}`)(input);
    assert.equal(valid, expected, `${verb} ${JSON.stringify(input)}`);
    count++;
  }

  const target = { id: "work/42" };
  assert.ok(schema("Args_show")({ target }));
  assert.ok(!schema("Args_show")({ refs: [target] }));
  assert.ok(schema("Args_list")({ limit: 1 }));
  for (const includeSystem of [false, true, null, 0, "true", []])
    assert.equal(
      schema("Args_list")({ limit: 1, includeSystem }),
      typeof includeSystem === "boolean",
    );
  assert.ok(schema("Success_show")({ id: target, type: "task" }));
  assert.ok(!schema("Success_show")({ found: [], missing: [] }));
  assert.ok(schema("Success_list")([]));
  for (const verb of ["create", "update"]) {
    assert.ok(schema(`Success_${verb}`)({ id: target, type: "task", body: {} }));
    assert.ok(!schema(`Success_${verb}`)({ id: target, type: "task" }));
  }
  const create = { type: "issue/task" };
  const authority = "urn:example:issue:7";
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
  const example = read("specs/src/packages/core/core.lumen.md").split("### CLI examples")[1];
  const recipe = JSON.parse(example.split("| Create a task with a title |")[1].split("`")[1]);
  const task = command("create", ["--type", recipe.type, "--title", recipe.body.title]);
  assert.deepEqual(task.arguments, recipe);
  check("create", recipe);
  const declared = command("create", [
    "--authority",
    "urn:example:issues:1",
    "--type",
    "Task",
    "--title",
    "Plan",
  ]);
  assert.deepEqual(declared.arguments, {
    type: "Task",
    authority: "urn:example:issues:1",
    body: { title: "Plan" },
  });
  assert.ok(schema("Args_create")(declared.arguments));
  check("create", { ...recipe, scope: null }, false);
  // The example installs create at actions/new in each scope. Bind the
  // actual CLI envelope to the declared arguments before recording dispatch.
  const calls = [];
  const submit = (mount, wire) => {
    const url = new URL("actions/new/-/call", mount);
    assert.ok(schema("Request")(wire));
    if (!schema("Args_create")(wire.arguments))
      return {
        status: 400,
        code: "invalid-parameter",
        retry: "never",
        type: "tag:bdp.dev,2026:problem/invalid-parameter",
        title: "Invalid create arguments",
      };
    calls.push([url.href, wire.arguments]);
    return { status: 200 };
  };
  for (const mount of ["https://example.org/", "https://example.org/blog/"]) {
    const before = calls.length;
    const problem = submit(mount, { ...task, arguments: { ...recipe, scope: null } });
    assert.ok(schema("Problem")(problem));
    assert.equal(problem.status, 400);
    assert.equal(problem.code, "invalid-parameter");
    assert.ok(!Object.hasOwn(problem, "outcome"));
    assert.equal(calls.length, before);
    assert.equal(submit(mount, task).status, 200);
    assert.deepEqual(calls.slice(before), [[`${mount}actions/new/-/call`, recipe]]);
  }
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
  const edits = [
    ["a/b", "/a~1b"],
    ["c~d", "/c~0d"],
  ];
  for (const pair of [edits, edits.slice().reverse()]) {
    const request = command("update", [
      "--target",
      target.id,
      "--priority",
      "0",
      "--if-revision",
      "007",
      ...pair.flatMap(([key]) => ["--unset-metadata", key]),
    ]);
    assert.deepEqual(request, {
      ...expectedUpdate,
      arguments: {
        ...expectedUpdate.arguments,
        metadata: {
          kind: "jsonpatch",
          operations: pair.map(([, path]) => ({ op: "remove", path })),
        },
      },
    });
    assert.ok(schema("Args_update")(request.arguments));
  }
  for (const id of ["", "x/", "x/-", "//unknown/work/42", "../work", "a//b", "..", ".", "x@y"]) {
    assert.throws(() => command("create", ["--type", "Task", "--id", id]), /invalid local ID/);
  }
  check("update", changed.arguments);
  assert.throws(() => command("delete", [target.id, "work/43", "--dry-run=false"]), /target count/);
  check("create", full);
  check("create", { ...create, requestedId: { kind: "prefix", value: "work/" } });
  check("create", { ...create, idempotencyKey: "inner" }, false);
  check("create", { ...create, title: "misplaced" }, false);
  check("create", {}, false);
  check("create", { ...create, metadata: null }, false);
  for (const verb of ["create", "update"]) {
    check(
      verb,
      { ...(verb === "create" ? create : { target }), authority: { id: "pkg/issue", rev: "7" } },
      false,
    );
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
  check("update", { target, type: "issue/task", upsert: true, ifAbsent: true, body: merge });
  check("update", { target, ifAbsent: "true" }, false);
  check("update", { target, ifRevision: 7 }, false);

  for (const verb of ["update", "delete"]) {
    const args = verb === "update" ? { body: merge } : { dryRun: false };
    for (const guard of [{}, { ifRevision: "r7" }]) {
      check(verb, { ...args, ...guard, target });
      for (const rev of [null, "r7"]) {
        check(verb, { ...args, ...guard, target: { ...target, rev } }, false);
      }
    }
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
      const wire = project("delete", { target, cascade, ...flags }, "retry-1");
      assert.deepEqual(wire.arguments, { target, cascade, dryRun: expected });
      check("delete", wire.arguments);
    }
  }
  const init = ["--type", "Note", "--title", "test"];
  const allocate = (...args) => command("create", [...init, ...args]).arguments;
  assert.ok(!Object.hasOwn(allocate(), "requestedId"));
  for (const value of ["xy_", "parentid.", "notes/", "notes"]) {
    const args = allocate("--id-prefix", value);
    assert.deepEqual(args.requestedId, { kind: "prefix", value });
    check("create", args);
  }
  const exact = ["--id", "notes/42"];
  const prefix = ["--id-prefix", "notes/"];
  for (const pair of [
    [...exact, ...prefix],
    [...prefix, ...exact],
  ]) {
    assert.throws(() => allocate(...pair), /--id conflicts with --id-prefix/);
  }
  for (const pair of [exact, prefix]) {
    assert.throws(() => allocate(...pair, ...pair), /repeated option/);
    assert.throws(() => allocate(pair[0]));
    assert.throws(() => allocate(pair[0], ""));
  }
  const token = "pv_7c9+/=";
  const guarded = command("delete", [
    target.id,
    "--dry-run=false",
    "--cascade",
    "--if-affected=" + token,
    "--if-revision",
    "007",
  ]);
  assert.deepEqual(guarded.arguments, {
    target,
    dryRun: false,
    cascade: true,
    ifAffected: token,
    ifRevision: "007",
  });
  check("delete", guarded.arguments);
  // Independently bind the two projected commands. Observe dispatch
  // after parsing, including refused attempts with the same arguments.
  for (const verb of ["update", "delete"]) {
    const calls = [];
    const invoke = (args) => {
      const request = command(verb, args);
      assert.ok(schema("Args_" + verb)(request.arguments));
      calls.push(request);
    };
    const edit = verb === "update" ? ["--priority", "0"] : [];
    const positional = [target.id, ...edit];
    for (const [left, right] of [
      ["007", "006"],
      ["006", "007"],
      ["007", "007"],
    ]) {
      assert.throws(
        () => invoke([...positional, "--if-revision", left, "--if-revision=" + right]),
        /repeated option/,
      );
    }
    for (const args of [
      [...positional, "--target", target.id],
      [...positional, "--if-revision"],
      [...positional, "--if-revision", "--target", target.id],
      [target.id + "@r1", ...edit],
      ["--target", target.id + "@r1", ...edit],
    ])
      assert.throws(() => invoke(args));
    const write = verb === "delete" ? ["--dry-run=false"] : edit;
    for (const id of ["", "x/", "x/-", "//unknown/work/42", "../work", "a//b", "..", ".", "x@y"]) {
      for (const operand of [[id], ["--target", id]]) {
        assert.throws(() => invoke([...operand, ...write]), /invalid local ID/);
      }
    }
    assert.throws(
      () => invoke(["--target", target.id, "--target=" + target.id, ...write]),
      /repeated option/,
    );
    if (verb === "delete") {
      for (const flag of ["true", "false"])
        assert.throws(
          () => invoke([...positional, "--dry-run=true", "--dry-run=" + flag]),
          /repeated option/,
        );
    } else {
      assert.throws(() => invoke([...positional, "--priority", "1"]), /repeated option/);
      assert.throws(
        () => invoke([...positional, "--unset-metadata", "a/b", "--unset-metadata=a/b"]),
        /duplicate removal/,
      );
    }
    assert.deepEqual(calls, []);
    invoke(positional);
    invoke(["--target", target.id, ...edit, "--if-revision", "007@x"]);
    invoke(["x/%2D", ...edit]);
    const expected =
      verb === "update"
        ? { target, body: { kind: "merge", value: { priority: 0 } } }
        : { target, dryRun: true, cascade: false };
    assert.deepEqual(calls, [
      { arguments: expected, idempotencyKey: "retry-1" },
      { arguments: { ...expected, ifRevision: "007@x" }, idempotencyKey: "retry-1" },
      { arguments: { ...expected, target: { id: "x/%2D" } }, idempotencyKey: "retry-1" },
    ]);
  }
  for (const cascade of [false, true]) {
    for (const value of [undefined, "true", "false"]) {
      const argv = [target.id];
      if (cascade) argv.push("--cascade");
      if (value !== undefined) argv.push("--dry-run=" + value);
      const wire = command("delete", argv);
      assert.deepEqual(wire.arguments, { target, cascade, dryRun: value !== "false" });
      assert.ok(schema("Args_delete")(wire.arguments));
    }
  }
  assert.throws(() => command("delete", [target.id, "--dry-run=0"]), /invalid preview/);
  assert.throws(() => command("delete", [target.id, "--force"]), /Unknown option/);
  // The current operation rejects a following flag as a missing value.
  // Inline equals syntax still preserves a literal that looks like an option.
  assert.throws(
    () => command("update", [target.id, "--if-revision", "--priority", "0"]),
    /ambiguous/,
  );
  assert.deepEqual(
    command("update", [target.id, "--if-revision=--priority", "--priority", "0"]).arguments,
    { target, ifRevision: "--priority", body: { kind: "merge", value: { priority: 0 } } },
  );
  assert.throws(() => command("delete", [target.id, "--if-revision", "--cascade"]), /ambiguous/);
  check("delete", { target, force: true }, false);
  check("delete", { target, ifRevision: "007", precondition: [guard], dryRun: true });
  const receipt = { affected: [target], cascadeRequired: false, dryRun: true };
  assert.ok(schema("Success_delete")(receipt));
  assert.ok(!schema("DeleteResult")([{ ref: target, status: "would-delete" }]));
  console.log(`${count} CLI argument cases and both delete receipt shapes checked`);
}

const dir = mkdtempSync(join(tmpdir(), "package-writes-"));
try {
  const { values } = parseArgs({
    options: { downstream: { type: "boolean" }, emit: { type: "string" } },
  });
  const { schema, files } = contracts(dir, values.downstream);
  exercise(schema);
  if (values.emit !== undefined) {
    mkdirSync(values.emit);
    for (const [name, bytes] of Object.entries(files))
      writeFileSync(join(values.emit, name), bytes, { flag: "wx" });
  }
} finally {
  rmSync(dir, { recursive: true, force: true });
}
