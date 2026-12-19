//! Which OS and shell to ask the model about. The models only know two of each:
//! os "macos" / "debian" and shell "zsh" / "bash".

/// "macos" on macOS, "debian" on every other system (any Linux).
pub fn os() -> &'static str {
    if cfg!(target_os = "macos") {
        "macos"
    } else {
        "debian"
    }
}

/// Default shell when detection finds neither zsh nor bash.
pub fn default_shell() -> &'static str {
    if cfg!(target_os = "macos") {
        "zsh"
    } else {
        "bash"
    }
}

/// Accepts user spellings of an OS ("linux", "ubuntu", "mac", ...).
pub fn normalize_os(s: &str) -> Option<&'static str> {
    match s.trim().to_ascii_lowercase().as_str() {
        "debian" | "linux" | "ubuntu" => Some("debian"),
        "macos" | "mac" | "osx" | "darwin" => Some("macos"),
        _ => None,
    }
}

/// "zsh" or "bash" from a shell name or path ("/bin/zsh", "-bash", "zsh-5.9").
pub fn normalize_shell(s: &str) -> Option<&'static str> {
    let base = s.trim().rsplit('/').next().unwrap_or("");
    let base = base.trim_start_matches('-').to_ascii_lowercase();
    if base == "zsh" || base.starts_with("zsh-") {
        Some("zsh")
    } else if base == "bash" || base.starts_with("bash-") {
        Some("bash")
    } else {
        None
    }
}

/// Detect the shell: basename of `$SHELL` if zsh/bash, else (Linux) the parent
/// process name, else the platform default. Other shells (fish, ...) fall back quietly.
pub fn shell() -> &'static str {
    let env = std::env::var("SHELL").ok();
    shell_from(env.as_deref(), parent_comm().as_deref())
}

fn shell_from(shell_env: Option<&str>, parent: Option<&str>) -> &'static str {
    shell_env
        .and_then(normalize_shell)
        .or_else(|| parent.and_then(normalize_shell))
        .unwrap_or_else(default_shell)
}

#[cfg(target_os = "linux")]
fn parent_comm() -> Option<String> {
    let ppid = std::os::unix::process::parent_id();
    std::fs::read_to_string(format!("/proc/{ppid}/comm"))
        .ok()
        .map(|s| s.trim().to_string())
}

#[cfg(not(target_os = "linux"))]
fn parent_comm() -> Option<String> {
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn os_is_known() {
        assert!(matches!(os(), "macos" | "debian"));
        #[cfg(target_os = "linux")]
        assert_eq!(os(), "debian");
    }

    #[test]
    fn normalize() {
        assert_eq!(normalize_shell("/bin/zsh"), Some("zsh"));
        assert_eq!(normalize_shell("/usr/local/bin/bash"), Some("bash"));
        assert_eq!(normalize_shell("-bash"), Some("bash"));
        assert_eq!(normalize_shell("ZSH"), Some("zsh"));
        assert_eq!(normalize_shell("/usr/bin/fish"), None);
        assert_eq!(normalize_shell(""), None);
        assert_eq!(normalize_os("Linux"), Some("debian"));
        assert_eq!(normalize_os("macOS"), Some("macos"));
        assert_eq!(normalize_os("windows"), None);
    }

    #[test]
    fn precedence() {
        assert_eq!(shell_from(Some("/bin/zsh"), Some("bash")), "zsh");
        assert_eq!(shell_from(Some("/usr/bin/fish"), Some("bash")), "bash");
        assert_eq!(shell_from(None, Some("zsh")), "zsh");
        assert_eq!(
            shell_from(Some("/usr/bin/fish"), Some("fish")),
            default_shell()
        );
        assert_eq!(shell_from(None, None), default_shell());
    }

    #[test]
    fn detects_something() {
        assert!(matches!(shell(), "zsh" | "bash"));
    }
}
