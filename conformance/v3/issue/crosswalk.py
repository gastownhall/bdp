"""Review links from the pinned served corpus. No product code or expected values."""

import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

from grade import need

SHA = "3cc6ddf96d7790e77dbcf9568d3d48160875693c209dad2a4d85c3ca70148b4f"

# One-based rows in the locked corpus. A partial link covers one facet only.
LINKS = {
    "analogue": {
        "type-task": [1, 4, 92],
        "guarded-delete": [129],
        "filter-parent": [25, 46],
        "filter-updated-after": [42],
        "show-missing": [6],
        "ready-default": [16],
        "list-combined": [23, 43],
        "list-title": [34],
        "filter-multi-id": [35],
        "list-substring": [36],
        "list-range": [40],
        "kind-blocks": [56, 144],
        "tree-none": [59],
        "blocked-blocks": [60],
        "parent-edit": [87, 96],
        "field-deferred": [90],
        "field-ref": [91],
        "actor": [98, 99, 101, 105],
        "claim-closed": [102],
        "guarded-update": [103, 104],
        "guard-assignee": [106],
        "combined-assignment": [107, 108, 109],
        "metadata-edit": [117, 120, 150],
        "merge-fields": [118, 121],
        "close-reopen": [124, 125, 127],
        "reclaim-expired": [133],
        "lease-renew": [134],
        "heartbeat-other": [135],
        "lease-end-close": [136],
        "default-kind": [143],
        "comment": [145],
    },
    "partial": {
        "type-task": [2, 7, 88, 89],
        "ready-assignee": [9, 14],
        "ready-limit": [8, 15],
        "ready-combined": [10, 11, 12, 13],
        "ready-type": [17],
        "ready-parent": [18],
        "list-combined": [19, 26, 30],
        "filter-all": [20, 45],
        "list-limit": [21, 22],
        "list-status": [27, 28, 29, 38],
        "inherited": [63],
        "filter-metadata": [31],
        "filter-type": [32],
        "type-gate": [33, 80, 81],
        "special-timer": [151, 153, 154],
        "list-substring": [37],
        "ready-exclude": [41],
        "stats": [55],
        "blocked-blocks": [57, 61, 62],
        "edge-filter": [58],
        "context": [71],
        "create-fields": [86],
        "kind-blocks": [93, 94],
        "merge-fields": [95, 97, 110, 111, 112, 113, 114],
        "sweep-preview": [77],
        "metadata-edit": [115, 116, 119],
        "close-direct": [122],
        "guarded-update": [123],
        "retire-blocks": [128, 130, 131, 132],
        "comment": [146],
        "create-assignee": [148],
        "claim-next": [156],
    },
    "gap": {
        "time or session filters": [24, 39],
    },
    "outside": {
        "wisp, session or orchestration": [
            3,
            5,
            47,
            48,
            49,
            50,
            64,
            65,
            66,
            67,
            100,
            126,
            137,
            138,
            139,
            140,
            141,
            142,
            155,
        ],
        "annotation labels": [44, 147],
        "other package query, count or search": [51, 52, 53, 54],
        "administration, SQL or CLI": [68, 69, 70, 72, 73, 74, 75, 76, 78, 79, 85, 149],
        "gate automation": [82, 83, 84, 152],
    },
}


def mapping(rows):
    ids = {c["id"] for c in rows}
    result = {}
    for category, groups in LINKS.items():
        for target, indices in groups.items():
            if category in ("analogue", "partial"):
                need(target in ids, "missing scenario " + target)
            for i in indices:
                need(i not in result, f"duplicate product row {i}")
                result[i] = {
                    "category": category,
                    "scenario"
                    if category in ("analogue", "partial")
                    else "reason": target,
                }
    need(set(result) == set(range(1, 157)), "product denominator changed")
    return result


def compare(rows, path):
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == SHA, "review changed Beads served corpus")
    names = re.findall(r"^  - id: (\S+)", raw.decode(), re.MULTILINE)
    data = mapping(rows)
    need(len(names) == len(set(names)) == len(data), "product ID mismatch")
    return {
        "counts": dict(Counter(v["category"] for v in data.values())),
        "links": {name: data[i] for i, name in enumerate(names, 1)},
    }


# Beads OSS d021f43ba0. These are leads to related behaviors. No assertion
# about product fixture, Go errors, history, actor policy or backend parity.
BACKEND = {
    "TreeWalker": {
        "AnswersARootWithNoEdges": "empty-tree",
        "BoundsTheDescentAtMaxDepth": "tree-1",
        "RefusesAnInvalidRequest": "tree-negative1",
        "RendersASharedSubtreeOnce": "diamond-blocks",
        "TerminatesOnACycle": "tree-loop-related",
        "WalksTheDependenciesOfARoot": "tree-none",
        "WritesNothing": "tree-loop-tracks",
        "FollowsEveryTypeButRelatesTo": "tree-loop-relates-to",
    },
    "GraphCounter": {
        "CountsOutboundEdges": "counter-direction",
        "FiltersEdgesNotAnchors": "edge-filter",
        "WritesNothing": "counter-direction",
    },
    "CycleDetector": {
        "ReportsNoCycleForAnAcyclicSubgraph": "diamond-conditional-blocks",
        "FollowsOnlyBlockingEdges": "tree-loop-waits-for",
        "ReportsTheSameCyclesEveryRun": "tree-loop-related",
        "WritesNothing": "tree-loop-tracks",
    },
    "BlockingAnnotator": {
        "IgnoresNonBlockingEdgeTypes": "annotate-blocks",
        "ReportsOpenBlockersOnly": "annotate-conditional-blocks",
        "ReportsTheTransitiveBlockedFlag": "inherited",
        "SeparatesParentFromBlockers": "annotate-blocks",
        "WritesNothing": "annotate-conditional-blocks",
    },
    "ReadyCounter": {
        "CountsOnlyTheOpenRowsItsListingLists": "unblock",
        "CountsTheBlockerAwareSet": "blocked-blocks",
        "EmptyFrontIsZeroAndNil": "ready-empty",
        "EqualsTheUnboundedPage": "ready-default",
    },
    "ReaderList": {
        "FilterFamiliesNarrowToTheirRows": "filter-multi-id",
        "LimitBoundaryUnderASortTheDatabaseCanExpress": "core-sort",
        "ReadyFlagAnswersTheBlockerAwareSet": "blocked-conditional-blocks",
        "ReadyFlagCarriesTheAssigneeAndPriorityFilters": "ready-combined",
        "TimeBoundsAreStrictAndWholeSecond": "filter-updated-after",
    },
    "LeaseReclaimer": {"RevertsAStaleLease": "reclaim-expired"},
    "DependencyEditor": {
        "SameTypeReAddWithIdenticalMetadataIsANoOp": "repeat-blocks",
        "RemoveIsIdempotent": "repeat-relates-to",
        "RefusesAMissingLocalTarget": "reject-missing",
        "RemovesOnlyTheNamedEdge": "pair-related",
        "ValidationRefusalsWriteNothing": "parent-metadata",
        "AcceptsATypeOutsideTheConstants": "unknown",
        "AcceptsAForeignRepoTarget": "reject-foreign",
        "AcceptsADiamond": "diamond-blocks",
        "SameTypeReAddIsIdempotent": "edge-repeat",
        "SameTypeReAddWithChangedMetadataMintsOneVersion": "edge-metadata",
        "SameTypeReAddWithChangedThreadMintsOneVersion": "edge-thread",
        "RetypeRefusalLeavesTheOriginalEdge": "pair-blocks",
        "RefusalWritesNothing": "mixed-lookup",
        "RefusesACycleThroughAParentChildHop": "mixed-lookup",
        "RefusesSelfDependencyWithTheProbeSkipped": "reject-self",
        "AddMarksItsSourceInTheSameVerb": "blocked-blocks",
        "RemoveUnmarksItsSourceAndDescendants": "remove-unblocks",
        "RelatesToAddLeavesItsSourceUnblocked": "blocked-relates-to",
        "AcceptsBlockingAcrossIssueTypes": "mixed-types",
    },
    "IssueOperations": {
        "UpdateWritesEveryScalarPatchField": "scalar-edit-notes",
        "UpdateClosedFieldsMatchClose": "closed-free",
        "CreateClosedDerivesTheClosedStamp": "closed-create",
        "UpdateStatusCrossingSettlesDependers": "unblock",
        "UpdateRawMetadataTakesTheFunnelsValueShapes": "metadata-edit",
    },
    "LifecycleCreate": {
        "RefusesAnOccupiedID": "duplicate-id",
        "WritesEveryScalarField": "create-fields",
    },
    "LifecycleUpdate": {
        "PersistsThePatchAndHydratesTheResult": "merge-fields",
        "ClearsTheNullableMembers": "clear-assignee",
        "RefusalWritesNoMemberOfThePatch": "core-metadata-rollback",
        "ConditionalGuardsGateOrdinaryEdits": "guard-priority",
        "ExpectedVersionSingleWinnerWithDisjointColumnsUnderConcurrency": "race-disjoint",
        "ExpectedVersionSingleWinnerUnderConcurrency": "race-same",
        "MetadataPatchOrdersMergeSetUnset": "metadata-edit",
        "ClosePolicy": "core-close-direct",
        "AssigneeTransferFence": "claim-fence-assignee",
        "ParentIDReplacesTheParentEdge": "parent-edit",
    },
    "LifecycleClose": {
        "RefusalsCarryTheirTypesAndWriteNothing": "close-direct",
        "AdmitsATransitivelyBlockedTarget": "inherited",
        "CountsOpenChildrenInBothPlanes": "core-close-child",
        "EnforcesTheCloseGuards": "close-owner",
        "AndReopenKeepTheClaimHolder": "lease-end-close",
    },
    "LifecycleReopen": {"ReblocksItsDependers": "unblock"},
    "Claimer": {
        "ClaimsAnUnassignedOpenIssueAndAnswersTheBareRow": "actor",
        "GrantsALiveLeaseOnTheRowItWonAndLeavesARefusedOneAlone": "lease-renew",
    },
    "ReadyClaimer": {
        "AnswersTheQuestionReaderReadyLists": "claim-next",
        "SkipsIneligibleFrontRows": "ready-assigned-only",
    },
    "ExpectedRevision": {
        "AcceptsAWriteNamingTheCurrentVersion": "claim-revision-current",
        "CoversFieldsOutsideAnyWatchedSubset": "claim-revision-stale",
    },
    "Releaser": {"RefusesAForeignClaimUntilForced": "former-unclaim"},
    "Heartbeater": {
        "RefusesAfterReclaim": "former-heartbeat",
        "RefusesAfterClose": "lease-end-close",
        "RefusesAfterRelease": "lease-end-unclaim",
        "RefreshesTheHoldersLease": "lease-renew",
        "RefusesAForeignHolder": "heartbeat-other",
    },
    "MetadataCAS": {
        "CreatesAKeyThatWasAbsent": "cas-false",
        "RefusesASecondCreateAndReportsTheHolder": "cas-zero",
        "SwapsOnAMatchAndReportsTheNewValue": "cas-array",
        "RefusalReportsTheCurrentValueAndWritesNothing": "cas-object",
        "PreservesSiblingKeys": "cas-siblings",
    },
}


def backend_links(rows):
    names = {row["id"] for row in rows}
    pairs = {
        "Run" + family + suffix: case
        for family, tests in BACKEND.items()
        for suffix, case in tests.items()
    }
    need(set(pairs.values()) <= names, "missing portable backend case")
    return pairs


BACKEND_SHA = "2c8058edd792550896ac2450bb7cf005f284ddd3f60be0e3ab0af345bf1c3c09"
ROUTES = {
    "issue",
    "core",
    "stdlib",
    "annotation",
    "memory",
    "protocol",
    "api",
    "workspace",
    "storage",
    "native",
    "batch",
    "plane",
}


def backend_inventory(path=None):
    if path is None:
        path = Path(__file__).with_name("backend.tsv")
    lines = path.read_text(encoding="utf-8").splitlines()
    need(lines[:1] == ["contract\tfunction\troute"], "invalid backend header")
    routes = {}
    for line in lines[1:]:
        fields = line.split("\t")
        need(len(fields) == 3, "invalid backend row")
        family, name, route = fields
        need(re.fullmatch("[a-z_]+", family) and route in ROUTES, line)
        need(name not in routes, "duplicate backend function " + name)
        routes[name] = (family, route)
    digest = sha256("".join(n + "\n" for n in sorted(routes)).encode()).hexdigest()
    need(digest == BACKEND_SHA, "review changed Beads backend test names")
    return routes


def compare_backend(rows, root):
    routes = backend_inventory()
    paths = sorted((root / "backend/conformance").glob("*_contract.go"))
    actual = [
        (name, path.name.removesuffix("_contract.go"))
        for path in paths
        for name in re.findall(r"^func (Run\w+)\(", path.read_text(), re.MULTILINE)
    ]
    expected = [(name, family) for name, (family, _) in routes.items()]
    need(sorted(actual) == sorted(expected), "review changed Beads backend contracts")
    links = backend_links(rows)
    need(links.keys() <= routes.keys(), "unknown backend lead")
    return {
        "inventory": BACKEND_SHA,
        "total": len(routes),
        "routes": Counter(route for _, route in routes.values()),
        "leads": links,
        "unmapped": sorted(routes.keys() - links.keys()),
    }
