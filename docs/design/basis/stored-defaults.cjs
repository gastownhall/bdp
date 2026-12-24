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
  assert.ok(valid(defaults));
  assert.ok(!valid({ ...defaults, priority: null }));
  assert.ok(!valid({})); // Missing on live replacement or retype.
  for (const value of [false, 0, "", [], {}, null]) {
    const stored = { ...defaults, priority: 0, note: value };
    assert.ok(valid(stored));
    assert.deepEqual(stored, { priority: 0, note: value });
  }
};
