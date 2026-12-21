---
distribution: Beads
status: draft
implementation: none
package: beads-common
version: 0.1.0-draft.1
extern.cli.mount: /
imports:
  model: "0.2.3"
  core: "0.2.3"
  stdlib: "0.2.3"
  issue: "0.1.0-draft.1"
files:
  - analysis.lumen.md
  - journal.lumen.md
  - issue-workflows.lumen.md
---

# Beads Common

The [analysis operations](analysis.lumen.md), [journal](journal.lumen.md) and
[Issue workflows](issue-workflows.lumen.md) belong to Beads 1.5.
They ship separately from the BDP 0.2.3 standard library. The draft
version identifies this source only. The addressed service supplies
the scope. Resolve operations by their installed member IDs.

## Build status

Lumen `93fb35f` rejects hyphens in manifest package names. Bind the three source files with explicit Model, Core, Stdlib and Issue imports.
Require direct manifest loading before publishing this package.
