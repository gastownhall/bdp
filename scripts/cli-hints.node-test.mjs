/**
 * Guard for the CLI hints in the generated callables (`scripts/lumen-to-callables.py`, bdp#699).
 *
 * Hints sit where bdp-cli §6.1 puts them (bdp#873, Donna 2026-12-11). An operation's own hints are
 * on its Operation bead's `metadata.extern.cli`: `name`, `aliases`, `hidden`, `longHelp`, `modeOf`, and `mount`
 * (from the package front matter). A parameter's are on that parameter's own
 * `metadata.extern.cli`, in the catalog entry's `parameters` list.
 *
 * A record's field hints go on each property's own `metadata.extern.cli`, in the catalog's `types`
 * list, which lists every property of a hinted record with its `about`. `mount` is on every
 * operation. Every operation, parameter, type and property carries its declared `about` verbatim,
 * and there is no derived `summary`.
 *
 * Two directions are checked against the committed packages:
 *   - every `extern.cli.*` hint the source declares on an operation, a parameter or a record field
 *     is emitted;
 *   - every emitted hint traces back to a source hint (or, for `mount`, the front matter).
 *
 * Fixtures check the errors: a key outside the vocabulary, a `default` that does not type-check,
 * non-contiguous positional slots, and a dashed flag.
 *
 * Red/green: drop the `metadata` emission and the first test fails; drop a check in
 * `hint_value`/`typed_default`/`cli_hints` and its fixture test fails.
 */
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const generator = path.join(root, "scripts", "lumen-to-callables.py");
const PACKAGES = ["issue", "memory", "ops", "stdlib"];
const HINT = /^\s*\/\/\/ extern\.cli\.([\w.]+):\s*(.*?)\s*$/;
const OP =
  /^(?:(?:idempotent|safe|readonly|cacheable|atomic)\s+)*(?:command|fn|operation)\s+(?:[A-Za-z_]\w*\.)*([A-Za-z_]\w*)/;

/** The operation, parameter and record-field hints a lowered package source declares. */
function sourceHints(pkg) {
  const lines = readFileSync(
    path.join(root, `specs/generated/packages/${pkg}.lumen`),
    "utf8",
  ).split("\n");
  const out = [];
  let pending = [];
  let op = null;
  let depth = 0;
  let type = null;
  let typeDepth = 0;
  for (const line of lines) {
    const h = line.match(HINT);
    if (h) {
      pending.push([h[1], h[2]]);
      continue;
    }
    const s = line.trim();
    // other doc lines (a description) may sit between a hint and what it annotates
    if (s.startsWith("///")) continue;
    if (op === null && type === null) {
      const t = s.match(/^(?:abstract\s+)?type\s+([A-Za-z_]\w*)\b[^{=]*(?:=\s*)?\{\s*$/);
      if (t) {
        type = t[1];
        typeDepth = 1;
        pending = [];
        continue;
      }
    }
    if (type !== null) {
      const f =
        typeDepth === 1 &&
        line.match(
          /^\s*(?:(?:computed|readonly|initOnly|serviceManaged)\s+)*([A-Za-z_]\w*)\??\s*:/,
        );
      if (f && pending.length)
        for (const [k] of pending) out.push(`type:${type}.properties.${f[1]}.${k}`);
      if (s !== "") pending = [];
      typeDepth += (line.match(/\{/g) ?? []).length - (line.match(/\}/g) ?? []).length;
      if (typeDepth <= 0) type = null;
      continue;
    }
    const o = op === null && s.match(OP);
    if (o) {
      op = o[1];
      for (const [k] of pending) out.push(`${op}.${k}`);
      pending = [];
    } else if (op !== null && pending.length) {
      const p = line.match(/^\s*([A-Za-z_]\w*)\??\s*:/);
      if (p) for (const [k] of pending) out.push(`${op}.parameters.${p[1]}.${k}`);
      pending = [];
    } else if (op === null && (s === "" || /^(?:abstract\s+)?type\s/.test(s))) {
      pending = [];
    }
    if (op !== null) {
      depth += (line.match(/[([{]/g) ?? []).length - (line.match(/[)\]}]/g) ?? []).length;
      if (depth <= 0 && /\)/.test(line) && !/,\s*$/.test(line)) {
        op = null;
        depth = 0;
      }
    }
  }
  return out.sort();
}

/** A catalog entry's parameter hints, by parameter name (each from its own `metadata.extern.cli`). */
function paramHints(c) {
  return Object.fromEntries(
    c.parameters.filter((p) => p.metadata).map((p) => [p.name, p.metadata.extern.cli]),
  );
}

/** A catalog type's property hints, by property name. */
function propHints(t) {
  return Object.fromEntries(
    t.properties.filter((p) => p.metadata).map((p) => [p.name, p.metadata.extern.cli]),
  );
}

/** The hints the committed catalog emits, as the same paths. */
function emittedHints(pkg) {
  const catalog = JSON.parse(
    readFileSync(path.join(root, `specs/generated/callables/${pkg}.callables.json`), "utf8"),
  );
  const out = [];
  for (const t of catalog.types ?? []) {
    for (const p of t.properties)
      for (const hk of Object.keys(p.metadata?.extern?.cli ?? {}))
        out.push(`type:${t.type}.properties.${p.name}.${hk}`);
  }
  for (const c of catalog.callables) {
    for (const k of Object.keys(c.metadata?.extern?.cli ?? {}))
      if (k !== "mount") out.push(`${c.operation}.${k}`);
    for (const p of c.parameters)
      for (const hk of Object.keys(p.metadata?.extern?.cli ?? {}))
        out.push(`${c.operation}.parameters.${p.name}.${hk}`);
  }
  return out.sort();
}

test("every operation, parameter and field hint in the packages is emitted, and nothing else is", () => {
  for (const pkg of PACKAGES) {
    assert.deepEqual(
      emittedHints(pkg),
      sourceHints(pkg),
      `${pkg}: source hints and emitted hints differ`,
    );
  }
});

test("the CLI covers exactly the Core bindings and arguments in both profiles", () => {
  const spec = readFileSync(path.join(root, "specs/src/bdp-cli.lumen.md"), "utf8");
  const table = spec
    .split("### Protocol routes and installed Core bindings\n")[1]
    .split("### Current Call binding")[0];
  const rows = table
    .split("\n")
    .filter((line) => line.startsWith("| `core/"))
    .map((line) =>
      line
        .split("|")
        .slice(1, -1)
        .map((cell) => cell.trim()),
    );
  for (const profile of ["set1", "combined"]) {
    const bundle = (file) =>
      JSON.parse(readFileSync(path.join(root, "specs/generated", profile, file), "utf8"));
    const operations = bundle("operations.json");
    const defs = bundle("set1.schema.json").$defs;
    assert.deepEqual(
      rows.map(([name]) => name.slice(1, -1)).sort(),
      Object.keys(operations)
        .filter((key) => key.startsWith("core/"))
        .sort(),
    );
    for (const [name, binding, fields] of rows) {
      const op = operations[name.slice(1, -1)];
      assert.equal(binding, op.transport, name);
      const args = defs[op.arguments.split("/").at(-1)];
      const actual = fields === "None" ? [] : fields.split(", ").map((field) => field.slice(1, -1));
      assert.deepEqual(actual.sort(), Object.keys(args.properties ?? {}).sort(), name);
    }
  }
});

test("compatibility package mounts distinguish two commands named purge", () => {
  const commands = ["issue", "ops"].map((pkg) => {
    const catalog = JSON.parse(
      readFileSync(path.join(root, `specs/generated/callables/${pkg}.callables.json`), "utf8"),
    );
    const purges = catalog.callables.filter((op) => op.metadata?.extern?.cli?.name === "purge");
    assert.equal(purges.length, 1, pkg);
    const { mount, name } = purges[0].metadata.extern.cli;
    return [...mount.split("/").filter(Boolean), name].join(" ");
  });
  assert.deepEqual(commands, ["purge", "ops purge"]);
});

test("mount comes from the front matter, on every operation", () => {
  const expected = { issue: "/", memory: "/memory", ops: "/ops", stdlib: "/" };
  for (const pkg of PACKAGES) {
    const catalog = JSON.parse(
      readFileSync(path.join(root, `specs/generated/callables/${pkg}.callables.json`), "utf8"),
    );
    for (const c of catalog.callables) {
      assert.equal(c.metadata?.extern?.cli?.mount, expected[pkg], `${pkg}.${c.operation}`);
    }
  }
});

function run(source, frontMatter = "") {
  const dir = mkdtempSync(path.join(tmpdir(), "cli-hints-"));
  writeFileSync(path.join(dir, "p.lumen"), source);
  writeFileSync(path.join(dir, "p.lumen.md"), `${frontMatter}# p\n`);
  return spawnSync(
    "python3",
    [generator, path.join(dir, "p.lumen"), path.join(dir, "p.json"), path.join(dir, "p.lumen.md")],
    {
      encoding: "utf8",
    },
  );
}

const op = (hints, params) => `/// description: demo.
/// bdp.path: p/demo
${hints}command demo(
${params}
  ) -> integer
`;

test("a well-formed block lowers with typed defaults and the front-matter mount", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "cli-hints-ok-"));
  writeFileSync(
    path.join(dir, "p.lumen"),
    op(
      '/// extern.cli.name: "dep add"\n/// extern.cli.longHelp: Run dep add to add a dependency.\n/// extern.cli.aliases: [save, refs/add, /p/link, /link]\n',
      "    /// extern.cli.positional: 0\n    id: string,\n    /// extern.cli.short: p\n    /// extern.cli.default: 2\n    priority?: integer { 0..4 },\n    /// extern.cli.flag: dry-run\n    /// extern.cli.default: false\n    dryRun?: bool",
    ),
  );
  writeFileSync(path.join(dir, "p.lumen.md"), "---\nextern.cli.mount: /p\n---\n# p\n");
  execFileSync("python3", [
    generator,
    path.join(dir, "p.lumen"),
    path.join(dir, "p.json"),
    path.join(dir, "p.lumen.md"),
  ]);
  const [c] = JSON.parse(readFileSync(path.join(dir, "p.json"), "utf8")).callables;
  assert.deepEqual(c.metadata, {
    extern: {
      cli: {
        name: "dep add",
        longHelp: "Run dep add to add a dependency.",
        aliases: ["save", "refs/add", "/p/link", "/link"],
        mount: "/p",
      },
    },
  });
  assert.deepEqual(paramHints(c), {
    id: { positional: 0 },
    priority: { short: "p", default: 2 },
    dryRun: { flag: "dry-run", default: false },
  });
});

test("an operation with no hints still carries mount; a field hint lands on its type", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "cli-hints-type-"));
  writeFileSync(
    path.join(dir, "p.lumen"),
    `${op("", "    id: string")}\ntype Thing is Bead {\n  /// extern.cli.short: p\n  /// extern.cli.default: 2\n  priority: integer { 0..4 },\n  plain?: string\n}\n`,
  );
  writeFileSync(path.join(dir, "p.lumen.md"), "---\nextern.cli.mount: /p\n---\n# p\n");
  execFileSync("python3", [
    generator,
    path.join(dir, "p.lumen"),
    path.join(dir, "p.json"),
    path.join(dir, "p.lumen.md"),
  ]);
  const catalog = JSON.parse(readFileSync(path.join(dir, "p.json"), "utf8"));
  assert.deepEqual(catalog.callables[0].metadata, { extern: { cli: { mount: "/p" } } });
  assert.deepEqual(catalog.types, [
    {
      type: "Thing",
      refines: "Bead",
      properties: [
        { name: "priority", metadata: { extern: { cli: { short: "p", default: 2 } } } },
        { name: "plain" },
      ],
    },
  ]);
});

test("the generator refuses a field default that does not type-check", () => {
  const r = run(`type Thing = {\n  /// extern.cli.default: high\n  priority: integer\n}\n`);
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /does not type-check/);
});

for (const [label, hints, params, message] of [
  ["boolean long help", "/// extern.cli.longHelp: true\n", "    id: string", /nonempty string/],
  ["blank long help", '/// extern.cli.longHelp: " "\n', "    id: string", /nonempty string/],
  [
    "parameter long help",
    "",
    "    /// extern.cli.longHelp: Wrong\n    id: string",
    /not a parameter hint/,
  ],
  [
    "an unknown operation hint",
    "/// extern.cli.mount: /x\n",
    "    id: string",
    /not an operation hint/,
  ],
  [
    "an unknown parameter hint",
    "",
    "    /// extern.cli.alias: -i\n    id: string",
    /not a parameter hint/,
  ],
  [
    "a default that does not type-check",
    "",
    "    /// extern.cli.default: high\n    priority?: integer",
    /does not type-check/,
  ],
  [
    "a default outside a literal union",
    "",
    '    /// extern.cli.default: maybe\n    mode?: "a" | "b"',
    /is not one of/,
  ],
  [
    "non-contiguous positional slots",
    "",
    "    /// extern.cli.positional: 0\n    a: string,\n    /// extern.cli.positional: 2\n    b: string",
    /not contiguous/,
  ],
  ["a dashed flag", "", "    /// extern.cli.flag: --id\n    id: string", /bare long name/],
  ["a two-letter short", "", "    /// extern.cli.short: id\n    id: string", /one letter/],
  [
    "an operation alias with an empty relative segment",
    "/// extern.cli.aliases: [refs//link]\n",
    "    id: string",
    /absolute command paths/,
  ],
  [
    "an operation alias with the reserved `-` segment",
    "/// extern.cli.aliases: [/p/-/link]\n",
    "    id: string",
    /absolute command paths/,
  ],
]) {
  test(`the generator refuses ${label}`, () => {
    const r = run(op(hints, params));
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, message);
  });
}

// Module blocks (Brianna's proposal, approved by Donna 2026-12-11): an operation's path is its
// module nesting joined by `/` with its name, and its command is that path without the package,
// each camelCase segment lowered to a dashed word. `bdp.path` and `extern.cli.name` still win.
function runModules(source) {
  const dir = mkdtempSync(path.join(tmpdir(), "cli-modules-"));
  writeFileSync(path.join(dir, "p.lumen"), source);
  writeFileSync(path.join(dir, "p.lumen.md"), "---\nextern.cli.mount: /\n---\n# p\n");
  const r = spawnSync(
    "python3",
    [generator, path.join(dir, "p.lumen"), path.join(dir, "p.json"), path.join(dir, "p.lumen.md")],
    { encoding: "utf8" },
  );
  const catalog =
    r.status === 0 ? JSON.parse(readFileSync(path.join(dir, "p.json"), "utf8")) : null;
  return { r, catalog };
}

test("module paths, derived commands, readonly, and the overrides", () => {
  const { r, catalog } = runModules(
    [
      "module issue {",
      "  module gate {",
      "    /// description: Add a waiter.",
      "    operation addWaiter(gate: string, waiter: string) -> any",
      "",
      "    /// description: List waiters.",
      "    readonly operation listWaiters(gate: string) -> any",
      "",
      "    /// description: Check gates.",
      "    /// bdp.path: issue/gate/evaluate",
      '    /// extern.cli.name: "gate check"',
      "    operation checkGates() -> any",
      "  }",
      "}",
      "",
    ].join("\n"),
  );
  assert.equal(r.status, 0, r.stderr);
  const got = catalog.callables.map((c) => [c.path, c.cli, c.safe, c.metadata.extern.cli.name]);
  assert.deepEqual(got, [
    ["issue/gate/addWaiter", "gate add-waiter", false, "gate add-waiter"],
    ["issue/gate/listWaiters", "gate list-waiters", true, "gate list-waiters"],
    ["issue/gate/evaluate", "gate check", false, "gate check"],
  ]);
});

for (const [label, source, message] of [
  [
    "an operation outside any module with no bdp.path",
    "/// description: Loose.\noperation loose() -> any\n",
    /outside any module block/,
  ],
  [
    "two operations with one path",
    "module p {\n  /// description: A.\n  operation a() -> any\n\n  /// description: B.\n  /// bdp.path: p/a\n  operation b() -> any\n}\n",
    /share the path `p\/a`/,
  ],
  [
    "two operations with one command",
    'module p {\n  module x {\n    /// description: A.\n    operation y() -> any\n  }\n\n  /// description: B.\n  /// extern.cli.name: "x y"\n  operation z() -> any\n}\n',
    /both the command `x y`/,
  ],
  [
    "an unclosed module",
    "module p {\n  /// description: A.\n  operation a() -> any\n",
    /is not closed/,
  ],
]) {
  test(`the generator refuses ${label}`, () => {
    const { r } = runModules(source);
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, message);
  });
}

// G1 `modeOf`, G2 `filters`, G4 `source` (ruled by Donna 2026-12-11, asdesired §G1–G4).
const g = (body) =>
  [
    "module p {",
    "  /// description: A thing.",
    "  type Thing {",
    '    /// extern.cli.filters: [ { flag: "min", arm: "compare", op: "ge" }, { flag: "unset", arm: "missing" }, { flag: "any-of", arm: "contains-any" } ]',
    "    n: integer",
    "  }",
    "",
    "  /// description: Make a thing.",
    "  operation make(",
    "    /// extern.cli.positional: 0",
    "    title: string,",
    "    size?: integer",
    "  ) -> any",
    "",
    body,
    "}",
    "",
  ].join("\n");

const mode = (flag) => `  /// description: Make many.
  /// extern.cli.modeOf: { of: "p/make", flag: "${flag}" }
  operation makeMany(
    /// extern.cli.source: { file: "${flag}", stdin: true }
    plan: string
  ) -> any
`;

test("modeOf, filters and source lower into the catalog", () => {
  const { r, catalog } = runModules(
    g(`${mode("many")}
  /// description: Find things.
  readonly operation find(
    /// extern.cli.filters: { from: "p/Thing" }
    where?: QueryExpr,
    limit?: integer
  ) -> any
`),
  );
  assert.equal(r.status, 0, r.stderr);
  const byPath = Object.fromEntries(catalog.callables.map((c) => [c.path, c]));
  assert.equal(byPath["p/makeMany"].cli, undefined, "a mode has no command of its own");
  assert.deepEqual(byPath["p/makeMany"].metadata.extern.cli.modeOf, { of: "p/make", flag: "many" });
  assert.deepEqual(paramHints(byPath["p/makeMany"]).plan.source, {
    file: "many",
    stdin: true,
  });
  assert.deepEqual(paramHints(byPath["p/find"]).where.filters, {
    from: "p/Thing",
  });
  assert.deepEqual(propHints(catalog.types[0]).n.filters, [
    { flag: "min", arm: "compare", op: "ge" },
    { flag: "unset", arm: "missing" },
    { flag: "any-of", arm: "contains-any" },
  ]);
});

for (const [label, body, message] of [
  ["a mode flag the target already has", mode("size"), /clashes with a flag `p\/make` already has/],
  [
    "two modes on one flag",
    `${mode("many")}\n${mode("many").replace("makeMany", "makeMore")}`,
    /both claim `--many`/,
  ],
  [
    "a mode of an unknown operation",
    mode("many").replace('"p/make"', '"p/nope"'),
    /names no operation in this source/,
  ],
  [
    "a mode with a command of its own",
    mode("many").replace(
      "  operation makeMany",
      '  /// extern.cli.name: "mm"\n  operation makeMany',
    ),
    /has no command of its own/,
  ],
  [
    "an empty source",
    "  /// description: S.\n  operation s(\n    /// extern.cli.source: { }\n    x: string\n  ) -> any\n",
    /needs `file`, `stdin`, or both/,
  ],
  [
    "two parameters on stdin",
    "  /// description: S.\n  operation s(\n    /// extern.cli.source: { stdin: true }\n    x: string,\n    /// extern.cli.source: { stdin: true }\n    y: string\n  ) -> any\n",
    /only one parameter may read stdin/,
  ],
  [
    "a source file flag that clashes",
    '  /// description: S.\n  operation s(\n    /// extern.cli.source: { file: "x-file" }\n    x: string,\n    xFile?: string\n  ) -> any\n',
    /clash|comes from both/,
  ],
  [
    "filters on a parameter that is not a QueryExpr",
    '  /// description: F.\n  operation f(\n    /// extern.cli.filters: { from: "p/Thing" }\n    where?: string\n  ) -> any\n',
    /goes on a `QueryExpr` parameter/,
  ],
  [
    "filters from an undeclared type",
    '  /// description: F.\n  operation f(\n    /// extern.cli.filters: { from: "p/Nope" }\n    where?: QueryExpr\n  ) -> any\n',
    /names no declared type/,
  ],
  [
    "filter flags that clash with the operation's own",
    '  /// description: F.\n  operation f(\n    /// extern.cli.filters: { from: "p/Thing" }\n    where?: QueryExpr,\n    min?: integer\n  ) -> any\n',
    /clash with its own flags: min/,
  ],
]) {
  test(`the generator refuses ${label}`, () => {
    const { r } = runModules(g(body));
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, message);
  });
}

for (const [label, filters, message] of [
  ["a filter arm Core lacks", '[ { flag: "x", arm: "near" } ]', /not a Core condition kind/],
  [
    "a filter arm in Lumen spelling, not wire",
    '[ { flag: "x", arm: "containsAny" } ]',
    /not a Core condition kind/,
  ],
  ["a compare filter with no op", '[ { flag: "x", arm: "compare" } ]', /needs an `op`/],
  ["an op on a non-compare arm", '[ { flag: "x", arm: "has", op: "eq" } ]', /needs `arm: compare`/],
  [
    "a compare op Core lacks",
    '[ { flag: "x", arm: "compare", op: "approx" } ]',
    /needs `arm: compare` and one of/,
  ],
]) {
  test(`the generator refuses ${label}`, () => {
    const { r } = runModules(
      `module p {\n  /// description: T.\n  type T {\n    /// extern.cli.filters: ${filters}\n    n: integer\n  }\n}\n`,
    );
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, message);
  });
}

// bdp-cli §6.1 (gastownhall/bdp#885): a filter `where` has no own flag (cli-own-flags), and a
// type's own `selectors` are read and checked (cli-hint-closed, cli-selector-checked).
test("a filter `where` contributes no own flag, even with a `flag` hint", () => {
  const { r } = runModules(
    g(`  /// description: Find things.
  readonly operation find(
    /// extern.cli.filters: { from: "p/Thing" }
    /// extern.cli.flag: min
    where?: QueryExpr
  ) -> any
`),
  );
  assert.equal(r.status, 0, r.stderr);
});

const selType = (hint) =>
  `module p {\n  /// description: T.\n  ${hint}\n  type T {\n    /// extern.cli.filters: [ { flag: "late", arm: "has" } ]\n    title: string,\n    status: string,\n    owner?: ref<T>\n  }\n}\n`;

test("a type's selectors lower onto its type entry", () => {
  const { r, catalog } = runModules(
    selType(
      '/// extern.cli.selectors: [ { flag: "brief", selector: { include: [/title, status] } }, { flag: "full", selector: { omit: [/status], expand: [owner] } } ]',
    ),
  );
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(catalog.types[0].metadata.extern.cli.selectors, [
    { flag: "brief", selector: { include: ["/title", "status"] } },
    { flag: "full", selector: { omit: ["/status"], expand: ["owner"] } },
  ]);
});

for (const [label, hint, message] of [
  ["an unknown type hint", "/// extern.cli.mount: /x", /not a type hint/],
  [
    "a selector pointer at a property the type lacks",
    '/// extern.cli.selectors: [ { flag: "brief", selector: { include: [/nope] } } ]',
    /name no property of `T`/,
  ],
  [
    "a selector key Core's selector lacks",
    '/// extern.cli.selectors: [ { flag: "brief", selector: { pick: [/title] } } ]',
    /a selector has only/,
  ],
  [
    "a selector with no flag",
    "/// extern.cli.selectors: [ { selector: { include: [/title] } } ]",
    /is `\{ flag, selector \}`/,
  ],
  [
    "two selectors on one flag",
    '/// extern.cli.selectors: [ { flag: "b", selector: { include: [/title] } }, { flag: "b", selector: { omit: [/title] } } ]',
    /clashes with `--b` from a selector/,
  ],
  [
    "a selector flag that clashes with a filter flag",
    '/// extern.cli.selectors: [ { flag: "late", selector: { include: [/title] } } ]',
    /clashes with `--late` from the filter on `title`/,
  ],
]) {
  test(`the generator refuses ${label}`, () => {
    const { r } = runModules(selType(hint));
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, message);
  });
}

test("the generator refuses type hints on a type that is not a record", () => {
  const { r } = runModules(
    'module p {\n  /// description: T.\n  /// extern.cli.selectors: [ { flag: "b", selector: { include: [/x] } } ]\n  type T is string\n}\n',
  );
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /go on a record type/);
});

// Dotted declaration names (donnabox/lumen modules.md; Donna 2026-12-11): `operation a.b.f` is
// `module a.b { operation f }`, in or out of a block, and reopening a module merges it.
test("a dotted operation name is its modules, and modules reopen", () => {
  const { r, catalog } = runModules(
    [
      "/// description: Add a waiter.",
      "operation issue.gate.addWaiter(gate: string) -> any",
      "",
      "module issue {",
      "  /// description: List waiters.",
      "  readonly operation gate.list() -> any",
      "}",
      "",
      "module issue {",
      "  /// description: Close.",
      "  operation close(id: string) -> any",
      "}",
      "",
    ].join("\n"),
  );
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(
    catalog.callables.map((c) => [c.path, c.operation, c.cli]),
    [
      ["issue/gate/addWaiter", "addWaiter", "gate add-waiter"],
      ["issue/gate/list", "list", "gate list"],
      ["issue/close", "close", "close"],
    ],
  );
});

test("the extract lowers core and type qualifiers away, keeps dotted operation names, and leaves prose alone", () => {
  const out = execFileSync(
    "python3",
    [
      "-c",
      "import importlib.util,sys;s=importlib.util.spec_from_file_location('x',sys.argv[1]);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);print(m.lower_module_names(sys.stdin.read()),end='')",
      path.join(root, "scripts", "lumen-md-extract.py"),
    ],
    {
      encoding: "utf8",
      input: [
        "type core.Scope is string",
        'type issue.gate.Gate { scope: core.Scope, owner: issue.Person, note: "core.Scope" }',
        "operation issue.gate.add(s: Scope) -> core.Rev",
        "using issue.gate",
        "/// see core.lumen#Scope",
        "---: Wraps [[core.lumen#delete]],",
        "  continued: [[core.lumen#put]].",
        "---: |",
        "  As [[core.lumen#show]].",
        "---",
        "x-go-type: json.RawMessage",
        "---",
        "type issue.Note { at: core.Rev } // vs core.Rev",
      ].join("\n"),
    },
  );
  assert.equal(
    out,
    [
      "type Scope is string",
      'type Gate { scope: Scope, owner: Person, note: "core.Scope" }',
      "operation issue.gate.add(s: Scope) -> Rev",
      "/// see core.lumen#Scope",
      "---: Wraps [[core.lumen#delete]],",
      "  continued: [[core.lumen#put]].",
      "---: |",
      "  As [[core.lumen#show]].",
      "---",
      "x-go-type: json.RawMessage",
      "---",
      "type Note { at: Rev } // vs core.Rev",
    ].join("\n"),
  );
});

// Parameter aliases (bdp-cli §6.1, Brianna 2026-12-11): extra long flags for one value, in the
// same clash check as `flag`.
test("a parameter's aliases are extra flags for it", () => {
  const { r, catalog } = runModules(
    "/// description: Close.\noperation p.close(\n  /// extern.cli.aliases: [comment, resolution]\n  reason?: string\n) -> any\n",
  );
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(paramHints(catalog.callables[0]).reason, {
    aliases: ["comment", "resolution"],
  });
});

for (const [label, params, message] of [
  [
    "an alias that clashes with another parameter's flag",
    "  /// extern.cli.aliases: [note]\n  reason?: string,\n  note?: string",
    /`--note` comes from both/,
  ],
  [
    "a dashed alias",
    "  /// extern.cli.aliases: [--note]\n  reason?: string",
    /bare long flag names/,
  ],
]) {
  test(`the generator refuses ${label}`, () => {
    const { r } = runModules(`/// description: Close.\noperation p.close(\n${params}\n) -> any\n`);
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, message);
  });
}

// A file-level module header (donnabox/lumen modules.md; Donna 2026-12-11): `module issue` before
// every declaration makes `issue` the module of the whole file; dotted names are relative to it.
test("a file-level module header is the module of every operation", () => {
  const { r, catalog } = runModules(
    "module issue\n\n/// description: Close.\noperation close(id: string) -> any\n\n/// description: Add.\noperation gate.add() -> any\n",
  );
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(
    catalog.callables.map((c) => [c.path, c.cli]),
    [
      ["issue/close", "close"],
      ["issue/gate/add", "gate add"],
    ],
  );
});

test("the generator refuses a module header after a declaration", () => {
  const { r } = runModules("/// description: A.\noperation p.a() -> any\n\nmodule issue\n");
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /must come before every declaration/);
});

// bdp-cli `cli-own-flags`: a positional or source parameter has a flag when its `flag` hint names
// one, and that flag joins the clash check.
for (const [label, params] of [
  [
    "a positional parameter's explicit flag that clashes",
    "  /// extern.cli.positional: 0\n  /// extern.cli.flag: id\n  ref: string,\n  /// extern.cli.aliases: [id]\n  other?: string",
  ],
  [
    "a source parameter's explicit flag that clashes",
    '  /// extern.cli.source: { file: "body-file" }\n  /// extern.cli.flag: description\n  body: string,\n  description?: string',
  ],
]) {
  test(`the generator refuses ${label}`, () => {
    const { r } = runModules(`/// description: S.\noperation p.s(\n${params}\n) -> any\n`);
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, /comes from both/);
  });
}

// Front matter may name the file's module (`module: issue`) and its usings (donnabox/lumen
// modules.md; Donna 2026-12-11); a header too is an error.
function runWithFrontMatter(source, frontMatter) {
  const dir = mkdtempSync(path.join(tmpdir(), "cli-fm-"));
  writeFileSync(path.join(dir, "p.lumen"), source);
  writeFileSync(path.join(dir, "p.lumen.md"), `---\n${frontMatter}\n---\n# p\n`);
  const r = spawnSync(
    "python3",
    [generator, path.join(dir, "p.lumen"), path.join(dir, "p.json"), path.join(dir, "p.lumen.md")],
    { encoding: "utf8" },
  );
  const catalog =
    r.status === 0 ? JSON.parse(readFileSync(path.join(dir, "p.json"), "utf8")) : null;
  return { r, catalog };
}

test("front matter `module:` is the module of every operation", () => {
  const { r, catalog } = runWithFrontMatter(
    "/// description: Close.\noperation close(id: string) -> any\n",
    "extern.cli.mount: /\nmodule: issue\nusing: [stdlib]",
  );
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(
    catalog.callables.map((c) => [c.path, c.cli]),
    [["issue/close", "close"]],
  );
});

test("the generator refuses front matter `module:` beside a header", () => {
  const { r } = runWithFrontMatter(
    "module issue\n\n/// description: Close.\noperation close() -> any\n",
    "module: issue",
  );
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /front matter already names/);
});

// A default is typed through a named type's declaration (Brianna, from Donna's playtest).
function runCatalog(source) {
  const dir = mkdtempSync(path.join(tmpdir(), "cli-named-"));
  writeFileSync(path.join(dir, "p.lumen"), source);
  writeFileSync(path.join(dir, "p.lumen.md"), "# p\n");
  const r = spawnSync(
    "python3",
    [generator, path.join(dir, "p.lumen"), path.join(dir, "p.json"), path.join(dir, "p.lumen.md")],
    { encoding: "utf8" },
  );
  return {
    r,
    catalog: r.status === 0 ? JSON.parse(readFileSync(path.join(dir, "p.json"), "utf8")) : null,
  };
}
const named = (defaults) =>
  `type Prio is integer\ntype Kind = "bug" | "task"\n${op(
    "",
    `    /// extern.cli.default: ${defaults.p}\n    p?: Prio,\n    /// extern.cli.default: ${defaults.k}\n    k?: Kind,\n    /// extern.cli.default: ${defaults.d}\n    d?: Duration`,
  )}`;

test("a default on a named type is typed through its declaration", () => {
  const { r, catalog } = runCatalog(named({ p: 2, k: "task", d: "PT30M" }));
  assert.equal(r.status, 0, r.stderr);
  const text = JSON.stringify(catalog);
  assert.ok(text.includes('"default":2'), text);
  assert.ok(!text.includes('"default":"2"'), text);
  assert.ok(text.includes('"default":"task"'), text);
});

test("a named enum default outside its values is refused", () => {
  const { r } = runCatalog(named({ p: 2, k: "nope", d: "PT30M" }));
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /is not one of/);
});

test("a named integer default that is not an integer is refused", () => {
  const { r } = runCatalog(named({ p: "high", k: "task", d: "PT30M" }));
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /does not type-check/);
});

test("a Duration default must be ISO 8601", () => {
  const { r } = runCatalog(named({ p: 2, k: "task", d: "0s" }));
  assert.notEqual(r.status, 0);
  assert.match(r.stderr, /ISO 8601/);
});

// bdp#873 Q2: a return clause's description is Core's `Signature.returns.about`. The extract keeps
// it as `/// returns.description:` after the rejoined `) -> T` line, and the catalog carries it as
// `returnsAbout`. A literal union option's description has no slot yet and is still lifted out.
// Red/green: drop the `returns.description` line from `_rejoin_unprojected`, or its capture in the
// generator, and this fails.
test("a return clause's description reaches the catalog as returnsAbout (#873)", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "returns-about-"));
  const md = [
    "---",
    "extern.cli.mount: /",
    "---",
    "# p",
    "",
    "```lumen!",
    "module p {",
    "command make(",
    "    ---: The name.",
    "    name: string",
    "  )",
    "  ---: The made thing, with a comma.",
    "  -> any",
    "",
    "type Choice is",
    "  ---: The first.",
    '  "a"',
    '  | "b"',
    "}",
    "```",
    "",
  ].join("\n");
  writeFileSync(path.join(dir, "p.lumen.md"), md);
  execFileSync("python3", [
    "-c",
    "import importlib.util,sys;s=importlib.util.spec_from_file_location('x',sys.argv[1]);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);open(sys.argv[3],'w').write(m.extract(open(sys.argv[2]).read(),'p.lumen.md',lower=True))",
    path.join(root, "scripts", "lumen-md-extract.py"),
    path.join(dir, "p.lumen.md"),
    path.join(dir, "p.lumen"),
  ]);
  const lumen = readFileSync(path.join(dir, "p.lumen"), "utf8");
  assert.match(lumen, /\) -> any\n\s*\/\/\/ returns\.description: The made thing, with a comma\./);
  assert.match(lumen, /type Choice is "a" \| "b"/, "a union option is still rejoined");
  assert.doesNotMatch(lumen, /The first\./, "a union option's description is still lifted out");
  execFileSync("python3", [
    generator,
    path.join(dir, "p.lumen"),
    path.join(dir, "p.json"),
    path.join(dir, "p.lumen.md"),
  ]);
  const [c] = JSON.parse(readFileSync(path.join(dir, "p.json"), "utf8")).callables;
  assert.equal(c.returns, "any");
  assert.equal(c.returnsAbout, "The made thing, with a comma.");
});

test("every committed catalog entry whose source describes its return clause carries returnsAbout", () => {
  for (const pkg of ["issue", "memory", "ops", "stdlib"]) {
    const catalog = JSON.parse(
      readFileSync(path.join(root, `specs/generated/callables/${pkg}.callables.json`), "utf8"),
    );
    const extract = readFileSync(path.join(root, `specs/generated/packages/${pkg}.lumen`), "utf8");
    const described = (extract.match(/^\s*\/\/\/ returns\.description:/gm) ?? []).length;
    const carried = catalog.callables.filter((c) => typeof c.returnsAbout === "string").length;
    assert.equal(carried, described, pkg);
  }
});

// #912: `cli-flag-clash` counts short flags too. asdesired `issue/ready` had `sort` with `short: s`
// and a `status` filter with `short: s` on the same command, and the build accepted it. Red/green:
// drop `own_shorts` / `type_filter_shorts` from the generator and the three refusals pass the build.
const shortFixture = (filters, params) =>
  [
    "module p {",
    "  /// description: A thing.",
    "  type Thing {",
    `    /// extern.cli.filters: ${filters}`,
    "    status: string,",
    "    n?: integer",
    "  }",
    "",
    "  /// description: Ready things.",
    "  operation ready(",
    '    /// extern.cli.filters: { from: "p/Thing" }',
    "    where?: QueryExpr,",
    params,
    "  ) -> any",
    "}",
    "",
  ].join("\n");

for (const [label, filters, params, message] of [
  [
    "a parameter short that a filter short also gives",
    '[ { flag: "status", arm: "compare", op: "eq", short: "s" } ]',
    "    /// extern.cli.short: s\n    sort?: string",
    /`-s` comes from both `sort` and the filter `--status` of `p\/Thing`/,
  ],
  [
    "two parameters with the same short",
    '[ { flag: "status", arm: "compare", op: "eq" } ]',
    "    /// extern.cli.short: x\n    sort?: string,\n    /// extern.cli.short: x\n    limit?: integer",
    /`-x` comes from both `sort` and `limit`/,
  ],
  [
    "two filters on one type with the same short",
    '[ { flag: "status", arm: "compare", op: "eq", short: "s" }, { flag: "no-status", arm: "missing", short: "s" } ]',
    "    sort?: string",
    /filter short `-s` is on both `--status` and `--no-status`/,
  ],
]) {
  test(`the generator refuses ${label} (#912)`, () => {
    const { r } = runModules(shortFixture(filters, params));
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, message);
  });
}

test("distinct short flags from parameters and filters are accepted (#912)", () => {
  const { r } = runModules(
    shortFixture(
      '[ { flag: "status", arm: "compare", op: "eq", short: "s" } ]',
      "    /// extern.cli.short: o\n    sort?: string",
    ),
  );
  assert.equal(r.status, 0, r.stderr);
});

// bdp#873 Q3 (Donna 2026-12-11): the catalog carries each declaration's full `about`, verbatim, and
// no derived `summary`. Red/green: emit `summary` again, or drop the parameter `about` capture, and
// this fails.
test("operations, parameters, types and properties carry their about; no summary", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "cli-hints-about-"));
  writeFileSync(
    path.join(dir, "p.lumen"),
    [
      "module p {",
      "/// description: Make a thing. It takes a while, and the second sentence stays.",
      "command make(",
      "    /// description: The thing's name.",
      "    /// extern.cli.positional: 0",
      "    name: string,",
      "    opts?: {",
      "      /// description: A nested field, not a parameter.",
      "      name?: string",
      "    },",
      "    plain?: bool",
      "  ) -> any",
      "/// description: A thing.",
      "type Thing is Bead {",
      "  /// description: How big it is.",
      "  /// extern.cli.short: s",
      "  size: integer,",
      "  /// description: A note.",
      "  note?: string",
      "}",
      "}",
      "",
    ].join("\n"),
  );
  execFileSync("python3", [generator, path.join(dir, "p.lumen"), path.join(dir, "p.json")]);
  const catalog = JSON.parse(readFileSync(path.join(dir, "p.json"), "utf8"));
  const [c] = catalog.callables;
  assert.equal(c.about, "Make a thing. It takes a while, and the second sentence stays.");
  assert.equal("summary" in c, false);
  assert.deepEqual(
    c.parameters.map((p) => [p.name, p.about]),
    [
      ["name", "The thing's name."],
      ["opts", undefined],
      ["plain", undefined],
    ],
  );
  assert.deepEqual(catalog.types, [
    {
      type: "Thing",
      about: "A thing.",
      refines: "Bead",
      properties: [
        { name: "size", about: "How big it is.", metadata: { extern: { cli: { short: "s" } } } },
        { name: "note", about: "A note." },
      ],
    },
  ]);
});

test("no committed catalog carries a summary, and every operation carries its about", () => {
  for (const pkg of ["issue", "memory", "ops", "stdlib"]) {
    const catalog = JSON.parse(
      readFileSync(path.join(root, `specs/generated/callables/${pkg}.callables.json`), "utf8"),
    );
    for (const c of catalog.callables) {
      assert.equal("summary" in c, false, `${c.path} has a summary`);
      assert.equal(typeof c.about, "string", `${c.path} has no about`);
    }
  }
});

// Lydia/Shelly (bdp-rs#52): a client resolves a type word to its type from the catalog, and reads a
// type's registrations from its metadata. So the catalog exports every bead type (a record whose
// `refines` chain reaches Bead) with its `refines` and `abstract`, and each exported type's metadata
// bag as the source wrote it. Red/green: drop EMPTY_TYPE_RE, the bead-type rule, or `preceding_meta`
// from the generator and this fails.
test("bead types export with refines, abstract and their metadata bag; a rel type does not", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "cli-hints-subtypes-"));
  writeFileSync(
    path.join(dir, "p.lumen"),
    [
      op("", "    id: string"),
      "/// description: A unit of work.",
      "/// bdp.create: p/create",
      "/// bdp.update: p/update",
      "/// bdp.cutCandidate: [ a, b ]",
      "type Work is Bead {",
      "  /// description: Its title.",
      "  title: string,",
      "}",
      "",
      "/// description: A kind of work.",
      "abstract type Kind is Work {}",
      "",
      "/// description: A defect.",
      "/// bdp.storageClass: ephemeral",
      "type Bug is Kind {}",
      "",
      "type Link is rel<Work, Work> {}",
      "type Plain {",
      "  x: string,",
      "}",
      "",
    ].join("\n"),
  );
  execFileSync("python3", [generator, path.join(dir, "p.lumen"), path.join(dir, "p.json")]);
  const catalog = JSON.parse(readFileSync(path.join(dir, "p.json"), "utf8"));
  assert.deepEqual(catalog.types, [
    {
      type: "Work",
      about: "A unit of work.",
      refines: "Bead",
      properties: [{ name: "title", about: "Its title." }],
      metadata: { bdp: { create: "p/create", update: "p/update", cutCandidate: ["a", "b"] } },
    },
    { type: "Kind", about: "A kind of work.", abstract: true, refines: "Work", properties: [] },
    {
      type: "Bug",
      about: "A defect.",
      refines: "Kind",
      properties: [],
      metadata: { bdp: { storageClass: "ephemeral" } },
    },
  ]);
});

test("every committed issue type word has a catalog type refining Issue", () => {
  const catalog = JSON.parse(
    readFileSync(path.join(root, "specs/generated/callables/issue.callables.json"), "utf8"),
  );
  const subtypes = catalog.types.filter((t) => t.refines === "Issue").map((t) => t.type);
  assert.equal(subtypes.length, 13);
  assert.equal(catalog.types.find((t) => t.type === "Issue").refines, "Bead");
});

test("only array successes offer incremental delivery", () => {
  for (const ret of ["[integer]", "Result<[integer], string>", "[[integer]]"]) {
    const src = op("/// extern.bdp.produces: [json, jsonl, sse]\n", "    rows: [string]").replace(
      "-> integer",
      "-> " + ret,
    );
    const { r, catalog } = runCatalog(src);
    assert.equal(r.status, 0, r.stderr);
    const [entry] = catalog.callables;
    assert.deepEqual(entry.produces, ["json", "jsonl", "sse"]);
    assert.equal(entry.accepts, undefined);
    assert.equal(entry.parameters[0].type, "[string]");
    assert.equal(entry.returns, ret.startsWith("Result") ? "[integer]" : ret);
  }
  for (const [key, list, ret] of [
    ["accepts", "[jsonl]", "[integer]"],
    ["produces", "[jsonl]", "integer"],
    ["produces", "[jsonl]", "Result<integer, [string]>"],
    ["produces", "[jsonl]", "[integer] | [string]"],
    ["produces", "[jsonl]", "Result<[integer],string> | Result<integer,string>"],
    ["produces", "[json, json]", "[integer]"],
    ["produces", "[]", "[integer]"],
    ["produces", "[sse]", "seq<integer>"],
    ["produces", "[json]", "Result<integer, seq<string>>"],
  ]) {
    const src = op(`/// extern.bdp.${key}: ${list}\n`, "    rows: [string]").replace(
      "-> integer",
      "-> " + ret,
    );
    assert.notEqual(runCatalog(src).r.status, 0, src);
  }
  for (const arg of ["seq<string>", "[seq<string>]", "seq<seq<string>>"]) {
    assert.notEqual(runCatalog(op("", "    rows: " + arg)).r.status, 0, arg);
  }
});

test("streaming follows local structural array aliases without erasing the signature", () => {
  const src = op("/// extern.bdp.produces: [jsonl]\n", "").replace(
    "-> integer",
    "-> Result<Hits, string>",
  );
  const { catalog, r } = runCatalog("schema Rows is [integer]\nschema Hits is Rows\n" + src);
  assert.equal(r.status, 0, r.stderr);
  assert.equal(catalog.callables[0].returns, "Hits");
  for (const decl of [
    "schema Hits is Hits",
    "schema Hits is integer",
    "schema Hits is [integer] | [string]",
  ]) {
    assert.notEqual(runCatalog(decl + "\n" + src).r.status, 0);
  }
});

test("direct sequences advertise the right media and continuation controls", () => {
  const { paths, components } = JSON.parse(
    readFileSync(path.join(root, "specs/generated/openapi/core.openapi.json"), "utf8"),
  );
  const call = paths["/{opPath}/-/call"].post;
  assert.deepEqual(Object.keys(call.requestBody.content).sort(), ["application/json"]);
  assert.deepEqual(Object.keys(call.responses[200].content).sort(), [
    "application/json",
    "application/jsonl",
    "text/event-stream",
  ]);
  assert.ok(call.responses[406] && call.responses[415]);
  const changes = paths["/-/changes"].get;
  const cut = components.schemas.ExportBegin.properties;
  const resume = changes.parameters.find((p) => p.name === "after").schema;
  assert.equal(cut.changeOrdinal.$ref, "#/components/schemas/Ordinal");
  assert.equal(cut.changeOrdinal.$ref, resume.$ref);
  assert.equal(cut.cursor.$ref, "#/components/schemas/Cursor");
  assert.equal(components.schemas.Ordinal.type, "integer");
  assert.equal(components.schemas.Cursor.type, "string");
  assert.deepEqual(Object.keys(changes.responses[200].content).sort(), [
    "application/jsonl",
    "text/event-stream",
  ]);
  for (const read of [changes, paths["/-/enumerate"].get, paths["/{id}/-/revisions"].get]) {
    const names = read.parameters.map((p) => p.name);
    assert.ok(names.includes("after") && names.includes("limit"));
    assert.ok(read.responses[410]);
  }
  assert.ok(!Object.keys(paths).some((path) => /\/-\/(pull|push)$/.test(path)));
  assert.ok(!components.schemas.Channel);
});

// A loopback fixture for the example signature. The server and reader here
// exercise the wire contract independently of any deployed provider.
test("array declaration to descriptor GET, JSON POST and streamed settlement", async (t) => {
  const { createServer } = await import("node:http");
  const { once } = await import("node:events");
  const { default: Ajv } = await import("ajv/dist/2020.js");
  const { $defs } = JSON.parse(
    readFileSync(path.join(root, "specs/generated/schema/core.schema.json")),
  );
  const validate = (name) =>
    new Ajv({ strict: false, validateFormats: false }).compile({ $defs, $ref: "#/$defs/" + name });
  const requestOK = validate("Request");
  const replyOK = validate("Reply");
  const dir = mkdtempSync(path.join(tmpdir(), "bdp-array-"));
  const md = path.join(dir, "p.lumen.md");
  const extracted = path.join(dir, "p.lumen");
  writeFileSync(
    md,
    [
      "# Test package",
      "",
      "```lumen!",
      "---: Return the demo values.",
      "---bdp.path: p/demo",
      "---extern.bdp.produces: [json, jsonl, sse]",
      "fn demo() -> Result<[integer], string>",
      "```",
      "",
    ].join("\n"),
  );
  execFileSync("python3", [
    path.join(root, "scripts/lumen-md-extract.py"),
    "--attrs",
    md,
    extracted,
  ]);
  const { catalog, r } = runCatalog(readFileSync(extracted, "utf8"));
  assert.equal(r.status, 0, r.stderr);
  const [entry] = catalog.callables;
  const scalar = (of) => ({ kind: "scalar", of });
  const descriptor = {
    memberName: entry.operation,
    produces: entry.produces,
    signature: {
      success: { kind: "array", element: scalar(entry.returns.slice(1, -1)) },
      failure: scalar(entry.errors[0]),
    },
  };
  const id = "sys/packages/" + entry.path;
  const media = { json: "application/json", jsonl: "application/jsonl", sse: "text/event-stream" };
  const server = createServer(async (req, res) => {
    if (req.method === "GET" && req.url === "/" + id) {
      res.setHeader("Content-Type", media.json);
      return res.end(JSON.stringify({ id: { id, rev: "1" }, type: "operation", body: descriptor }));
    }
    if (req.method !== "POST" || req.url !== "/" + id + "/-/call") return res.writeHead(404).end();
    if (req.headers["content-type"] !== media.json) return res.writeHead(415).end();
    if (!descriptor.produces.some((k) => media[k] === req.headers.accept))
      return res.writeHead(406).end();
    let raw = "";
    for await (const chunk of req) raw += chunk;
    const request = JSON.parse(raw);
    if (!requestOK(request)) return res.writeHead(400).end();
    const key = request.idempotencyKey;
    const items = key === "empty" ? [] : [17, 23];
    const outcome =
      key === "late"
        ? { kind: "failure", error: "stopped" }
        : { kind: "success", value: req.headers.accept === media.json ? items : null };
    const reply = JSON.stringify({ callId: key, cause: "a1", outcome });
    res.setHeader("Content-Type", req.headers.accept);
    if (req.headers.accept === media.json) return res.end(reply);
    const sse = req.headers.accept === media.sse;
    for (const n of items) {
      res.write(sse ? "data: " + n + "\n\n" : n + "\n");
      if (key === "full" && n === 17) await once(server, "first-item-" + req.headers.accept);
    }
    if (key === "missing") return res.end();
    res.end(sse ? "event: reply\ndata: " + reply + "\n\n" : reply);
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  const url = "http://127.0.0.1:" + server.address().port + "/" + id;
  const rep = await (await fetch(url)).json();
  assert.ok(validate("rep")(rep));
  const operationOK = validate("Operation");
  assert.ok(operationOK(rep.body));
  assert.ok(!operationOK({ ...rep.body, produces: [] }));
  assert.ok(!operationOK({ ...rep.body, produces: ["json", "json"] }));
  assert.deepEqual(rep.body.signature.success, { kind: "array", element: scalar("integer") });
  assert.deepEqual(rep.body.produces, ["json", "jsonl", "sse"]);
  const post = (key, accept, type = media.json) =>
    fetch(url + "/-/call", {
      method: "POST",
      signal: AbortSignal.timeout(5000),
      headers: { Accept: accept, "Content-Type": type },
      body: JSON.stringify({ arguments: {}, idempotencyKey: key }),
    });
  assert.equal((await post("bad", media.json, media.jsonl)).status, 415);
  assert.equal((await post("bad", "text/plain")).status, 406);
  for (const format of rep.body.produces) {
    for (const key of ["full", "empty", "late", "missing"]) {
      if (format === "json" && ["late", "missing"].includes(key)) continue;
      const response = await post(key, media[format]);
      assert.equal(response.status, 200);
      assert.equal(response.headers.get("content-type"), media[format]);
      const lines = [];
      const separator = format === "sse" ? "\n\n" : "\n";
      let pending = "";
      // An item is available at its delimiter, even when a chunk boundary
      // lands inside the record. Only clean EOF settles the JSONL tail.
      for await (const chunk of response.body.pipeThrough(new TextDecoderStream())) {
        pending += chunk;
        if (format === "json") continue;
        const records = pending.split(separator);
        pending = records.pop();
        for (const record of records) {
          lines.push(record);
          if (key === "full" && lines.length === 1) {
            assert.equal(record, format === "sse" ? "data: 17" : "17");
            assert.ok(server.emit("first-item-" + media[format]));
          }
        }
      }
      if (format === "sse") assert.equal(pending, "");
      const end =
        format === "sse"
          ? lines.at(-1)?.startsWith("event: reply\n") && lines.pop().split("data: ")[1]
          : pending;
      if (key === "missing") {
        assert.ok(!end);
        continue;
      }
      const reply = JSON.parse(end);
      assert.ok(replyOK(reply), JSON.stringify(replyOK.errors));
      const items =
        format === "json"
          ? reply.outcome.value
          : lines.map((l) => JSON.parse(l.replace(/^data: /, "")));
      assert.deepEqual(items, key === "empty" ? [] : [17, 23]);
      if (key === "late") assert.deepEqual(reply.outcome, { kind: "failure", error: "stopped" });
      else if (format !== "json") assert.deepEqual(reply.outcome, { kind: "success", value: null });
    }
  }
});

test("Core parameter descriptions preserve the five additional operation signatures", async () => {
  const { default: finiteCore } = await import("./set1/finite-core.cjs");
  const source = execFileSync(
    "python3",
    [
      path.join(root, "scripts/lumen-md-extract.py"),
      "--attrs",
      "--markers",
      path.join(root, "specs/src/packages/core/core.lumen.md"),
    ],
    { encoding: "utf8" },
  );
  const finite = finiteCore(source);
  assert.doesNotMatch(finite, /^readonly operation revisions\(/m);
  for (const [before, after] of [
    ["readonly operation revisions(", "operation revisions("],
    ["epoch?: Epoch", "epoch: Epoch"],
    ["request: Request", "request: any"],
    ["stream<ChangeEvent>", "seq<ChangeEvent>"],
    ["bdp.path: core/types", "bdp.path: core/other"],
  ]) {
    assert.throws(() => finiteCore(source.replaceAll(before, after)), { name: "AssertionError" });
  }
});
