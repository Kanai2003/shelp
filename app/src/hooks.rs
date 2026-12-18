//! Shell integration printed by `shelp init <bash|zsh>`.
//! Users add `eval "$(shelp init bash)"` to ~/.bashrc or `eval "$(shelp init zsh)"` to ~/.zshrc.

pub const BASH: &str = include_str!("../shell/shelp.bash");
pub const ZSH: &str = include_str!("../shell/shelp.zsh");

pub fn script(shell: &str) -> Option<&'static str> {
    match shell {
        "bash" => Some(BASH),
        "zsh" => Some(ZSH),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scripts() {
        assert!(script("bash").unwrap().contains("bind -x"));
        assert!(script("zsh").unwrap().contains("print -z"));
        assert!(script("fish").is_none());
        for s in [BASH, ZSH] {
            assert!(s.contains("--hook"));
        }
    }
}
