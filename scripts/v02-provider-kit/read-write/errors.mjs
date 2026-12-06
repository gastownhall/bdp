// The outcomes an obligation can end in besides `pass` are the read-only kit's own: a Violation is
// a provider failure, NotApplicable an unadvertised capability, NotRun a prerequisite that did not
// pass, and a HarnessError an observation the checker could not complete.
export { Violation, requireThat } from "../contract.mjs";
export { NotApplicable, NotRun } from "../runner.mjs";
export { HarnessError } from "../transport.mjs";
import { NotApplicable } from "../runner.mjs";

export function applicableIf(condition, reason) {
  if (!condition) throw new NotApplicable(reason);
}
