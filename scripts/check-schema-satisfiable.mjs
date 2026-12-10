/**
 * Gate helper: every generated object `$def` must ACCEPT a minimal instance built from its own
 * required members.
 *
 * WHY. A def can compile, match its committed copy, and list every member its source declares, and
 * still accept NOTHING. Closedness does not compose under `allOf`: `X is Base { … }` lowered to
 * `allOf: [Base (closed), { X's members (closed) }]`, so the base rejected every member X adds and
 * no document validated (#757). The compile check and check-schema-members.py both passed on
 * those schemas, since neither asks whether any document can satisfy a def.
 *
 * HOW. For each def, build a witness: an object holding every required property (through `allOf`
 * and `$ref`), each filled with a minimal value for its own schema (`const`/`enum` → the first
 * value, string → "x" (repeated to `minLength`), integer/number → `minimum` or 0, boolean → false,
 * array → `minItems` witnesses, object → recursively, `oneOf`/`anyOf` → the first option whose
 * witness validates). Then validate it with Ajv 2020, the validator `packages/conformance` uses.
 *
 * A def whose witness cannot be built is SKIPPED, and the skips are counted and named: a string
 * `pattern` (no regex inversion here), or a recursion that does not bottom out. So a clean run says
 * exactly how many defs it proved satisfiable.
 *
 * Usage: node scripts/check-schema-satisfiable.mjs [schemaDir]
 * Exit 0 with a summary, or 1 listing every def whose witness is rejected, with Ajv's first error.
 */
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import process from "node:process";
import Ajv2020 from "ajv/dist/2020.js";

const schemaDir = process.argv[2] ?? "specs/generated/schema";
const files = readdirSync(schemaDir)
  .filter((n) => n.endsWith(".schema.json"))
  .sort();
const ajv = new Ajv2020({ strict: false, allowUnionTypes: true, validateFormats: false });
const bundles = new Map();
for (const name of files) {
  const { $id, ...rest } = JSON.parse(readFileSync(path.join(schemaDir, name), "utf8"));
  bundles.set(name, rest);
  ajv.addSchema(rest, name);
}

class Skip extends Error {}

function resolve(ref, owner) {
  const [file, frag] = ref.split("#");
  const name = file || owner;
  let node = bundles.get(name);
  for (const key of (frag ?? "").split("/").filter(Boolean)) node = node?.[key];
  if (node === undefined) throw new Skip(`unresolved ${ref}`);
  return [node, name];
}

// The required properties and their schemas a def guarantees, through allOf and $ref.
function requiredOf(schema, owner, seen) {
  const props = new Map();
  const required = new Set();
  const visit = (s, o) => {
    if (s.$ref) {
      if (seen.has(s.$ref)) throw new Skip(`recursive ${s.$ref}`);
      const [t, to] = resolve(s.$ref, o);
      visit(t, to);
    }
    for (const sub of s.allOf ?? []) visit(sub, o);
    for (const [k, v] of Object.entries(s.properties ?? {}))
      if (!props.has(k)) props.set(k, [v, o]);
    for (const k of s.required ?? []) required.add(k);
  };
  visit(schema, owner);
  return [props, required];
}

function witness(schema, owner, depth = 0, seen = new Set()) {
  if (depth > 12) throw new Skip("too deep");
  if (schema === true || Object.keys(schema).length === 0) return "x";
  if ("const" in schema) return schema.const;
  if (schema.enum) return schema.enum[0];
  if (schema.$ref && !schema.allOf && !schema.properties) {
    if (seen.has(schema.$ref)) throw new Skip(`recursive ${schema.$ref}`);
    const [t, to] = resolve(schema.$ref, owner);
    return witness(t, to, depth + 1, new Set([...seen, schema.$ref]));
  }
  const options = schema.oneOf ?? schema.anyOf;
  if (options) {
    let last;
    for (const opt of options) {
      try {
        const w = witness(opt, owner, depth + 1, seen);
        if (validates(opt, owner, w)) return w;
        last = w;
      } catch (e) {
        if (!(e instanceof Skip)) throw e;
      }
    }
    if (last !== undefined) return last;
    throw new Skip("no option yields a witness");
  }
  const type = Array.isArray(schema.type) ? schema.type[0] : schema.type;
  if (type === "string" || (!type && schema.pattern)) {
    if (schema.pattern) throw new Skip(`pattern ${schema.pattern}`);
    return "x".repeat(Math.max(1, schema.minLength ?? 1));
  }
  if (type === "integer" || type === "number")
    return (
      schema.minimum ?? (schema.exclusiveMinimum !== undefined ? schema.exclusiveMinimum + 1 : 0)
    );
  if (type === "boolean") return false;
  if (type === "null") return null;
  if (type === "array") {
    const n = schema.minItems ?? 0;
    const items = [];
    for (let i = 0; i < n; i++) items.push(witness(schema.items ?? {}, owner, depth + 1, seen));
    return items;
  }
  // an object, possibly through allOf/$ref
  const [props, required] = requiredOf(schema, owner, seen);
  const out = {};
  for (const k of required) {
    const entry = props.get(k);
    out[k] = entry ? witness(entry[0], entry[1], depth + 1, seen) : "x";
  }
  return out;
}

function validates(schema, owner, value) {
  return ajv.compile(rebase(schema, owner))(value);
}

// Rewrite local `#/$defs/…` refs inside an inline schema to the owning bundle's filename, so the
// fragment compiles standalone against the registered bundles.
function rebase(schema, owner) {
  return JSON.parse(JSON.stringify(schema).replaceAll('"$ref":"#/', `"$ref":"${owner}#/`));
}

const failures = [];
const skipped = [];
let proved = 0;
for (const [name, bundle] of bundles) {
  for (const [def, schema] of Object.entries(bundle.$defs ?? {})) {
    const looksObject =
      schema.type === "object" ||
      schema.properties ||
      schema.allOf ||
      (schema.$ref && !schema.oneOf);
    if (!looksObject) continue;
    let w;
    try {
      w = witness(schema, name);
    } catch (e) {
      if (!(e instanceof Skip)) throw e;
      skipped.push(`${name}#${def} (${e.message})`);
      continue;
    }
    const validate = ajv.getSchema(`${name}#/$defs/${def}`);
    if (validate(w)) {
      proved += 1;
    } else {
      const err = validate.errors?.[0];
      failures.push(
        `${name}#${def}: rejects its own minimal instance ${JSON.stringify(w).slice(0, 120)} — ` +
          `${err?.instancePath || "/"} ${err?.message}${err?.params?.additionalProperty ? ` (${err.params.additionalProperty})` : ""}`,
      );
    }
  }
}

if (failures.length) {
  console.error(
    `${failures.length} def(s) accept no minimal instance (unsatisfiable or over-closed):`,
  );
  for (const f of failures) console.error(`  ${f}`);
  console.error(`(${proved} proved satisfiable; ${skipped.length} skipped)`);
  process.exit(1);
}
console.log(
  `${proved} object defs accept a minimal instance built from their required members ` +
    `(${skipped.length} skipped: ${skipped.join("; ") || "none"}).`,
);
