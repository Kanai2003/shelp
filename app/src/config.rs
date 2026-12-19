//! Optional user config: `$XDG_CONFIG_HOME/shelp/config.toml`, else
//! `~/.config/shelp/config.toml` (on macOS too). Every field is optional:
//!
//! ```toml
//! model = "g270-v2"     # or "g270", "s135" (default: g270-v2, else any installed model)
//! idle_timeout = 300    # seconds the daemon keeps the model loaded
//! os = "debian"         # or "macos"
//! shell = "bash"        # or "zsh"
//! lookup = true         # answer common requests from the built-in verified table first
//! ```

use anyhow::Context as _;
use serde::Deserialize;
use std::path::{Path, PathBuf};

#[derive(Debug, Default, Clone, PartialEq, Deserialize)]
pub struct Config {
    pub model: Option<String>,
    pub idle_timeout: Option<u64>,
    pub os: Option<String>,
    pub shell: Option<String>,
    pub lookup: Option<bool>,
}

pub fn path() -> Option<PathBuf> {
    let xdg = std::env::var_os("XDG_CONFIG_HOME")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute());
    let base =
        xdg.or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".config")))?;
    Some(base.join("shelp/config.toml"))
}

/// Missing file = defaults; unreadable or invalid file = error naming the path.
pub fn load() -> anyhow::Result<Config> {
    match path() {
        Some(p) => load_from(&p),
        None => Ok(Config::default()),
    }
}

pub fn load_from(path: &Path) -> anyhow::Result<Config> {
    let text = match std::fs::read_to_string(path) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Config::default()),
        Err(e) => return Err(e).with_context(|| format!("cannot read config {}", path.display())),
    };
    toml::from_str(&text).map_err(|e| {
        anyhow::anyhow!(
            "invalid config {}: {}",
            path.display(),
            e.to_string().trim_end()
        )
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp(name: &str, body: Option<&str>) -> PathBuf {
        let dir =
            std::env::temp_dir().join(format!("shelp-config-test-{}-{name}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let p = dir.join("config.toml");
        if let Some(b) = body {
            std::fs::write(&p, b).unwrap();
        }
        p
    }

    #[test]
    fn missing_file_is_default() {
        assert_eq!(load_from(&tmp("missing", None)).unwrap(), Config::default());
    }

    #[test]
    fn full_file() {
        let p = tmp(
            "full",
            Some(
                "model = \"s135\"\nidle_timeout = 60\nos = \"macos\"\nshell = \"zsh\"\nlookup = false\n",
            ),
        );
        let c = load_from(&p).unwrap();
        assert_eq!(c.model.as_deref(), Some("s135"));
        assert_eq!(c.idle_timeout, Some(60));
        assert_eq!(c.os.as_deref(), Some("macos"));
        assert_eq!(c.shell.as_deref(), Some("zsh"));
        assert_eq!(c.lookup, Some(false));
    }

    #[test]
    fn partial_file() {
        let c = load_from(&tmp(
            "partial",
            Some("# just a comment\nmodel = \"g270\"\n"),
        ))
        .unwrap();
        assert_eq!(
            c,
            Config {
                model: Some("g270".into()),
                ..Default::default()
            }
        );
    }

    #[test]
    fn parse_error_names_path() {
        let p = tmp("bad", Some("idle_timeout = \"soon\"\n"));
        let e = load_from(&p).unwrap_err().to_string();
        assert!(e.contains(&p.display().to_string()), "{e}");
        assert!(e.starts_with("invalid config"), "{e}");
    }
}
