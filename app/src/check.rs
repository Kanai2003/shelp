//! Cheap sanity check of a model answer before the user sees it (< 20 ms).
//!
//! Marks the answer "low" confidence, with warnings, when:
//! (a) the program of a pipeline segment is not on PATH (and is not a shell builtin/keyword);
//!     only when the request targets this machine's OS;
//! (b) `<shell> -n -c <command>` (bash or zsh) reports a syntax error;
//! (c) a flag or subcommand of a common tool is not in its built-in allowlist.
//! Conservative: anything it cannot parse confidently is left alone.

use std::collections::HashSet;
use std::os::unix::fs::PermissionsExt;
use std::path::Path;
use std::process::{Command, Stdio};
use std::sync::OnceLock;
use std::time::{Duration, Instant};

#[derive(Debug, Default, Clone, PartialEq)]
pub struct Report {
    pub warnings: Vec<String>,
}

impl Report {
    pub fn confidence(&self) -> &'static str {
        if self.warnings.is_empty() {
            "high"
        } else {
            "low"
        }
    }
}

pub struct Options<'a> {
    /// Check programs against $PATH (the answer is for this machine).
    pub path: bool,
    /// Shell to syntax-check with ("bash" | "zsh" | "ash"); None skips the check.
    pub shell: Option<&'a str>,
}

pub fn check(command: &str, opts: &Options) -> Report {
    let mut r = Report::default();
    let command = command.trim();
    if command.is_empty() {
        return r;
    }
    if let Some(sh) = opts.shell
        && let Some(err) = syntax_error(sh, command)
    {
        r.warnings
            .push(format!("{sh} reports a syntax error: {err}"));
        return r; // parsing further would only add noise
    }
    let Some(cmds) = simple_commands(command) else {
        return r;
    };
    let mut seen = HashSet::new();
    for words in &cmds {
        let Some((prog, args)) = program(words) else {
            continue;
        };
        if opts.path
            && !seen.contains(prog)
            && !is_builtin(prog)
            && !prog.contains('/')
            && plain_word(prog)
            && !on_path(prog)
        {
            r.warnings
                .push(format!("`{prog}` not found on this system"));
        }
        seen.insert(prog);
        if let Some(w) = check_flags(prog, args)
            && !r.warnings.contains(&w)
        {
            r.warnings.push(w);
        }
    }
    r
}

// ---------------------------------------------------------------- shell syntax

fn syntax_error(shell: &str, command: &str) -> Option<String> {
    let bin = match shell {
        "bash" | "zsh" | "ash" => find_in_path(shell)?,
        _ => return None,
    };
    let mut child = Command::new(bin)
        .args(["-n", "-c", command])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .env("LC_ALL", "C")
        .spawn()
        .ok()?;
    let t0 = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(st)) => {
                if st.success() {
                    return None;
                }
                let mut err = String::new();
                use std::io::Read;
                let _ = child.stderr.take()?.read_to_string(&mut err);
                let line = err
                    .lines()
                    .find(|l| !l.trim().is_empty())
                    .unwrap_or("")
                    .trim();
                // "bash: -c: line 1: syntax error near unexpected token `)'" -> from "syntax error"/"parse error"
                let msg = ["syntax error", "parse error", "unexpected"]
                    .iter()
                    .find_map(|k| line.find(k).map(|p| line[p..].to_string()))
                    .unwrap_or_else(|| line.rsplit(": ").next().unwrap_or("").to_string());
                return Some(if msg.is_empty() {
                    "invalid syntax".into()
                } else {
                    msg
                });
            }
            Ok(None) if t0.elapsed() < Duration::from_millis(500) => {
                std::thread::sleep(Duration::from_millis(1))
            }
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    }
}

// ---------------------------------------------------------------- lexer

#[derive(Debug, Clone, PartialEq)]
enum Lex {
    Word(String),
    /// | || && ; & ( ) newline, and the start of $( ... ) / `...`
    Op(&'static str),
    /// > >> < 2> &> <<< ... : the next word is a target, not a command
    Redir,
}

/// Tokenise roughly like a POSIX shell. Command substitutions are emitted inline between
/// Op("(") / Op(")") so their commands are checked too. None if quotes don't close.
fn lex(s: &str) -> Option<Vec<Lex>> {
    let c: Vec<char> = s.chars().collect();
    let mut out = Vec::new();
    let mut cur = String::new();
    let mut in_word = false;
    let mut i = 0;
    let flush = |cur: &mut String, in_word: &mut bool, out: &mut Vec<Lex>| {
        if *in_word {
            out.push(Lex::Word(std::mem::take(cur)));
            *in_word = false;
        }
    };
    let mut backtick_open = false;
    while i < c.len() {
        let ch = c[i];
        match ch {
            ' ' | '\t' => {
                flush(&mut cur, &mut in_word, &mut out);
                i += 1;
            }
            '\n' => {
                flush(&mut cur, &mut in_word, &mut out);
                out.push(Lex::Op(";"));
                i += 1;
            }
            '\\' => {
                if i + 1 < c.len() {
                    cur.push(c[i + 1]);
                }
                in_word = true;
                i += 2;
            }
            '\'' => {
                let j = c[i + 1..].iter().position(|&x| x == '\'')? + i + 1;
                cur.extend(&c[i + 1..j]);
                in_word = true;
                i = j + 1;
            }
            '"' => {
                let mut j = i + 1;
                while j < c.len() && c[j] != '"' {
                    if c[j] == '\\' {
                        j += 1;
                    }
                    j += 1;
                }
                if j >= c.len() {
                    return None;
                }
                // Keep a marker for substitutions inside double quotes; contents are not commands we check.
                cur.extend(&c[i + 1..j]);
                in_word = true;
                i = j + 1;
            }
            '`' => {
                flush(&mut cur, &mut in_word, &mut out);
                out.push(Lex::Op(if backtick_open { ")" } else { "(" }));
                backtick_open = !backtick_open;
                i += 1;
            }
            '$' if c.get(i + 1) == Some(&'(') && c.get(i + 2) != Some(&'(') => {
                flush(&mut cur, &mut in_word, &mut out);
                out.push(Lex::Op("("));
                i += 2;
            }
            '$' if c.get(i + 1) == Some(&'(') => {
                // $(( arithmetic )): copy through the matching ))
                let mut depth = 0;
                let mut j = i + 1;
                while j < c.len() {
                    if c[j] == '(' {
                        depth += 1;
                    } else if c[j] == ')' {
                        depth -= 1;
                        if depth == 0 {
                            break;
                        }
                    }
                    j += 1;
                }
                cur.extend(&c[i..(j + 1).min(c.len())]);
                in_word = true;
                i = j + 1;
            }
            '$' if c.get(i + 1) == Some(&'{') => {
                let j = c[i..]
                    .iter()
                    .position(|&x| x == '}')
                    .map(|p| p + i)
                    .unwrap_or(c.len() - 1);
                cur.extend(&c[i..=j]);
                in_word = true;
                i = j + 1;
            }
            '|' | '&' | ';' => {
                flush(&mut cur, &mut in_word, &mut out);
                let two: String = c[i..(i + 2).min(c.len())].iter().collect();
                let op = match two.as_str() {
                    "||" => "||",
                    "&&" => "&&",
                    ";;" => ";;",
                    "|&" => "|",
                    "&>" => {
                        out.push(Lex::Redir);
                        i += if c.get(i + 2) == Some(&'>') { 3 } else { 2 };
                        continue;
                    }
                    _ => match ch {
                        '|' => "|",
                        '&' => "&",
                        _ => ";",
                    },
                };
                out.push(Lex::Op(op));
                i += op.len();
            }
            '(' | ')' => {
                if ch == '(' && in_word {
                    // f() or arr=( ... ): give up on this word's structure, keep it as text
                    cur.push(ch);
                    i += 1;
                    continue;
                }
                flush(&mut cur, &mut in_word, &mut out);
                out.push(Lex::Op(if ch == '(' { "(" } else { ")" }));
                i += 1;
            }
            '>' | '<' => {
                // fd number prefix (2>) belongs to the redirection
                if in_word && cur.chars().all(|x| x.is_ascii_digit()) {
                    cur.clear();
                    in_word = false;
                }
                flush(&mut cur, &mut in_word, &mut out);
                let mut j = i + 1;
                while j < c.len() && matches!(c[j], '>' | '<' | '&' | '|') {
                    j += 1;
                }
                // >&2 / 2>&1: the target is a fd, glued
                if c.get(j).is_some_and(|x| x.is_ascii_digit()) && c[j - 1] == '&' {
                    while j < c.len() && (c[j].is_ascii_digit() || c[j] == '-') {
                        j += 1;
                    }
                    i = j;
                    continue;
                }
                let op: String = c[i..j].iter().collect();
                if (op == "<" || op == ">") && c.get(j) == Some(&'(') {
                    // process substitution: treat as a subshell
                    out.push(Lex::Op("("));
                    i = j + 1;
                    continue;
                }
                out.push(Lex::Redir);
                i = j;
                if op.starts_with("<<") && op != "<<<" {
                    return None; // heredoc: not worth parsing
                }
            }
            _ => {
                cur.push(ch);
                in_word = true;
                i += 1;
            }
        }
    }
    flush(&mut cur, &mut in_word, &mut out);
    Some(out)
}

/// Words of each simple command (pipeline segments, subshell contents), redirection targets removed.
/// None when the command uses constructs we do not try to follow (case, heredocs, unbalanced quotes).
fn simple_commands(s: &str) -> Option<Vec<Vec<String>>> {
    let toks = lex(s)?;
    let mut cmds = Vec::new();
    let mut cur: Vec<String> = Vec::new();
    let mut skip_next = false;
    for t in toks {
        match t {
            Lex::Word(w) => {
                if skip_next {
                    skip_next = false;
                } else {
                    if cur.is_empty() && (w == "case" || w == "esac") {
                        return None;
                    }
                    cur.push(w);
                }
            }
            Lex::Redir => skip_next = true,
            Lex::Op(_) => {
                skip_next = false;
                if !cur.is_empty() {
                    cmds.push(std::mem::take(&mut cur));
                }
            }
        }
    }
    if !cur.is_empty() {
        cmds.push(cur);
    }
    Some(cmds)
}

/// Words that start a compound command: the next word is the command.
const PREFIX_KEYWORDS: &[&str] = &[
    "then", "do", "else", "elif", "if", "while", "until", "{", "!", "time", "}", "coproc",
];
/// Segments starting with these are not commands we check.
const SKIP_KEYWORDS: &[&str] = &[
    "for", "select", "function", "done", "fi", "esac", "in", "[[", "]]", "((", "))",
];

/// The program a simple command runs and its arguments, after env assignments and wrappers.
fn program(words: &[String]) -> Option<(&str, &[String])> {
    let mut i = 0;
    loop {
        let w = words.get(i)?.as_str();
        if PREFIX_KEYWORDS.contains(&w) {
            i += 1;
            continue;
        }
        if SKIP_KEYWORDS.contains(&w) || w.ends_with("()") {
            return None;
        }
        if is_assignment(w) {
            i += 1;
            continue;
        }
        let rest = &words[i + 1..];
        let skip = match w {
            "sudo" | "doas" => wrapper_skip(
                rest,
                &["-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T"],
            ),
            "env" => {
                let mut k = 0;
                while k < rest.len() && (rest[k].starts_with('-') || is_assignment(&rest[k])) {
                    k += if matches!(rest[k].as_str(), "-u" | "-C" | "-S") {
                        2
                    } else {
                        1
                    };
                }
                Some(k)
            }
            "nice" => wrapper_skip(rest, &["-n"]),
            "nohup" | "command" | "builtin" | "exec" | "noglob" | "caffeinate" => {
                wrapper_skip(rest, &[])
            }
            "timeout" | "gtimeout" => {
                wrapper_skip(rest, &["-s", "-k", "--signal", "--kill-after"]).map(|k| k + 1)
            }
            "xargs" => wrapper_skip(
                rest,
                &["-I", "-n", "-P", "-L", "-d", "-s", "-E", "-a", "-J"],
            ),
            "watch" => wrapper_skip(rest, &["-n", "-d"]),
            "stdbuf" | "unbuffer" => wrapper_skip(rest, &[]),
            _ => None,
        };
        match skip {
            Some(k) if i + 1 + k < words.len() => {
                i += 1 + k;
                continue;
            }
            Some(_) => return None, // wrapper alone (`sudo -v`, `xargs` reading echo)
            None => return Some((w, rest)),
        }
    }
}

fn wrapper_skip(rest: &[String], takes_value: &[&str]) -> Option<usize> {
    let mut k = 0;
    while k < rest.len() && rest[k].starts_with('-') && rest[k] != "-" {
        if rest[k] == "--" {
            return Some(k + 1);
        }
        k += if takes_value.contains(&rest[k].as_str()) {
            2
        } else {
            1
        };
    }
    Some(k)
}

fn is_assignment(w: &str) -> bool {
    match w.split_once('=') {
        Some((name, _)) => {
            !name.is_empty()
                && name.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
                && !name.starts_with(|c: char| c.is_ascii_digit())
        }
        None => false,
    }
}

/// Only literal program names are looked up (no `$VAR`, globs, `~`).
fn plain_word(w: &str) -> bool {
    !w.is_empty()
        && w.chars()
            .all(|c| c.is_ascii_alphanumeric() || "._+-".contains(c))
        && !w.starts_with('-')
}

const BUILTINS: &[&str] = &[
    // keywords
    "if",
    "then",
    "else",
    "elif",
    "fi",
    "for",
    "while",
    "until",
    "do",
    "done",
    "case",
    "esac",
    "function",
    "select",
    "in",
    "time",
    "[[",
    "]]",
    "!",
    "{",
    "}",
    "coproc",
    // POSIX / bash builtins
    ".",
    ":",
    "[",
    "alias",
    "bg",
    "bind",
    "break",
    "builtin",
    "caller",
    "cd",
    "command",
    "compgen",
    "complete",
    "compopt",
    "continue",
    "declare",
    "dirs",
    "disown",
    "echo",
    "enable",
    "eval",
    "exec",
    "exit",
    "export",
    "false",
    "fc",
    "fg",
    "getopts",
    "hash",
    "help",
    "history",
    "jobs",
    "kill",
    "let",
    "local",
    "logout",
    "mapfile",
    "popd",
    "printf",
    "pushd",
    "pwd",
    "read",
    "readarray",
    "readonly",
    "return",
    "set",
    "shift",
    "shopt",
    "source",
    "suspend",
    "test",
    "times",
    "trap",
    "true",
    "type",
    "typeset",
    "ulimit",
    "umask",
    "unalias",
    "unset",
    "wait",
    // zsh
    "autoload",
    "bindkey",
    "compdef",
    "emulate",
    "functions",
    "noglob",
    "print",
    "r",
    "rehash",
    "setopt",
    "unsetopt",
    "vared",
    "whence",
    "where",
    "which",
    "zle",
    "zmodload",
    "zstyle",
    "limit",
    "unlimit",
    "sched",
    // common shell functions from tool installers
    "nvm",
    "deactivate",
    "conda",
    "pyenv",
    "rbenv",
    "sdk",
];

fn is_builtin(w: &str) -> bool {
    BUILTINS.contains(&w)
}

fn find_in_path(prog: &str) -> Option<std::path::PathBuf> {
    let path = std::env::var_os("PATH")?;
    std::env::split_paths(&path)
        .map(|d| d.join(prog))
        .find(|p| is_executable(p))
}

fn is_executable(p: &Path) -> bool {
    std::fs::metadata(p)
        .map(|m| m.is_file() && m.permissions().mode() & 0o111 != 0)
        .unwrap_or(false)
}

pub fn on_path(prog: &str) -> bool {
    find_in_path(prog).is_some()
}

/// The group for admins is `sudo` on Debian and `wheel` on the other Linux systems.
pub fn fit_group(command: &mut String, os: &str) {
    if matches!(os, "arch" | "fedora" | "opensuse" | "alpine") {
        *command = command.replace("usermod -aG sudo ", "usermod -aG wheel ");
    }
}

/// `sudo` and `doas` do the same for the commands shelp gives: use the one this system has.
/// Only where they start a command without options, which the two write differently.
pub fn fit_admin(command: &mut String, has: impl Fn(&str) -> bool) {
    let (from, to) = match (command.contains("sudo "), command.contains("doas ")) {
        (true, false) => ("sudo", "doas"),
        (false, true) => ("doas", "sudo"),
        _ => return,
    };
    if has(from) || !has(to) {
        return;
    }
    static RE: OnceLock<fancy_regex::Regex> = OnceLock::new();
    let re = RE.get_or_init(|| {
        fancy_regex::Regex::new(r"(?<![^\s;&|(])(sudo|doas)(?= +[\w./~])").expect("admin pattern")
    });
    // Quoted text can be anything, as in `echo 'sudo is missing'`.
    if !command.contains(['\'', '"']) && !command.contains(&format!("{from} -")) {
        *command = re.replace_all(command, to).into_owned();
    }
}

// ---------------------------------------------------------------- flag tables

struct Tool {
    name: &'static str,
    /// Short option letters allowed (GNU and BSD union).
    short: &'static str,
    /// Short options that take a value (rest of the cluster or the next word).
    short_val: &'static str,
    /// Long options allowed (without the leading --).
    long: &'static [&'static str],
    /// -NUM allowed (head -20, kill -9, grep -3).
    numeric: bool,
}

const TOOLS: &[Tool] = &[
    Tool {
        name: "ls",
        short: "aAbBcCdDfFgGhHiIklLmnNopqQrRsStTuUvwxXZ1@eEOPW%,",
        short_val: "ITw",
        long: &[
            "all",
            "almost-all",
            "author",
            "escape",
            "block-size",
            "ignore-backups",
            "color",
            "colour",
            "directory",
            "dired",
            "classify",
            "file-type",
            "format",
            "full-time",
            "group-directories-first",
            "no-group",
            "human-readable",
            "si",
            "dereference-command-line",
            "dereference-command-line-symlink-to-dir",
            "hide",
            "hyperlink",
            "indicator-style",
            "inode",
            "ignore",
            "kibibytes",
            "dereference",
            "numeric-uid-gid",
            "literal",
            "hide-control-chars",
            "show-control-chars",
            "quote-name",
            "quoting-style",
            "reverse",
            "recursive",
            "size",
            "sort",
            "time",
            "time-style",
            "tabsize",
            "width",
            "context",
            "zero",
            "help",
            "version",
        ],
        numeric: false,
    },
    Tool {
        name: "grep",
        short: "aAbBcCdDeEfFGhHiIjJlLmnoOpPqrRsStTuUvVwxyzZ0123456789",
        short_val: "ABCdDefm",
        long: &[
            "extended-regexp",
            "fixed-strings",
            "basic-regexp",
            "perl-regexp",
            "regexp",
            "file",
            "ignore-case",
            "no-ignore-case",
            "word-regexp",
            "line-regexp",
            "null-data",
            "no-messages",
            "invert-match",
            "version",
            "help",
            "max-count",
            "byte-offset",
            "line-number",
            "line-buffered",
            "with-filename",
            "no-filename",
            "label",
            "only-matching",
            "quiet",
            "silent",
            "binary-files",
            "text",
            "directories",
            "devices",
            "recursive",
            "dereference-recursive",
            "include",
            "exclude",
            "exclude-from",
            "exclude-dir",
            "files-without-match",
            "files-with-matches",
            "count",
            "initial-tab",
            "null",
            "before-context",
            "after-context",
            "context",
            "color",
            "colour",
            "binary",
            "no-group-separator",
            "group-separator",
        ],
        numeric: true,
    },
    Tool {
        name: "find",
        short: "HLPEXdfsx",
        short_val: "f",
        long: &[],
        numeric: false,
    },
    Tool {
        name: "tar",
        short: "AcdrtuxbBCfFgGhiIjJkKlLmMnNoOpPRsSTUvVwWXzZ",
        short_val: "bCfFgIKLNTVX",
        long: &[
            "create",
            "extract",
            "get",
            "list",
            "append",
            "update",
            "diff",
            "compare",
            "delete",
            "concatenate",
            "catenate",
            "file",
            "directory",
            "gzip",
            "gunzip",
            "bzip2",
            "xz",
            "lzma",
            "zstd",
            "auto-compress",
            "verbose",
            "exclude",
            "exclude-from",
            "exclude-vcs",
            "strip-components",
            "transform",
            "keep-old-files",
            "overwrite",
            "preserve-permissions",
            "same-permissions",
            "no-same-owner",
            "same-owner",
            "numeric-owner",
            "owner",
            "group",
            "mode",
            "mtime",
            "wildcards",
            "anchored",
            "totals",
            "checkpoint",
            "files-from",
            "null",
            "to-stdout",
            "one-file-system",
            "dereference",
            "absolute-names",
            "sparse",
            "use-compress-program",
            "warning",
            "show-transformed-names",
            "sort",
            "help",
            "version",
            "keep-newer-files",
            "skip-old-files",
            "remove-files",
            "recursion",
            "no-recursion",
            "ignore-failed-read",
            "atime-preserve",
            "label",
            "format",
        ],
        numeric: false,
    },
    Tool {
        name: "ps",
        short: "aAcCdeEfFgGhHjlLmMNOopqrsStTuUvVwxXyZ",
        short_val: "CgGOopqstTuU",
        long: &[
            "sort",
            "forest",
            "pid",
            "ppid",
            "user",
            "User",
            "group",
            "Group",
            "format",
            "no-headers",
            "headers",
            "cols",
            "columns",
            "lines",
            "rows",
            "width",
            "cumulative",
            "deselect",
            "help",
            "info",
            "version",
            "sid",
            "tty",
            "quick-pid",
            "context",
        ],
        numeric: false,
    },
    Tool {
        name: "kill",
        short: "lLsn",
        short_val: "sn",
        long: &["signal", "list", "table", "help", "version"],
        numeric: true,
    },
    Tool {
        name: "lsof",
        short: "?abChlnNOPRtUvVXwiscdDfFgkKLmMopruTxE",
        short_val: "icsdDFgkKmMopTux",
        long: &[],
        numeric: false,
    },
    Tool {
        name: "ss",
        short: "hVHnreoimpTKs4601tuwSxladAfDFNMzZbE",
        short_val: "AfDFNM",
        long: &[
            "help",
            "version",
            "no-header",
            "numeric",
            "resolve",
            "extended",
            "options",
            "memory",
            "processes",
            "info",
            "tos",
            "cgroup",
            "kill",
            "summary",
            "events",
            "context",
            "contexts",
            "net",
            "bpf",
            "ipv4",
            "ipv6",
            "packet",
            "tcp",
            "udp",
            "dccp",
            "raw",
            "unix",
            "sctp",
            "vsock",
            "tipc",
            "xdp",
            "mptcp",
            "inet-sockopt",
            "family",
            "listening",
            "all",
            "query",
            "socket",
            "diag",
            "filter",
            "threads",
            "oneline",
            "bpf-maps",
        ],
        numeric: false,
    },
    Tool {
        name: "du",
        short: "0aAbBcdDghHiIklLmnPrsStxX",
        short_val: "BdtIX",
        long: &[
            "null",
            "all",
            "apparent-size",
            "block-size",
            "bytes",
            "total",
            "dereference-args",
            "max-depth",
            "files0-from",
            "human-readable",
            "inodes",
            "dereference",
            "count-links",
            "no-dereference",
            "separate-dirs",
            "si",
            "summarize",
            "threshold",
            "time",
            "time-style",
            "exclude-from",
            "exclude",
            "one-file-system",
            "help",
            "version",
        ],
        numeric: false,
    },
    Tool {
        name: "df",
        short: "aBhHiklmnPtTvxg",
        short_val: "Btx",
        long: &[
            "all",
            "block-size",
            "human-readable",
            "si",
            "inodes",
            "local",
            "no-sync",
            "output",
            "portability",
            "print-type",
            "sync",
            "total",
            "type",
            "exclude-type",
            "help",
            "version",
        ],
        numeric: false,
    },
    Tool {
        name: "head",
        short: "cnqvz",
        short_val: "cn",
        long: &[
            "bytes",
            "lines",
            "quiet",
            "silent",
            "verbose",
            "zero-terminated",
            "help",
            "version",
        ],
        numeric: true,
    },
    Tool {
        name: "tail",
        short: "cfFnqrsvz",
        short_val: "cns",
        long: &[
            "bytes",
            "follow",
            "lines",
            "max-unchanged-stats",
            "pid",
            "quiet",
            "silent",
            "retry",
            "sleep-interval",
            "verbose",
            "zero-terminated",
            "help",
            "version",
        ],
        numeric: true,
    },
];

const SUBCOMMANDS: &[(&str, &[&str], &[&str])] = &[
    // (tool, subcommands, global options that take a value)
    (
        "git",
        &[
            "add",
            "am",
            "annotate",
            "apply",
            "archive",
            "bisect",
            "blame",
            "branch",
            "bundle",
            "cat-file",
            "check-ignore",
            "checkout",
            "cherry",
            "cherry-pick",
            "citool",
            "clean",
            "clone",
            "commit",
            "config",
            "count-objects",
            "describe",
            "diff",
            "difftool",
            "fetch",
            "filter-branch",
            "format-patch",
            "fsck",
            "gc",
            "grep",
            "gui",
            "help",
            "init",
            "instaweb",
            "log",
            "ls-files",
            "ls-remote",
            "ls-tree",
            "maintenance",
            "merge",
            "merge-base",
            "mergetool",
            "mv",
            "notes",
            "prune",
            "pull",
            "push",
            "range-diff",
            "rebase",
            "reflog",
            "remote",
            "repack",
            "replace",
            "request-pull",
            "reset",
            "restore",
            "rev-list",
            "rev-parse",
            "revert",
            "rm",
            "send-email",
            "shortlog",
            "show",
            "show-branch",
            "show-ref",
            "sparse-checkout",
            "stash",
            "status",
            "submodule",
            "switch",
            "symbolic-ref",
            "tag",
            "update-index",
            "update-ref",
            "var",
            "verify-commit",
            "version",
            "whatchanged",
            "worktree",
            "write-tree",
            "lfs",
            "credential",
            "hash-object",
            "for-each-ref",
            "name-rev",
            "stage",
            "rerere",
            "fast-export",
            "fast-import",
            "column",
        ],
        &[
            "-C",
            "-c",
            "--git-dir",
            "--work-tree",
            "--namespace",
            "--exec-path",
        ],
    ),
    (
        "docker",
        &[
            "attach",
            "build",
            "builder",
            "buildx",
            "checkpoint",
            "commit",
            "compose",
            "config",
            "container",
            "context",
            "cp",
            "create",
            "debug",
            "diff",
            "events",
            "exec",
            "export",
            "history",
            "image",
            "images",
            "import",
            "info",
            "init",
            "inspect",
            "kill",
            "load",
            "login",
            "logout",
            "logs",
            "manifest",
            "network",
            "node",
            "pause",
            "plugin",
            "port",
            "ps",
            "pull",
            "push",
            "rename",
            "restart",
            "rm",
            "rmi",
            "run",
            "save",
            "scout",
            "search",
            "secret",
            "service",
            "stack",
            "start",
            "stats",
            "stop",
            "swarm",
            "system",
            "tag",
            "top",
            "trust",
            "unpause",
            "update",
            "version",
            "volume",
            "wait",
            "sbom",
            "help",
        ],
        &[
            "-H",
            "--host",
            "-c",
            "--context",
            "--config",
            "-l",
            "--log-level",
            "--tlscacert",
            "--tlscert",
            "--tlskey",
        ],
    ),
    (
        "systemctl",
        &[
            "start",
            "stop",
            "restart",
            "reload",
            "try-restart",
            "reload-or-restart",
            "try-reload-or-restart",
            "status",
            "enable",
            "disable",
            "reenable",
            "is-active",
            "is-enabled",
            "is-failed",
            "is-system-running",
            "list-units",
            "list-unit-files",
            "list-timers",
            "list-sockets",
            "list-dependencies",
            "list-jobs",
            "list-machines",
            "list-automounts",
            "list-paths",
            "daemon-reload",
            "daemon-reexec",
            "mask",
            "unmask",
            "cat",
            "edit",
            "show",
            "kill",
            "clean",
            "freeze",
            "thaw",
            "reset-failed",
            "reboot",
            "poweroff",
            "halt",
            "suspend",
            "hibernate",
            "hybrid-sleep",
            "suspend-then-hibernate",
            "isolate",
            "get-default",
            "set-default",
            "set-property",
            "revert",
            "preset",
            "preset-all",
            "link",
            "add-wants",
            "add-requires",
            "help",
            "show-environment",
            "set-environment",
            "unset-environment",
            "import-environment",
            "emergency",
            "rescue",
            "default",
            "exit",
            "switch-root",
            "condrestart",
            "force-reload",
            "whoami",
            "soft-reboot",
            "kexec",
            "bind",
            "mount-image",
            "log-level",
        ],
        &[
            "-t",
            "--type",
            "--state",
            "-p",
            "--property",
            "-H",
            "--host",
            "-M",
            "--machine",
            "-n",
            "--lines",
            "-o",
            "--output",
            "-s",
            "--signal",
            "--kill-whom",
            "--root",
        ],
    ),
    (
        "apt",
        &[
            "install",
            "remove",
            "purge",
            "autoremove",
            "update",
            "upgrade",
            "full-upgrade",
            "dist-upgrade",
            "search",
            "show",
            "list",
            "edit-sources",
            "reinstall",
            "policy",
            "depends",
            "rdepends",
            "satisfy",
            "autoclean",
            "clean",
            "download",
            "source",
            "build-dep",
            "changelog",
            "moo",
            "showsrc",
            "auto-remove",
            "autopurge",
            "help",
        ],
        &["-o", "-c", "-t", "--target-release", "--option"],
    ),
    (
        "apt-get",
        &[
            "update",
            "upgrade",
            "dist-upgrade",
            "full-upgrade",
            "install",
            "reinstall",
            "remove",
            "purge",
            "autoremove",
            "auto-remove",
            "autopurge",
            "clean",
            "autoclean",
            "source",
            "build-dep",
            "check",
            "download",
            "changelog",
            "markauto",
            "unmarkauto",
            "dselect-upgrade",
            "satisfy",
            "distclean",
            "indextargets",
            "help",
            "moo",
        ],
        &["-o", "-c", "-t", "--target-release", "--option"],
    ),
    (
        "brew",
        &[
            "install",
            "uninstall",
            "remove",
            "rm",
            "reinstall",
            "upgrade",
            "update",
            "update-reset",
            "list",
            "ls",
            "search",
            "info",
            "abv",
            "home",
            "homepage",
            "outdated",
            "cleanup",
            "doctor",
            "dr",
            "services",
            "tap",
            "untap",
            "tap-info",
            "link",
            "ln",
            "unlink",
            "pin",
            "unpin",
            "deps",
            "uses",
            "leaves",
            "config",
            "edit",
            "fetch",
            "log",
            "missing",
            "options",
            "autoremove",
            "bundle",
            "commands",
            "create",
            "formulae",
            "casks",
            "shellenv",
            "--version",
            "--prefix",
            "--cache",
            "--cellar",
            "--repository",
            "--repo",
            "--env",
            "--caskroom",
            "analytics",
            "cat",
            "desc",
            "developer",
            "docs",
            "gist-logs",
            "help",
            "migrate",
            "postinstall",
            "readall",
            "tab",
            "vendor-install",
            "which-formula",
            "alias",
            "unalias",
            "completions",
            "command-not-found-init",
            "nodenv-sync",
            "pyenv-sync",
            "rbenv-sync",
            "setup-ruby",
            "style",
            "test",
            "audit",
            "livecheck",
            "bump",
            "extract",
            "irb",
            "sh",
            "ruby",
            "unbottled",
            "update-report",
            "version-install",
            "mcp-server",
            "source",
        ],
        &[],
    ),
];

fn check_flags(prog: &str, args: &[String]) -> Option<String> {
    if let Some((_, subs, global_val)) = SUBCOMMANDS.iter().find(|(n, _, _)| *n == prog) {
        let mut i = 0;
        while i < args.len() {
            let a = args[i].as_str();
            if a == "--" {
                return None;
            }
            if a.starts_with('-') {
                if prog == "brew" && subs.contains(&a) {
                    return None;
                }
                let name = a.split('=').next().unwrap_or(a);
                i += if global_val.contains(&name) && !a.contains('=') {
                    2
                } else {
                    1
                };
                continue;
            }
            if !plain_word(a) {
                return None; // $VAR, alias expansions, ...
            }
            if subs.contains(&a) {
                return None;
            }
            // `git foo` runs git-foo from PATH; docker plugins likewise.
            if (prog == "git" || prog == "docker") && on_path(&format!("{prog}-{a}")) {
                return None;
            }
            return Some(format!("`{prog} {a}`: unknown subcommand"));
        }
        return None;
    }
    if prog == "find" {
        return check_find(args);
    }
    let tool = TOOLS.iter().find(|t| t.name == prog)?;
    let mut first = true;
    let mut i = 0;
    while i < args.len() {
        let a = args[i].as_str();
        i += 1;
        if a == "--" {
            break;
        }
        // tar's old style: `tar xzf file`
        let cluster: Option<&str> = if prog == "tar"
            && first
            && !a.starts_with('-')
            && a.chars().all(|c| c.is_ascii_alphabetic())
        {
            Some(a)
        } else {
            a.strip_prefix('-')
                .filter(|s| !s.is_empty() && !s.starts_with('-'))
        };
        first = false;
        if let Some(long) = a.strip_prefix("--") {
            if long.is_empty() {
                break;
            }
            let name = long.split('=').next().unwrap_or(long);
            if !tool.long.is_empty()
                && !tool.long.contains(&name)
                && !tool
                    .long
                    .iter()
                    .any(|l| l.starts_with(name) && name.len() >= 3)
            {
                return Some(format!("`{prog} --{name}`: unknown option"));
            }
            continue;
        }
        let Some(cl) = cluster else { continue };
        if tool.numeric && cl.chars().all(|c| c.is_ascii_digit()) {
            continue;
        }
        if prog == "kill"
            && (cl
                .chars()
                .all(|c| c.is_ascii_uppercase() || c.is_ascii_digit())
                || cl.starts_with("SIG"))
        {
            continue; // -TERM, -KILL, -SIGHUP
        }
        for (k, ch) in cl.char_indices() {
            if !tool.short.contains(ch) {
                return Some(format!("`{prog} -{ch}`: unknown option"));
            }
            if tool.short_val.contains(ch) {
                if k + ch.len_utf8() == cl.len() && !(prog == "tar" && cluster == Some(a)) {
                    i += 1; // value is the next word
                }
                break;
            }
        }
    }
    None
}

/// find: options before the paths, then predicates (single dash words).
fn check_find(args: &[String]) -> Option<String> {
    const PRED_VAL: &[&str] = &[
        "name",
        "iname",
        "type",
        "xtype",
        "size",
        "mtime",
        "mmin",
        "atime",
        "amin",
        "ctime",
        "cmin",
        "newer",
        "anewer",
        "cnewer",
        "perm",
        "user",
        "group",
        "maxdepth",
        "mindepth",
        "path",
        "ipath",
        "regex",
        "iregex",
        "links",
        "inum",
        "samefile",
        "fstype",
        "used",
        "uid",
        "gid",
        "wholename",
        "iwholename",
        "lname",
        "ilname",
        "regextype",
        "fprint",
        "fprint0",
        "fls",
        "printf",
        "Btime",
        "Bmin",
        "Bnewer",
        "flags",
        "context",
        "files0-from",
        "depth",
    ];
    const PRED: &[&str] = &[
        "print",
        "print0",
        "delete",
        "empty",
        "prune",
        "quit",
        "ls",
        "true",
        "false",
        "not",
        "o",
        "a",
        "or",
        "and",
        "follow",
        "xdev",
        "mount",
        "depth",
        "daystart",
        "noleaf",
        "nouser",
        "nogroup",
        "readable",
        "writable",
        "executable",
        "ignore_readdir_race",
        "noignore_readdir_race",
        "nowarn",
        "warn",
        "help",
        "version",
        "d",
        "E",
        "x",
        "s",
        "X",
        "H",
        "L",
        "P",
        "O0",
        "O1",
        "O2",
        "O3",
        "acl",
        "Bnewer",
        "newerBt",
        "D",
    ];
    let mut i = 0;
    while i < args.len() {
        let a = args[i].as_str();
        i += 1;
        if a == "!" || a == "(" || a == ")" || a == "," {
            continue;
        }
        let Some(p) = a.strip_prefix('-') else {
            continue;
        };
        if p.is_empty() {
            continue;
        }
        if matches!(p, "exec" | "execdir" | "ok" | "okdir") {
            // the executed command runs up to ; or +
            while i < args.len() && args[i] != ";" && args[i] != "+" && args[i] != "\\;" {
                i += 1;
            }
            i += 1;
            continue;
        }
        if p.starts_with("newer") || PRED_VAL.contains(&p) {
            i += if p == "fprintf" { 2 } else { 1 };
            continue;
        }
        if p == "fprintf" {
            i += 2;
            continue;
        }
        if PRED.contains(&p) {
            continue;
        }
        return Some(format!("`find -{p}`: unknown predicate"));
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn admin_group() {
        let fit = |command: &str, os: &str| {
            let mut c = command.to_string();
            fit_group(&mut c, os);
            c
        };
        let c = "sudo usermod -aG sudo sam";
        assert_eq!(fit(c, "fedora"), "sudo usermod -aG wheel sam");
        assert_eq!(fit(c, "debian"), c);
        assert_eq!(
            fit("sudo usermod -aG docker sam", "arch"),
            "sudo usermod -aG docker sam"
        );
    }

    #[test]
    fn sudo_or_doas() {
        let fit = |command: &str, installed: &str| {
            let mut c = command.to_string();
            fit_admin(&mut c, |p| p == installed);
            c
        };
        assert_eq!(fit("doas apk add htop", "sudo"), "sudo apk add htop");
        assert_eq!(fit("doas apk add htop", "doas"), "doas apk add htop");
        assert_eq!(fit("doas apk add htop", ""), "doas apk add htop");
        assert_eq!(
            fit("sudo apt update && sudo apt upgrade", "doas"),
            "doas apt update && doas apt upgrade"
        );
        assert_eq!(fit("sudo -u www ls", "doas"), "sudo -u www ls");
        assert_eq!(fit("echo 'use sudo ls'", "doas"), "echo 'use sudo ls'");
        assert_eq!(fit("man sudo ", "doas"), "man sudo ");
    }

    fn progs(s: &str) -> Vec<String> {
        simple_commands(s)
            .unwrap()
            .iter()
            .filter_map(|w| program(w).map(|(p, _)| p.to_string()))
            .collect()
    }

    #[test]
    fn pipelines_and_lists() {
        assert_eq!(
            progs("ps aux | grep node | head -n 5"),
            ["ps", "grep", "head"]
        );
        assert_eq!(
            progs("make && ./run || echo fail; ls &"),
            ["make", "./run", "echo", "ls"]
        );
        assert_eq!(progs("lsof -ti tcp:3000 | xargs kill"), ["lsof", "kill"]);
        assert_eq!(progs("xargs -I {} rm {}"), ["rm"]);
        assert_eq!(progs("cat a |& tee log"), ["cat", "tee"]);
    }

    #[test]
    fn quotes_and_substitutions() {
        assert_eq!(progs("grep -rn 'a | b' ."), ["grep"]);
        assert_eq!(progs("echo \"x && y\""), ["echo"]);
        assert_eq!(progs("docker stop $(docker ps -q)"), ["docker", "docker"]);
        assert_eq!(progs("echo `date +%s`"), ["echo", "date"]);
        assert_eq!(
            progs("upower -i $(upower -e | grep BAT)"),
            ["upower", "upower", "grep"]
        );
        assert_eq!(
            progs("sleep $((5 * 60)) && printf '\\a'"),
            ["sleep", "printf"]
        );
        assert_eq!(progs("diff <(sort a) <(sort b)"), ["diff", "sort", "sort"]);
        assert!(simple_commands("echo 'unterminated").is_none());
    }

    #[test]
    fn prefixes() {
        assert_eq!(progs("sudo apt install htop"), ["apt"]);
        assert_eq!(progs("sudo -u postgres psql"), ["psql"]);
        assert_eq!(progs("PORT=3000 npm run dev"), ["npm"]);
        assert_eq!(progs("env -i FOO=1 BAR=2 python3 x.py"), ["python3"]);
        assert_eq!(progs("nohup ./x.sh > out.log 2>&1 &"), ["./x.sh"]);
        assert_eq!(progs("timeout 60 ./x.sh"), ["./x.sh"]);
        assert_eq!(progs("nice -n 10 make"), ["make"]);
        assert_eq!(progs("time ls"), ["ls"]);
        assert_eq!(progs("watch -n 2 df -h"), ["df"]);
        assert!(progs("sudo -v").is_empty());
    }

    #[test]
    fn redirections() {
        assert_eq!(progs("ls > files.txt"), ["ls"]);
        assert_eq!(progs("sort < in.txt > out.txt"), ["sort"]);
        assert_eq!(progs("cmd 2>/dev/null"), ["cmd"]);
        assert_eq!(progs("column -s, -t < data.csv"), ["column"]);
        assert_eq!(progs("echo hi &> log"), ["echo"]);
    }

    #[test]
    fn compound_and_builtins() {
        assert_eq!(
            progs("for f in *.jpg; do convert \"$f\" x.png; done"),
            ["convert"]
        );
        assert_eq!(
            progs("while true; do clear; df -h; sleep 2; done"),
            ["true", "clear", "df", "sleep"]
        );
        assert_eq!(progs("if [ -f x ]; then cat x; fi"), ["[", "cat"]);
        assert_eq!(progs("(cd src && make)"), ["cd", "make"]);
        assert_eq!(progs("{ ls; pwd; }"), ["ls", "pwd"]);
        assert!(simple_commands("case $x in a) ls;; esac").is_none());
        for b in [
            "cd", "export", "source", ".", "alias", "history", "kill", "echo", "print", "setopt",
            "nvm",
        ] {
            assert!(is_builtin(b), "{b}");
        }
    }

    fn warn(cmd: &str) -> Vec<String> {
        check(
            cmd,
            &Options {
                path: false,
                shell: None,
            },
        )
        .warnings
    }

    #[test]
    fn flag_tables_accept_common_commands() {
        for c in [
            "ls -lhS",
            "ls -la --color=auto",
            "ls -1",
            "ls -lt ~/Downloads | head -n 10",
            "grep -rn --include='*.py' TODO .",
            "grep -C 3 -n x f",
            "grep -i -E 'a|b' f",
            "grep -5 x f",
            "find . -type f -mtime +7 -delete",
            "find . -name node_modules -type d -prune -exec rm -rf {} +",
            "find ~ -type f -size +500M 2>/dev/null",
            "find . -type f -exec basename {} \\; | sort | uniq -d",
            "find -L . -newermt 2024-01-01",
            "tar -xzf a.tgz -C out",
            "tar xzf a.tgz",
            "tar -czf b.tar.gz dir",
            "tar --strip-components=1 -xf a.tar",
            "ps aux --sort=-%mem | head -n 10",
            "ps -eo pid,comm",
            "ps -ef --forest",
            "ps axo rss,comm",
            "kill -9 1234",
            "kill -TERM 1",
            "kill -s HUP 1",
            "lsof -i :3000",
            "lsof -iTCP -sTCP:LISTEN -n -P",
            "lsof -ti tcp:3000",
            "ss -tulpn",
            "ss -ltnp 'sport = :3000'",
            "du -sh * | sort -rh",
            "du -d 1 -h",
            "du --max-depth=1",
            "df -h /",
            "df -i",
            "tail -f app.log",
            "head -n 1 x",
            "tail -n +2 x",
            "head -20 x",
            "git status",
            "git -C repo log --oneline -n 5",
            "git stash pop",
            "git push -u origin HEAD",
            "docker compose up -d",
            "docker ps -a",
            "docker --context x ps",
            "systemctl list-units --type=service --state=running",
            "sudo systemctl restart nginx",
            "systemctl --user status foo",
            "sudo apt install htop",
            "apt list --installed",
            "sudo apt-get install -y curl",
            "brew install wget",
            "brew --prefix",
            "brew services list",
        ] {
            assert_eq!(warn(c), Vec::<String>::new(), "{c}");
        }
    }

    #[test]
    fn flag_tables_reject_invented_options() {
        assert!(warn("ls --sizes")[0].contains("ls --sizes"));
        assert!(warn("grep -Y x f")[0].contains("grep -Y"));
        assert!(warn("find . -older 7")[0].contains("find -older"));
        assert!(warn("find . -type f -modified -7")[0].contains("-modified"));
        assert!(warn("git stats")[0].contains("git stats"));
        assert!(warn("docker containers")[0].contains("docker containers"));
        assert!(warn("systemctl started nginx")[0].contains("systemctl started"));
        assert!(warn("sudo apt get install x")[0].contains("apt get"));
        assert!(warn("brew installs x")[0].contains("brew installs"));
        assert!(warn("du -y .")[0].contains("du -y"));
        assert!(warn("ps aux --mem")[0].contains("ps --mem"));
    }

    #[test]
    fn path_check() {
        let o = Options {
            path: true,
            shell: None,
        };
        assert!(check("ls -la | grep x", &o).warnings.is_empty());
        assert!(
            check(
                "cd /tmp && export X=1 && source ~/.bashrc && alias ll='ls -l'",
                &o
            )
            .warnings
            .is_empty()
        );
        let w = check("frobnicate-xyz --all | sort", &o).warnings;
        assert_eq!(w, ["`frobnicate-xyz` not found on this system"]);
        assert!(check("sudo frobnicate-xyz", &o).warnings[0].contains("frobnicate-xyz"));
        assert!(
            check("./deploy.sh && $EDITOR x", &o).warnings.is_empty(),
            "paths and variables are not looked up"
        );
        assert_eq!(
            check("frobnicate-xyz | frobnicate-xyz", &o).warnings.len(),
            1
        );
    }

    #[test]
    fn syntax_check() {
        if find_in_path("bash").is_none() {
            return;
        }
        let o = Options {
            path: false,
            shell: Some("bash"),
        };
        assert!(
            check("for f in *; do echo \"$f\"; done", &o)
                .warnings
                .is_empty()
        );
        let w = check("for f in *; do echo $f", &o).warnings;
        assert_eq!(w.len(), 1, "{w:?}");
        assert!(w[0].starts_with("bash reports a syntax error"), "{w:?}");
        assert!(!check("echo (", &o).warnings.is_empty());
    }

    #[test]
    fn fast() {
        let o = Options {
            path: true,
            shell: find_in_path("bash").map(|_| "bash"),
        };
        let t0 = Instant::now();
        let r = check(
            "ps aux --sort=-%mem | head -n 10 && git status && docker ps -a",
            &o,
        );
        let el = t0.elapsed();
        eprintln!("check took {el:?}: {r:?}");
        assert!(el < Duration::from_millis(200), "{el:?}");
    }
}
