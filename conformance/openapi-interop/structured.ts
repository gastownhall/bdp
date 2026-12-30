// Capture generated Requests in memory. No installed Call reaches a listener.
import { getCoreList } from "./client";
import { base } from "./target";
import { example, windows } from "./examples";

type Fields = Record<string, unknown>;

function check(value: unknown, message: string): asserts value {
  if (!value) throw Error(message);
}

// This fixture only needs strings, booleans, null, arrays and safe integers.
// Require a lossless representation elsewhere for other numbers.
function prepare(query: Fields, sensitive = false) {
  check(!sensitive, "use POST");
  const args = query["bdp-args"];
  check(args && typeof args === "object" && !Array.isArray(args), "object required");
  check(Object.keys(query).every(k => ["bdp-args", "bdp-format", "bdp-page-size"].includes(k)), "mixed");
  const encoded = JSON.stringify(args, (_, value) => {
    if (typeof value === "number") check(Number.isSafeInteger(value), "precision");
    return value;
  });
  const form = new URLSearchParams({"bdp-args": encoded});
  for (const key of ["bdp-format", "bdp-page-size"]) {
    if (key in query) form.set(key, String(query[key]));
  }
  return form.toString();
}

export async function checkStructured() {
  const origin = new URL(base).origin;
  const captures: string[] = [];
  const options = {
    headers: {"BDP-Version": "0.2.3-rc.8.1.3"} as const,
    throwOnError: true as const,
    fetch: async (input: RequestInfo | URL) => {
      check(input instanceof Request && input.method === "GET", "expected GET Request");
      captures.push(input.url);
      return Response.json({});
    },
  };
  const sample = {"bdp-args": {label: "A + %2B & café", tag: []}, "bdp-format": "json"} as const;
  check(prepare(sample) === example, "form encoding drift");
  for (const [query, sensitive, reason] of [
    [{...sample, limit: 2}, false, "mixed"],
    [{"bdp-args": []}, false, "object required"],
    [{"bdp-args": {where: [{value: Number.MAX_SAFE_INTEGER + 1}]}}, false, "precision"],
    [sample, true, "use POST"],
  ] as const) {
    try { prepare(query, sensitive); } catch (error) {
      if (error instanceof Error && error.message === reason) continue;
      throw error;
    }
    throw Error("accepted " + reason);
  }

  // Exercise the same characters inside a declared List comparison.
  const encodedQuery = {"bdp-args": {where: [
    {kind: "compare" as const, field: ["body", "label"], op: "eq" as const, value: sample["bdp-args"].label},
  ]}};
  const searchLabel = prepare(encodedQuery);
  check(searchLabel.includes("A+%2B+%252B+%26+caf%C3%A9"), "lost literal plus or percent");
  await getCoreList({...options, baseUrl: origin, query: encodedQuery, querySerializer: data => prepare(data)});
  check(captures.length === 1 && captures[0] === origin + "/actions/42/-/call?" + searchLabel,
        "encoded value changed in SDK");

  const expected: string[] = [];
  for (const boundary of ["notes/0", "notes/2"]) {
    const query = {
      "bdp-args": {
        where: [{kind: "compare" as const, field: ["id", "id"], op: "gt" as const, value: boundary}],
        sort: [{field: ["id", "id"], direction: "asc" as const}], limit: 2,
      },
      "bdp-format": "json" as const,
    };
    const search = prepare(query);
    for (const mount of ["", "/blog"]) {
      const baseUrl = origin + mount;
      const path = mount + "/actions/42/-/call?" + search;
      expected.push(path);
      const before: number = captures.length;
      try {
        await getCoreList({...options, baseUrl, query});
        throw Error("raw serializer behavior changed");
      } catch (error) {
        check(error instanceof Error && error.message.includes("Deeply-nested") &&
              captures.length === before, "unexpected raw SDK result");
      }
      await getCoreList({...options, baseUrl, query, querySerializer: data => prepare(data)});
      check(captures.length === before + 1 && captures[before] === origin + path, "window URL drift");
    }
  }
  check(JSON.stringify(expected) === JSON.stringify(windows), "published windows differ");
}
