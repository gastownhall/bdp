/**
 * Guard for the CLI hints in the generated callables (`scripts/lumen-to-callables.py`, bdp#699).
 *
 * Donna ruled (2026-12-11) that an operation's CLI hints hang off its Operation bead's `metadata`,
 * at `metadata.extern.cli`: `name`, `aliases`, `hidden`, `mount` (from the package front matter),
 * and `parameters` keyed by parameter name. Each catalog entry carries that block, so a service
 * loads it into the bead and a CLI renders from it.
 *
 * Two directions are checked against the committed packages:
 *   - every `extern.cli.*` hint the source declares on an operation or a parameter is emitted;
 *   - every emitted hint traces back to a source hint (or, for `mount`, the front matter).
 * Type-level hints (on a record's fields) belong on the BeadType bead and are not emitted here.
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
const OP = /^(?:idempotent\s+|safe\s+)?(?:command|fn)\s+([A-Za-z_]\w*)/;

/** The operation-level and parameter-level hints a lowered package source declares. */
function sourceHints(pkg) {
  const lines = readFileSync(
    path.join(root, `specs/generated/packages/${pkg}.lumen`),
    "utf8",
  ).split("\n");
  const out = [];
  let pending = [];
  let op = null;
  let depth = 0;
  for (const line of lines) {
    const h = line.match(HINT);
    if (h) {
      pending.push([h[1], h[2]]);
      continue;
    }
    const s = line.trim();
    // other doc lines (a description) may sit between a hint and what it annotates
    if (s.startsWith("///")) continue;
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

/** The hints the committed catalog emits, as the same `op.key` / `op.parameters.p.key` paths. */
function emittedHints(pkg) {
  const catalog = JSON.parse(
    readFileSync(path.join(root, `specs/generated/callables/${pkg}.callables.json`), "utf8"),
  );
  const out = [];
  for (const c of catalog.callables) {
    const cli = c.metadata?.extern?.cli ?? {};
    for (const [k, v] of Object.entries(cli)) {
      if (k === "mount") continue;
      if (k === "parameters") {
        for (const [p, hs] of Object.entries(v))
          for (const hk of Object.keys(hs)) out.push(`${c.operation}.parameters.${p}.${hk}`);
      } else out.push(`${c.operation}.${k}`);
    }
  }
  return out.sort();
}

test("every operation and parameter hint in the packages is emitted, and nothing else is", () => {
  for (const pkg of PACKAGES) {
    assert.deepEqual(
      emittedHints(pkg),
      sourceHints(pkg),
      `${pkg}: source hints and emitted hints differ`,
    );
  }
});

test("mount comes from the front matter, on every operation that has hints", () => {
  const expected = { issue: "/", memory: "/memory", ops: "/ops", stdlib: "/" };
  for (const pkg of PACKAGES) {
    const catalog = JSON.parse(
      readFileSync(path.join(root, `specs/generated/callables/${pkg}.callables.json`), "utf8"),
    );
    for (const c of catalog.callables) {
      if (c.metadata)
        assert.equal(c.metadata.extern.cli.mount, expected[pkg], `${pkg}.${c.operation}`);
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
      '/// extern.cli.name: "dep add"\n/// extern.cli.aliases: [link, /link]\n',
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
        aliases: ["link", "/link"],
        mount: "/p",
        parameters: {
          id: { positional: 0 },
          priority: { short: "p", default: 2 },
          dryRun: { flag: "dry-run", default: false },
        },
      },
    },
  });
});

for (const [label, hints, params, message] of [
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
]) {
  test(`the generator refuses ${label}`, () => {
    const r = run(op(hints, params));
    assert.notEqual(r.status, 0, `${label} was accepted`);
    assert.match(r.stderr, message);
  });
}
