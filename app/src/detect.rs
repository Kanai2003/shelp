//! Which system and shell to ask the model about.
//!
//! v3 and v4 models know Debian, Arch, Fedora, openSUSE, Alpine and macOS, plus "linux" for every
//! other Linux. Older models know only Debian and macOS: `models::ModelInfo::names` maps the names
//! back for them.

use std::sync::OnceLock;

/// "macos", or the family of this Linux: "debian", "arch", "fedora", "opensuse", "alpine", "linux".
pub fn os() -> &'static str {
    static OS: OnceLock<&'static str> = OnceLock::new();
    OS.get_or_init(|| {
        if cfg!(target_os = "macos") {
            return "macos";
        }
        ["/etc/os-release", "/usr/lib/os-release"]
            .iter()
            .find_map(|p| std::fs::read_to_string(p).ok())
            .map_or("linux", |text| os_from(&text))
    })
}

/// The family from the text of an os-release file: `ID` first, then the words of `ID_LIKE`.
fn os_from(text: &str) -> &'static str {
    let value = |key: &str| {
        text.lines()
            .filter_map(|l| l.trim().strip_prefix(key)?.strip_prefix('='))
            .next_back()
            .map(|v| v.trim().trim_matches(['"', '\'']).to_ascii_lowercase())
            .unwrap_or_default()
    };
    let (id, like) = (value("ID"), value("ID_LIKE"));
    std::iter::once(id.as_str())
        .chain(like.split_whitespace())
        .find_map(family)
        .unwrap_or("linux")
}

/// The family of one distribution name.
fn family(name: &str) -> Option<&'static str> {
    Some(match name {
        "debian" | "ubuntu" | "linuxmint" | "mint" | "pop" | "raspbian" | "kali" | "elementary"
        | "zorin" => "debian",
        "arch" | "archlinux" | "archarm" | "manjaro" | "endeavouros" | "cachyos" | "garuda"
        | "artix" => "arch",
        "fedora" | "rhel" | "centos" | "rocky" | "almalinux" | "alma" | "ol" | "amzn"
        | "nobara" | "redhat" => "fedora",
        "suse" | "opensuse" | "sles" | "sled" => "opensuse",
        n if n.starts_with("opensuse-") => "opensuse",
        "alpine" | "postmarketos" => "alpine",
        _ => return None,
    })
}

/// Default shell when detection finds none that shelp knows.
pub fn default_shell(os: &str) -> &'static str {
    match os {
        "macos" => "zsh",
        "alpine" => "ash",
        _ => "bash",
    }
}

/// Names `--os` and the config accept, for error messages.
pub const OS_NAMES: &str = "debian, arch, fedora, opensuse, alpine, linux, macos";

/// Accepts user spellings of a system ("ubuntu", "manjaro", "mac", ...).
pub fn normalize_os(s: &str) -> Option<&'static str> {
    match s.trim().to_ascii_lowercase().as_str() {
        "macos" | "mac" | "osx" | "darwin" => Some("macos"),
        // "linux" is this Linux when shelp runs on one
        "linux" if cfg!(target_os = "linux") => Some(os()),
        "linux" => Some("linux"),
        name => family(name),
    }
}

/// "zsh", "bash" or "ash" from a shell name or path ("/bin/zsh", "-bash", "zsh-5.9", "busybox").
/// Plain "sh" is ash only on Alpine.
pub fn normalize_shell(s: &str) -> Option<&'static str> {
    let base = s.trim().rsplit('/').next().unwrap_or("");
    let base = base.trim_start_matches('-').to_ascii_lowercase();
    ["zsh", "bash"]
        .into_iter()
        .find(|k| base == *k || base.starts_with(&format!("{k}-")))
        .or(matches!(base.as_str(), "ash" | "busybox").then_some("ash"))
}

/// Detect the shell: basename of `$SHELL` if shelp knows it, else (Linux) the parent
/// process name, else the default of `os`. Other shells (fish, ...) fall back quietly.
pub fn shell(os: &str) -> &'static str {
    let env = std::env::var("SHELL").ok();
    shell_from(os, env.as_deref(), parent_comm().as_deref())
}

fn shell_from(os: &str, shell_env: Option<&str>, parent: Option<&str>) -> &'static str {
    shell_env
        .and_then(normalize_shell)
        .or_else(|| parent.and_then(normalize_shell))
        .unwrap_or_else(|| default_shell(os))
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
        assert!(OS_NAMES.split(", ").any(|n| n == os()));
        assert_eq!(os() == "macos", cfg!(target_os = "macos"));
    }

    #[test]
    fn os_release() {
        // First lines of the real files.
        for (text, want) in [
            ("ID=debian\n", "debian"),
            ("ID=ubuntu\nID_LIKE=debian\n", "debian"),
            ("ID=linuxmint\nID_LIKE=\"ubuntu debian\"\n", "debian"),
            ("ID=neon\nID_LIKE=\"ubuntu debian\"\n", "debian"),
            ("NAME=\"Arch Linux\"\nID=arch\nBUILD_ID=rolling\n", "arch"),
            ("ID=manjaro\nID_LIKE=arch\n", "arch"),
            ("ID=\"steamos\"\nID_LIKE=\"arch\"\n", "arch"),
            ("ID=fedora\nVERSION_ID=43\n", "fedora"),
            ("ID=\"rocky\"\nID_LIKE=\"rhel centos fedora\"\n", "fedora"),
            ("ID=\"amzn\"\nID_LIKE=\"fedora\"\n", "fedora"),
            (
                "ID=\"opensuse-tumbleweed\"\nID_LIKE=\"opensuse suse\"\n",
                "opensuse",
            ),
            ("ID=\"sles\"\nID_LIKE=\"suse\"\n", "opensuse"),
            ("ID=alpine\nVERSION_ID=3.23.0\n", "alpine"),
            ("ID=postmarketos\nID_LIKE=\"alpine\"\n", "alpine"),
            ("ID=void\n", "linux"),
            ("ID=nixos\nID_LIKE=\"\"\n", "linux"),
            ("PRETTY_NAME=\"Debian\"\nVERSION_ID=13\n", "linux"), // no ID
            ("", "linux"),
        ] {
            assert_eq!(os_from(text), want, "{text:?}");
        }
    }

    #[test]
    fn normalize() {
        assert_eq!(normalize_shell("/bin/zsh"), Some("zsh"));
        assert_eq!(normalize_shell("/usr/local/bin/bash"), Some("bash"));
        assert_eq!(normalize_shell("-bash"), Some("bash"));
        assert_eq!(normalize_shell("ZSH"), Some("zsh"));
        assert_eq!(normalize_shell("/bin/ash"), Some("ash"));
        assert_eq!(normalize_shell("busybox"), Some("ash"));
        assert_eq!(normalize_shell("/bin/sh"), None);
        assert_eq!(normalize_shell("/usr/bin/fish"), None);
        assert_eq!(normalize_shell(""), None);
        assert_eq!(normalize_os("Ubuntu"), Some("debian"));
        assert_eq!(normalize_os("Manjaro"), Some("arch"));
        assert_eq!(normalize_os("opensuse-leap"), Some("opensuse"));
        assert_eq!(normalize_os("macOS"), Some("macos"));
        assert_eq!(normalize_os("windows"), None);
        #[cfg(target_os = "linux")]
        assert_eq!(normalize_os("Linux"), Some(os()));
    }

    #[test]
    fn precedence() {
        let from = |env, parent| shell_from("debian", env, parent);
        assert_eq!(from(Some("/bin/zsh"), Some("bash")), "zsh");
        assert_eq!(from(Some("/usr/bin/fish"), Some("bash")), "bash");
        assert_eq!(from(None, Some("zsh")), "zsh");
        assert_eq!(from(Some("/usr/bin/fish"), Some("fish")), "bash");
        assert_eq!(from(None, None), "bash");
        assert_eq!(shell_from("macos", None, None), "zsh");
        assert_eq!(shell_from("alpine", Some("/bin/sh"), Some("sh")), "ash");
        assert_eq!(shell_from("alpine", Some("/bin/bash"), None), "bash");
    }

    #[test]
    fn detects_something() {
        assert!(matches!(shell(os()), "zsh" | "bash" | "ash"));
    }
}
