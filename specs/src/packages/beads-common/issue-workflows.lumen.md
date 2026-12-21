# Beads Issue workflows

Beads defines these product operations over [Issue](../issue/rc7/issue.lumen.md).
Use the installed Beads Common member for each command. A service that
offers Issue alone need not provide these operations.

## advanceMolecule

```lumen!
---: Advance a molecule to its next eligible step.
---extern.cli.name: "advance"
---bdp.path: beads-common/advance
operation advanceMolecule(
    ---: The molecule to advance.
    ---extern.cli.positional: 0
    issue: core.ref<issue.Issue>
  )
  ---: The molecule, one step on.
  -> Result<core.rep<issue.Issue>, AdvanceError>
```

## compareAndSetMetadata

```lumen!
---: Update one metadata key if its current value matches.
---extern.cli.name: "metadata compare-and-set"
---bdp.path: beads-common/metadata/compare-and-set
operation compareAndSetMetadata(
    ---: The issue whose metadata to set.
    issue: core.ref<issue.Issue>,

    ---: The metadata key.
    key: string,

    ---: The value the caller expects the key to hold now. Absent means the key is unset.
    expected?: any,

    ---: The new value.
    value: any
  )
  ---: The updated issue.
  -> Result<core.rep<issue.Issue>, CasError>
```

## sweepIssues

```lumen!
---: Preview or perform a sweep of the selected tier.
---extern.cli.name: "purge"
---extern.cli.aliases: [/prune]
---bdp.path: beads-common/sweepIssues
operation sweepIssues(
    ---: Which tier to sweep.
    tier?: string,

    ---: Report what would be swept without sweeping it.
    dryRun?: bool
  )
  ---: An `ImportReport` of what was swept.
  -> core.ImportReport
```

## AdvanceError

```lumen!
---: Domain refusals of `advanceMolecule`.
type AdvanceError is union {
  ---: The issue is not a molecule.
  notAMolecule {}
  ---: There is no next step.
  noNextStep {}
  ---: The step's gate is unmet.
  gateUnmet {}
}
```

## CasError

```lumen!
---: Domain refusal of `compareAndSetMetadata` (optimistic concurrency).
type CasError is union {
  ---: The expected value did not match the current one.
  expectationMismatch {}
}
```
