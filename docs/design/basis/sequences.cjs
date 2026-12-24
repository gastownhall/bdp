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
  const marker = "urn:bdp:stream:error";
  const read = (text, complete = true) => {
    const items = [];
    let settled = "success";
    if (text) {
      assert.ok(text.endsWith("\n"));
      for (const line of text.slice(0, -1).split("\n")) {
        assert.equal(settled, "success");
        const value = JSON.parse(line);
        if (value?.$bdp !== marker) {
          items.push(value);
          continue;
        }
        delete value.$bdp;
        assert.ok(schema("Reply")(value));
        settled = value.outcome.kind;
        assert.ok(["failure", "fault", "canceled"].includes(settled));
      }
    }
    if (!complete && settled === "success") settled = "unknown";
    return { items, settled };
  };
  const lines = response.split("\n");
  const events = block(sections[1], "text").trim().split("\n\n");
  assert.deepEqual(
    events.map((e) => e.match(/^event: (\w+)/)?.[1] ?? "message"),
    ["message", "message", "failure"],
  );
  assert.deepEqual(
    events.map((e) => e.split("data: ")[1]),
    lines,
  );
  assert.deepEqual(read(""), { items: [], settled: "success" });
  assert.deepEqual(read("17\n23\n"), { items: [17, 23], settled: "success" });
  assert.deepEqual(read(`${response}\n`), { items: [17, 23], settled: "canceled" });
  assert.deepEqual(read("17\n23\n", false), { items: [17, 23], settled: "unknown" });
  const { $bdp, ...canceled } = JSON.parse(lines.at(-1));
  assert.equal($bdp, marker);
  assert.ok(schema("Reply")(canceled));
  assert.doesNotMatch(canceled.outcome.reason, /caller/i);
  const ordinary = [{ nested: { $bdp: marker } }, { $bdp: "other" }, null];
  assert.deepEqual(read(`${ordinary.map((x) => JSON.stringify(x)).join("\n")}\n`).items, ordinary);
  assert.throws(() => read(response));
  assert.throws(() => read(`${response}\n17\n`));
  assert.throws(() => read(`{"$bdp":"${marker}"}\n`));
  assert.throws(() => read(`${response.replace("canceled", "success")}\n`));
};
