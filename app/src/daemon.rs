//! Warm daemon: keeps one model loaded and answers requests over a Unix socket.
use crate::engine::{self, Engine};
use crate::models;
use crate::prompt;
use crate::protocol::{self, Request, Response};
use std::fs::{self, File, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::os::fd::AsRawFd;
use std::os::unix::fs::{MetadataExt, PermissionsExt};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

pub const DEFAULT_IDLE_TIMEOUT: Duration = Duration::from_secs(300);

/// Tokens generated per answer at most.
pub const MAX_TOKENS: usize = 200; // v2 answers can carry up to 3 `alt:` lines
/// Longest request line accepted.
const MAX_REQUEST_BYTES: u64 = 64 * 1024;

pub struct DaemonOptions {
    /// Unload the model and exit after this long with no requests.
    pub idle_timeout: Duration,
}

/// Create the runtime dir (mode 0700) if needed and return it.
pub fn ensure_runtime_dir() -> anyhow::Result<PathBuf> {
    let dir = protocol::runtime_dir();
    fs::create_dir_all(&dir)?;
    let meta = fs::metadata(&dir)?;
    if meta.uid() != unsafe { libc::getuid() } {
        anyhow::bail!("{} is not owned by the current user", dir.display());
    }
    if meta.permissions().mode() & 0o777 != 0o700 {
        fs::set_permissions(&dir, fs::Permissions::from_mode(0o700))?;
    }
    Ok(dir)
}

/// Listen on protocol::socket_path() until idle timeout or a Stop request.
pub fn run(opts: DaemonOptions) -> anyhow::Result<()> {
    let dir = ensure_runtime_dir()?;
    let sock = protocol::socket_path();

    // One daemon per runtime dir: hold an exclusive lock for our whole lifetime.
    let lock = OpenOptions::new()
        .create(true)
        .truncate(false)
        .write(true)
        .open(dir.join("daemon.lock"))?;
    if unsafe { libc::flock(lock.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } != 0 {
        return Ok(()); // another daemon is running or starting
    }
    if sock.exists() {
        if UnixStream::connect(&sock).is_ok() {
            return Ok(()); // someone is serving (should not happen while we hold the lock)
        }
        fs::remove_file(&sock)?; // stale
    }
    let listener = UnixListener::bind(&sock)?;
    fs::set_permissions(&sock, fs::Permissions::from_mode(0o600))?;
    let ino = fs::metadata(&sock)?.ino();
    let _cleanup = SocketCleanup {
        path: sock.clone(),
        ino,
    };
    let _ = fs::write(dir.join("daemon.pid"), format!("{}\n", std::process::id()));

    let mut daemon = Daemon {
        engine: None,
        idle_timeout: opts.idle_timeout,
    };
    let mut last = Instant::now();
    loop {
        let remaining = opts.idle_timeout.saturating_sub(last.elapsed());
        if remaining.is_zero() {
            break;
        }
        if !wait_readable(&listener, remaining)? {
            continue; // timed out; loop re-checks idle
        }
        let stream = match listener.accept() {
            Ok((s, _)) => s,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => continue,
            Err(e) => return Err(e.into()),
        };
        let stop = daemon.serve(stream);
        last = Instant::now();
        if stop {
            break;
        }
    }
    drop(daemon); // unload model
    let _ = fs::remove_file(dir.join("daemon.pid"));
    Ok(())
}

/// Removes the socket on exit if it is still ours.
struct SocketCleanup {
    path: PathBuf,
    ino: u64,
}

impl Drop for SocketCleanup {
    fn drop(&mut self) {
        if fs::metadata(&self.path)
            .map(|m| m.ino() == self.ino)
            .unwrap_or(false)
        {
            let _ = fs::remove_file(&self.path);
        }
    }
}

/// poll(2) the listener; true if a connection is waiting.
fn wait_readable(listener: &UnixListener, timeout: Duration) -> anyhow::Result<bool> {
    let mut pfd = libc::pollfd {
        fd: listener.as_raw_fd(),
        events: libc::POLLIN,
        revents: 0,
    };
    let ms = timeout.as_millis().clamp(1, 60_000) as libc::c_int;
    let r = unsafe { libc::poll(&mut pfd, 1, ms) };
    if r < 0 {
        let e = std::io::Error::last_os_error();
        if e.kind() == std::io::ErrorKind::Interrupted {
            return Ok(false);
        }
        return Err(e.into());
    }
    Ok(r > 0)
}

struct Daemon {
    engine: Option<Box<dyn Engine>>,
    idle_timeout: Duration,
}

impl Daemon {
    /// Handle one connection. Returns true on Stop.
    fn serve(&mut self, stream: UnixStream) -> bool {
        let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
        let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));
        let mut line = String::new();
        let read = match stream.try_clone() {
            Ok(s) => BufReader::new(s.take(MAX_REQUEST_BYTES)).read_line(&mut line),
            Err(e) => Err(e),
        };
        let (resp, stop) = match read {
            Ok(0) => return false,
            Ok(_) => match serde_json::from_str::<Request>(line.trim_end()) {
                Ok(req) => self.handle(req),
                Err(e) => (Response::err(format!("bad request: {e}")), false),
            },
            Err(e) => (Response::err(format!("read error: {e}")), false),
        };
        let mut stream = stream;
        if let Ok(mut s) = serde_json::to_string(&resp) {
            s.push('\n');
            let _ = stream.write_all(s.as_bytes());
            let _ = stream.flush();
        }
        stop
    }

    fn handle(&mut self, req: Request) -> (Response, bool) {
        match req {
            Request::Status => {
                let resp = Response {
                    ok: true,
                    version: env!("CARGO_PKG_VERSION").to_string(),
                    pid: std::process::id(),
                    loaded: self
                        .engine
                        .as_ref()
                        .map(|e| e.model().name.to_string())
                        .unwrap_or_default(),
                    idle_timeout_s: self.idle_timeout.as_secs(),
                    ..Default::default()
                };
                (resp, false)
            }
            Request::Stop => {
                self.engine = None;
                (
                    Response {
                        ok: true,
                        pid: std::process::id(),
                        ..Default::default()
                    },
                    true,
                )
            }
            Request::Ask {
                model,
                os,
                shell,
                request,
            } => (self.ask(&model, &os, &shell, &request), false),
        }
    }

    fn ask(&mut self, model: &str, os: &str, shell: &str, request: &str) -> Response {
        let Some(info) = models::lookup(model) else {
            let known: Vec<_> = models::MODELS.iter().map(|m| m.key).collect();
            return Response::err(format!(
                "unknown model {model:?} (known: {})",
                known.join(", ")
            ));
        };
        let mut load_ms = 0;
        if self
            .engine
            .as_ref()
            .is_some_and(|e| e.model().key != info.key)
        {
            self.engine = None; // free the old model before loading the new one
        }
        if self.engine.is_none() {
            let Some(path) = models::find(info) else {
                return Response::err(models::install_hint(info));
            };
            match engine::load(info, &path) {
                Ok((e, ms)) => {
                    self.engine = Some(e);
                    load_ms = ms;
                }
                Err(e) => {
                    return Response::err(format!("failed to load {}: {e:#}", path.display()));
                }
            }
        }
        let eng = self.engine.as_mut().expect("engine loaded");
        let text = prompt::render(info.chat_format, info.style, os, shell, request);
        match eng.generate(&text, MAX_TOKENS) {
            Ok(g) => {
                if std::env::var_os("SHELP_DEBUG").is_some() {
                    eprintln!(
                        "shelp daemon: {} prompt={} tokens load={}ms gen={}ms raw={:?}",
                        info.name, g.prompt_tokens, load_ms, g.gen_ms, g.text
                    );
                }
                let a = prompt::parse_answer(&g.text);
                if g.cut && a.safety.is_empty() {
                    // Half a command can do something else than the whole one.
                    return Response::err(
                        "the model did not finish its answer; try asking in other words",
                    );
                }
                Response {
                    ok: true,
                    command: a.command,
                    safety: a.safety,
                    explanation: a.explanation,
                    raw: g.text,
                    model: info.name.to_string(),
                    load_ms,
                    gen_ms: g.gen_ms,
                    source: "model".to_string(),
                    ..Default::default()
                }
            }
            Err(e) => Response::err(format!("{e:#}")),
        }
    }
}

/// Log file the autostarted daemon writes to.
pub fn log_path(dir: &Path) -> PathBuf {
    dir.join("daemon.log")
}

/// Keep the log from growing forever: start over past this size.
pub(crate) fn open_log(dir: &Path) -> std::io::Result<File> {
    let path = log_path(dir);
    let big = fs::metadata(&path)
        .map(|m| m.len() > 1 << 20)
        .unwrap_or(false);
    let mut o = OpenOptions::new();
    o.create(true);
    if big {
        o.write(true).truncate(true);
    } else {
        o.append(true);
    }
    let f = o.open(&path)?;
    let _ = fs::set_permissions(&path, fs::Permissions::from_mode(0o600));
    Ok(f)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::client;
    use crate::engine::tests::{ENV_LOCK, test_model_dir};

    fn tmp_runtime(tag: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("shelp-rt-{tag}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        d
    }

    fn wait_socket(sock: &Path) {
        let t0 = Instant::now();
        while UnixStream::connect(sock).is_err() {
            assert!(
                t0.elapsed() < Duration::from_secs(5),
                "daemon did not start"
            );
            std::thread::sleep(Duration::from_millis(10));
        }
    }

    #[test]
    fn idle_exit_and_status_stop() {
        let _g = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let rt = tmp_runtime("idle");
        unsafe { std::env::set_var("SHELP_RUNTIME_DIR", &rt) };
        let sock = protocol::socket_path();

        // 1. Idle exit after ~1 s with no requests.
        let t0 = Instant::now();
        let h = std::thread::spawn(|| {
            run(DaemonOptions {
                idle_timeout: Duration::from_secs(1),
            })
        });
        wait_socket(&sock);
        let mode = fs::metadata(&rt).unwrap().permissions().mode() & 0o777;
        assert_eq!(mode, 0o700);
        let mode = fs::metadata(&sock).unwrap().permissions().mode() & 0o777;
        assert_eq!(mode, 0o600);
        // A second daemon exits immediately.
        run(DaemonOptions {
            idle_timeout: Duration::from_secs(1),
        })
        .unwrap();
        h.join().unwrap().unwrap();
        let el = t0.elapsed();
        assert!(
            el >= Duration::from_secs(1) && el < Duration::from_secs(3),
            "idle exit took {el:?}"
        );
        assert!(!sock.exists(), "socket removed on exit");
        assert!(client::send(&Request::Status, false, Duration::from_secs(1)).is_err());

        // 2. Status + Stop.
        let h = std::thread::spawn(|| {
            run(DaemonOptions {
                idle_timeout: Duration::from_secs(30),
            })
        });
        wait_socket(&sock);
        let st = client::send(&Request::Status, false, Duration::from_secs(30)).unwrap();
        assert!(st.ok);
        assert_eq!(st.version, env!("CARGO_PKG_VERSION"));
        assert_eq!(st.pid, std::process::id());
        assert_eq!(st.loaded, "");
        assert_eq!(st.idle_timeout_s, 30);
        let bad = client::send(
            &Request::Ask {
                model: "gpt".into(),
                os: "debian".into(),
                shell: "bash".into(),
                request: "ls".into(),
            },
            false,
            Duration::from_secs(30),
        )
        .unwrap();
        assert!(!bad.ok && bad.error.contains("unknown model"));
        let r = client::send(&Request::Stop, false, Duration::from_secs(30)).unwrap();
        assert!(r.ok);
        h.join().unwrap().unwrap();
        assert!(!sock.exists());

        // 3. Stale socket file is replaced.
        fs::write(&sock, b"").unwrap();
        let h = std::thread::spawn(|| {
            run(DaemonOptions {
                idle_timeout: Duration::from_millis(300),
            })
        });
        h.join().unwrap().unwrap();
        assert!(!sock.exists());

        unsafe { std::env::remove_var("SHELP_RUNTIME_DIR") };
        let _ = fs::remove_dir_all(&rt);
    }

    #[test]
    fn ask_round_trip_with_models() {
        let Some(dir) = test_model_dir() else {
            eprintln!("SHELP_TEST_MODEL_DIR not set; skipping");
            return;
        };
        let _g = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let rt = tmp_runtime("ask");
        unsafe {
            std::env::set_var("SHELP_RUNTIME_DIR", &rt);
            std::env::set_var("SHELP_MODEL_DIR", &dir);
        }
        let sock = protocol::socket_path();
        let h = std::thread::spawn(|| {
            run(DaemonOptions {
                idle_timeout: Duration::from_secs(60),
            })
        });
        wait_socket(&sock);
        let ask = |model: &str, os: &str, shell: &str, req: &str| {
            let r = client::send(
                &Request::Ask {
                    model: model.into(),
                    os: os.into(),
                    shell: shell.into(),
                    request: req.into(),
                },
                false,
                Duration::from_secs(60),
            )
            .unwrap();
            assert!(r.ok, "{}", r.error);
            r
        };
        let r = ask("g270", "debian", "bash", "what is my ip address");
        assert_eq!(r.command, "hostname -I");
        assert_eq!(r.safety, "safe");
        assert_eq!(
            r.explanation,
            "Prints this computer's local network IP address."
        );
        assert_eq!(r.model, "shelp:g270");
        assert!(r.load_ms > 0);
        eprintln!("cold g270: load {} ms gen {} ms", r.load_ms, r.gen_ms);
        let mut warm = Vec::new();
        for _ in 0..5 {
            let t0 = Instant::now();
            let r = ask("g270", "debian", "bash", "kill the process on port 3000");
            warm.push(t0.elapsed().as_millis());
            assert_eq!(r.load_ms, 0);
            assert_eq!(r.command, "fuser -k 3000/tcp");
            assert_eq!(r.safety, "confirm");
        }
        eprintln!("warm g270 round trips (ms): {warm:?}");
        eprintln!("daemon-process RSS with g270 loaded: {} kB", rss_kb());
        let st = client::send(&Request::Status, false, Duration::from_secs(5)).unwrap();
        assert_eq!(st.loaded, "shelp:g270");

        // Switch models.
        let r = ask(
            "shelp:s135",
            "macos",
            "zsh",
            "kill the process on port 3000",
        );
        assert_eq!(r.model, "shelp:s135");
        assert!(r.load_ms > 0);
        assert_eq!(r.command, "lsof -ti tcp:3000 | xargs kill");
        assert_eq!(r.safety, "confirm");
        let st = client::send(&Request::Status, false, Duration::from_secs(5)).unwrap();
        assert_eq!(st.loaded, "shelp:s135");

        let _ = client::send(&Request::Stop, false, Duration::from_secs(5)).unwrap();
        h.join().unwrap().unwrap();
        unsafe {
            std::env::remove_var("SHELP_MODEL_DIR");
            std::env::remove_var("SHELP_RUNTIME_DIR");
        }
        let _ = fs::remove_dir_all(&rt);
    }

    fn rss_kb() -> u64 {
        fs::read_to_string("/proc/self/status")
            .ok()
            .and_then(|s| {
                s.lines()
                    .find(|l| l.starts_with("VmRSS:"))
                    .map(|l| l.to_string())
            })
            .and_then(|l| l.split_whitespace().nth(1).and_then(|v| v.parse().ok()))
            .unwrap_or(0)
    }
}
