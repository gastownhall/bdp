// Executable example for the three properties in the distribution chapter.
// The service supplies defaults before validation. AJV never mutates inputs.
const assert = require("node:assert/strict");
const Ajv = require("ajv/dist/2020.js");

module.exports = (schema, chapter) => {
  const example = chapter.split("Its reflected record has the following shape.")[1];
  const record = JSON.parse(example.split("```json")[1].split("```")[0]);
  assert.ok(schema(record), JSON.stringify(schema.errors));
  const [priority, note, comment] = record.properties;
  assert.equal(priority.required, true);
  assert.equal(priority.default, 2);
  assert.equal(note.default, null);
  assert.ok(!Object.hasOwn(comment, "default"));

  const ajv = new Ajv();
  const integer = ajv.compile({ type: "integer" });
  const valid = ajv.compile({
    type: "object",
    properties: { priority: { type: "integer" }, note: {}, comment: {} },
    required: ["priority"],
    additionalProperties: false,
  });
  function install(properties) {
    const defaults = {};
    for (const field of properties) {
      if (!Object.hasOwn(field, "default")) continue;
      if (field.access === "computed") throw new Error("computed default");
      if (field.name === "priority" && !integer(field.default)) throw new Error("invalid default");
      defaults[field.name] = field.default;
    }
    return defaults;
  }

  assert.throws(() => install([{ ...priority, default: "2" }]), /invalid default/);
  assert.throws(() => install([{ ...note, access: "computed" }]), /computed default/);
  const defaults = install(record.properties);
  assert.deepEqual(defaults, { priority: 2, note: null });
  const settled = new Map();
  function write(key, mode, body, currentDefaults) {
    if (settled.has(key)) return settled.get(key);
    const fresh = mode === "create" || mode === "revive";
    const candidate = fresh ? { ...currentDefaults, ...body } : { ...body };
    if (!valid(candidate)) throw new Error("invalid stored body");
    settled.set(key, candidate);
    return candidate;
  }
  const expected = new Map([
    ["one", { priority: 2, note: null }],
    ["two", { priority: 0, note: null }],
  ]);
  assert.deepEqual(write("one", "create", {}, defaults), expected.get("one"));
  assert.deepEqual(write("two", "create", { priority: 0 }, defaults), expected.get("two"));
  assert.deepEqual(settled, expected);
  assert.throws(() => write("three", "create", { priority: null }, defaults), /invalid stored/);
  assert.deepEqual(settled, expected);
  const changed = install([{ ...priority, default: 3 }, note, comment]);
  expected.set("four", { priority: 3, note: null });
  assert.deepEqual(write("four", "revive", {}, changed), expected.get("four"));
  assert.deepEqual(settled, expected);
  assert.deepEqual(write("one", "create", {}, changed), expected.get("one"));
  assert.deepEqual(settled, expected);
  for (const mode of ["replace", "retype"]) {
    assert.throws(() => write(mode, mode, { note: null }, changed), /invalid stored/);
    assert.deepEqual(settled, expected);
  }
  assert.ok(valid(defaults));
  assert.ok(!valid({ ...defaults, priority: null }));
  assert.ok(!valid({})); // Missing on live replacement or retype.
  for (const value of [false, 0, "", [], {}, null]) {
    const stored = { ...defaults, priority: 0, note: value };
    assert.ok(valid(stored));
    assert.deepEqual(stored, { priority: 0, note: value });
  }
};
