// Every resource of a versioned scope has a revision, and a get pinned at it resolves: not only the
// resources the profile writes, but every one the scope serves, whatever its StorageClass (the
// capabilities, the changefeed's channel, anything the service computes). The read-only profile
// holds every inventoried resource to `id.rev` on a versioned scope; this holds a read/write scope
// to the same, so a scope whose intrinsic resources carry none cannot pass one profile and fail
// the other.
import { isDeepStrictEqual } from "node:util";
import { requireThat } from "./errors.mjs";
import * as shape from "./contract.mjs";

// The channel is read as a resource here, so its descriptor must be served (core.feed.channel).
const D = ["core.discovery", "core.discovery.versioned", "core.feed.channel"];
// A revision no resource is at: Rev is opaque (core.lumen L115-118), so this only has to be one
// the scope never minted.
const NEVER = "bdp-conformance-no-such-revision";
// Resources a scope need not list but every versioned scope serves.
const WELL_KNOWN = ["sys/capabilities", "sys/changes"];

// The resources a reader of the whole scope meets: every one it lists, then the capabilities and
// the channel. The first of each type listed stands for its type in the point reads. Read once a run.
const inventory = (ctx) => (ctx.revInventory ??= take(ctx));
async function take(ctx) {
  const created = await ctx.create("rev", ctx.body(ctx.text("rev")));
  const listed = await ctx.list();
  requireThat(
    listed.some((r) => r.id?.id === created.id),
    "The list does not hold the resource just created",
  );
  const samples = new Map();
  for (const r of listed) if (!samples.has(r.type)) samples.set(r.type, r.id?.id);
  return { listed, reads: [...new Set([...WELL_KNOWN, ...samples.values()])] };
}
const named = (ctx, id) => (WELL_KNOWN.includes(id) ? `/${id}` : ctx.own(id));

export const revisionObligations = [
  {
    id: "core.rev.every-resource",
    needs: D,
    title:
      "Every resource of a versioned scope carries id.rev: each one listed, the capabilities, the channel, and a point read of each type",
    cites: [
      "core.lumen L218 rep (on a representation id.rev is the resolved revision)",
      "core.lumen L378-381 StorageClass (revisions are scope-wide; StorageClass, intrinsic included, is orthogonal)",
      "core.lumen L1817 RevisionModel (versioned: the scope mints revisions)",
      "core.lumen L2386-2388 Appendix E 5 (under versioned, a revision per resource)",
    ],
    run: async (ctx) => {
      const { listed, reads } = await inventory(ctx);
      const missing = listed.filter((r) => typeof r.id?.rev !== "string" || !r.id.rev).length;
      requireThat(!missing, `${missing} of the ${listed.length} resources listed carry no id.rev`);
      for (const r of listed) shape.resource(r, { what: "A listed resource" });
      for (const id of reads) {
        const rep = ctx.json(await ctx.get(id), 200, `get of ${named(ctx, id)}`);
        shape.resource(rep, { what: `The representation of ${named(ctx, id)}` });
        const inList = listed.find((r) => r.id.id === id);
        if (inList)
          requireThat(
            rep.id.rev === inList.id.rev,
            `${named(ctx, id)} is read at another revision than the list gives it`,
          );
      }
    },
  },
  {
    id: "core.rev.pinned-get",
    needs: D,
    title:
      "A get pinned (?revision=) at a resource's current revision resolves to it, for every kind of resource; one of a type it does not write is missing at a revision it never had",
    cites: [
      "core.lumen L1817 RevisionModel (versioned: pinned-revision get resolves)",
      "core.lumen L171-181 get (a pinned revision when ?revision= is set; 404/410 when absent)",
      "core.lumen L191-193 pinned (a reference pinned to one exact revision)",
      "core.lumen L115-118 Rev (opaque, compared for equality)",
    ],
    run: async (ctx) => {
      const { reads } = await inventory(ctx);
      for (const id of reads) {
        const current = ctx.json(await ctx.get(id), 200, `get of ${named(ctx, id)}`);
        // A resource without a revision is core.rev.every-resource's to report; nothing to pin.
        if (typeof current.id?.rev !== "string") continue;
        const at = ctx.json(
          await ctx.get(id, { revision: current.id.rev }),
          200,
          `get of ${named(ctx, id)} pinned at its current revision`,
        );
        requireThat(
          isDeepStrictEqual(at, current),
          `${named(ctx, id)} pinned at its current revision differs from its current representation`,
        );
        // The type the profile writes, and whatever this run wrote (its aliases too), are core.versions.pinned's,
        // unknown revisions included.
        if (current.type === ctx.subject.type || id.includes(ctx.runId)) continue;
        ctx.fault(
          await ctx.get(id, { revision: NEVER }),
          [404, 410],
          ["resource-not-found", "resource-erased"],
          `get of ${named(ctx, id)} pinned at a revision it never had`,
        );
      }
    },
  },
];
