// Executable import-progress examples. The fixture knows one required
// link and one conflicting destination ID. Only published rows survive
// an interrupted input. Implementations may stage larger units.
"use strict";

const assert = require("node:assert/strict");

module.exports = (schema, begin, history) => {
  const open = { ...begin, history: false };
  const row = (id, body = {}) => ({ id: { id }, type: "note", body });
  const rows = [row("A"), row("B", { requires: "C" }), row("C"), row("D")];
  const end = { kind: "export-end", count: 4 };
  const conflict = { ordinal: 4, id: { id: "D" }, reason: "different stored value" };
  const destination = () => ({ rows: new Map([["D", { original: true }]]), writes: [] });
  const complete = [open, ...rows, end];

  // Observe each replacement of the visible map independently of
  // staging. A later repair cannot hide an invalid published prefix.
  function observe(db) {
    // This example publishes by replacement only. structuredClone
    // copies Map entries into a fresh mutable staging area.
    function protect(rows) {
      // All values in this fixture are flat. A reader must never see
      // an intermediate edit to an already published value.
      for (const row of rows.values()) Object.freeze(row);
      for (const name of ["set", "delete", "clear"]) {
        Object.defineProperty(rows, name, {
          value: () => assert.fail("in-place publication"),
        });
      }
      return rows;
    }
    let visible = protect(db.rows);
    const published = [];
    Object.defineProperty(db, "rows", {
      enumerable: true,
      get: () => visible,
      set(value) {
        assert.ok(!value.has("B") || value.has("C"), "published B without C");
        assert.deepEqual(value.get("D"), { original: true });
        published.push([...value.keys()]);
        visible = protect(value);
      },
    });
    let writes = Object.freeze(db.writes);
    Object.defineProperty(db, "writes", {
      enumerable: true,
      get: () => writes,
      set(value) {
        assert.deepEqual(
          value,
          [...visible.keys()].filter((id) => id !== "D"),
        );
        writes = Object.freeze(value);
      },
    });
    return published;
  }

  // Each unit is one or more validated resource records. Report
  // predictions separately from published positions.
  function read(db, file, { atomic = false, preview = false, fail = false } = {}) {
    const work = structuredClone(db);
    const pending = new Set();
    const report = { created: 0, updated: 0, unchanged: 0, imported: 0, skipped: 0, conflicts: [] };
    const empty = structuredClone(report);
    let committed,
      count = 0;
    function publish() {
      assert.equal(pending.size, 0);
      if (!preview) {
        db.rows = structuredClone(work.rows);
        db.writes = work.writes.slice();
        committed = structuredClone({ ...report, acceptedThrough: count });
      }
    }
    function bad(ordinal) {
      const error = {
        type: "tag:bdp.dev,2026:problem/malformed-request",
        status: 400,
        code: "malformed-request",
        title: "Malformed import",
        retry: "never",
      };
      if (committed) error.partialReport = committed;
      if (ordinal !== undefined) error.offendingRecord = ordinal;
      assert.ok(schema("Problem")(error));
      return error;
    }
    if (file[0]?.kind !== "export-begin" || !schema("ExportBegin")(file[0])) return bad();
    for (const [index, record] of file.slice(1).entries()) {
      if (record?.kind === "export-end") {
        if (index !== file.length - 2 || !schema("ExportEnd")(record) || record.count !== count)
          return bad();
        assert.equal(pending.size, 0);
        if (atomic) publish();
        const result = preview ? report : committed;
        assert.ok(schema("ImportReport")(result));
        return result;
      }
      if (!schema("Resource")(record)) return bad(count + 1);
      count++;
      const id = record.id.id;
      const prior = work.rows.get(id);
      if (prior?.original) {
        if (fail) {
          const result = atomic
            ? empty
            : preview
              ? report
              : (committed ?? { ...empty, acceptedThrough: 0 });
          result.conflicts.push({ ordinal: count, id: record.id, reason: "different" });
          assert.ok(schema("ImportReport")(result));
          return result;
        }
        report.skipped++;
        report.conflicts.push({ ordinal: count, id: record.id, reason: "different stored value" });
      } else {
        report.imported++;
        if (prior) {
          assert.deepEqual(prior, record.body);
          report.unchanged++;
        } else {
          report.created++;
          work.rows.set(id, structuredClone(record.body));
          work.writes.push(id);
        }
        pending.delete(id);
        if (record.body.requires && !work.rows.has(record.body.requires))
          pending.add(record.body.requires);
      }
      if (!atomic && !preview && !pending.size) publish();
    }
    return bad();
  }

  // A new first row, a conflict and an unreachable third row. Compare
  // an early evaluated stop with the same conflict in a complete upload.
  for (const atomic of [true, false])
    for (const preview of [true, false]) {
      for (const tail of [[], [row("C"), { kind: "export-end", count: 3 }]]) {
        const db = { rows: new Map([["B", { original: true }]]), writes: [] };
        const report = read(db, [open, row("A"), row("B"), ...tail], {
          atomic,
          preview,
          fail: true,
        });
        const published = !atomic && !preview;
        assert.deepEqual(report, {
          imported: atomic ? 0 : 1,
          created: atomic ? 0 : 1,
          updated: 0,
          unchanged: 0,
          skipped: 0,
          conflicts: [{ ordinal: 2, id: { id: "B" }, reason: "different" }],
          ...(published ? { acceptedThrough: 1 } : {}),
        });
        assert.deepEqual(
          [...db.rows],
          [["B", { original: true }], ...(published ? [["A", {}]] : [])],
        );
        assert.deepEqual(db.writes, published ? ["A"] : []);
      }
    }
  const expected = (through, created = through === 4 ? 3 : through) => ({
    acceptedThrough: through,
    created,
    updated: 0,
    unchanged: Math.min(3, through) - created,
    imported: Math.min(3, through),
    skipped: through === 4 ? 1 : 0,
    conflicts: through === 4 ? [conflict] : [],
  });
  for (const [file, through, ordinal] of [
    [[{ kind: "bad" }, ...rows, end], 0],
    [[open, rows[0], rows[1], null], 1, 3],
    [[open, ...rows.slice(0, 3)], 3],
    [[open, ...rows, { ...end, count: 5 }], 4],
    [[open, ...rows], 4],
    [[open, ...rows, end, end], 4],
  ]) {
    for (const options of [
      {},
      { atomic: true },
      { preview: true },
      { atomic: true, preview: true },
    ]) {
      const db = destination();
      const published = observe(db);
      const problem = read(db, file, options);
      const limit = options.preview || options.atomic ? 0 : through;
      assert.deepEqual(
        published,
        [
          ["D", "A"],
          ["D", "A", "B", "C"],
          ["D", "A", "B", "C"],
        ].slice(0, [1, 3, 4].filter((position) => position <= limit).length),
      );
      const boundary = destination();
      for (const r of rows.slice(0, Math.min(limit, 3))) {
        boundary.rows.set(r.id.id, r.body);
        boundary.writes.push(r.id.id);
      }
      assert.deepEqual(db, boundary);
      assert.deepEqual(problem, {
        type: "tag:bdp.dev,2026:problem/malformed-request",
        status: 400,
        code: "malformed-request",
        title: "Malformed import",
        retry: "never",
        ...(limit ? { partialReport: expected(limit) } : {}),
        ...(ordinal ? { offendingRecord: ordinal } : {}),
      });
      const { acceptedThrough, ...prediction } = expected(4, 3 - Math.min(limit, 3));
      assert.equal(acceptedThrough, 4);
      assert.deepEqual(read(db, complete, { preview: true }), prediction);
      assert.deepEqual(db, boundary);
      assert.deepEqual(read(db, complete), { ...prediction, acceptedThrough: 4 });
      const after = {
        rows: new Map([
          ["D", { original: true }],
          ["A", {}],
          ["B", { requires: "C" }],
          ["C", {}],
        ]),
        writes: ["A", "B", "C"],
      };
      assert.deepEqual(db, after);
      assert.deepEqual(read(db, complete, { atomic: true }), expected(4, 0));
      assert.deepEqual(db, after);
    }
  }

  const test = destination();
  observe(test);
  for (const name of ["set", "delete", "clear"]) {
    assert.throws(() => test.rows[name]("D"), /in-place publication/);
  }
  assert.throws(() => {
    test.rows.get("D").original = false;
  }, TypeError);
  assert.deepEqual(test, destination());

  const fresh = destination();
  const published = observe(fresh);
  const { acceptedThrough, ...forecast } = expected(4);
  assert.equal(acceptedThrough, 4);
  assert.deepEqual(read(fresh, complete, { atomic: true, preview: true }), forecast);
  assert.deepEqual(fresh, destination());
  assert.deepEqual(published, []);
  assert.deepEqual(read(fresh, complete, { atomic: true }), expected(4));
  assert.deepEqual(published, [["D", "A", "B", "C"]]);
  for (const name of ["set", "delete", "clear"]) {
    assert.throws(() => fresh.rows[name]("B"), /in-place publication/);
  }
  assert.throws(() => {
    fresh.rows.get("B").requires = "missing";
  }, TypeError);
  assert.deepEqual(fresh, {
    rows: new Map([
      ["D", { original: true }],
      ["A", {}],
      ["B", { requires: "C" }],
      ["C", {}],
    ]),
    writes: ["A", "B", "C"],
  });

  // A history transaction closes only at the next transaction or
  // at a verified end. A cut within the second transaction keeps
  // the first complete group, even with more records staged.
  function historyPrefix(items) {
    let unit = [];
    const stored = [];
    for (const item of items) {
      assert.ok(schema("Resource")(item));
      if (unit.length && unit[0].transaction !== item.transaction) {
        stored.push(...unit);
        unit = [];
      }
      unit.push(item);
    }
    const count = stored.length;
    const partialReport = {
      imported: count,
      skipped: 0,
      conflicts: [],
      identities: new Set(stored.map((r) => r.id.id)).size,
      revisions: count,
      acceptedThrough: count,
    };
    assert.ok(schema("ImportReport")(partialReport));
    return { stored, partialReport };
  }
  const original = structuredClone(history);
  for (const size of [1, 2, 3]) {
    const { stored, partialReport } = historyPrefix(history.slice(0, size));
    const count = size === 3 ? 2 : 0;
    assert.deepEqual(stored, original.slice(0, count));
    assert.deepEqual(partialReport, {
      imported: count,
      skipped: 0,
      conflicts: [],
      identities: count,
      revisions: count,
      acceptedThrough: count,
    });
    assert.deepEqual(history, original);
  }
};
