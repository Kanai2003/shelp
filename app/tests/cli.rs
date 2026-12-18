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
    for s in ["REQUEST", "--model", "--hook", "init", "status", "models", "eval \"$(shelp init bash)\""] {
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
fn models_lists_both() {
    let o = shelp("models", &["models"]);
    assert!(o.status.success());
    let out = stdout(&o);
    assert!(out.contains("g270  shelp:g270 (default)"), "{out}");
    assert!(out.contains("s135  shelp:s135"), "{out}");
    assert!(out.contains("google/gemma-3-270m-it"));
    assert!(out.contains("Apache-2.0"));
}

#[test]
fn models_finds_installed_file() {
    let dir = tmpdir("models-installed");
    std::fs::write(dir.join("shelp-s135.gguf"), b"x").unwrap();
    let o = Command::new(env!("CARGO_BIN_EXE_shelp")).arg("models").env("SHELP_MODEL_DIR", &dir).output().unwrap();
    let out = stdout(&o);
    assert!(out.contains(&dir.join("shelp-s135.gguf").canonicalize().unwrap().display().to_string()), "{out}");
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
    let st = Command::new("bash").args(["-n", "-c", &stdout(&o)]).status().unwrap();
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
