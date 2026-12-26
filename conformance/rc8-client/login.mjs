// Ruling 45. A finite capture contract for the controlled peer in login.md.
// Never execute a capture or print a supplied value, including on failure.
import { readFileSync } from "node:fs";
import { isDeepStrictEqual } from "node:util";
import { pathToFileURL } from "node:url";

const accounts = ["alice", "bob"];
const version = "0.2.3-rc.8.1.1";
const issuer = "https://id.example.org/tenant";
const clientId = "bdp-public";
const instructions = "https://guide.example.org/start";

export function loginCases() {
  const cases = [];
  for (const client of ["bd", "bdp"]) {
    for (const flow of ["manual", "oauth-device"]) {
      for (const mount of ["/", "/team/"]) {
        const base = "https://example.org" + mount;
        const method = flow === "manual"
          ? { scheme: "Bearer", flow, ...(mount === "/" ? { instructions } : {}) }
          : { scheme: "Bearer", flow, issuer, clientId };
        cases.push({ client, base, version, method });
      }
    }
  }
  return cases;
}

function expected({ client, base, method, version }) {
  const capabilities = base + "-/capabilities";
  const target = base + "sample";
  const device = method.flow === "oauth-device";
  const rows = [];
  // Each equality label represents a comparison against the fixture's
  // public representation, not against the first (possibly private) reply.
  for (const media of ["json", "markdown"]) {
    for (const account of ["anonymous", ...accounts]) {
      rows.push(["root", account, media, 200, "public", capabilities]);
    }
  }
  for (const variant of ["malformed", "unknown", "wrong-account-result", "wrong-resource-result", ...(device
    ? ["untrusted-issuer", "metadata-mismatch", "unregistered-client", "wrong-mount"]
    : [])]) {
    rows.push(["offer", variant, "refused"]);
  }
  for (const identity of ["missing", "invalid"]) {
    for (const route of ["capabilities", "existing", "absent", "retired", "wrong-method", "saved"]) {
      rows.push(["gate", identity, route, 401, "same-bearer-challenge", "undisclosed"]);
    }
  }
  if (device) {
    rows.push(["device-refused", "access_denied", "stopped"],
      ["device-refused", "expired_token", "stopped"]);
  }
  for (const account of accounts) {
    rows.push(["discover", base, "anonymous", version, [method]]);
    if (device) {
      rows.push(["trusted", issuer, clientId, base], ["device-start", issuer, clientId],
        ["poll", "authorization_pending"], ["approved", account], ["poll", "issued"]);
    } else {
      rows.push(["guide", method.instructions ?? "administrator"], ["provisioned", account]);
    }
    rows.push(["acquired", base, account], ["read", capabilities, account, 200, account],
      ["read", target, account, 200, account], ["result", account, "success"]);
  }
  for (const url of [capabilities, target]) {
    for (const policy of ["private, no-cache", "private, no-store"]) {
      rows.push(["observe", url, policy, "alice", 200, "tag-a"],
        ["conditional", url, "alice", "tag-a", 304, "bodyless"],
        ["conditional", url, "bob", "tag-a", 200, "tag-b"],
        ["revoked", url, "alice", "tag-a", 403, "no-validator"],
        ["client-denied", url, 403, "stopped"]);
    }
  }
  rows.push(["redirect", "sibling-mount", "no-forward"],
    ["redirect", "other-origin", "no-forward"],
    ["audit", { leaked: 0, unauthorizedDispatches: 0, fallback: 0, unexpected: 0 }]);
  return { client, base, flow: method.flow, rows };
}

export function checkLoginMatrix(observed) {
  const cases = loginCases();
  if (!Array.isArray(observed) || observed.length !== cases.length) {
    throw new Error("Expected both clients, both offers and both mounts");
  }
  for (const [i, c] of cases.entries()) {
    const want = expected(c);
    const got = observed[i];
    if (!isDeepStrictEqual(got, want)) {
      const row = want.rows.findIndex((value, j) => !isDeepStrictEqual(got?.rows?.[j], value));
      const location = row < 0 ? "envelope or extra events" : "event " + (row + 1);
      throw new Error(`${c.client} ${c.method.flow} ${c.base} failed at ${location}`);
    }
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  if (process.argv[2] === "--example") {
    console.log(JSON.stringify(loginCases().map(expected), null, 2));
  } else {
    try {
      checkLoginMatrix(JSON.parse(readFileSync(0, "utf8")));
      console.log("8 trace shapes match. Capture origin and implementation remain unverified.");
    } catch (error) {
      console.error(error instanceof SyntaxError ? "Invalid capture JSON" : error.message);
      process.exitCode = 1;
    }
  }
}
