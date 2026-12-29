//! The shelp model variants and where their GGUF files live.

use crate::prompt::{ChatFormat, PromptStyle};
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct ModelInfo {
    /// Short key users type: `shelp --model s135`.
    pub key: &'static str,
    /// Display name, also what the model calls itself: "shelp:g270".
    pub name: &'static str,
    /// GGUF file name inside a models directory (also the release asset name).
    pub file: &'static str,
    /// Debian package that ships the file.
    pub deb_package: &'static str,
    pub chat_format: ChatFormat,
    /// Which training recipe the prompt follows (v1 system prompt, or v2 without one).
    pub style: PromptStyle,
    /// Knows every system in `detect::OS_NAMES` and ash; older models only Debian, macOS, bash and zsh.
    pub all_systems: bool,
    pub base_model: &'static str,
    pub license: &'static str,
}

pub const DEFAULT_MODEL: &str = "g270-v4";

pub const MODELS: &[ModelInfo] = &[
    ModelInfo {
        // v4: Gemma 3 270M trained on shelp-dataset-v2 and shelp-dataset-v3 together
        // (training/notebooks/v4/).
        key: "g270-v4",
        name: "shelp:g270-v4",
        file: "shelp-g270-v4.gguf",
        deb_package: "shelp-model-g270-v4",
        chat_format: ChatFormat::Gemma,
        style: PromptStyle::V2,
        all_systems: true,
        base_model: "google/gemma-3-270m-it",
        license: "Gemma Terms of Use (https://ai.google.dev/gemma/terms)",
    },
    ModelInfo {
        // v2: LoRA on Gemma 3 270M, shelp-dataset-v2 (training/notebooks/v2/shelp_g270_lora_v2.ipynb).
        key: "g270-v2",
        name: "shelp:g270-v2",
        file: "shelp-g270-v2.gguf",
        deb_package: "shelp-model-g270-v2",
        chat_format: ChatFormat::Gemma,
        style: PromptStyle::V2,
        all_systems: false,
        base_model: "google/gemma-3-270m-it",
        license: "Gemma Terms of Use (https://ai.google.dev/gemma/terms)",
    },
    ModelInfo {
        key: "g270",
        name: "shelp:g270",
        file: "shelp-g270.gguf",
        deb_package: "shelp-model-g270",
        chat_format: ChatFormat::Gemma,
        style: PromptStyle::V1,
        all_systems: false,
        base_model: "google/gemma-3-270m-it",
        license: "Gemma Terms of Use (https://ai.google.dev/gemma/terms)",
    },
    ModelInfo {
        key: "s135",
        name: "shelp:s135",
        file: "shelp-s135.gguf",
        deb_package: "shelp-model-s135",
        chat_format: ChatFormat::ChatMl,
        style: PromptStyle::V1,
        all_systems: false,
        base_model: "HuggingFaceTB/SmolLM2-135M-Instruct",
        license: "Apache-2.0",
    },
];

impl ModelInfo {
    /// The system and shell to name in the prompt: an older model gets the nearest one it knows.
    pub fn names(&self, os: &'static str, shell: &'static str) -> (&'static str, &'static str) {
        match (self.all_systems, os) {
            (true, _) => (os, shell),
            (false, "macos") => (os, if shell == "ash" { "bash" } else { shell }),
            (false, _) => ("debian", if shell == "ash" { "bash" } else { shell }),
        }
    }
}

/// Accepts "g270", "shelp:g270", "shelp-g270" (any case).
pub fn lookup(name: &str) -> Option<&'static ModelInfo> {
    let n = name.trim().to_ascii_lowercase();
    let key = n
        .strip_prefix("shelp:")
        .or_else(|| n.strip_prefix("shelp-"))
        .unwrap_or(&n);
    MODELS.iter().find(|m| m.key == key)
}

/// Directories searched for GGUF files, in order:
/// 1. `$SHELP_MODEL_DIR`
/// 2. `<exe dir>/../share/shelp/models` (Homebrew prefix, /usr for the .deb, tarball layout)
/// 3. `$XDG_DATA_HOME/shelp/models` or `~/.local/share/shelp/models`
/// 4. `/usr/share/shelp/models`, `/usr/local/share/shelp/models`, `/opt/homebrew/share/shelp/models`
pub fn search_dirs() -> Vec<PathBuf> {
    let mut dirs = Vec::new();
    if let Some(d) = std::env::var_os("SHELP_MODEL_DIR") {
        dirs.push(PathBuf::from(d));
    }
    if let Ok(exe) = std::env::current_exe() {
        let exe = exe.canonicalize().unwrap_or(exe);
        if let Some(bin) = exe.parent() {
            dirs.push(bin.join("../share/shelp/models"));
        }
    }
    if let Some(d) = std::env::var_os("XDG_DATA_HOME") {
        dirs.push(PathBuf::from(d).join("shelp/models"));
    } else if let Some(h) = std::env::var_os("HOME") {
        dirs.push(PathBuf::from(h).join(".local/share/shelp/models"));
    }
    for d in [
        "/usr/share/shelp/models",
        "/usr/local/share/shelp/models",
        "/opt/homebrew/share/shelp/models",
    ] {
        dirs.push(PathBuf::from(d));
    }
    dirs
}

/// First existing GGUF for this model, if any.
pub fn find(model: &ModelInfo) -> Option<PathBuf> {
    find_in(model, &search_dirs())
}

pub fn find_in(model: &ModelInfo, dirs: &[PathBuf]) -> Option<PathBuf> {
    dirs.iter()
        .map(|d| d.join(model.file))
        .find(|p| p.is_file())
        .map(|p| clean(&p))
}

fn clean(p: &Path) -> PathBuf {
    p.canonicalize().unwrap_or_else(|_| p.to_path_buf())
}

/// The model to use when none was chosen (flag, SHELP_MODEL, config): DEFAULT_MODEL when its
/// file is installed, otherwise the first installed model in MODELS order (so a machine that
/// only has, say, shelp-model-s135 still works). Falls back to DEFAULT_MODEL when none is.
pub fn default_model() -> &'static ModelInfo {
    default_model_in(&search_dirs())
}

pub fn default_model_in(dirs: &[PathBuf]) -> &'static ModelInfo {
    let default = lookup(DEFAULT_MODEL).expect("DEFAULT_MODEL is in MODELS");
    if find_in(default, dirs).is_some() {
        return default;
    }
    MODELS
        .iter()
        .find(|m| find_in(m, dirs).is_some())
        .unwrap_or(default)
}

/// What to tell the user when a model file is missing.
pub fn install_hint(model: &ModelInfo) -> String {
    format!(
        "model {} is not installed. To install it, run:\n    curl -fsSL https://github.com/Kanai2003/shelp/releases/latest/download/install.sh | sh -s -- --model {}\n  Or put {} in ~/.local/share/shelp/models/ (or set SHELP_MODEL_DIR).",
        model.name, model.key, model.file
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn older_models_get_names_they_know() {
        let (v4, v2) = (lookup("g270-v4").unwrap(), lookup("g270-v2").unwrap());
        assert_eq!(v4.names("arch", "zsh"), ("arch", "zsh"));
        assert_eq!(v4.names("alpine", "ash"), ("alpine", "ash"));
        assert_eq!(v2.names("arch", "zsh"), ("debian", "zsh"));
        assert_eq!(v2.names("alpine", "ash"), ("debian", "bash"));
        assert_eq!(v2.names("macos", "zsh"), ("macos", "zsh"));
    }

    #[test]
    fn default_falls_back_to_an_installed_model() {
        let dir = std::env::temp_dir().join(format!("shelp-default-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let dirs = std::slice::from_ref(&dir);
        assert_eq!(default_model_in(dirs).key, DEFAULT_MODEL); // nothing installed
        std::fs::write(dir.join("shelp-s135.gguf"), b"GGUF").unwrap();
        assert_eq!(default_model_in(dirs).key, "s135");
        std::fs::write(dir.join("shelp-g270-v2.gguf"), b"GGUF").unwrap();
        assert_eq!(default_model_in(dirs).key, "g270-v2");
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn lookup_forms() {
        assert_eq!(lookup("g270").unwrap().key, "g270");
        assert_eq!(lookup("shelp:S135").unwrap().key, "s135");
        assert_eq!(lookup("shelp-s135").unwrap().key, "s135");
        assert!(lookup("gpt").is_none());
        assert_eq!(lookup("shelp:g270-v2").unwrap().style, PromptStyle::V2);
        assert_eq!(lookup("shelp-g270-v2").unwrap().file, "shelp-g270-v2.gguf");
        assert_eq!(
            lookup(DEFAULT_MODEL).unwrap().chat_format,
            ChatFormat::Gemma
        );
    }

    #[test]
    fn find_in_dir() {
        let dir = std::env::temp_dir().join(format!("shelp-models-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let m = lookup("s135").unwrap();
        assert!(find_in(m, std::slice::from_ref(&dir)).is_none());
        std::fs::write(dir.join(m.file), b"x").unwrap();
        assert!(find_in(m, std::slice::from_ref(&dir)).is_some());
        std::fs::remove_dir_all(dir).unwrap();
    }
}
