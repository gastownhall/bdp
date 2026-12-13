/**
 * Guard for the generator's declared-open union projection
 * (`scripts/lumen-to-jsonschema.py`, `/// jsonschema = { open = true }`).
 *
 * core.lumen declares two unions OPEN — IdentityBasis and Outcome's non-domain set —
 * where a reader MUST tolerate an unrecognized arm, so the GENERATED JSON Schema MUST
 * validate one. A closed union (plain `oneOf`/`enum`) rejects an unknown arm, which is
 * the bug #523 fixes. This test lowers a fixture carrying both an open VALUE union and
 * an open RECORD union (the latter with a `$ref` arm to a closed domain union, mirroring
 * Outcome -> Result), then checks the lowered SHAPE and, with the SAME Ajv 2020 validator
 * the conformance gate compiles bundles with, the four semantic cases the shape must get
 * right: known-valid accepts, known-MALFORMED rejects (strictness kept), unknown-arm
 * accepts (openness), missing discriminator rejects. A closed control union proves the
 * projection fires ONLY under the directive — absent the hint, closed as before.
 *
 * A union option that NAMES a record (`union { Created  Updated }`, not an inline `Tag { … }`) gets
 * its `kind` tag on that record, as an inline option does, so the record can be closed (#791).
 *
 * Red/green: remove `open_union`/the directive from the generator and the openness
 * assertions (unknown value string, unknown record kind) flip to rejection; restore
 * `additionalProperties: false` on the union's own arms and the #616 extension-member
 * assertions flip.
 */
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import Ajv2020 from "ajv/dist/2020.js";

const scriptsDir = path.dirname(fileURLToPath(import.meta.url));
const generator = path.join(scriptsDir, "lumen-to-jsonschema.py");

// An open value union, a closed domain union, an open record union that REFS the closed
// one (so its known-kind set must reach `ok`/`bad` one level down), and a closed control.
const FIXTURE = `## Basis
/// description: demo value union
/// jsonschema = { open = true }
type Basis = union {
  "a"
  "b"
}

## Inner
/// description: demo closed domain union
type Inner = union {
  ok { v: string }
  bad { e: string }
}

## Fate
/// description: demo open record union with a ref arm
/// jsonschema = { open = true }
type Fate<T> = union {
  Inner
  boom { problem: string }
  stopped { reason?: string }
}

## ClosedCtl
/// description: demo closed record union (control)
type ClosedCtl = union {
  one { a: string }
  two { b: string }
}
`;

function lowerFixture() {
  const dir = mkdtempSync(path.join(tmpdir(), "open-union-"));
  const src = path.join(dir, "fixture.lumen");
  const out = path.join(dir, "fixture.schema.json");
  writeFileSync(src, FIXTURE);
  execFileSync("python3", [generator, src, out], { encoding: "utf8" });
  return JSON.parse(readFileSync(out, "utf8"));
}

const bundle = lowerFixture();
const defs = bundle.$defs;

// A validator built exactly as scripts/compile-generated-schemas.mjs builds it, so
// "validates here" means "validated the same way the conformance gate validates wire".
function validatorFor(defName) {
  const ajv = new Ajv2020({ strict: false, allowUnionTypes: true, validateFormats: false });
  const { $id, ...rest } = bundle;
  ajv.addSchema(rest, "fixture");
  return ajv.compile({ $ref: `fixture#/$defs/${defName}` });
}

test("the open directive is CONSUMED, never emitted as a schema keyword", () => {
  assert.equal(
    JSON.stringify(bundle).includes('"open"'),
    false,
    "`open` leaked into the generated schema",
  );
});

test("an open VALUE union (Basis) lowers to an open enum: known consts + a not-known escape", () => {
  // Same partition rule as the record union: enumerate the known members as strict `const`
  // arms, then ONE escape arm admitting any other string. Not a bare `type:string` — the
  // known set is normative, so codegen sees `"a"|"b"|string`, not just `string`.
  assert.deepEqual(defs.Basis, {
    description: "demo value union",
    oneOf: [{ const: "a" }, { const: "b" }, { type: "string", not: { enum: ["a", "b"] } }],
  });
  assert.ok(Array.isArray(defs.Basis.oneOf), "Basis is a oneOf, not a bare type:string");
  assert.equal(defs.Basis.oneOf.length, 3, "two known consts + one not-known escape arm");
  const ok = validatorFor("Basis");
  assert.equal(ok("a"), true, "a known value validates (via its const, NOT the escape)");
  assert.equal(ok("writer-did-not-exist-yet"), true, "an UNRECOGNIZED value is tolerated");
  assert.equal(ok(""), true, "the empty string is tolerated (fully open, unconstrained)");
  assert.equal(ok(123), false, "a non-string is still rejected");
});

test("an open RECORD union (Fate) keeps strict known arms + a kind-excluding fallback", () => {
  const arms = defs.Fate.oneOf;
  assert.equal(defs.Fate.discriminator.propertyName, "kind", "discriminator kept");
  const fallback = arms.at(-1);
  // the fallback excludes EVERY known kind, including ok/bad reached through the Inner ref
  assert.deepEqual(fallback, {
    type: "object",
    required: ["kind"],
    properties: { kind: { type: "string", not: { enum: ["ok", "bad", "boom", "stopped"] } } },
  });
  assert.equal(
    "additionalProperties" in fallback,
    false,
    "the fallback must admit an unknown arm's own members",
  );

  const ok = validatorFor("Fate");
  assert.equal(ok({ kind: "ok", v: "x" }), true, "a valid known arm validates");
  assert.equal(ok({ kind: "boom", problem: "p" }), true, "another valid known arm validates");
  assert.equal(
    ok({ kind: "ok" }),
    false,
    "a MALFORMED known arm is still rejected (strictness kept, not swallowed by the fallback)",
  );
  assert.equal(ok({ kind: "mystery", any: 1 }), true, "an UNRECOGNIZED arm is tolerated");
  // #616: each of the union's own arms is an OPEN record — a reader ignores a member it
  // does not know, so a known arm carrying an extension member validates, per known arm.
  assert.equal(
    ok({ kind: "boom", problem: "p", ext: 1 }),
    true,
    "a known arm (boom) with an extension member validates",
  );
  assert.equal(
    ok({ kind: "stopped", ext: "x" }),
    true,
    "a known arm (stopped) with an extension member validates",
  );
  assert.equal(
    ok({ kind: "boom", ext: 1 }),
    false,
    "an open arm still requires its own members (boom without problem is rejected)",
  );
  for (const arm of arms.slice(1, 3)) {
    assert.equal("additionalProperties" in arm, false, "the union's own arms are open records");
  }
  // The `$ref` arm keeps its declaration's lowering: Inner is a closed union of its own.
  assert.equal(
    ok({ kind: "ok", v: "x", ext: 1 }),
    false,
    "the closed referenced union stays closed",
  );
  assert.equal(ok({ problem: "p" }), false, "an object with no discriminator is rejected");
});

test("a union WITHOUT the directive stays closed (projection fires only when declared)", () => {
  // control union + the referenced domain union are both plain closed oneOf+discriminator
  for (const name of ["ClosedCtl", "Inner"]) {
    assert.ok(Array.isArray(defs[name].oneOf), `${name} is a oneOf`);
    assert.equal(
      defs[name].oneOf.some((a) => a.properties?.kind?.not),
      false,
      `${name} has no open fallback arm`,
    );
  }
  const ctl = validatorFor("ClosedCtl");
  assert.equal(ctl({ kind: "one", a: "x" }), true, "a known closed arm validates");
  assert.equal(ctl({ kind: "three" }), false, "a closed union REJECTS an unknown arm");
});

// #791: an option that names a record. The tag is the option's name in kebab-case, declared on the
// record itself, first and required, so the record stays closed and still validates a real event.
// Red/green: drop the "tag the records a union names" pass and every assertion here fails.
const NAMED = `## Thing
/// description: demo base record
type Thing {
  at: string
}

## MadeOne
/// description: demo option, a refinement of Thing
type MadeOne is Thing {
  made: string
}

## GoneAway
/// description: demo option, a plain record
type GoneAway {
  why?: string
}

## Happened
/// description: demo union whose options name records
type Happened is union {
  MadeOne
  GoneAway
}
`;

function lowerNamed() {
  const dir = mkdtempSync(path.join(tmpdir(), "named-arms-"));
  writeFileSync(path.join(dir, "n.lumen"), NAMED);
  execFileSync("python3", [generator, path.join(dir, "n.lumen"), path.join(dir, "n.json")]);
  return JSON.parse(readFileSync(path.join(dir, "n.json"), "utf8"));
}

test("a union option that names a record declares its kind on the record, which stays closed", () => {
  const named = lowerNamed();
  const d = named.$defs;
  assert.deepEqual(d.MadeOne.properties.kind, { const: "made-one" });
  assert.deepEqual(d.GoneAway.properties.kind, { const: "gone-away" });
  assert.equal(d.MadeOne.required[0], "kind");
  assert.equal(d.GoneAway.required[0], "kind");
  assert.equal(d.MadeOne.additionalProperties, false);
  assert.equal(d.GoneAway.additionalProperties, false);
  assert.equal("kind" in d.Thing.properties, false, "the base is not an option and gets no tag");

  const ajv = new Ajv2020({ strict: false, allowUnionTypes: true, validateFormats: false });
  const { $id, ...rest } = named;
  ajv.addSchema(rest, "named");
  const v = ajv.compile({ $ref: "named#/$defs/Happened" });
  assert.equal(v({ kind: "made-one", at: "t", made: "x" }), true, "a tagged event validates");
  assert.equal(v({ kind: "gone-away" }), true);
  assert.equal(v({ at: "t", made: "x" }), false, "an event with no tag is rejected");
  assert.equal(v({ kind: "gone-away", at: "t" }), false, "a member the option lacks is rejected");
  assert.equal(v({ kind: "made-one", at: "t", made: "x", extra: 1 }), false, "closed");
});

test("the shipped ChangeEvent options declare their kind and are closed", () => {
  const core = JSON.parse(
    readFileSync(path.join(scriptsDir, "../specs/generated/schema/core.schema.json"), "utf8"),
  );
  const tags = {
    Created: "created",
    Updated: "updated",
    Deleted: "deleted",
    CallEnter: "call-enter",
    CallLeave: "call-leave",
  };
  for (const [name, tag] of Object.entries(tags)) {
    const rec = core.$defs[name];
    assert.deepEqual(rec.properties.kind, { const: tag }, name);
    assert.equal(rec.required[0], "kind", name);
    assert.equal(rec.additionalProperties, false, name);
  }
});
