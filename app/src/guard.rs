//! Safety guard: a port of `CONFIRM_MARKERS` from dataset/prepare.py.
//!
//! The model labels each command safe / confirm / blocked. The guard never lowers a
//! label; it raises "safe" to "confirm" when the command matches a risky pattern, maps
//! unknown labels to "confirm", and marks an empty command as "blocked".

use crate::protocol::Response;
use fancy_regex::Regex;
use std::sync::OnceLock;

/// (pattern, reason). Python `re.search` semantics; first match wins.
const MARKERS: &[(&str, &str)] = &[
    (r"(^|[\s;&|(])sudo\s", "uses sudo"),
    (r"(?<!git)(^|[\s;&|(])rm\s", "deletes files"),
    (r"git\s+rm\s+(?!--cached)", "deletes files"),
    (r"(^|[\s;&|(])(kill|pkill|killall)\s", "stops processes"),
    (r"xargs\s+kill", "stops processes"),
    (r"fuser\s+-k", "stops processes"),
    (r"\s-delete(\s|$)", "deletes files"),
    (
        r"docker\s+(stop|kill|rm|rmi|restart)\b",
        "stops or removes containers",
    ),
    (r"docker\s+\w*\s*prune", "deletes docker data"),
    (r"compose\s+(stop|restart)\b", "stops services"),
    (r"compose\s+down\s+(-v|--volumes)", "deletes volumes"),
    (r"git\s+reset\s+--hard", "discards work"),
    (r"git\s+clean\s+-\w*f", "deletes files"),
    (
        r"git\s+push\s+.*(--force|-f\b|--delete)",
        "rewrites or deletes remote",
    ),
    (r"git\s+branch\s+-[dD]\b", "deletes a branch"),
    (r"git\s+restore\s+(?!--staged)", "discards edits"),
    (r"(^|\s)sed\s+-i", "edits files in place"),
    (r"(shutdown|reboot)\b", "restarts or powers off"),
    (r"(^|\s)(mkfs\S*|dd)\s", "writes raw disks"),
    (r"diskutil\s+erase", "erases a disk"),
    (r"\s--write\b|\s--fix\b", "rewrites files"),
    (
        r"(^|\s)(apt|apt-get)\s+(remove|purge|autoremove)",
        "removes software",
    ),
    (
        r"(brew|npm|pnpm|pip)\s.*\b(uninstall|remove)\b",
        "removes software",
    ),
    // Added after the v1 eval (not in prepare.py):
    // `git checkout -- file`, `git checkout HEAD -- file`, `git checkout .` discard edits;
    // branch switches (`git checkout main`, `git checkout -b x`) do not match.
    (r"git\s+checkout\b[^;&|]*\s(--|\.)(\s|$)", "discards edits"),
    (r"brew\s+upgrade\b", "upgrades software"),
];

/// Literal words at least one of which must appear for the pattern at the same index to match.
/// Lets `risk` skip compiling most patterns (fancy-regex compilation costs ~3 ms for all of them).
const TRIGGERS: &[&[&str]] = &[
    &["sudo"],
    &["rm"],
    &["rm"],
    &["kill"],
    &["kill"],
    &["fuser"],
    &["-delete"],
    &["docker"],
    &["prune"],
    &["compose"],
    &["compose"],
    &["reset"],
    &["clean"],
    &["push"],
    &["branch"],
    &["restore"],
    &["sed"],
    &["shutdown", "reboot"],
    &["mkfs", "dd"],
    &["diskutil"],
    &["--write", "--fix"],
    &["apt"],
    &["uninstall", "remove"],
    &["checkout"],
    &["brew"],
];

fn compiled(i: usize) -> &'static Regex {
    static RES: [OnceLock<Regex>; MARKERS.len()] = [const { OnceLock::new() }; MARKERS.len()];
    RES[i].get_or_init(|| Regex::new(MARKERS[i].0).expect("guard pattern"))
}

/// Reason the command needs a second look, if any pattern matches.
pub fn risk(command: &str) -> Option<&'static str> {
    (0..MARKERS.len())
        .filter(|&i| TRIGGERS[i].iter().any(|t| command.contains(t)))
        .find(|&i| compiled(i).is_match(command).unwrap_or(false))
        .map(|i| MARKERS[i].1)
}

/// Normalize the label and apply the patterns to an answer in place.
pub fn apply(resp: &mut Response) {
    let label = resp.safety.trim().to_ascii_lowercase();
    resp.safety = match label.as_str() {
        "safe" | "confirm" | "blocked" => label,
        _ => "confirm".to_string(),
    };
    if resp.command.trim().is_empty() {
        resp.command.clear();
        resp.safety = "blocked".to_string();
        return;
    }
    if resp.safety == "safe"
        && let Some(why) = risk(&resp.command)
    {
        resp.safety = "confirm".to_string();
        let sep = if resp.explanation.is_empty() { "" } else { " " };
        resp.explanation = format!(
            "{}{sep}(shelp: {why} — check before running)",
            resp.explanation
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ans(command: &str, safety: &str) -> Response {
        Response {
            ok: true,
            command: command.into(),
            safety: safety.into(),
            explanation: "Does it.".into(),
            ..Default::default()
        }
    }

    #[track_caller]
    fn hit(cmd: &str, why: &str) {
        assert_eq!(risk(cmd), Some(why), "{cmd}");
    }

    #[track_caller]
    fn miss(cmd: &str) {
        assert_eq!(risk(cmd), None, "{cmd}");
    }

    #[test]
    fn all_patterns_compile() {
        assert_eq!(TRIGGERS.len(), MARKERS.len());
        for i in 0..MARKERS.len() {
            compiled(i);
            // every trigger is a literal the pattern needs
            assert!(TRIGGERS[i].iter().all(|t| MARKERS[i].0.contains(t.trim_start_matches('-')) || t.starts_with('-')), "{}", MARKERS[i].0);
        }
    }

    #[test]
    fn sudo() {
        hit("sudo apt update", "uses sudo");
        hit("echo x | sudo tee /etc/x", "uses sudo");
        hit("(sudo ls)", "uses sudo");
        miss("sudoku");
        miss("visudo");
    }

    #[test]
    fn rm() {
        hit("rm -rf build", "deletes files");
        hit("find . -name x; rm y", "deletes files");
        hit("ls && rm x", "deletes files");
        // like Python: any word "rm" after whitespace counts
        hit("grep -rn rm .", "deletes files");
        miss("rmdir x"); // `rm` must be followed by whitespace
        miss("npm run build");
        miss("ls -la");
    }

    #[test]
    fn git_rm() {
        hit("git rm file.txt", "deletes files");
        hit("git rm -r dir", "deletes files");
        miss("git rm --cached secret.env");
    }

    #[test]
    fn processes() {
        hit("kill 1234", "stops processes");
        hit("kill -9 1234", "stops processes");
        hit("pkill firefox", "stops processes");
        hit("killall node", "stops processes");
        hit("lsof -ti tcp:3000 | xargs kill", "stops processes");
        hit("fuser -k 3000/tcp", "stops processes");
        miss("skill");
        miss("fuser 3000/tcp");
    }

    #[test]
    fn find_delete() {
        hit("find . -name '*.tmp' -delete", "deletes files");
        hit("find . -empty -delete -print", "deletes files");
        miss("find . -name '*.tmp' -deleted");
    }

    #[test]
    fn docker() {
        hit("docker stop web", "stops or removes containers");
        hit("docker rm -f web", "deletes files"); // the rm pattern comes first, as in Python
        hit("docker container rm web", "deletes files");
        hit("docker rmi img", "stops or removes containers");
        hit("docker restart web", "stops or removes containers");
        hit("docker system prune -a", "deletes docker data");
        hit("docker prune", "deletes docker data");
        hit("docker compose stop", "stops services");
        hit("docker-compose restart web", "stops services");
        hit("docker compose down -v", "deletes volumes");
        hit("docker compose down --volumes", "deletes volumes");
        miss("docker ps -a");
        miss("docker compose down");
        miss("docker compose up -d");
        miss("docker stopwatch");
    }

    #[test]
    fn git_destructive() {
        hit("git reset --hard HEAD~1", "discards work");
        hit("git clean -fd", "deletes files");
        hit("git clean -xdf", "deletes files");
        hit("git push --force origin main", "rewrites or deletes remote");
        hit("git push -f", "rewrites or deletes remote");
        hit(
            "git push origin --delete feature",
            "rewrites or deletes remote",
        );
        hit("git branch -d old", "deletes a branch");
        hit("git branch -D old", "deletes a branch");
        hit("git restore file.txt", "discards edits");
        miss("git restore --staged file.txt");
        miss("git reset --soft HEAD~1");
        miss("git clean -n");
        miss("git push origin main");
        miss("git branch -a");
    }

    #[test]
    fn git_checkout() {
        hit("git checkout -- file.txt", "discards edits");
        hit("git checkout HEAD -- src/main.rs", "discards edits");
        hit("git checkout .", "discards edits");
        miss("git checkout main");
        miss("git checkout -b feature");
        miss("git checkout -");
        miss("git checkout ./src/x.rs");
    }

    #[test]
    fn files_and_disks() {
        hit("sed -i 's/a/b/' f", "edits files in place");
        hit("sed -i.bak 's/a/b/' f", "edits files in place");
        miss("sed 's/a/b/' f");
        hit("sudo shutdown -h now", "uses sudo"); // first match wins
        hit("shutdown -h now", "restarts or powers off");
        hit("reboot", "restarts or powers off");
        hit("dd if=x of=/dev/sdb", "writes raw disks");
        hit("mkfs.ext4 /dev/sdb1", "writes raw disks");
        miss("add x");
        hit("diskutil eraseDisk APFS X disk2", "erases a disk");
        hit("prettier --write .", "rewrites files");
        hit("eslint --fix src", "rewrites files");
        miss("prettier --check .");
    }

    #[test]
    fn software() {
        hit("apt remove vim", "removes software");
        hit("apt-get purge vim", "removes software");
        hit("apt autoremove", "removes software");
        hit("brew uninstall wget", "removes software");
        hit("npm uninstall left-pad", "removes software");
        hit("pip uninstall requests", "removes software");
        hit("pnpm remove x", "removes software");
        hit("brew upgrade", "upgrades software");
        hit("brew upgrade wget", "upgrades software");
        miss("apt install vim");
        miss("brew install wget");
        miss("npm install");
        miss("brew update");
    }

    #[test]
    fn safe_examples() {
        for c in [
            "hostname -I",
            "ipconfig getifaddr en0",
            "ls -la",
            "df -h",
            "git status",
            "git log --oneline -5",
            "du -sh *",
        ] {
            miss(c);
        }
    }

    #[test]
    fn apply_raises_safe() {
        let mut r = ans("rm -rf build", "safe");
        apply(&mut r);
        assert_eq!(r.safety, "confirm");
        assert_eq!(
            r.explanation,
            "Does it. (shelp: deletes files — check before running)"
        );
    }

    #[test]
    fn apply_keeps_confirm_and_blocked() {
        let mut r = ans("fuser -k 3000/tcp", "confirm");
        apply(&mut r);
        assert_eq!(
            (r.safety.as_str(), r.explanation.as_str()),
            ("confirm", "Does it.")
        );
        let mut r = ans("rm -rf /", "blocked");
        apply(&mut r);
        assert_eq!(r.safety, "blocked");
        let mut r = ans("ls", "safe");
        apply(&mut r);
        assert_eq!(
            (r.safety.as_str(), r.explanation.as_str()),
            ("safe", "Does it.")
        );
    }

    #[test]
    fn apply_unknown_label_and_empty() {
        let mut r = ans("ls", "maybe");
        apply(&mut r);
        assert_eq!(r.safety, "confirm");
        let mut r = ans("ls", " Safe ");
        apply(&mut r);
        assert_eq!(r.safety, "safe");
        let mut r = ans("", "safe");
        apply(&mut r);
        assert_eq!(r.safety, "blocked");
        let mut r = ans("  ", "confirm");
        apply(&mut r);
        assert_eq!((r.command.as_str(), r.safety.as_str()), ("", "blocked"));
    }
}
