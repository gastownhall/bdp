// Input is a decoded BDP ID. Never undo escaping on a constructed URL.
import { show, revisions } from "./client";
import { base } from "./target";

function address(scope: string, id: string) {
  // This executable target only admits the two disposable loopback mounts.
  if (!/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}(?:\/v-bdp)?\/?$/.test(scope) ||
      new URL(scope).href.replace(/\/$/, "") !== scope.replace(/\/$/, "")) {
    throw new Error("invalid scope");
  }
  const parts = id.split("/");
  if (parts.some(s => !s || [".", "..", "-"].includes(s) || s.includes("@"))) {
    throw new Error("invalid ID");
  }
  const leaf = parts.pop()!;
  // Reject malformed Unicode in the last component before passing it to the SDK.
  encodeURIComponent(leaf);
  return {
    baseUrl: [scope.replace(/\/$/, ""), ...parts.map(encodeURIComponent)].join("/"),
    path: { id: leaf },
  };
}

export async function checkSegments() {
  // Capture Requests in memory. Even the deliberately wrong raw paths stay local.
  const seen: string[] = [];
  const options = {
    headers: { "BDP-Version": "0.2.3-rc.8.1.2", Accept: "application/json" } as const,
    fetch: async (input: RequestInfo | URL) => {
      if (!(input instanceof Request) || input.method !== "GET" ||
          input.headers.get("BDP-Version") !== "0.2.3-rc.8.1.2") throw Error("bad request");
      seen.push(input.url);
      return Response.json({});
    },
  };
  async function capture(binding: ReturnType<typeof address>, path: string) {
    const offset = seen.length;
    await show({ ...options, ...binding });
    await revisions({ ...options, ...binding });
    if (seen.length !== offset + 2 || seen[offset] !== base + path ||
        seen[offset + 1] !== base + path + "/-/revisions") {
      throw Error("path drift: " + JSON.stringify(seen.slice(offset)));
    }
  }
  await capture({baseUrl: base, path:{id:"a/b"}}, "/a%2Fb");
  await capture({baseUrl: base + "/", path:{id:"a"}}, "//a");
  for (const scope of [base, base + "/"]) {
    for (const [id, path] of [
      ["a", "/a"], ["a/b", "/a/b"], ["a b/%2D", "/a%20b/%252D"],
      ["%2F/%40/%2e%2e", "/%252F/%2540/%252e%252e"],
      ["bdp/a?b#c", "/bdp/a%3Fb%23c"], ["ñ/--/x+y", "/%C3%B1/--/x%2By"],
    ]) await capture(address(scope, id), path);
  }
  function refuse(scope: string, id: string) {
    try { address(scope, id); } catch { return; }
    throw Error("invalid address accepted");
  }
  for (const id of ["", "/a", "a/", "a//b", ".", "..", "-", "a/-", "-/b",
    "a/../b", "a/./b", "a/-/b", "a@b", "a/x@y", "\uD800/b", "a/\uDC00"]) refuse(base, id);
  for (const suffix of ["//", "/../", "/%2e/", "?q", "#x", "/-/list", "/a%2Fb"]) refuse(base + suffix, "x");
  // No shared client configuration changed.
  await show({ ...options, path: {id:"a"} });
  if (seen.at(-1) !== base + "/a") throw Error("base leaked");
}
