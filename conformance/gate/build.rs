// The original prose obligations belong to the immutable compatibility profile.
use std::{env, fs, path::PathBuf, process::Command};

fn main() {
    let source = "../../scripts/rc6-source.py";
    println!("cargo:rerun-if-changed={source}");
    let output = Command::new("python3")
        .args([source, "core"])
        .output()
        .expect("read frozen RC6 input");
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    let dir = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    fs::write(dir.join("rc6.md"), output.stdout).unwrap();
}
