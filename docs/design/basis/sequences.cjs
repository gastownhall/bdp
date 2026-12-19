// Exercise Protocol examples against the active Core envelopes.
const assert = require("node:assert/strict");

module.exports = function sequences(protocol, schema) {
  const sections = protocol.split("### 5.3  ")[1].split("### 5.5  ");
  const block = (s, lang) => s.split(`\`\`\`${lang}\n`)[1].split("\n```")[0];
  const upload = (text) => {
    assert.ok(text.endsWith("\n"));
    const [head, ...items] = text.slice(0, -1).split("\n").map(JSON.parse);
    assert.ok(schema("Request")(head));
    assert.ok(!Object.hasOwn(head.arguments, "records"));
    return items;
  };
  const input = block(sections[0], "jsonl");
  const records = upload(`${input}\n`);
  assert.deepEqual(
    records.map((r) => r.kind),
    ["export-begin", "export-end"],
  );
  assert.deepEqual(upload('{"arguments":{}}\n'), []);
  assert.throws(() => upload(input));
  assert.throws(() => upload('{"arguments":{"records":[]}}\n'));
  assert.throws(() => upload('{"arguments":{}}\n\n'));
  const response = block(sections[1], "jsonl");
  const read = (text) => {
    const frames = text.split("\n").map(JSON.parse);
    const first = frames.shift();
    const last = frames.pop();
    assert.ok(schema("StreamStart")(first));
    assert.equal(first.outcome.kind, "success");
    assert.ok(last && schema("Reply")(last));
    assert.equal(first.callId, last.callId);
    assert.equal(first.cause, last.cause);
    if (last.outcome.kind === "success") assert.equal(last.outcome.value, null);
    return { items: frames, settled: last.outcome.kind };
  };
  const lines = response.split("\n");
  const events = block(sections[1], "text").trim().split("\n\n");
  assert.deepEqual(
    events.map((e) => e.match(/^event: (\w+)/)?.[1] ?? "message"),
    ["start", "message", "message", "reply"],
  );
  assert.deepEqual(
    events.map((e) => e.split("data: ")[1]),
    lines,
  );
  assert.deepEqual(read(response), { items: [17, 23], settled: "success" });
  const first = lines[0],
    last = lines.at(-1);
  assert.deepEqual(read([first, last].join("\n")).items, []);
  assert.deepEqual(read([first, last, last].join("\n")).items, [JSON.parse(last)]);
  assert.equal(read(response.replace('"success","value":null', '"canceled"')).settled, "canceled");
  assert.throws(() => read(`${response}\n`));
  assert.throws(() => read(first));
  assert.throws(() => read(response.replace("c7", "c8")));
};
