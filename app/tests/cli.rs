//! CLI tests that need neither a model nor a daemon.
use std::path::PathBuf;
use std::process::{Command, Output};

fn tmpdir(name: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("shelp-cli-test-{}-{name}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

/// Run the built binary with an isolated runtime dir, config dir and no model dirs.
fn shelp(name: &str, args: &[&str]) -> Output {
    let dir = tmpdir(name);
    Command::new(env!("CARGO_BIN_EXE_shelp"))
        .args(args)
        .env("SHELP_RUNTIME_DIR", dir.join("run"))
        .env("XDG_CONFIG_HOME", dir.join("config"))
        .env("SHELP_MODEL_DIR", dir.join("models"))
        .env_remove("SHELP_MODEL")
        .env_remove("SHELP_IDLE_TIMEOUT")
        .output()
        .unwrap()
}

fn stdout(o: &Output) -> String {
    String::from_utf8_lossy(&o.stdout).into_owned()
}

fn stderr(o: &Output) -> String {
    String::from_utf8_lossy(&o.stderr).into_owned()
}

#[test]
fn help() {
    let o = shelp("help", &["--help"]);
    assert!(o.status.success());
    let out = stdout(&o);
    for s in [
        "REQUEST",
        "--model",
        "--hook",
        "init",
        "status",
        "models",
        "eval \"$(shelp init bash)\"",
    ] {
        assert!(out.contains(s), "missing {s:?} in help:\n{out}");
    }
}

#[test]
fn no_args_prints_help() {
    let o = shelp("noargs", &[]);
    assert!(o.status.success());
    assert!(stdout(&o).contains("Usage:"));
}

#[test]
fn hook_without_request_keeps_stdout_empty() {
    let o = shelp("hooknoargs", &["--hook", "--shell", "bash"]);
    assert_eq!(o.status.code(), Some(2));
    assert!(o.stdout.is_empty());
    assert!(stderr(&o).contains("Usage:"));
}

#[test]
fn version() {
    let o = shelp("version", &["--version"]);
    assert!(o.status.success());
    assert!(stdout(&o).starts_with("shelp 0."));
}

#[test]
fn models_lists_all() {
    let o = shelp("models", &["models"]);
    assert!(o.status.success());
    let out = stdout(&o);
    assert!(out.contains("shelp:g270-v4 (default)"), "{out}");
    assert!(out.contains("g270-v2  shelp:g270-v2"), "{out}");
    assert!(out.contains("g270  shelp:g270"), "{out}");
    assert!(out.contains("s135  shelp:s135"), "{out}");
    assert!(out.contains("google/gemma-3-270m-it"));
    assert!(out.contains("Apache-2.0"));
}

#[test]
fn models_finds_installed_file() {
    let dir = tmpdir("models-installed");
    std::fs::write(dir.join("shelp-s135.gguf"), b"x").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_shelp"))
        .arg("models")
        .env("SHELP_MODEL_DIR", &dir)
        .output()
        .unwrap();
    let out = stdout(&o);
    assert!(
        out.contains(
            &dir.join("shelp-s135.gguf")
                .canonicalize()
                .unwrap()
                .display()
                .to_string()
        ),
        "{out}"
    );
}

#[test]
fn init_scripts() {
    let o = shelp("initbash", &["init", "bash"]);
    assert!(o.status.success());
    let out = stdout(&o);
    assert!(out.contains("bind -x"));
    assert!(out.contains("--hook --shell bash"));
    let o = shelp("initzsh", &["init", "zsh"]);
    assert!(o.status.success());
    assert!(stdout(&o).contains("print -z"));
    let o = shelp("initfish", &["init", "fish"]);
    assert_eq!(o.status.code(), Some(1));
    assert!(stderr(&o).starts_with("shelp: unknown shell"));
}

#[test]
fn bash_hook_parses() {
    let o = shelp("bashsyntax", &["init", "bash"]);
    let st = Command::new("bash")
        .args(["-n", "-c", &stdout(&o)])
        .status()
        .unwrap();
    assert!(st.success());
}

#[test]
fn unknown_model() {
    let o = shelp("badmodel", &["--model", "gpt5", "what", "is", "my", "ip"]);
    assert_eq!(o.status.code(), Some(1));
    let err = stderr(&o);
    assert!(err.starts_with("shelp: unknown model"), "{err}");
    assert!(err.contains("g270") && err.contains("s135"), "{err}");
}

#[test]
fn unknown_model_from_env() {
    let dir = tmpdir("badmodelenv");
    let o = Command::new(env!("CARGO_BIN_EXE_shelp"))
        .args(["list", "files"])
        .env("SHELP_MODEL", "nope")
        .env("SHELP_RUNTIME_DIR", &dir)
        .env("XDG_CONFIG_HOME", &dir)
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(stderr(&o).contains("unknown model \"nope\""));
}

#[test]
fn bad_config_is_reported() {
    let dir = tmpdir("badconfig");
    std::fs::create_dir_all(dir.join("shelp")).unwrap();
    std::fs::write(dir.join("shelp/config.toml"), "model = [").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_shelp"))
        .args(["list", "files"])
        .env("XDG_CONFIG_HOME", &dir)
        .env("SHELP_RUNTIME_DIR", dir.join("run"))
        .output()
        .unwrap();
    assert_eq!(o.status.code(), Some(1));
    assert!(stderr(&o).contains("invalid config"), "{}", stderr(&o));
}

#[test]
fn status_and_stop_without_daemon() {
    let o = shelp("status", &["status"]);
    assert!(o.status.success());
    assert!(stdout(&o).contains("not running"));
    let o = shelp("stop", &["stop"]);
    assert!(o.status.success());
    assert!(stdout(&o).contains("not running"));
}

// ---------------------------------------------------------------- lookup table + confidence

fn fixture_table() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/lookup.json")
}

/// Like `shelp()`, with the fixture lookup table and a 1 s daemon idle timeout.
fn shelp_lookup(name: &str, args: &[&str], extra_env: &[(&str, &str)]) -> (Output, PathBuf) {
    let dir = tmpdir(name);
    let mut c = Command::new(env!("CARGO_BIN_EXE_shelp"));
    c.args(args)
        .env("SHELP_RUNTIME_DIR", dir.join("run"))
        .env("XDG_CONFIG_HOME", dir.join("config"))
        .env("SHELP_MODEL_DIR", dir.join("models"))
        .env("SHELP_LOOKUP_FILE", fixture_table())
        .env("SHELP_IDLE_TIMEOUT", "1")
        .env_remove("SHELP_MODEL");
    for (k, v) in extra_env {
        c.env(k, v);
    }
    (c.output().unwrap(), dir)
}

fn json(o: &Output) -> serde_json::Value {
    serde_json::from_str(stdout(o).trim())
        .unwrap_or_else(|e| panic!("bad json {e}: {}\nstderr: {}", stdout(o), stderr(o)))
}

#[test]
fn lookup_answers_without_daemon() {
    let (o, dir) = shelp_lookup(
        "lookup-json",
        &[
            "--json", "--os", "debian", "what", "is", "my", "ip", "address",
        ],
        &[],
    );
    assert_eq!(o.status.code(), Some(0), "{}", stderr(&o));
    let j = json(&o);
    assert_eq!(j["command"], "hostname -I");
    assert_eq!(j["safety"], "safe");
    assert_eq!(j["source"], "lookup");
    assert_eq!(j["confidence"], "high");
    assert_eq!(j["lookup_id"], "net.ip_local");
    assert_eq!(j["warnings"], serde_json::json!([]));
    assert!(
        !dir.join("run/daemon.sock").exists(),
        "no daemon may be started for a lookup hit"
    );

    let (o, _) = shelp_lookup(
        "lookup-json-mac",
        &[
            "--json", "--os", "macos", "kill", "the", "process", "on", "port", "8080",
        ],
        &[],
    );
    let j = json(&o);
    assert_eq!(j["command"], "lsof -ti tcp:8080 | xargs kill");
    assert_eq!(j["safety"], "confirm");
    assert_eq!(
        j["explanation"],
        "Stops the process listening on port 8080."
    );
}

#[test]
fn lookup_card_raw_and_hook() {
    let (o, _) = shelp_lookup(
        "lookup-card",
        &["--os", "debian", "list", "files"],
        &[("NO_COLOR", "1")],
    );
    assert_eq!(
        stdout(&o),
        "ls -lh\nsafe · Lists files in the current folder with readable sizes.\n"
    );
    let (o, _) = shelp_lookup(
        "lookup-raw",
        &["--raw", "--os", "debian", "list", "files"],
        &[],
    );
    assert_eq!(
        stdout(&o),
        "command: ls -lh\nsafety: safe\nexplanation: Lists files in the current folder with readable sizes.\n"
    );
    let (o, _) = shelp_lookup(
        "lookup-hook",
        &[
            "--hook",
            "--shell",
            "bash",
            "--os",
            "debian",
            "delete",
            "notes.txt",
        ],
        &[],
    );
    assert_eq!(o.status.code(), Some(0));
    assert_eq!(
        stdout(&o),
        "rm notes.txt\n",
        "stdout must hold only the command, for the hook to insert"
    );
    assert_eq!(
        stderr(&o),
        "rm notes.txt\nconfirm · Deletes notes.txt. Review before running.\n"
    );
}

/// A request the table must not answer goes to the daemon/model: either the model answers
/// (source "model"; a model is installed in a standard place on this machine) or it is missing.
fn assert_went_to_model(o: &Output, dir: &std::path::Path) {
    assert!(dir.join("run").exists(), "the daemon was contacted");
    match o.status.code() {
        Some(1) => assert!(
            stderr(o).contains("shelp-g270.gguf") || stderr(o).contains("not installed"),
            "{}",
            stderr(o)
        ),
        Some(0) | Some(2) => {
            let j = json(o);
            assert_eq!(j["source"], "model", "{j}");
            assert!(j["confidence"] == "high" || j["confidence"] == "low", "{j}");
        }
        c => panic!("exit {c:?}: {}", stderr(o)),
    }
}

#[test]
fn no_lookup_flag_forces_model() {
    let (o, dir) = shelp_lookup(
        "nolookup",
        &[
            "--no-lookup",
            "--json",
            "--os",
            "debian",
            "what",
            "is",
            "my",
            "ip",
            "address",
        ],
        &[],
    );
    assert_went_to_model(&o, &dir);
}

#[test]
fn lookup_false_in_config_forces_model() {
    let dir = tmpdir("nolookup-config");
    std::fs::create_dir_all(dir.join("config/shelp")).unwrap();
    std::fs::write(dir.join("config/shelp/config.toml"), "lookup = false\n").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_shelp"))
        .args(["--json", "--os", "debian", "list", "files"])
        .env("SHELP_RUNTIME_DIR", dir.join("run"))
        .env("XDG_CONFIG_HOME", dir.join("config"))
        .env("SHELP_MODEL_DIR", dir.join("models"))
        .env("SHELP_LOOKUP_FILE", fixture_table())
        .env("SHELP_IDLE_TIMEOUT", "1")
        .output()
        .unwrap();
    assert_went_to_model(&o, &dir);
}

#[test]
fn lookup_miss_goes_to_model() {
    for (i, req) in [
        "delete all files",
        "show files without extensions",
        "what is my public ip address",
    ]
    .iter()
    .enumerate()
    {
        let mut args = vec!["--json", "--os", "debian"];
        args.extend(req.split(' '));
        let (o, dir) = shelp_lookup(&format!("lookup-miss-{i}"), &args, &[]);
        assert_went_to_model(&o, &dir);
    }
}

#[test]
fn bad_lookup_file_is_reported() {
    let dir = tmpdir("badlookup");
    std::fs::write(dir.join("l.json"), "{").unwrap();
    let p = dir.join("l.json");
    let (o, _) = shelp_lookup(
        "badlookup-run",
        &["list", "files"],
        &[("SHELP_LOOKUP_FILE", p.to_str().unwrap())],
    );
    assert_eq!(o.status.code(), Some(1));
    assert!(
        stderr(&o).contains("invalid lookup table"),
        "{}",
        stderr(&o)
    );
}

#[test]
fn embedded_table_answers_reference_requests() {
    let dir = tmpdir("embedded");
    let o = Command::new(env!("CARGO_BIN_EXE_shelp"))
        .args([
            "--json", "--os", "debian", "kill", "the", "process", "on", "port", "3000",
        ])
        .env("SHELP_RUNTIME_DIR", dir.join("run"))
        .env("XDG_CONFIG_HOME", dir.join("config"))
        .env("SHELP_MODEL_DIR", dir.join("models"))
        .env_remove("SHELP_LOOKUP_FILE")
        .output()
        .unwrap();
    let j = json(&o);
    assert_eq!(j["command"], "fuser -k 3000/tcp");
    assert_eq!(j["source"], "lookup");
}

/// With the real models (SHELP_TEST_MODEL_DIR): --no-lookup answers come from the model and are checked.
#[test]
fn model_answer_has_source_and_confidence() {
    let Some(models) = std::env::var_os("SHELP_TEST_MODEL_DIR") else {
        eprintln!("SHELP_TEST_MODEL_DIR not set; skipping");
        return;
    };
    let models = PathBuf::from(models);
    if !models.join("shelp-g270.gguf").is_file() {
        eprintln!("no shelp-g270.gguf in SHELP_TEST_MODEL_DIR; skipping");
        return;
    }
    let (o, _) = shelp_lookup(
        "model-json",
        &[
            "--no-lookup",
            "--json",
            "--os",
            "debian",
            "--shell",
            "bash",
            "what",
            "is",
            "my",
            "ip",
            "address",
        ],
        &[("SHELP_MODEL_DIR", models.to_str().unwrap())],
    );
    assert_eq!(o.status.code(), Some(0), "{}", stderr(&o));
    let j = json(&o);
    assert_eq!(j["command"], "hostname -I");
    assert_eq!(j["source"], "model");
    assert!(j["confidence"] == "high" || j["confidence"] == "low", "{j}");
    assert!(j["warnings"].is_array());
    if j["confidence"] == "low" {
        // only possible if this machine lacks `hostname`
        assert!(
            j["warnings"][0].as_str().unwrap().contains("hostname"),
            "{j}"
        );
    }
}

#[test]
fn request_too_long() {
    let o = shelp("toolong", &["find", &"word ".repeat(4000)]);
    assert_eq!(o.status.code(), Some(1));
    assert!(
        stderr(&o).contains("the request is too long"),
        "{}",
        stderr(&o)
    );
}

#[test]
fn hook_with_another_shell() {
    let (o, _) = shelp_lookup(
        "hookshell",
        &[
            "--hook",
            "--shell",
            "bash",
            "--shell",
            "zsh",
            "delete",
            "notes.txt",
        ],
        &[],
    );
    assert_eq!(o.status.code(), Some(0), "{}", stderr(&o));
    assert_eq!(stdout(&o), "rm notes.txt\n");
}
