// Two installed signatures and one value. Fixture subset: full object bodies,
// no extraction, JSON front matter. Only the declared arm distinguishes them.
const assert = require("node:assert/strict");

function project(kind, value) {
  const resource = kind === "rep";
  const { type, body, ...envelope } = value;
  const properties = { ...(resource ? body : value) };
  const controls = resource ? envelope : {};
  for (const key of ["type", "$bdp"]) {
    if (!Object.hasOwn(properties, key)) continue;
    controls.fields ??= {};
    controls.fields[key] = properties[key];
    delete properties[key];
  }
  if (resource) properties.type = type;
  if (Object.keys(controls).length) properties.$bdp = controls;
  return `---\n${JSON.stringify(properties, null, 2)}\n---\n`;
}

function recover(kind, text) {
  const { $bdp = {}, ...inline } = JSON.parse(text.slice(4, -5));
  const { fields = {}, ...envelope } = $bdp;
  for (const key of Object.keys(fields)) assert.ok(["type", "$bdp"].includes(key));
  if (kind === "record") {
    assert.deepEqual(envelope, {});
    return { ...inline, ...fields };
  }
  const { type, ...properties } = inline;
  return { ...envelope, type, body: { ...properties, ...fields } };
}

module.exports = (validate, named) => {
  const id = { id: "notes/42", rev: "r7" };
  const body = { id: "user id", type: "literal", $bdp: { fields: false }, color: "blue" };
  const value = { id, type: named.id.memberName, authority: named.id.authority, body };
  const record = {
    kind: "record",
    open: false,
    properties: Object.keys(value).map((name) => ({ name, required: true, type: { kind: "any" } })),
  };
  const documents = [];
  for (const success of [{ kind: "rep", body: named }, record]) {
    const descriptor = {
      packageAuthority: named.id.authority,
      memberName: success.kind === "rep" ? "showNode" : "describeNode",
      definition: { id: "docs/7", rev: "r1" },
      signature: { success },
    };
    assert.ok(validate("Operation")(descriptor));
    const reflected = JSON.parse(JSON.stringify(descriptor)).signature.success;
    assert.deepEqual(reflected, success);
    const text = project(reflected.kind, value);
    assert.deepEqual(recover(reflected.kind, text), value);
    documents.push(JSON.parse(text.slice(4, -5)));
  }
  assert.deepEqual(documents[0], {
    type: value.type,
    id: body.id,
    color: "blue",
    $bdp: { id, authority: value.authority, fields: { type: body.type, $bdp: body.$bdp } },
  });
  assert.deepEqual(documents[1], {
    id,
    authority: value.authority,
    body,
    $bdp: { fields: { type: value.type } },
  });
};
