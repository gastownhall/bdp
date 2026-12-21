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
BACKEND_PIN = "d021f43ba033056bf87a02768f85747f418f96b8"
SOURCE_SHA = "0282e38251363fb394700df4062077613a92072a835e1b3be484e4d4c8c91533"
ROUTE_SHA = "d58f25628f493edd27d21280cc103bdec25ca6c89dac03445f767e236741b57d"
LINK_SHA = "8b98af5a34db382eea5133b517e5562ddec159b089ece0ce7ebe8521f89a07f5"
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


def reviewed_lines(path, expected):
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == expected, f"review changed {path.name}")
    return raw.decode("utf-8").splitlines()


def backend_inventory(path=None):
    if path is None:
        path = Path(__file__).with_name("backend.tsv")
    lines = reviewed_lines(path, ROUTE_SHA)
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


def backend_mapping(rows, path=None):
    """Resolve the reviewed leads against actual export profiles."""
    from bindings import binding_cases
    from core_edits import core_edits
    from dependency_inputs import dependency_cases
    from queue_views import queue_cases

    routes = backend_inventory()
    profiles = {
        "default": rows,
        "bindings": binding_cases(),
        "dependency-inputs": dependency_cases(),
        "core-edits": core_edits(),
        "queue-views": queue_cases(),
    }
    available = {}
    for profile, cases in profiles.items():
        names = [c["id"] for c in cases]
        available[profile] = set(names)
        need(len(names) == len(available[profile]), "ambiguous scenario in " + profile)
    if path is None:
        path = Path(__file__).with_name("backend-links.tsv")
    header, *lines = reviewed_lines(path, LINK_SHA)
    need(header == "function\tprofile\tscenario\toriginal", "invalid lead header")
    original = {}
    links = {}
    for line in lines:
        name, profile, scenario, legacy = line.split("\t")
        need(name in routes and legacy in ("yes", "no"), "invalid lead " + name)
        need(
            scenario in available.get(profile, ()),
            "missing portable backend case " + line,
        )
        targets = links.setdefault(name, {})
        ids = targets.setdefault(profile, [])
        need(scenario not in ids, "duplicate lead " + line)
        ids.append(scenario)
        if legacy == "yes":
            need(profile == "default" and name not in original, "invalid original lead")
            original[name] = scenario
    return original, links


def backend_links(rows):
    """Preserve the original single-scenario interface."""
    return backend_mapping(rows)[0]


def source_manifest():
    lines = reviewed_lines(
        Path(__file__).with_name("backend-sources.sha256"), SOURCE_SHA
    )
    files = {}
    for line in lines:
        digest, name = line.split("  ")
        need(name not in files, "duplicate contract " + name)
        files[name] = digest
    return files


def check_sources(directory, expected):
    paths = {p.name: p for p in directory.glob("*_contract.go")}
    changed = sorted(paths.keys() ^ expected.keys())
    need(not changed, "review backend contract file set " + str(changed))
    actual = []
    for name, path in paths.items():
        raw = path.read_bytes()
        need(sha256(raw).hexdigest() == expected[name], "review changed " + name)
        family = name.removesuffix("_contract.go")
        for function in re.findall(
            r"^func (Run\w+)\(", raw.decode("utf-8"), re.MULTILINE
        ):
            actual.append((function, family))
    return actual


def compare_backend(rows, root):
    routes = backend_inventory()
    actual = check_sources(root / "backend/conformance", source_manifest())
    expected = [(name, family) for name, (family, _) in routes.items()]
    need(sorted(actual) == sorted(expected), "review changed Beads backend contracts")
    original, links = backend_mapping(rows)
    return {
        "inventory": BACKEND_SHA,
        "total": len(routes),
        "routes": Counter(route for _, route in routes.values()),
        "leads": original,
        "unmapped": sorted(routes.keys() - original.keys()),
        "portable": {
            "sourcePin": BACKEND_PIN,
            "sourcesSha256": SOURCE_SHA,
            "routesSha256": ROUTE_SHA,
            "linksSha256": LINK_SHA,
            "leads": links,
            "unmapped": sorted(routes.keys() - links.keys()),
        },
    }
