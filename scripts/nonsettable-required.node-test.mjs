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
 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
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
