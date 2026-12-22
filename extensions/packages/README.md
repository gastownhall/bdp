# Independently governed packages

Use one directory per package. Start with a literate Lumen manifest, a named owner, a target version, explicit dependency versions and usage examples. Keep optional case data beside the package in the conformance directory. A directory does not register a package with a runner or publish a package authority.

| Package | Responsibility |
| --- | --- |
| [remote](remote/v0.1.0/src/remote.lumen.md) | Personal destinations, defaults and sign-in |
| [authn](authn/v0.1.0/src/authn.lumen.md) | Client credential acquisition and presentation |

The package owner proposes compatibility and review policy. Consumers pin the exact reviewed version and source. Changes do not require a BDP version bump. Before a conformance claim, publish traceability from each requirement to its evidence and identify any gaps. Approval and evidence procedures remain under review.

Product-specific packages such as beads-oss belong here if maintained in this repository, or in the owning product repository. Product teams control their release cadence. A shared location does not confer BDP endorsement.

## Target version policy

Choose the intended release before editing a contract. Put the manifest, sources, examples and conformance cases under that exact target, such as `remote/v1.2.0/`. Apply the same convention to transport specifications. Parent directories may contain indexes and ownership information only. Every source has one target. The directory alone makes no release claim.

Develop in place until stable promotion. For instance, two candidates for remote 1.2.0 use the same directory at different commits. Identify each candidate by an immutable Git tag such as `remote/v1.2.0-rc.1` or a review label paired with the full commit SHA. Record the exact source and corpus digests in the evidence. A mutable label alone cannot identify a tested revision. Never create a candidate directory.

Check that the manifest version targets the directory version. If distributing a prerelease, its SemVer suffix must distinguish it from the stable artifact. Stable promotion requires an approved release record, an exact version match and a pinned commit. Freeze the directory at that point. Any subsequent change targets a new version directory, including a patch release.

The initial 0.1.0 targets are proposals. No tag, package authority or release is assigned here.
