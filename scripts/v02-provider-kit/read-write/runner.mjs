// Runs the Core 0.2.3 read/write profile against one scope and reports it the way the read-only
// kit does (../runner.mjs): obligation rows with their own `required` flag and a state (pass,
// fail, not-applicable, harness-error, or not-run when a prerequisite did not pass), a lifecycle
// record, and the verdict of ../specification.mjs over exactly the rows executed.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { qualify } from "../specification.mjs";
import { createContext, normalizeSubject } from "./context.mjs";
import { coreObligations } from "./discovery.mjs";
import { HarnessError, NotApplicable, NotRun, Violation } from "./errors.mjs";
import { createClient } from "./http.mjs";

const coreLumen = fileURLToPath(new URL("../../../specs/generated/core.lumen", import.meta.url));

export const obligations = coreObligations;
export const obligationIds = obligations.map((o) => o.id);

// target: {scope, authorization?, cleanup?}, the read-only kit's adapter shape (restart is not used).
export async function runReadWrite(target, options = {}) {
  const subject = normalizeSubject(options.subject);
  const http = createClient({
    scope: target.scope,
    authorization: target.authorization,
    timeoutMs: options.timeoutMs,
  });
  const ctx = createContext({
    http,
    subject,
    concurrency: options.concurrency ?? 8,
    maxPages: options.maxPages ?? 10000,
  });
  const report = {
    kit: "bdp-v0.2-read-write",
    profile: "read-write",
    qualificationScope:
      "Core 0.2.3 read/write on a versioned scope: discovery, create/put/patch/delete, guards, " +
      "revisions, aliases, the changefeed, export/import, call argument envelopes and call provenance",
    specification: {
      source: "specs/generated/core.lumen",
      sha256: createHash("sha256").update(readFileSync(coreLumen)).digest("hex"),
    },
    scope: target.scope,
    runId: ctx.runId,
    qualificationComplete: false,
    claimEligible: false,
    obligations: [],
    exchanges: http.receipts,
    lifecycle: { provision: "pass", cleanup: "not-run" },
  };

  const byId = new Map(obligations.map((o) => [o.id, o]));
  const needed = new Set();
  const want = (id) => {
    if (needed.has(id)) return;
    needed.add(id);
    for (const need of byId.get(id)?.needs ?? []) want(need);
  };
  for (const id of options.only ?? []) want(id);

  const done = new Map();
  try {
    for (const o of obligations) {
      const row = { id: o.id, title: o.title, cites: o.cites, required: true, state: "not-run" };
      try {
        if (options.only && !needed.has(o.id)) throw new NotRun("Outside a focused run");
        for (const need of o.needs ?? [])
          if (done.get(need) !== "pass") throw new NotRun(`Prerequisite ${need} did not pass`);
        await o.run(ctx);
        row.state = "pass";
      } catch (error) {
        row.state =
          error instanceof NotApplicable
            ? "not-applicable"
            : error instanceof NotRun
              ? "not-run"
              : error instanceof Violation
                ? "fail"
                : "harness-error";
        row.reason =
          error instanceof Violation ||
          error instanceof NotApplicable ||
          error instanceof NotRun ||
          error instanceof HarnessError
            ? error.message
            : "Checker could not complete the observation";
        if (row.state === "not-applicable") row.required = false;
      }
      done.set(o.id, row.state);
      report.obligations.push(row);
      options.progress?.({ obligation: row.id, state: row.state });
    }
  } finally {
    try {
      await retire(ctx);
      await target.cleanup?.();
      report.lifecycle.cleanup = "pass";
    } catch {
      report.lifecycle.cleanup = "harness-error";
    }
  }
  return qualify(report, { executionIds: obligationIds });
}

// Retire what the run created that is still live. Under a permanent id model the tombstones stay:
// that is the model, not residue to purge.
async function retire(ctx) {
  if (!ctx.caps?.core?.delete) return;
  let failures = 0;
  for (const id of ctx.created) {
    const r = await ctx.get(id);
    if (r.status !== 200) continue;
    const d = await ctx.delete(id);
    if (d.status !== 200) failures++;
  }
  if (failures) throw new HarnessError(`Could not retire ${failures} test resource(s)`);
}
