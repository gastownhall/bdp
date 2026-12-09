#!/usr/bin/env node
import { fileURLToPath, pathToFileURL } from "node:url";
import path from "node:path";
import { readFileSync } from "node:fs";
import { runV02Provider } from "./v02-provider-kit/runner.mjs";
import { runReadWrite } from "./v02-provider-kit/read-write/runner.mjs";
export { runV02Provider, runReadWrite };
export const usage =
  "Usage: current-provider-kit.mjs --spec v0.2 --profile read-only --scope SCOPE_URL [--token-env NAME] [--allow-refusal-probes] [--stdlib-binding NAME] [--timeout-ms N] [--max-bytes N] [--max-pages N]\n" +
  "       current-provider-kit.mjs --spec v0.2 --profile read-write --scope SCOPE_URL --allow-writes [--token-env NAME] [--subject FILE] [--timeout-ms N] [--max-pages N]\n";
export function parseV02Arguments(argv, env = {}) {
  const args = {},
    seen = new Set();
  for (let i = 0; i < argv.length; i++) {
    const flag = argv[i];
    if (seen.has(flag)) return null;
    seen.add(flag);
    if (flag === "--allow-refusal-probes") {
      args.allowRefusalProbes = true;
      continue;
    }
    if (flag === "--allow-writes") {
      args.allowWrites = true;
      continue;
    }
    if (
      ![
        "--spec",
        "--profile",
        "--scope",
        "--provider",
        "--token-env",
        "--subject",
        "--timeout-ms",
        "--max-bytes",
        "--max-pages",
        "--stdlib-binding",
      ].includes(flag)
    )
      return null;
    const value = argv[++i];
    if (!value || value.startsWith("--")) return null;
    if (["--timeout-ms", "--max-bytes", "--max-pages"].includes(flag)) {
      if (!/^[1-9][0-9]*$/.test(value) || !Number.isSafeInteger(Number(value))) return null;
      args[
        { "--timeout-ms": "timeoutMs", "--max-bytes": "maxBytes", "--max-pages": "maxPages" }[flag]
      ] = Number(value);
    } else args[flag.slice(2)] = value;
  }
  if (
    args.spec !== "v0.2" ||
    !["read-only", "read-write"].includes(args.profile) ||
    (!args.scope && !args.provider) ||
    (args.scope && args.provider)
  )
    return null;
  // The read/write profile writes to the scope it checks: it runs only when that is acknowledged,
  // and the read-only profile takes none of its flags.
  if (
    args.profile === "read-write" &&
    (!args.allowWrites || args.allowRefusalProbes || args.maxBytes !== undefined)
  )
    return null;
  if (args.profile === "read-only" && (args.allowWrites || args.subject)) return null;
  // The binding the scope installs the standard library under (core.lumen.md#PathString): one path
  // segment, read by the read-only profile alone. The read/write profile's subject names its
  // operation by its whole path.
  if (args["stdlib-binding"] !== undefined) {
    if (args.profile !== "read-only" || !/^[A-Za-z0-9._~-]+$/.test(args["stdlib-binding"]))
      return null;
    args.stdlibBinding = args["stdlib-binding"];
    delete args["stdlib-binding"];
  }
  if (args.provider && !path.isAbsolute(args.provider)) return null;
  if (args.scope) {
    try {
      const u = new URL(args.scope);
      if (
        !["http:", "https:"].includes(u.protocol) ||
        !u.pathname.endsWith("/") ||
        u.search ||
        u.hash ||
        u.username ||
        u.password ||
        u.href !== args.scope
      )
        return null;
    } catch {
      return null;
    }
  }
  if (args["token-env"]) {
    if (args.provider) return null;
    const token = env[args["token-env"]];
    if (typeof token !== "string" || !token) return null;
    args.authorization = `Bearer ${token}`;
    delete args["token-env"];
  }
  return args;
}
export async function main(argv = process.argv.slice(2), env = process.env) {
  const args = parseV02Arguments(argv, env);
  if (!args) {
    process.stderr.write(usage);
    return 64;
  }
  let target;
  try {
    if (args.provider) {
      const adapter = await import(pathToFileURL(args.provider).href);
      target = await adapter.provision();
      if (
        !target ||
        typeof target.scope !== "string" ||
        Object.keys(target).some(
          (k) => !["scope", "authorization", "restart", "cleanup"].includes(k),
        )
      )
        throw Error();
    } else target = { scope: args.scope, authorization: args.authorization };
    if (args.subject) args.subject = JSON.parse(readFileSync(args.subject, "utf8"));
    if (
      !parseV02Arguments(["--spec", "v0.2", "--profile", "read-only", "--scope", target.scope]) ||
      (target.authorization !== undefined && typeof target.authorization !== "string") ||
      (target.restart !== undefined && typeof target.restart !== "function") ||
      (target.cleanup !== undefined && typeof target.cleanup !== "function")
    )
      throw Error();
    const run = args.profile === "read-write" ? runReadWrite : runV02Provider;
    const report = await run(target, {
      ...args,
      progress: (event) => process.stderr.write(`${JSON.stringify({ progress: event })}\n`),
    });
    process.stdout.write(`${JSON.stringify(report, null, 2)}\n`);
    return report.exitCode;
  } catch {
    try {
      if (typeof target?.cleanup === "function") await target.cleanup();
    } catch {}
    process.stdout.write(
      `${JSON.stringify({
        kit: `bdp-v0.2-${args.profile}`,
        profile: args.profile,
        state: "harness-error",
        qualificationComplete: false,
        claimEligible: false,
        harnessFailure: "Provider or checker initialization failed",
      })}\n`,
    );
    return 3;
  }
}
if (process.argv[1] === fileURLToPath(import.meta.url)) process.exitCode = await main();
