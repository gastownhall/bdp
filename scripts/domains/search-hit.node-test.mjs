import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import Ajv from "ajv/dist/2020.js";
import addFormats from "ajv-formats";

// A single ranked response before and after projection. Scores do not
// have to be comparable across independent searches.
const resource = { id: "a", rev: "r1" };
const hit = { resource, score: 0.75, snippet: "sample" };
const empty = { id: resource, type: "item" };
const selected = { ...empty, body: { title: "sample" } };
const projected = (representation) => ({ ...hit, representation });

for (const profile of ["set1", "combined"]) {
  test(profile + " search preserves the reference alongside selected fields", () => {
    const schema = JSON.parse(
      readFileSync(
        new URL("../../specs/generated/" + profile + "/set1.schema.json", import.meta.url),
        "utf8",
      ),
    );
    const ajv = new Ajv({ strict: false });
    addFormats(ajv);
    ajv.addSchema(schema, "urn:bdp:search");
    const hits = ajv.getSchema("urn:bdp:search#/$defs/stdlib.search.success");
    const valid = (rows) => {
      assert.ok(hits(rows), ajv.errorsText(hits.errors));
      for (const row of rows) {
        const { representation, ...original } = row;
        assert.deepEqual(original, hit);
        if (representation) assert.deepEqual(representation.id, row.resource);
      }
    };
    valid([]);
    valid([hit]);
    valid([projected(selected)]);
    valid([projected(empty)]);
    // The source has a restricted field. Only the visible title survives.
    const source = { ...selected, body: { ...selected.body, private: "hidden" } };
    const redacted = projected({ ...source, body: { title: source.body.title } });
    valid([redacted]);
    assert.deepEqual(redacted.representation, selected);
    for (const bad of [
      { ...hit, resource: selected },
      projected(null),
      projected({ body: {} }),
      { representation: selected, score: 1 },
      { resource },
    ]) {
      assert.equal(hits([bad]), false);
    }
    for (const bad of [
      projected({ ...empty, id: { id: "b", rev: "r1" } }),
      projected({ ...empty, id: { id: "a", rev: "r2" } }),
      { ...hit, score: 0 },
      { ...hit, snippet: "changed" },
    ]) {
      assert.ok(hits([bad]));
      assert.throws(() => valid([bad]), assert.AssertionError);
    }
  });
}
