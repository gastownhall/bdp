/**
 * Guard for named generic instances in the schema generator (`scripts/lumen-to-jsonschema.py`).
 *
 * A generic declaration that carries `extern.jsonschema.name: "{T}Page"` gets one named schema per
 * use with concrete arguments: `Page<Item>` is `$defs/ItemPage`, `Page`'s schema with `T := Item`.
 * A named alias `type X is Page<Item>` IS that instance under X's name, and every other use refs X.
 * A generic without the attribute erases as before (its uses ref the base def). A name that clashes
 * with a declared type, a template that misses a parameter, and an argument with no schema name
 * all fail the build.
 *
 * Red/green: drop the `GENERICS` branch from `lower_generic` and the instance assertions fail.
 */
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const generator = path.join(path.dirname(fileURLToPath(import.meta.url)), "lumen-to-jsonschema.py");

const PAGE = `## Page
/// description: One window.
/// extern.jsonschema.name: "{T}Page"
type Page<T> {
  items:   [T],
  cursor?: string
}

## Item
type Item {
  name: string
}
`;

function run(source, extra = [], files = {}) {
  const dir = mkdtempSync(path.join(tmpdir(), "generic-instances-"));
  writeFileSync(path.join(dir, "f.lumen"), source);
  for (const [name, text] of Object.entries(files)) writeFileSync(path.join(dir, name), text);
  const args = extra.map((a) => (a.startsWith("@") ? path.join(dir, a.slice(1)) : a));
  const r = spawnSync(
    "python3",
    [generator, path.join(dir, "f.lumen"), path.join(dir, "f.json"), ...args],
    {
      encoding: "utf8",
    },
  );
  if (r.status !== 0) return { status: r.status, stderr: r.stderr };
  return { status: 0, defs: JSON.parse(readFileSync(path.join(dir, "f.json"), "utf8")).$defs };
}

function lower(source, extra, files) {
  const r = run(source, extra, files);
  assert.equal(r.status, 0, r.stderr);
  return r.defs;
}

function refuses(source, pattern) {
  const r = run(source);
  assert.notEqual(r.status, 0, "the build should fail");
  assert.match(r.stderr, pattern);
}

test("a use of a templated generic gets its own named schema with typed members", () => {
  const defs = lower(`${PAGE}
## Holder
type Holder {
  page: Page<Item>
}
`);
  assert.deepEqual(defs.Holder.properties.page, { $ref: "#/$defs/ItemPage" });
  assert.deepEqual(defs.ItemPage.properties.items, {
    type: "array",
    items: { $ref: "#/$defs/Item" },
  });
  assert.equal(defs.ItemPage.description, "One window.");
  assert.deepEqual(defs.ItemPage.required, ["items"]);
  assert.deepEqual(
    defs.Page.properties.items,
    { type: "array", items: {} },
    "the base def still erases",
  );
});

test("the template is read with or without quotes", () => {
  const defs = lower(`${PAGE.replace('"{T}Page"', "{T}Page")}
## Holder
type Holder {
  page: Page<Item>
}
`);
  assert.ok(defs.ItemPage, "the instance is named from an unquoted template");
});

test("a named alias is the instance itself, and other uses ref it", () => {
  const defs = lower(`${PAGE}
## ItemWindow
/// description: The items, a window at a time.
type ItemWindow is Page<Item>

## Holder
type Holder {
  page: Page<Item>
}
`);
  assert.equal(defs.ItemWindow.description, "The items, a window at a time.");
  assert.deepEqual(defs.ItemWindow.properties.items, {
    type: "array",
    items: { $ref: "#/$defs/Item" },
  });
  assert.deepEqual(defs.Holder.properties.page, { $ref: "#/$defs/ItemWindow" });
  assert.equal(defs.ItemPage, undefined, "no second schema for the aliased use");
});

test("nested arguments are named first", () => {
  const defs = lower(`${PAGE}
## Box
/// extern.jsonschema.name: "{T}Box"
type Box<T> {
  value: T
}

## Holder
type Holder {
  pages: Page<Box<Item>>
}
`);
  assert.deepEqual(defs.Holder.properties.pages, { $ref: "#/$defs/ItemBoxPage" });
  assert.deepEqual(defs.ItemBoxPage.properties.items.items, { $ref: "#/$defs/ItemBox" });
  assert.deepEqual(defs.ItemBox.properties.value, { $ref: "#/$defs/Item" });
});

test("a generic without a template, or a use whose arguments are all any, refs the base def", () => {
  const defs = lower(`${PAGE}
## Pair
type Pair<A, B> {
  left: A,
  right: B
}

## Holder
type Holder {
  pair: Pair<Item, Item>,
  any: Page<any>
}
`);
  assert.deepEqual(defs.Holder.properties.pair, { $ref: "#/$defs/Pair" });
  assert.deepEqual(defs.Holder.properties.any, { $ref: "#/$defs/Page" });
});

test("a core generic and its alias reach a package through --generic-source", () => {
  const core = `${PAGE}
## ItemWindow
type ItemWindow is Page<Item>

## Thing
type Thing {
  id: string
}
`;
  const defs = lower(
    `## Holder
type Holder {
  things: Page<Thing>,
  items: Page<Item>
}
`,
    ["--generic-source", "@core.lumen"],
    { "core.lumen": core },
  );
  assert.deepEqual(defs.Holder.properties.things, { $ref: "#/$defs/ThingPage" });
  assert.deepEqual(defs.ThingPage.properties.items.items, { $ref: "#/$defs/Thing" });
  assert.deepEqual(
    defs.Holder.properties.items,
    { $ref: "#/$defs/ItemWindow" },
    "core's alias names it",
  );
});

test("an instance name that clashes with a declared type fails the build", () => {
  refuses(
    `${PAGE}
## ItemPage
type ItemPage {
  other: string
}

## Holder
type Holder {
  page: Page<Item>
}
`,
    /names its schema ItemPage, which is already a declared type/,
  );
});

test("a template that leaves out a parameter fails the build", () => {
  refuses(
    `## Pair
/// extern.jsonschema.name: "{A}Pair"
type Pair<A, B> {
  left: A,
  right: B
}
`,
    /must use each of its parameters/,
  );
});

test("an argument with no schema name fails the build", () => {
  refuses(
    `${PAGE}
## Holder
type Holder {
  page: Page<[Item]>
}
`,
    /has no schema name to put in a name template/,
  );
});

test("the shipped core schema types ResourcePage's items", () => {
  const core = JSON.parse(
    readFileSync(new URL("../specs/generated/schema/core.schema.json", import.meta.url), "utf8"),
  );
  // the member's description rides along (#886); the shape is what this test is about
  const { description, ...items } = core.$defs.ResourcePage.properties.items;
  assert.deepEqual(items, {
    type: "array",
    items: { $ref: "#/$defs/ProjectedResource" },
  });
  assert.equal(core.$defs.Page, undefined);
  assert.equal(core.$defs.ReadRequest, undefined);
  assert.deepEqual(core.$defs.ResourcePage.required, ["items"]);
  assert.equal(core.$defs.ResourcePage.additionalProperties, false);
  assert.equal(core.$defs.ResourcePage.properties.cursor.$ref, "#/$defs/Cursor");
});
