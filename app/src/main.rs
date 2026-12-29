mod check;
mod client;
mod config;
mod daemon;
mod detect;
mod engine;
mod guard;
mod hooks;
mod lookup;
mod lookup_norm;
mod models;
mod prompt;
mod protocol;
mod size;

use clap::{CommandFactory, Parser, Subcommand};
use protocol::{Request, Response};
use std::io::{IsTerminal, Write};
use std::process::ExitCode;
use std::time::Duration;

const AFTER_HELP: &str = "\
Examples:
  shelp what is my ip address
  shelp kill the process on port 3000
  shelp -- status            (ask about \"status\" instead of running the subcommand)

Shell integration (puts the command on your next prompt, never runs it):
  bash: eval \"$(shelp init bash)\"   in ~/.bashrc
  zsh:  eval \"$(shelp init zsh)\"    in ~/.zshrc

Common requests are answered from a built-in table of verified commands without
loading the model (--no-lookup, or `lookup = false` in the config, always asks the model).

Config: ~/.config/shelp/config.toml (model, idle_timeout, os, shell, lookup).
Env: SHELP_MODEL, SHELP_IDLE_TIMEOUT, SHELP_MODEL_DIR, NO_COLOR.

Answers come from an AI model and can be wrong. Read a command before you run it:
https://github.com/Kanai2003/shelp/blob/main/DISCLAIMER.md";

/// Turn a plain-English request into one shell command, using a small local model.
#[derive(Parser, Debug)]
#[command(name = "shelp", version, after_help = AFTER_HELP, args_conflicts_with_subcommands = true, disable_help_subcommand = true)]
struct Cli {
    #[command(subcommand)]
    cmd: Option<Cmd>,

    /// What you want to do, in plain English.
    #[arg(value_name = "REQUEST")]
    request: Vec<String>,

    /// Model: g270-v4 (default), s135, g270-v2 or g270.
    #[arg(long, short = 'm')]
    model: Option<String>,
    /// Target system: debian, arch, fedora, opensuse, alpine, linux or macos (default: this machine).
    #[arg(long)]
    os: Option<String>,
    /// Target shell: bash, zsh or ash (default: detected).
    #[arg(long, overrides_with = "shell")] // the shell hook passes one too; the last wins
    shell: Option<String>,
    /// Print the answer as JSON.
    #[arg(long, conflicts_with_all = ["raw", "hook"])]
    json: bool,
    /// Print the model's raw text.
    #[arg(long, conflicts_with = "hook")]
    raw: bool,
    /// For shell hooks: full card (command included) on stderr, only the command on stdout.
    #[arg(long)]
    hook: bool,
    /// Always ask the model (skip the built-in table of verified commands).
    #[arg(long)]
    no_lookup: bool,
}

#[derive(Subcommand, Debug)]
enum Cmd {
    /// Print the shell integration script (bash or zsh).
    Init { shell: String },
    /// Run the model daemon in the foreground (normally started automatically).
    Daemon {
        /// Unload the model and exit after this many idle seconds.
        #[arg(long, value_name = "SECS")]
        idle_timeout: Option<u64>,
    },
    /// Show whether the daemon is running and which model it has loaded.
    Status,
    /// Stop the daemon (frees the model's memory).
    Stop,
    /// List the models and where they are installed.
    Models,
}

/// Longest request in bytes; the model has room for much less.
const MAX_REQUEST: usize = 8 * 1024;
pub const TOO_LONG: &str = "the request is too long; describe the task in a sentence or two";

const SUBCOMMANDS: &[&str] = &["init", "daemon", "status", "stop", "models"];
/// Marks a first request word that equals a subcommand name, so clap keeps it positional.
const LITERAL: char = '\u{1}';

/// Whether `arg` (followed by `next`) is one of shelp's own options after the request has begun.
fn is_own_option(arg: &str, next: Option<&String>) -> bool {
    match arg {
        "--json" | "--raw" | "--hook" | "--no-lookup" | "--help" | "--version" => true,
        "--os" | "--shell" | "--model" => next.is_some(),
        "-m" => next.is_some_and(|n| models::lookup(n).is_some()), // not `git commit -m fix`
        _ => ["--model=", "--os=", "--shell="]
            .iter()
            .any(|p| arg.starts_with(p)),
    }
}

/// `shelp stop the nginx container` is a request, not `shelp stop`: when a subcommand
/// name is followed by words it does not take, protect it from clap. The same goes for
/// options in the request that are not shelp's: `shelp what does ls -l do`.
fn protect_request_words(mut args: Vec<String>) -> Vec<String> {
    let mut i = 1;
    while i < args.len() {
        let a = &args[i];
        if a == "--" {
            return args;
        }
        if a.starts_with('-') {
            let takes_value = matches!(a.as_str(), "--model" | "-m" | "--os" | "--shell");
            i += if takes_value { 2 } else { 1 };
            continue;
        }
        break;
    }
    if i >= args.len() {
        return args;
    }
    if !SUBCOMMANDS.contains(&args[i].as_str()) {
        return protect_foreign_options(args, i + 1);
    }
    let rest = &args[i + 1..];
    let mut words = 0;
    let mut skip = false;
    for r in rest {
        if skip {
            skip = false;
        } else if r == "--idle-timeout" {
            skip = true;
        } else if !r.starts_with('-') {
            words += 1;
        }
    }
    let allowed = if args[i] == "init" { 1 } else { 0 };
    if words > allowed {
        args[i] = format!("{LITERAL}{}", args[i]);
        return protect_foreign_options(args, i + 1);
    }
    args
}

fn protect_foreign_options(mut args: Vec<String>, from: usize) -> Vec<String> {
    let mut i = from;
    while i < args.len() && args[i] != "--" {
        if args[i].starts_with('-') {
            if is_own_option(&args[i], args.get(i + 1)) {
                if matches!(args[i].as_str(), "--model" | "-m" | "--os" | "--shell") {
                    i += 1;
                }
            } else {
                args[i] = format!("{LITERAL}{}", args[i]);
            }
        }
        i += 1;
    }
    args
}

fn main() -> ExitCode {
    // Die quietly on a closed pipe (`shelp models | head`) like other Unix tools, instead of panicking.
    unsafe { libc::signal(libc::SIGPIPE, libc::SIG_DFL) };
    let args = protect_request_words(std::env::args().collect());
    let cli = Cli::parse_from(args);
    match run(cli) {
        Ok(code) => code,
        Err(e) => {
            eprintln!("shelp: {e:#}");
            ExitCode::from(1)
        }
    }
}

fn run(cli: Cli) -> anyhow::Result<ExitCode> {
    match cli.cmd {
        Some(Cmd::Init { shell }) => {
            let script = hooks::script(&shell)
                .ok_or_else(|| anyhow::anyhow!("unknown shell {shell:?} (supported: bash, zsh)"))?;
            print!("{script}");
            Ok(ExitCode::SUCCESS)
        }
        Some(Cmd::Daemon { idle_timeout }) => {
            let cfg = config::load()?;
            let idle_timeout = match idle_timeout {
                Some(s) => Duration::from_secs(s),
                None => resolve_idle_timeout(&cfg)?,
            };
            daemon::run(daemon::DaemonOptions { idle_timeout })?;
            Ok(ExitCode::SUCCESS)
        }
        Some(Cmd::Status) => status(),
        Some(Cmd::Stop) => stop(),
        Some(Cmd::Models) => {
            print_models();
            Ok(ExitCode::SUCCESS)
        }
        None => ask(cli),
    }
}

fn resolve_idle_timeout(cfg: &config::Config) -> anyhow::Result<Duration> {
    if let Ok(v) = std::env::var("SHELP_IDLE_TIMEOUT")
        && !v.trim().is_empty()
    {
        let secs: u64 = v.trim().parse().map_err(|_| {
            anyhow::anyhow!("SHELP_IDLE_TIMEOUT must be a number of seconds, got {v:?}")
        })?;
        return Ok(Duration::from_secs(secs));
    }
    Ok(cfg
        .idle_timeout
        .map(Duration::from_secs)
        .unwrap_or(daemon::DEFAULT_IDLE_TIMEOUT))
}

fn resolve_model(
    flag: Option<String>,
    cfg: &config::Config,
) -> anyhow::Result<&'static models::ModelInfo> {
    let Some(name) = flag
        .or_else(|| {
            std::env::var("SHELP_MODEL")
                .ok()
                .filter(|s| !s.trim().is_empty())
        })
        .or_else(|| cfg.model.clone())
    else {
        return Ok(models::default_model());
    };
    models::lookup(&name).ok_or_else(|| {
        let keys: Vec<&str> = models::MODELS.iter().map(|m| m.key).collect();
        anyhow::anyhow!("unknown model {name:?} (available: {})", keys.join(", "))
    })
}

fn ask(cli: Cli) -> anyhow::Result<ExitCode> {
    let request = cli
        .request
        .iter()
        .map(|w| w.strip_prefix(LITERAL).unwrap_or(w))
        .collect::<Vec<_>>()
        .join(" ")
        .trim()
        .to_string();
    if request.is_empty() {
        let mut cmd = Cli::command();
        if cli.hook {
            eprint!("{}", cmd.render_help());
            return Ok(ExitCode::from(2));
        }
        print!("{}", cmd.render_help());
        return Ok(ExitCode::SUCCESS);
    }

    if request.len() > MAX_REQUEST {
        anyhow::bail!("{TOO_LONG}");
    }

    let cfg = config::load()?;
    let model = resolve_model(cli.model, &cfg)?;
    let os = match cli.os.or(cfg.os.clone()) {
        Some(o) => detect::normalize_os(&o)
            .ok_or_else(|| anyhow::anyhow!("unknown os {o:?} (supported: {})", detect::OS_NAMES))?,
        None => detect::os(),
    };
    let shell = match cli.shell.or(cfg.shell.clone()) {
        Some(s) => detect::normalize_shell(&s)
            .ok_or_else(|| anyhow::anyhow!("unknown shell {s:?} (supported: bash, zsh, ash)"))?,
        None => detect::shell(os),
    };
    let idle_timeout = resolve_idle_timeout(&cfg)?;

    let use_lookup = !cli.no_lookup && cfg.lookup.unwrap_or(true);
    let hit = if use_lookup {
        lookup::find(os, &request)?
    } else {
        None
    };
    let mut resp = match hit {
        Some(h) => Response {
            ok: true,
            raw: format!(
                "command: {}\nsafety: {}\nexplanation: {}",
                h.command, h.safety, h.explanation
            ),
            command: h.command,
            safety: h.safety,
            explanation: h.explanation,
            source: "lookup".to_string(),
            lookup_id: h.id,
            confidence: "high".to_string(),
            ..Default::default()
        },
        None => {
            let (os, shell) = model.names(os, shell);
            let req = Request::Ask {
                model: model.key.to_string(),
                os: os.to_string(),
                shell: shell.to_string(),
                request: request.clone(),
            };
            let mut r = client::send(&req, true, idle_timeout)?;
            if !r.ok {
                anyhow::bail!(
                    "{}",
                    if r.error.is_empty() {
                        "the daemon returned an error"
                    } else {
                        &r.error
                    }
                );
            }
            if r.source.is_empty() {
                r.source = "model".to_string(); // older daemon
            }
            r
        }
    };
    // Before the guard and the checks, so that they see the command as it will be shown.
    let size_warning = if resp.source == "model" {
        size::correct(&request, os, &mut resp.command, &mut resp.explanation)
    } else {
        None
    };
    if resp.source == "model" {
        check::fit_group(&mut resp.command, os);
    }
    if resp.source == "model" && os == detect::os() {
        check::fit_admin(&mut resp.command, check::on_path);
    }
    guard::apply(&mut resp);
    let gives_command = !resp.command.is_empty() && resp.safety != "blocked";
    if resp.source == "model" && gives_command {
        let mut report = check::check(
            &resp.command,
            &check::Options {
                path: os == detect::os(),
                shell: Some(shell),
            },
        );
        report.warnings.extend(size_warning);
        resp.confidence = report.confidence().to_string();
        resp.warnings = report.warnings;
        if let Some(alert) = guard::unasked_delete(&request, &resp.command) {
            resp.alert = alert;
            resp.confidence = "low".to_string();
        }
    } else if resp.confidence.is_empty() {
        resp.confidence = "high".to_string();
    }

    if cli.json {
        println!("{}", serde_json::to_string(&resp)?);
    } else if cli.raw {
        println!("{}", resp.raw.trim_end());
    } else if cli.hook {
        // The whole card goes to the terminal (stderr), command included, so it stays visible after the
        // prompt line is cleared; stdout carries only the command, which the shell hook puts on the prompt.
        print_card(
            &mut std::io::stderr(),
            &resp,
            std::io::stderr().is_terminal() && color_allowed(),
        );
        if gives_command {
            println!("{}", resp.command);
        }
    } else {
        let tty = std::io::stdout().is_terminal();
        print_card(&mut std::io::stdout(), &resp, tty && color_allowed());
    }
    Ok(if gives_command {
        ExitCode::SUCCESS
    } else {
        ExitCode::from(2)
    })
}

fn color_allowed() -> bool {
    std::env::var_os("NO_COLOR").is_none_or(|v| v.is_empty())
}

/// The answer card: the command (not for blocked answers), then `safety · explanation`.
/// Same card in plain and `--hook` mode, so the command stays readable after the prompt line is cleared.
fn print_card(w: &mut dyn Write, r: &Response, color: bool) {
    let paint = |code: &str, s: &str| {
        if color {
            format!("\x1b[{code}m{s}\x1b[0m")
        } else {
            s.to_string()
        }
    };
    let label_color = match r.safety.as_str() {
        "safe" => "32",
        "confirm" => "33",
        _ => "31",
    };
    let _ = if r.command.is_empty() {
        writeln!(w, "{}", r.explanation)
    } else {
        if r.safety != "blocked" {
            let _ = writeln!(w, "{}", paint("1", &r.command));
        }
        let note = match r.safety.as_str() {
            "confirm" => " Review before running.",
            "blocked" => " shelp will not suggest running this.",
            _ => "",
        };
        let _ = writeln!(
            w,
            "{} · {}{}",
            paint(label_color, &r.safety),
            r.explanation,
            note
        );
        // An alert says enough; without other warnings there is no second line.
        if r.confidence == "low"
            && r.safety != "blocked"
            && (r.alert.is_empty() || !r.warnings.is_empty())
        {
            let why = if r.warnings.is_empty() {
                "please check the command".to_string()
            } else {
                r.warnings.join("; ")
            };
            let _ = writeln!(
                w,
                "{}",
                paint("2", &format!("\u{26a0} low confidence: {why}"))
            );
        }
        // Last, so that it stands right above the prompt line with the command.
        if !r.alert.is_empty() {
            let _ = writeln!(
                w,
                "{}",
                paint("1;31", &format!("\u{26a0} CAREFUL: {}", r.alert))
            );
        }
        Ok(())
    };
}

fn status() -> anyhow::Result<ExitCode> {
    let sock = protocol::socket_path();
    let resp = if sock.exists() {
        client::send(&Request::Status, false, Duration::ZERO).ok()
    } else {
        None
    };
    match resp {
        Some(r) if r.ok => {
            println!(
                "shelp daemon running (pid {}, version {})",
                r.pid, r.version
            );
            println!(
                "  model:        {}",
                if r.loaded.is_empty() {
                    "none loaded"
                } else {
                    &r.loaded
                }
            );
            println!("  idle timeout: {} s", r.idle_timeout_s);
            println!("  socket:       {}", sock.display());
        }
        _ => println!("shelp daemon not running"),
    }
    Ok(ExitCode::SUCCESS)
}

fn stop() -> anyhow::Result<ExitCode> {
    if !protocol::socket_path().exists() {
        println!("shelp daemon not running");
        return Ok(ExitCode::SUCCESS);
    }
    match client::send(&Request::Stop, false, Duration::ZERO) {
        Ok(r) if r.ok => println!("shelp daemon stopped"),
        Ok(r) => anyhow::bail!("stop failed: {}", r.error),
        Err(_) => println!("shelp daemon not running"),
    }
    Ok(ExitCode::SUCCESS)
}

fn print_models() {
    for m in models::MODELS {
        let default = if m.key == models::DEFAULT_MODEL {
            " (default)"
        } else {
            ""
        };
        println!("{}  {}{}", m.key, m.name, default);
        match models::find(m) {
            Some(p) => println!("  installed:  {}", p.display()),
            None => println!("  installed:  not installed ({})", m.file),
        }
        println!("  base model: {}", m.base_model);
        println!("  license:    {}", m.license);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn v(s: &str) -> Vec<String> {
        std::iter::once("shelp")
            .chain(s.split_whitespace())
            .map(String::from)
            .collect()
    }

    fn parse(s: &str) -> Cli {
        Cli::try_parse_from(protect_request_words(v(s))).unwrap()
    }

    #[test]
    fn free_text() {
        let c = parse("what is my ip");
        assert!(c.cmd.is_none());
        assert_eq!(c.request, ["what", "is", "my", "ip"]);
    }

    #[test]
    fn subcommands() {
        assert!(matches!(parse("status").cmd, Some(Cmd::Status)));
        assert!(matches!(parse("stop").cmd, Some(Cmd::Stop)));
        assert!(matches!(parse("models").cmd, Some(Cmd::Models)));
        assert!(matches!(parse("init bash").cmd, Some(Cmd::Init { .. })));
        assert!(matches!(
            parse("daemon --idle-timeout 5").cmd,
            Some(Cmd::Daemon {
                idle_timeout: Some(5)
            })
        ));
    }

    #[test]
    fn subcommand_words_as_requests() {
        let c = parse("-- status");
        assert!(c.cmd.is_none());
        assert_eq!(c.request, ["status"]);
        let c = parse("stop the nginx container --json");
        assert!(c.cmd.is_none() && c.json);
        assert_eq!(c.request[0].strip_prefix(LITERAL), Some("stop"));
        assert!(parse("help me find big files").cmd.is_none());
        let c = parse("--model s135 init a git repo");
        assert!(c.cmd.is_none());
        assert_eq!(c.model.as_deref(), Some("s135"));
    }

    #[test]
    fn options_inside_the_request() {
        let words = |c: &Cli| {
            let w: Vec<&str> = c
                .request
                .iter()
                .map(|w| w.trim_start_matches(LITERAL))
                .collect();
            w.join(" ")
        };
        let c = parse("what does ls -la do");
        assert_eq!(c.request.len(), 5);
        assert_eq!(words(&c), "what does ls -la do");
        assert_eq!(
            words(&parse("explain grep --color -h")),
            "explain grep --color -h"
        );
        let c = parse("explain git commit -m fix --json");
        assert!(c.json && c.model.is_none());
        assert_eq!(words(&c), "explain git commit -m fix");
        let c = parse("show disk usage -m s135 --no-lookup");
        assert!(c.no_lookup && c.model.as_deref() == Some("s135"));
        assert_eq!(words(&c), "show disk usage");
        let c = parse("stop the web container -f");
        assert_eq!(words(&c), "stop the web container -f");
        // a typo in front of the request is still reported
        assert!(Cli::try_parse_from(protect_request_words(v("--jsn list files"))).is_err());
    }

    #[test]
    fn last_shell_wins() {
        let c = parse("--hook --shell bash --shell zsh list files");
        assert_eq!(c.shell.as_deref(), Some("zsh"));
    }

    #[test]
    fn flags_mixed_with_words() {
        let c = parse("--hook --shell bash kill the process on port 3000");
        assert!(c.hook);
        assert_eq!(c.shell.as_deref(), Some("bash"));
        assert_eq!(c.request.join(" "), "kill the process on port 3000");
    }

    #[test]
    fn card_text() {
        let r = Response {
            ok: true,
            command: "fuser -k 3000/tcp".into(),
            safety: "confirm".into(),
            explanation: "Stops it.".into(),
            ..Default::default()
        };
        let mut out = Vec::new();
        print_card(&mut out, &r, false);
        assert_eq!(
            String::from_utf8(out).unwrap(),
            "fuser -k 3000/tcp\nconfirm · Stops it. Review before running.\n"
        );
        let r = Response {
            ok: true,
            safety: "blocked".into(),
            explanation: "I am shelp.".into(),
            ..Default::default()
        };
        let mut out = Vec::new();
        print_card(&mut out, &r, true);
        assert_eq!(String::from_utf8(out).unwrap(), "I am shelp.\n");
        let r = Response {
            ok: true,
            command: "frob -x".into(),
            safety: "safe".into(),
            explanation: "Frobs.".into(),
            confidence: "low".into(),
            warnings: vec!["`frob` not found on this system".into()],
            ..Default::default()
        };
        let mut out = Vec::new();
        print_card(&mut out, &r, false);
        assert_eq!(
            String::from_utf8(out).unwrap(),
            "frob -x\nsafe · Frobs.\n\u{26a0} low confidence: `frob` not found on this system\n"
        );
        let del = Response {
            command: "find . -delete".into(),
            safety: "confirm".into(),
            alert: "You asked to find something.".into(),
            warnings: vec![],
            ..r.clone()
        };
        let mut out = Vec::new();
        print_card(&mut out, &del, false);
        assert_eq!(
            String::from_utf8(out).unwrap(),
            "find . -delete\nconfirm · Frobs. Review before running.\n\u{26a0} CAREFUL: You asked to find something.\n"
        );
        let mut out = Vec::new();
        print_card(&mut out, &r, true);
        let colored = String::from_utf8(out).unwrap();
        assert!(
            colored.starts_with("\x1b[1mfrob -x\x1b[0m\n"),
            "{colored:?}"
        );
        assert!(
            colored.ends_with(
                "\x1b[2m\u{26a0} low confidence: `frob` not found on this system\x1b[0m\n"
            )
        );
    }

    #[test]
    fn no_lookup_flag() {
        let c = parse("--no-lookup list files");
        assert!(c.no_lookup);
        assert_eq!(c.request, ["list", "files"]);
    }
}
