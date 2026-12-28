"""Offline semantic vectors for #1434. No transport or file syntax."""
from copy import deepcopy
import json


# Labels represent independently verified facts. These are not backup records.
ROLES = {
    "pkg": "definition", "sys/i": "installation", "mounted/b": "derived binding",
    "opaque/17": "derived descriptor", "sys/audit": "data", "x": "data", "y": "data",
}
DATA = {
    "sys/audit": ["audit1", "A", "Audit", {"enabled": False}],
    "x": ["x2", "A", "Note", {"count": 43, "required": {"id": "y"}}],
    "y": ["y1", "A", "Note", {"count": "43", "required": {"id": "x"}}],
}
CURRENT = {k: DATA[k][0] if k in DATA else k + "-1" for k in ROLES}
HISTORY = [*CURRENT.values(), "x1", "old-live", "old-tombstone"]
REQUIREMENTS = ["A/Audit", "A/Note", "B/Base"]
CUT = ["source", "snapshot-1", "epoch-1", 19]


def exports():
    rows = {}

    def add(name, flags, profile, mode, emitted, requirements=None, **facts):
        rows[name] = dict(argv=["export", *flags], profile=profile, mode=mode,
                          emitted=sorted(emitted), count=len(emitted), cut=CUT,
                          dependencies=requirements, authorized=True, verified_end=True,
                          **facts)

    add("baseline", [], "mixed", "whole-current", CURRENT.values())
    add("history", ["--history=true"], "mixed", "whole-history", HISTORY)
    flag = ["--data-only"]
    for profile in ("mixed", "segmented", "annotations"):
        add(profile, flag, profile, "data-only", [row[0] for row in DATA.values()],
            REQUIREMENTS, images=DATA, normative_opening=True,
            checks=["cut1", "cut1"] if profile == "segmented" else ["cut1"])
    add("empty", flag, "definitions-only", "data-only", [], [],
        images={}, normative_opening=True, checks=["cut1"])
    for name, flags in (("history-first", ["--history=true", *flag]),
                        ("history-last", [*flag, "--history=true"])):
        rows[name] = dict(argv=["export", *flags], outcome="local refusal",
                          application_attempts=[], successful_file=False)
    for profile in ("unsupported", "unauthorized", "unauthorized-empty"):
        rows[profile] = dict(argv=["export", *flag], profile=profile, outcome="refusal",
                             disclosed=[], fallback=False, successful_file=False)
    rows["revoked"] = dict(argv=["export", *flag], profile="revoked", outcome="refusal",
                           checks=["cut1", "cut1"], second_segment_bytes=0,
                           fallback=False, successful_file=False)
    return deepcopy_rows(rows)


def tally(created, unchanged):
    return dict(imported=created + unchanged, created=created, updated=0,
                unchanged=unchanged, skipped=0, conflicts=[])


def imports():
    rows = {}
    # The fixture has no ID conflicts. Failure is independent of conflict policy.
    for policy in ("fail", "skip", "replace"):
        for action in ("preview", "commit"):
            for profile in ("matched", "empty", "repeat", "unsupported", "missing",
                            "transitive-missing", "divergent", "untrusted", "missing-required",
                            "wrong-pin", "missing-pin", "definition-in-data", "late-missing",
                            "drift-after-preview", "contradictory-mode", "metadata-only-requirements"):
                if profile == "drift-after-preview" and action == "preview":
                    continue
                success = profile in ("matched", "empty", "repeat")
                write = action == "commit" and profile == "matched"
                expected = dict(profile=profile, action=action, policy=policy,
                                mode_source="file", outcome="success" if success else "refusal",
                                forbidden_effects=[], omitted_unchanged=True, retries=[],
                                new_ids=sorted(DATA) if write else [],
                                data_changes=3 if write else 0)
                if success:
                    expected.update(requirements_verified=True, refs_preserved=True,
                                    report=tally(3 if profile == "matched" else 0,
                                                 3 if profile == "repeat" else 0))
                if write:
                    expected.update(verification_before_first_write=True,
                                    stored={key: row[1:] for key, row in DATA.items()},
                                    destination_revision_origin="destination")
                else:
                    expected.update(no_writes=True, stable_state=True)
                rows[".".join((profile, policy, action))] = expected
    return deepcopy_rows(rows)


def files():
    # Independent assessment against source evidence, including transport closure.
    return {name: dict(verified_export=False)
            for name in ("count-includes-omitted", "count-includes-frames", "truncated",
                         "trailing-data", "mixed-cuts", "history-and-data", "no-requirements",
                         "incomplete-requirements", "changed-type", "changed-reference")}


def deepcopy_rows(rows):
    return {k: deepcopy(v) for k, v in rows.items()}


def vectors():
    return dict(exports=exports(), imports=imports(), files=files())


def check_trace(events, profile, action):
    """Evaluate ordered independent observations, without prescribing a wire event."""
    if profile not in {"matched", "empty", "repeat"}:
        raise ValueError("expected a supported transfer")
    expected = set() if profile == "empty" else set(REQUIREMENTS)
    written = set()
    verified = set()
    for kind, name in events:
        if kind == "verified" and name in expected:
            verified.add(name)
        elif kind == "write" and profile == "matched" and action == "commit":
            if verified != expected or name not in DATA or name in written:
                raise ValueError("unverified or unexpected write")
            written.add(name)
        else:
            raise ValueError("unexpected effect")
    if action not in {"preview", "commit"} or verified != expected:
        raise ValueError("incomplete verification")
    if profile == "matched" and action == "commit" and written != set(DATA):
        raise ValueError("missing effect")


def check(observed):
    expected = vectors()
    if observed.keys() != expected.keys():
        raise ValueError("sections")
    for section, cases in expected.items():
        actual = observed[section]
        if actual.keys() != cases.keys():
            raise ValueError(section)
        for key, want in cases.items():
            if json.dumps(actual[key], sort_keys=True, allow_nan=False) != json.dumps(want, sort_keys=True):
                raise ValueError((section, key))


if __name__ == "__main__":
    print(json.dumps(vectors(), sort_keys=True, allow_nan=False))
