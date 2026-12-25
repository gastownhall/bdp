/**
 * Guard for the generator's required-set rule (`scripts/lumen-to-jsonschema.py`, #718).
 *
 * A NON-SETTABLE member (`computed` / `readonly`) is set by the service, never by a writer: the
 * `rep` access-mode rule refuses one on `create` and ignores one on `put`. One generated schema
 * serves reads and writes, so such a member is never `required` — otherwise a create validated
 * against the schema would demand the very value core refuses (BeadType.supertypes). A settable
 * member keeps its declared optionality; `initOnly` is settable (on create) and stays required.
 *
 * Red/green: drop NON_SETTABLE from parse_field and the computed/readonly assertions fail.
 *
 * A member with a DEFAULT (`m: T = v`) is never `required` either (#875, Lumen's rule B5): a
 * writer who omits it gets the default. Red/green: drop `opt = True` from the default branch of
 * parse_field and the defaulted-member assertions fail.
 *
 * A member's description (`---:`, lowered to `/// description:`) is its property's `description`
 * (#886, core Appendix C). Red/green: stop carrying `field_desc` in parse_decls and the
 * description assertions fail; compare redeclared members with their descriptions and the
 * refinement assertion fails.
 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const generator = path.join(path.dirname(fileURLToPath(import.meta.url)), "lumen-to-jsonschema.py");

const FIXTURE = `## Thing
/// description: demo record with every access mode
type Thing = {
  plain:             string,
  maybe?:            string,
  computed derived:  [ string ],
  readonly stamped:  string,
  initOnly fixed:    string
}
`;

function lower() {
  const dir = mkdtempSync(path.join(tmpdir(), "nonsettable-"));
  writeFileSync(path.join(dir, "f.lumen"), FIXTURE);
  execFileSync("python3", [generator, path.join(dir, "f.lumen"), path.join(dir, "f.json")]);
  return JSON.parse(readFileSync(path.join(dir, "f.json"), "utf8")).$defs.Thing;
}

test("computed and readonly members are never required; settable ones keep their optionality", () => {
  const thing = lower();
  assert.deepEqual(
    Object.keys(thing.properties).sort(),
    ["derived", "fixed", "maybe", "plain", "stamped"],
    "every member is still a property (a read carries it)",
  );
  assert.deepEqual([...thing.required].sort(), ["fixed", "plain"]);
});

test("the shipped core schema no longer requires BeadType.supertypes", () => {
  const core = JSON.parse(
    readFileSync(new URL("../specs/generated/schema/core.schema.json", import.meta.url), "utf8"),
  );
  const flat = JSON.stringify(core.$defs.BeadType);
  assert.ok(flat.includes('"supertypes"'), "supertypes is still a property");
  const required = (core.$defs.BeadType.allOf ?? [core.$defs.BeadType]).flatMap(
    (s) => s.required ?? [],
  );
  assert.equal(required.includes("supertypes"), false);
});

const DEFAULTED = `## Opts
/// description: demo record with defaulted members
type Opts = {
  name:    string,
  mode:    "a" | "b" = "a",
  limit:   integer = 10,
  marker:  string | null = null
}
`;

test("a member with a default is never required, and keeps its default (#875)", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "defaulted-"));
  writeFileSync(path.join(dir, "f.lumen"), DEFAULTED);
  execFileSync("python3", [generator, path.join(dir, "f.lumen"), path.join(dir, "f.json")]);
  const opts = JSON.parse(readFileSync(path.join(dir, "f.json"), "utf8")).$defs.Opts;
  assert.deepEqual(opts.required, ["name"]);
  assert.equal(opts.properties.mode.default, "a");
  assert.equal(opts.properties.limit.default, 10);
});

test("the shipped core schema does not require isType.match (#875)", () => {
  const core = JSON.parse(
    readFileSync(new URL("../specs/generated/schema/core.schema.json", import.meta.url), "utf8"),
  );
  const isType = core.$defs.listCondition.oneOf.find(
    (arm) => arm.properties?.kind?.const === "is-type",
  );
  assert.ok(isType, "listCondition has an is-type arm");
  assert.ok("match" in isType.properties, "match is still a property");
  assert.equal(isType.properties.match.default, "is-a");
  assert.equal((isType.required ?? []).includes("match"), false);
});

const DESCRIBED = `## Base
/// description: demo base record
type Base {
  /// description: Where it lives, with a comma, a {brace} and "quotes".
  where: string,
  /// description: How many.
  /// jsonschema = { minimum = 0 }
  count: integer,
  plain?: string
}

## Child
/// description: demo refinement redeclaring a base member
type Child is Base {
  /// description: Where the child lives.
  where: string
}

## Pick
/// description: demo union with a described inline arm
type Pick is union {
  /// description: The first arm.
  first { a: string }
  second { b: string }
}
`;

test("a member's description is its property's description (#886)", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "described-"));
  writeFileSync(path.join(dir, "f.lumen"), DESCRIBED);
  execFileSync("python3", [generator, path.join(dir, "f.lumen"), path.join(dir, "f.json")]);
  const defs = JSON.parse(readFileSync(path.join(dir, "f.json"), "utf8")).$defs;
  assert.equal(
    defs.Base.properties.where.description,
    'Where it lives, with a comma, a {brace} and "quotes".',
  );
  assert.equal(defs.Base.properties.count.description, "How many.");
  assert.equal(defs.Base.properties.count.minimum, 0, "a jsonschema attribute still applies");
  assert.equal("description" in defs.Base.properties.plain, false);
  assert.deepEqual(
    defs.Child.properties.where,
    { description: "Where the child lives.", type: "string" },
    "a redeclared member that differs only in its description is one member, not an allOf",
  );
  assert.equal(defs.Child.properties.count.description, "How many.", "inherited with its base's");
  assert.equal(defs.Pick.oneOf.length, 2, "a described union arm still lowers");
});

test("the shipped core schema carries member descriptions (#886)", () => {
  const core = JSON.parse(
    readFileSync(new URL("../specs/generated/schema/core.schema.json", import.meta.url), "utf8"),
  );
  assert.equal(
    core.$defs.ChangeEnvelope.properties.ordinal.description,
    "Position in the changefeed, assigned on append.",
  );
  // a narrowing keeps both constraints in an allOf, and its description beside it, not in a branch
  const rev = core.$defs.unpinned.properties.rev;
  assert.equal(typeof rev.description, "string");
  assert.equal(
    rev.allOf.some((b) => "description" in b),
    false,
  );
});

test("a record refinement declares its own openness (#1274)", (t) => {
  const dir = mkdtempSync(path.join(tmpdir(), "openness-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const input = path.join(dir, "f.lumen");
  const output = path.join(dir, "f.json");
  writeFileSync(
    input,
    `type Bead {}
type Station is Bead { label: string }
type Depot is Station { aisle: string, ...: any }
type Bin is Depot { slot: integer }
type Empty is Depot {}
type Open is Depot { ...: any }
type Alias is Depot
`,
  );
  execFileSync("python3", [generator, input, output]);
  const defs = JSON.parse(readFileSync(output, "utf8")).$defs;
  assert.equal(defs.Station.additionalProperties, false);
  assert.equal(defs.Depot.additionalProperties, true);
  assert.equal(defs.Bin.additionalProperties, false);
  assert.deepEqual(defs.Bin.required, ["label", "aisle", "slot"]);
  assert.equal(defs.Empty.additionalProperties, false);
  assert.deepEqual(defs.Empty.properties, defs.Depot.properties);
  assert.deepEqual(defs.Empty.required, defs.Depot.required);
  assert.equal(defs.Open.additionalProperties, true);
  assert.equal(defs.Alias.$ref, "#/$defs/Depot");

  execFileSync("python3", [generator, input, output, "--legacy-inherit-rest"]);
  const legacy = JSON.parse(readFileSync(output, "utf8")).$defs;
  assert.equal(legacy.Bin.additionalProperties, true);
  assert.equal(legacy.Empty.additionalProperties, true);
  assert.deepEqual(legacy.Bin.properties, defs.Bin.properties);
  assert.deepEqual(legacy.Bin.required, defs.Bin.required);
});

test("typed extras must not become unrestricted (#1237)", (t) => {
  const dir = mkdtempSync(path.join(tmpdir(), "typed-rest-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const input = path.join(dir, "f.lumen");
  const output = path.join(dir, "f.json");
  writeFileSync(
    input,
    `type Base { ...: string }
type Child is Base { ...: string }
type Closed is Child {}
type ResourceRef { id: string }
type Imports { ...: ResourceRef }
type Members { ...: { id: string } }
`,
  );
  execFileSync("python3", [generator, input, output]);
  const defs = JSON.parse(readFileSync(output, "utf8")).$defs;
  assert.deepEqual(defs.Base.additionalProperties, { type: "string" });
  assert.deepEqual(defs.Child.additionalProperties, { type: "string" });
  assert.equal(defs.Closed.additionalProperties, false);
  assert.deepEqual(defs.Imports.additionalProperties, { $ref: "#/$defs/ResourceRef" });
  assert.deepEqual(defs.Members.additionalProperties, defs.ResourceRef);
  execFileSync("python3", [generator, input, output, "--legacy-untyped-rest"]);
  const split = JSON.parse(readFileSync(output, "utf8")).$defs;
  assert.equal(split.Imports.additionalProperties, true);
  assert.equal(split.Closed.additionalProperties, false);
  writeFileSync(input, "type Base { ...: string }\ntype Child is Base { ...: any }\n");
  assert.throws(
    () => execFileSync("python3", [generator, input, output], { stdio: "pipe" }),
    /typed rest/,
  );
  execFileSync("python3", [generator, input, output, "--legacy-inherit-rest"]);
  const legacy = JSON.parse(readFileSync(output, "utf8")).$defs;
  assert.equal(legacy.Base.additionalProperties, true);
  assert.equal(legacy.Child.additionalProperties, true);
});
