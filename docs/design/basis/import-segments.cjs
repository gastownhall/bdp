// Protocol §6.3. One initially empty destination per transfer. This example
// tests the HTTP segment boundary. prefix.cjs covers conflict semantics.
"use strict";
const assert = require("node:assert/strict");

module.exports = (schema, begin, history) => {
  const policy = {
    history: true,
    maxRecords: 100,
    maxBytes: 64000,
    segmented: { minLifetimeSeconds: 60 },
  };
  const caps = (offer) =>
    schema("IntrinsicCapabilities")({
      show: {},
      list: {},
      types: {},
      operations: {},
      import: offer,
    });
  assert.ok(caps(policy));
  assert.ok(caps({ history: false }));
  for (const key of ["maxRecords", "maxBytes"]) assert.ok(!caps({ ...policy, [key]: 0 }));
  for (const segmented of [true, {}, { minLifetimeSeconds: 0 }])
    assert.ok(!caps({ ...policy, segmented }));

  const open = { ...begin, history: false, metadata: { source: "relay" } };
  const end = (count) => ({ kind: "export-end", count, metadata: { done: true } });
  const encode = (rows) => rows.map((r) => JSON.stringify(r) + "\n").join("");
  const initial = "first-key";
  const row = (id, body = {}) => ({ id: { id }, type: "note", body });

  // Stage the entire file except for one optional, independently valid
  // prefix. No acknowledgement is a publication boundary.
  function transfer(base, { preview = false, atomic = false, early = false } = {}, saved) {
    // Same-scope restart from durable state. The snapshot is private to this fixture.
    const { steps, staged, published, positions } = saved ?? {
      steps: new Map(),
      staged: [],
      published: [],
      positions: new Map(),
    };
    let expected = saved ? saved.expected : initial;
    let opener = saved?.opener;
    let validUntil = saved?.validUntil ?? Infinity;
    const lifetime = policy.segmented.minLifetimeSeconds;

    const report = (n) => {
      const counts = opener.history
        ? { identities: new Set(staged.slice(0, n).map((x) => x.id.id)).size, revisions: n }
        : { created: n, updated: 0, unchanged: 0 };
      return {
        imported: n,
        skipped: 0,
        conflicts: [],
        ...counts,
        ...(!preview && !atomic ? { acceptedThrough: published.length } : {}),
      };
    };
    function send(position, data, { authorized = true, now = 0, clean = true } = {}) {
      if (!authorized) return [403];
      // Transport interruption has no HTTP response in this fixture.
      // Even complete lines are private until the body is fully received.
      if (!clean) return undefined;
      const old = steps.get(position);
      if (now >= (old?.until ?? validUntil)) return [410];
      if (old) return old.data === data ? structuredClone(old.reply) : [400];
      if (!expected || position !== expected || !data.endsWith("\n")) return [400];
      if (Buffer.byteLength(data) > policy.maxBytes) return [413];
      const records = [];
      for (const text of data.slice(0, -1).split("\n")) {
        try {
          records.push(JSON.parse(text));
        } catch {
          if (!published.length) return [400];
          // This fixture treats a malformed resource after durable
          // progress as a terminal failure of the concatenated file.
          return settle([
            400,
            {
              code: "malformed-request",
              partialReport: report(published.length),
              offendingRecord: staged.length + records.length + 1,
            },
          ]);
        }
      }
      const first = position === initial;
      const header = first ? records.shift() : opener;
      if (!schema("ExportBegin")(header)) return [400];
      const trailer = records.at(-1)?.kind === "export-end" ? records.pop() : null;
      if (!records.length && !trailer) return [400];
      if (records.length > policy.maxRecords) return [413];
      if (!records.every((r) => schema("Resource")(r))) return [400];
      opener = header;
      function settle(reply, next = null) {
        expected = next;
        validUntil = now + lifetime;
        steps.set(position, { data, reply: structuredClone(reply), until: validUntil });
        return reply;
      }
      // Abbreviated refusals record the status and the details under test.
      if (!header.history) {
        for (const [offset, item] of records.entries()) {
          const ordinal = staged.length + offset + 1;
          const prior = positions.get(item.id.id);
          if (prior)
            return settle([
              400,
              "invalid-parameter",
              "Duplicate resource at positions " + prior + " and " + ordinal,
            ]);
          positions.set(item.id.id, ordinal);
        }
      }
      staged.push(...records);
      if (!trailer) {
        // This fixture may commit a single independent first row early.
        if (
          early &&
          !preview &&
          !atomic &&
          !header.history &&
          first &&
          !Object.hasOwn(staged[0].body ?? {}, "requires")
        )
          published.push(staged[0]);
        const next = new URL("-/imports/t" + (steps.size + 2), base).href;
        const progress = { receivedThrough: staged.length, next };
        if (!preview && !atomic) progress.acceptedThrough = published.length;
        assert.ok(schema("ImportProgress")(progress));
        return settle([202, progress], next);
      }
      if (!schema("ExportEnd")(trailer) || trailer.count !== staged.length) {
        return settle([400, published.length ? { partialReport: report(published.length) } : {}]);
      }
      const ids = new Set(staged.map((x) => x.id.id));
      for (const item of staged)
        if (Object.hasOwn(item.body ?? {}, "requires") && !ids.has(item.body.requires))
          return settle([409, "referential-integrity"]);
      if (!preview) published.push(...staged.slice(published.length));
      const result = report(staged.length);
      assert.ok(schema("ImportReport")(result));
      return settle([200, result]);
    }
    const snapshot = () =>
      structuredClone({ published, staged, positions, steps, expected, opener, validUntil });
    return { send, published, snapshot };
  }

  const rows = Array.from({ length: 12008 }, (_, i) =>
    row(String(i + 1), i === 99 ? { requires: "101" } : {}),
  );
  const file = [open, ...rows, end(rows.length)];
  const parts = [];
  for (let i = 0; i < rows.length; i += 100)
    parts.push(
      encode([
        ...(i === 0 ? [open] : []),
        ...rows.slice(i, i + 100),
        ...(i + 100 >= rows.length ? [file.at(-1)] : []),
      ]),
    );
  assert.equal(parts.length, 121);
  assert.equal(parts.join(""), encode(file));
  for (const base of ["https://example.org/", "https://example.org/blog/"]) {
    {
      // A clean malformed opener is correctable. A 202 survives restart
      // including the exact replay and remaining window of the first URL.
      const first = transfer(base);
      const original = first.snapshot();
      assert.deepEqual(first.send(initial, "{bad}\n"), [400]);
      assert.deepEqual(first.snapshot(), original);
      const bytes = encode([open, row("x")]);
      const accepted = first.send(initial, bytes);
      assert.equal(accepted[0], 202);
      const saved = first.snapshot();
      const restart = transfer(base, {}, structuredClone(saved));
      assert.deepEqual(restart.send(initial, bytes, { now: 59 }), accepted);
      assert.deepEqual(restart.snapshot(), saved);
      const url = accepted[1].next;
      const close = encode([end(1)]);
      assert.deepEqual(
        transfer(base, {}, structuredClone(saved)).send(url, close, { now: 60 }),
        [410],
      );
      assert.deepEqual(restart.send(url, "bad\n", { now: 59 }), [400]);
      assert.deepEqual(restart.snapshot(), saved);
      const settled = restart.send(url, close, { now: 59 });
      assert.equal(settled[0], 200);
      const finalRestart = transfer(base, {}, restart.snapshot());
      assert.deepEqual(finalRestart.send(url, close, { now: 61 }), settled);
      assert.deepEqual(finalRestart.published, [row("x")]);
      assert.deepEqual(finalRestart.send(url, close, { now: 119 }), [410]);
      for (const closing of [row("x"), end(0)]) {
        const large = {
          ...open,
          metadata: {
            pad: "x".repeat(policy.maxBytes - encode([{ ...open, metadata: { pad: "" } }]).length),
          },
        };
        assert.equal(Buffer.byteLength(encode([large])), policy.maxBytes);
        assert.ok(Buffer.byteLength(encode([closing])) < policy.maxBytes);
        const blocked = transfer(base);
        assert.deepEqual(blocked.send(initial, encode([large, closing])), [413]);
        assert.deepEqual(blocked.snapshot(), original);
      }
    }
    const duplicate = transfer(base);
    const repeated = encode([open, row("A"), row("B"), row("A"), end(3)]);
    assert.deepEqual(duplicate.send(initial, repeated), [
      400,
      "invalid-parameter",
      "Duplicate resource at positions 1 and 3",
    ]);
    assert.deepEqual(duplicate.published, []);
    const empty = transfer(base);
    const zero = encode([open, end(0)]);
    assert.deepEqual(empty.send(initial, encode([open])), [400]);
    assert.deepEqual(empty.send(initial, zero), [
      200,
      {
        imported: 0,
        skipped: 0,
        created: 0,
        updated: 0,
        unchanged: 0,
        conflicts: [],
        acceptedThrough: 0,
      },
    ]);
    assert.deepEqual(empty.published, []);
    const split = transfer(base);
    const start = encode([open, row("A")]);
    const [status, progress] = split.send(initial, start);
    assert.equal(status, 202);
    const trailer = encode([end(1)]);
    for (const wrong of [
      progress.next + "?dryRun=true",
      progress.next.replace("example.org", "other.example"),
      new URL("/other/-/imports/t2", base).href,
    ])
      assert.deepEqual(split.send(wrong, trailer), [400]);
    assert.deepEqual(split.send(progress.next, start), [400]);
    assert.deepEqual(split.published, []);
    assert.deepEqual(split.send(progress.next, trailer), [
      200,
      {
        imported: 1,
        skipped: 0,
        created: 1,
        updated: 0,
        unchanged: 0,
        conflicts: [],
        acceptedThrough: 1,
      },
    ]);
    assert.deepEqual(split.published, [row("A")]);
    // A transport cut and a fully received but malformed request are
    // distinct. The latter is tested separately below, without assuming
    // that corrected bytes can reuse a malformed request's position.
    const tailRows = rows.slice(0, 87);
    const completeTail = encode([...tailRows, end(88)]);
    const lines = encode(tailRows.slice(0, 86));
    const lastLine = encode([tailRows[86]]);
    const midRecord = lines + lastLine.slice(0, Math.floor(lastLine.length / 2));
    for (const cut of [lines, midRecord]) {
      const t = transfer(base, { early: true });
      const emptyState = t.snapshot();
      assert.equal(t.send(initial, start, { clean: false }), undefined);
      assert.deepEqual(t.snapshot(), emptyState);
      const position = new URL("-/imports/t2", base).href;
      const accepted = [202, { receivedThrough: 1, acceptedThrough: 1, next: position }];
      assert.deepEqual(t.send(initial, start), accepted);
      assert.deepEqual(t.published, [row("A")]);
      const prior = t.snapshot();
      assert.equal(t.send(position, cut, { clean: false, now: 1 }), undefined);
      assert.deepEqual(t.snapshot(), prior);
      assert.deepEqual(t.published, [row("A")]);
      assert.deepEqual(t.send(initial, start), accepted);
      assert.deepEqual(t.send(position, completeTail, { now: 2 }), [
        200,
        {
          imported: 88,
          created: 88,
          updated: 0,
          unchanged: 0,
          skipped: 0,
          conflicts: [],
          acceptedThrough: 88,
        },
      ]);
      assert.deepEqual(t.published, [row("A"), ...tailRows]);
    }
    const malformed = transfer(base, { early: true });
    const second = malformed.send(initial, start)[1].next;
    const badTail = `${midRecord}\n`;
    const failure = [
      400,
      {
        code: "malformed-request",
        offendingRecord: 88,
        partialReport: {
          imported: 1,
          skipped: 0,
          conflicts: [],
          created: 1,
          updated: 0,
          unchanged: 0,
          acceptedThrough: 1,
        },
      },
    ];
    assert.deepEqual(malformed.send(second, badTail), failure);
    const settled = malformed.snapshot();
    assert.deepEqual(malformed.send(second, badTail), failure);
    assert.deepEqual(malformed.send(second, completeTail), [400]);
    assert.deepEqual(malformed.snapshot(), settled);
    assert.deepEqual(malformed.published, [row("A")]);
    const late = transfer(base);
    const next = late.send(initial, start)[1].next;
    assert.deepEqual(late.send(next, encode(rows.slice(0, 101))), [413]);
    const completed = late.send(next, trailer, { now: 59 });
    assert.equal(completed[0], 200);
    for (const now of [61, 118.999]) {
      assert.deepEqual(late.send(next, trailer, { now, authorized: false }), [403]);
      assert.deepEqual(late.send(next, trailer, { now }), completed);
    }
    assert.deepEqual(late.send(next, trailer, { now: 119 }), [410]);
    assert.deepEqual(late.published, [row("A")]);
    const abandoned = transfer(base);
    const lost = abandoned.send(initial, start)[1].next;
    assert.deepEqual(abandoned.send(lost, trailer, { now: 60 }), [410]);
    assert.deepEqual(abandoned.published, []);

    const padded = (n) => encode([{ ...open, metadata: { padding: "x".repeat(n) } }, end(0)]);
    const pad = policy.maxBytes - Buffer.byteLength(padded(0));
    const bytes = transfer(base);
    assert.deepEqual(bytes.send(initial, padded(pad + 1)), [413]);
    assert.deepEqual(bytes.send(initial, padded(pad)), empty.send(initial, zero));

    for (const last of ["B", "A", "C"]) {
      const t = transfer(base, { early: true });
      const a = row("A", { requires: "B" });
      const pending = t.send(initial, encode([open, a]));
      assert.equal(pending[1].acceptedThrough, 0);
      assert.deepEqual(t.published, []);
      const data = encode([row(last), end(2)]);
      const finish = t.send(pending[1].next, data);
      if (last === "B") {
        assert.equal(finish[0], 200);
        assert.equal(finish[1].acceptedThrough, 2);
      } else {
        assert.deepEqual(
          finish,
          last === "A"
            ? [400, "invalid-parameter", "Duplicate resource at positions 1 and 2"]
            : [409, "referential-integrity"],
        );
      }
      assert.deepEqual(t.send(pending[1].next, data), finish);
      assert.deepEqual(t.published, last === "B" ? [a, row(last)] : []);
    }
    const { send, published } = transfer(base);
    let key = initial;
    assert.deepEqual(send(initial, encode([open, ...rows.slice(0, 101)])), [413]);
    const big = encode([open, row("big", { text: "é".repeat(33000) })]);
    assert.ok(big.length < policy.maxBytes);
    assert.deepEqual(send(initial, big), [413]);
    let first;
    for (const [i, part] of parts.entries()) {
      assert.equal(send(key, part, { clean: false }), undefined);
      const reply = send(key, part);
      if (i === 0) first = structuredClone(reply);
      assert.deepEqual(send(key, part, { authorized: false }), [403]);
      assert.deepEqual(send(key, part), reply);
      assert.deepEqual(send(key, " " + part), [400]);
      if (i < 120) {
        const next = new URL("-/imports/t" + (i + 2), base).href;
        assert.deepEqual(reply, [
          202,
          { receivedThrough: (i + 1) * 100, acceptedThrough: 0, next },
        ]);
        assert.equal(published.length, 0);
        key = reply[1].next;
      } else {
        assert.deepEqual(reply, [
          200,
          {
            imported: 12008,
            skipped: 0,
            created: 12008,
            updated: 0,
            unchanged: 0,
            conflicts: [],
            acceptedThrough: 12008,
          },
        ]);
      }
    }
    assert.deepEqual(send(initial, parts[0]), first);
    assert.deepEqual(send(key, parts.at(-1), { now: 60 }), [410]);
    assert.deepEqual(published, rows);

    for (const opts of [
      { early: true },
      { early: true, atomic: true },
      { early: true, preview: true },
    ]) {
      const t = transfer(base, opts);
      const pending = t.send(initial, encode([open, row("A"), row("B", { requires: "C" })]));
      const n = opts.atomic || opts.preview ? 0 : 1;
      assert.deepEqual(pending, [
        202,
        {
          receivedThrough: 2,
          ...(n ? { acceptedThrough: 1 } : {}),
          next: new URL("-/imports/t2", base).href,
        },
      ]);
      assert.deepEqual(t.published, n ? [row("A")] : []);
      const bad = encode([row("C"), end(2)]);
      const failed = t.send(pending[1].next, bad);
      assert.deepEqual(failed, [
        400,
        n
          ? {
              partialReport: {
                imported: 1,
                skipped: 0,
                created: 1,
                updated: 0,
                unchanged: 0,
                conflicts: [],
                acceptedThrough: 1,
              },
            }
          : {},
      ]);
      assert.deepEqual(t.send(pending[1].next, bad), failed);
      assert.deepEqual(t.published, n ? [row("A")] : []);
    }
    for (const preview of [false, true]) {
      const t = transfer(base, { preview, atomic: true });
      const progress = t.send(initial, encode([begin, history[0]]));
      assert.deepEqual(t.published, []);
      assert.equal(progress[1].receivedThrough, 1);
      assert.ok(!Object.hasOwn(progress[1], "acceptedThrough"));
      const tail = encode([...history.slice(1), end(3)]);
      const final = t.send(progress[1].next, tail);
      assert.deepEqual(final, [
        200,
        { imported: 3, skipped: 0, identities: 2, revisions: 3, conflicts: [] },
      ]);
      assert.deepEqual(t.send(progress[1].next, tail), final);
      assert.deepEqual(t.published, preview ? [] : history);
    }
  }
};
