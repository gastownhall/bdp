"""Review links from the pinned served corpus. No product code or expected values."""

import re
from collections import Counter
from hashlib import sha256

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
        "heartbeat on closed issue": [136],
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
