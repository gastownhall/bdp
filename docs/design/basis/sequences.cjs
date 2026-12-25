// Exercise Protocol examples against the active Core envelopes.
const assert = require("node:assert/strict");
const Ajv = require("ajv/dist/2020.js");
const operations = require("../../../specs/generated/combined/operations.json");
const bundle = require("../../../specs/generated/combined/set1.schema.json");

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
  const read = (text, complete = true, checkTerminal) => {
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
        checkTerminal?.(value);
        settled = value.outcome.kind;
        assert.ok(["failure", "fault", "canceled"].includes(settled));
      }
    }
    if (!complete && settled === "success") settled = "unknown";
    return { items, settled };
  };
  const lines = response.split("\n");
  // block excludes the LF immediately before the closing fence.
  // Keep it here, since it completes the last event's blank line.
  const raw = block(sections[1], "text") + "\n";
  function parseEvents(text) {
    assert.ok(text.endsWith("\n\n"), "missing SSE blank line");
    return text.slice(0, -2).split("\n\n");
  }
  assert.throws(() => parseEvents(raw.slice(0, -1)), /missing SSE blank line/);
  const events = parseEvents(raw);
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
  for (const complete of [true, false]) {
    const expected = { items: [17], settled: complete ? "success" : "unknown" };
    assert.deepEqual(read("17\n", complete), expected);
  }
  const { $bdp, ...canceled } = JSON.parse(lines.at(-1));
  assert.equal($bdp, marker);
  assert.ok(schema("Reply")(canceled));
  assert.doesNotMatch(canceled.outcome.reason, /caller/i);
  // The same terminal value closes both item encodings. A broken
  // transport without it leaves delivery uncertain.
  const data = events.map((e) => e.split("data: ")[1]);
  const sse = (items, complete) => read(items.map((line) => line + "\n").join(""), complete);
  assert.deepEqual(sse(data, true), { items: [17, 23], settled: "canceled" });
  assert.deepEqual(sse(data.slice(0, 2), true), { items: [17, 23], settled: "success" });
  assert.deepEqual(sse(data.slice(0, 2), false), { items: [17, 23], settled: "unknown" });
  const ordinary = [{ nested: { $bdp: marker } }, { $bdp: "other" }, null];
  assert.deepEqual(read(`${ordinary.map((x) => JSON.stringify(x)).join("\n")}\n`).items, ordinary);
  assert.throws(() => read(response));
  assert.throws(() => read(`${response}\n17\n`));
  assert.throws(() => read(`{"$bdp":"${marker}"}\n`));
  assert.throws(() => read(`${response.replace("canceled", "success")}\n`));

  // A Reply validates the envelope but cannot identify the operation's E.
  const ajv = new Ajv({ strict: false, validateFormats: false });
  ajv.addSchema(bundle, "urn:bdp:combined");
  const errorFor = (name) => {
    const op = operations[name];
    assert.equal(op.transport, "Call");
    return ajv.getSchema(`urn:bdp:combined${op.failure}`);
  };
  const memory = errorFor("memory/createReference");
  const issue = errorFor("issue/claimIssue");
  const self = "self-link";
  const held = { kind: "already-claimed" };
  const failure = (error) => ({
    callId: "c1",
    cause: "a1",
    outcome: { kind: "failure", error },
  });
  const failureStatus = Number(sections[0].match(/JSON Outcome with failure \| HTTP (\d+)/)[1]);
  const streamStatus = Number(sections[0].match(/Stream starts with HTTP (\d+)/)[1]);
  const checkReply = (validateError, status, reply, started = false) => {
    assert.ok(schema("Reply")(reply));
    const { outcome } = reply;
    if (outcome.kind === "failure") {
      assert.equal(status, started ? streamStatus : failureStatus);
      assert.ok(validateError(outcome.error), "wrong declared error");
    } else {
      assert.equal(outcome.kind, "fault");
      assert.equal(status, started ? streamStatus : outcome.problem.status);
    }
    return outcome.kind;
  };
  for (const [validateError, valid, wrong] of [
    [memory, self, held],
    [issue, held, self],
  ]) {
    assert.equal(checkReply(validateError, 409, failure(valid)), "failure");
    assert.throws(() => checkReply(validateError, 422, failure(valid)), assert.AssertionError);
    assert.throws(() => checkReply(validateError, 409, failure(wrong)), /wrong declared error/);
  }
  assert.throws(() => checkReply(issue, 409, failure(held.kind)), /wrong declared error/);
  assert.throws(() => checkReply(memory, 409, failure({ kind: self })), /wrong declared error/);
  // #1245. Two synthetic package operations use the same local domain
  // code. Only the selected operation's E determines which value is valid.
  const domainError = (property) =>
    ajv.compile({
      type: "object",
      properties: { code: { const: "busy" }, [property]: { type: "string" } },
      required: ["code", property],
      additionalProperties: false,
    });
  const byAuthority = new Map([
    ["urn:queue", domainError("job")],
    ["urn:booking", domainError("room")],
  ]);
  for (const [authority, other, value] of [
    ["urn:queue", "urn:booking", { code: "busy", job: "a" }],
    ["urn:booking", "urn:queue", { code: "busy", room: "a" }],
  ]) {
    const reply = JSON.parse(JSON.stringify(failure(value)));
    assert.equal(checkReply(byAuthority.get(authority), 409, reply), "failure");
    assert.deepEqual(reply.outcome, { kind: "failure", error: value });
    assert.throws(() => checkReply(byAuthority.get(other), 409, reply), /wrong declared error/);
  }
  const problem = {
    type: "tag:bdp.dev,2026:problem/referential-integrity",
    title: "Referenced resource",
    status: 409,
    code: "referential-integrity",
    retry: "after-state-change",
  };
  assert.ok(schema("Problem")(problem));
  assert.ok(!schema("Reply")(problem));
  const fault = { callId: "c2", cause: "a2", outcome: { kind: "fault", problem } };
  assert.equal(checkReply(issue, 409, fault), "fault");
  assert.throws(() => checkReply(issue, 400, fault), assert.AssertionError);
  assert.throws(() => checkReply(issue, 409, failure(problem)), /wrong declared error/);

  // Synthetic Result<seq<integer>, ClaimError>. Neither original Call offers streams.
  const late = (status, error) => {
    const terminal = JSON.stringify({ $bdp: marker, ...failure(error) });
    return read(`17\n${terminal}\n`, true, (reply) => checkReply(issue, status, reply, true));
  };
  assert.deepEqual(late(200, held), { items: [17], settled: "failure" });
  assert.throws(() => late(409, held), assert.AssertionError);
  assert.throws(() => late(200, self), /wrong declared error/);
};
