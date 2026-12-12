//! Every Core requirement is accounted for: in the obligation ledger, or classified in
//! `conformance/requirements.tsv`. "Needs a test" is an acceptable answer; silence is not.

use std::collections::{BTreeMap, BTreeSet};

const TSV: &str = include_str!("../../requirements.tsv");

fn key(text: &str) -> String {
    let hash = text.bytes().fold(0xcbf29ce484222325u64, |h, b| (h ^ u64::from(b)).wrapping_mul(0x100000001b3));
    format!("{hash:016x}")
}

fn rows() -> impl Iterator<Item = Vec<&'static str>> {
    TSV.lines().filter(|l| !l.starts_with('#') && !l.is_empty()).map(|l| l.split('\t').collect())
}

fn unregistered() -> BTreeMap<String, String> {
    let ledger: BTreeSet<&str> = bdp_gate::EXPECTED_OBLIGATIONS.iter().map(|r| r.text).collect();
    bdp_gate::normative_surface()
        .into_iter()
        .filter(|t| !ledger.contains(t.as_str()))
        .map(|t| (key(&t), t))
        .collect()
}

#[test]
fn every_requirement_is_classified() {
    let live = unregistered();
    let classified: BTreeSet<&str> = rows().map(|r| r[0]).collect();
    let missing: Vec<String> = live
        .iter()
        .filter(|(k, _)| !classified.contains(k.as_str()))
        .map(|(k, t)| format!("{k}\tneeds\t2\t-\t-\t{}", t.chars().take(80).collect::<String>()))
        .collect();
    assert!(
        missing.is_empty(),
        "{} Core requirement(s) are not classified. Add a line each to conformance/requirements.tsv \
         (set status and rank; its header explains them):\n{}",
        missing.len(),
        missing.join("\n")
    );
}

#[test]
fn no_classification_is_stale_or_malformed() {
    let live = unregistered();
    let mut seen = BTreeSet::new();
    for row in rows() {
        assert_eq!(row.len(), 6, "want six tab-separated fields: {row:?}");
        let (k, status, rank, tests) = (row[0], row[1], row[2], row[3]);
        assert!(seen.insert(k), "{k} is classified twice");
        assert!(
            live.contains_key(k),
            "{k} ({}) matches no unregistered requirement: it was reworded, removed, or moved into \
             the ledger. Delete or re-key the line.",
            row[5]
        );
        assert!(["tested", "partial", "needs", "schema", "untestable"].contains(&status), "{k}: status {status}");
        let ranked = status == "partial" || status == "needs";
        assert_eq!(ranked, ["1", "2", "3"].contains(&rank), "{k}: rank {rank} with status {status}");
        let named = status == "tested" || status == "partial";
        assert_eq!(named, tests != "-", "{k}: status {status} with tests {tests}");
    }
}

#[test]
fn every_named_test_exists() {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
    let kit = root.join("../../scripts/v02-provider-kit");
    let mut sources = String::new();
    for dir in [kit.clone(), kit.join("read-write")] {
        for entry in std::fs::read_dir(dir).expect("provider kit directory") {
            let path = entry.expect("directory entry").path();
            if path.extension().is_some_and(|e| e == "mjs") {
                sources.push_str(&std::fs::read_to_string(path).expect("kit source"));
            }
        }
    }
    let gate = std::fs::read_to_string(root.join("tests/gate.rs")).expect("gate.rs");
    for row in rows() {
        for name in row[3].split(',').filter(|n| *n != "-") {
            let found = if name.contains('.') {
                sources.contains(&format!("\"{name}\""))
            } else {
                gate.contains(&format!("fn {name}("))
            };
            assert!(found, "{}: no test called {name}", row[0]);
        }
    }
}
