import { checkStructured } from "./structured";
import { checkSegments } from "./segments";
import { export_, list, operations, types } from "./client";
import { base } from "./target";

const version = "0.2.3-rc.8.1.3";
const headers = { "BDP-Version": version, Accept: "application/json" } as const;

function check(ok: unknown, message: string): asserts ok {
  if (!ok) throw new Error(message);
}

// Observe the SDK's Request before sending it unchanged. Never follow redirects.
function expected(route: string) {
  return {
    headers,
    redirect: "error" as const,
    fetch: async (input: RequestInfo | URL) => {
      check(input instanceof Request, "expected SDK Request");
      check(input.method === "GET" && input.url === base + route, "route drift: " + input.url);
      check(input.headers.get("BDP-Version") === version, "request version drift");
      const response = await fetch(input);
      check(response.status === 200, route + " returned " + response.status);
      check(response.headers.get("BDP-Version") === version, "response version drift");
      check(response.headers.get("Content-Type")?.split(";")[0] === "application/json", "wrong media");
      return response;
    },
    throwOnError: true as const,
  };
}

type Identity = { id: { id: string; rev?: unknown } };

function compare(inclusive: Identity[], ...groups: Identity[][]) {
  const pins = new Map(inclusive.map(row => [row.id.id, row.id.rev]));
  check(pins.size === inclusive.length, "duplicate inclusive ID");
  for (const group of groups) {
    const seen = new Set<string>();
    for (const {id} of group) {
      check(!seen.has(id.id), "duplicate ID");
      seen.add(id.id);
      check(pins.has(id.id), "List missing " + id.id);
      check(pins.get(id.id) === id.rev, "revision mismatch");
    }
  }
}

function challenge() {
  const current = {id: {id: "a"}};
  const pinned = {id: {id: "a", rev: "r1"}};
  const changed = {id: {id: "a", rev: "r2"}};
  compare([pinned], [pinned]);
  for (const [list, rows, reason] of [
    [[current], [current, current], "duplicate ID"],
    [[current], [pinned], "revision mismatch"],
    [[pinned], [current], "revision mismatch"],
    [[pinned], [changed], "revision mismatch"],
  ] as const) {
    try { compare([...list], [...rows]); } catch (error) {
      if (error instanceof Error && error.message === reason) continue;
      throw error;
    }
    throw Error("undetected " + reason);
  }
}

// Check query placement without sending a transfer or interpreting a file.
async function exportQueries() {
  const seen: string[] = [];
  for (const dataOnly of [undefined, false, true]) {
    await export_({
      headers: { "BDP-Version": version },
      query: dataOnly === undefined ? {} : { dataOnly },
      throwOnError: true,
      fetch: async input => {
        check(input instanceof Request && input.method === "GET", "expected export GET");
        seen.push(input.url);
        return new Response(null, {status: 204});
      },
    });
  }
  const route = base + "/-/export";
  check(JSON.stringify(seen) === JSON.stringify([route, route + "?dataOnly=false", route + "?dataOnly=true"]),
        "export query drift");
}

async function probe() {
  await exportQueries();
  challenge();
  await checkSegments();
  await checkStructured();
  const ordinary = (await list(expected("/-/list"))).data;
  await list({
    headers,
    query: { orderById: true, afterId: "notes/2", limit: 2 },
    throwOnError: true,
    fetch: async input => {
      check(input instanceof Request && input.method === "GET", "expected List GET");
      check(input.headers.get("BDP-Version") === version, "scan version drift");
      const url = new URL(input.url);
      url.searchParams.sort();
      check(url.href === base + "/-/list?afterId=notes%2F2&limit=2&orderById=true", "scan query drift");
      return new Response(null, {status: 204});
    },
  });
  const inclusive = (await list({
    ...expected("/-/list?includeSystem=true"),
    query: { includeSystem: true },
  })).data;
  const ops = (await operations(expected("/-/operations"))).data;
  const catalog = (await types(expected("/-/types"))).data;
  for (const rows of [ordinary, inclusive, ops, catalog]) {
    check(Array.isArray(rows), "expected bare array");
    for (const row of rows) {
      check(typeof row.id.id === "string" && row.id.id.length && typeof row.type === "string" &&
        row.body != null, "invalid live resource");
    }
  }
  check(ops.length && catalog.length, "empty installation");
  check(inclusive.length > ordinary.length, "includeSystem ineffective");
  compare(inclusive, ordinary, ops, catalog);
  console.log(JSON.stringify([ordinary, inclusive, ops, catalog]));
}

void probe();
