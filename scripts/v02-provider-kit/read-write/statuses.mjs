// An operation answers only the fault statuses it declares (gastownhall/bdp#452). The gate's tier-1
// denominator is operations x declared statuses, so a status outside an operation's declaration
// has no row and nothing counts it. This obligation is the standing check: it holds every fault
// the kit provoked during the run against what the generated spec declares, read from the spec
// itself so the check moves with it.
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { Violation } from "./errors.mjs";

const generated = (name) =>
  readFileSync(fileURLToPath(new URL(`../../../specs/generated/${name}`, import.meta.url)), "utf8");

// Each primitive's declared `problem.status` set, from its `openapi` annotation in core.lumen.
export function declaredStatuses(lumen = generated("core.lumen")) {
  const declared = new Map();
  for (const line of lumen.split("\n")) {
    const op = /operationId = "([A-Za-z]+)"/.exec(line);
    const problem = /problem = \{ status = \[([0-9, ]*)\] \}/.exec(line);
    if (op && problem)
      declared.set(op[1], new Set(problem[1].split(",").filter(Boolean).map(Number)));
  }
  return declared;
}

// The statuses Core states once for every operation rather than per operation (core.md D.8): a
// CROSS-CUTTING status any operation may answer, and a CLIENT-REACTIVE one no origin declares.
export function crossCuttingStatuses(
  md = execFileSync(
    "python3",
    [fileURLToPath(new URL("../../rc6-source.py", import.meta.url)), "core"],
    { encoding: "utf8" },
  ),
) {
  const d8 = md.slice(md.indexOf("## D.8 Status codes"), md.indexOf("## D.9"));
  const statuses = new Set();
  for (const line of d8.replace(/\n +/g, " ").split("\n")) {
    const m = /^- \*\*([0-9]{3})\*\*/.exec(line);
    if (m && /CROSS-CUTTING|CLIENT-REACTIVE/.test(line)) statuses.add(Number(m[1]));
  }
  return statuses;
}

// The Core primitive a request addresses, from its method and its path below the scope, or
// undefined for one that addresses none (the signpost, an unknown action).
export function primitiveOf(method, path) {
  const segments = path.split("/");
  const fence = segments.indexOf("-");
  if (fence === -1) {
    if (path === "") return undefined;
    return { GET: "show", HEAD: "show", PUT: "put", PATCH: "patch", DELETE: "delete" }[method];
  }
  const action = segments.slice(fence + 1).join("/");
  const atRoot = fence === 0;
  if (atRoot && action === "create" && method === "POST") return "create";
  if (atRoot && action === "enumerate") return "enumerate";
  if (atRoot && action === "export" && method === "GET") return "export";
  if (atRoot && action === "import" && method === "POST") return "import";
  if (!atRoot && action === "revisions") return "revisions";
  if (!atRoot && action === "call" && method === "POST") return "call";
  if (atRoot && action === "changes" && method === "GET") return "changes";
  return undefined;
}

export const statusObligations = [
  {
    id: "core.declared-statuses",
    title:
      "Every fault the run provoked carries a status its operation declares, or one Core states for every operation",
    cites: [
      "core.lumen.md#Problem Problem (each operation's `problem.status` set, read from core.lumen's openapi annotations)",
      "core.lumen.md#D.8 Status codes (401, 403 and 429 cross-cutting; 413 and 414 client-reactive; 405 capability-not-supported for an un-offered primitive; 5xx off-surface)",
    ],
    run: async (ctx) => {
      const declared = declaredStatuses(),
        everywhere = crossCuttingStatuses();
      const undeclared = new Map();
      for (const f of ctx.http.faults) {
        const op = primitiveOf(f.method, f.path);
        if (op === undefined || !declared.has(op)) continue;
        if (declared.get(op).has(f.status) || everywhere.has(f.status)) continue;
        // 5xx is off-surface: any operation MAY answer it, and it is no conformance point.
        if (f.status >= 500) continue;
        // An un-offered primitive is declined 405 capability-not-supported, never 501 (D.8).
        if (f.status === 405 && f.code === "capability-not-supported") continue;
        const key = `${op} ${f.status}${f.code ? ` (${f.code})` : ""}`;
        undeclared.set(key, (undeclared.get(key) ?? 0) + 1);
      }
      if (undeclared.size)
        throw new Violation(
          `Faults outside the operation's declared statuses: ${[...undeclared]
            .map(([k, n]) => `${k} x${n}`)
            .join("; ")}`,
        );
    },
  },
];
