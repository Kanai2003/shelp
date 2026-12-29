//! Client side of the socket.
use crate::daemon;
use crate::protocol::{self, Request, Response};
use anyhow::Context as _;
use std::io::{BufRead, BufReader, ErrorKind, Write};
use std::os::unix::net::UnixStream;
use std::os::unix::process::CommandExt;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

/// How long to wait for an answer. The first request also loads the model.
const READ_TIMEOUT: Duration = Duration::from_secs(60);
/// How long to wait for an autostarted daemon to open its socket.
const START_TIMEOUT: Duration = Duration::from_secs(10);

/// Send one request. If no daemon is listening and `autostart` is set, start
/// `<current exe> daemon --idle-timeout <secs>` detached, wait for the socket, retry.
pub fn send(req: &Request, autostart: bool, idle_timeout: Duration) -> anyhow::Result<Response> {
    let sock = protocol::socket_path();
    let stream = match UnixStream::connect(&sock) {
        Ok(s) => s,
        Err(e) if !autostart => {
            return Err(anyhow::anyhow!(
                "shelp daemon is not running ({}: {e})",
                sock.display()
            ));
        }
        Err(_) => start_daemon(idle_timeout)?,
    };
    let reply = exchange(stream, req)?;
    // The daemon of an older shelp can outlive an upgrade for some minutes, and does not know the
    // new model: replace it. This program has checked the name already.
    if autostart && !reply.ok && reply.error.starts_with("unknown model") {
        let _ = UnixStream::connect(&sock).map(|s| exchange(s, &Request::Stop));
        let t0 = Instant::now();
        while UnixStream::connect(&sock).is_ok() && t0.elapsed() < Duration::from_secs(5) {
            std::thread::sleep(Duration::from_millis(20));
        }
        return exchange(start_daemon(idle_timeout)?, req);
    }
    Ok(reply)
}

fn exchange(stream: UnixStream, req: &Request) -> anyhow::Result<Response> {
    stream.set_read_timeout(Some(READ_TIMEOUT))?;
    stream.set_write_timeout(Some(Duration::from_secs(5)))?;
    let mut line = serde_json::to_string(req)?;
    line.push('\n');
    (&stream)
        .write_all(line.as_bytes())
        .context("sending request to shelp daemon")?;
    let mut reply = String::new();
    BufReader::new(&stream)
        .read_line(&mut reply)
        .map_err(|e| match e.kind() {
            ErrorKind::WouldBlock | ErrorKind::TimedOut => anyhow::anyhow!(
                "no answer after {} seconds. The computer may be busy; try again in a moment.",
                READ_TIMEOUT.as_secs()
            ),
            _ => anyhow::Error::new(e).context("reading reply from shelp daemon"),
        })?;
    if reply.trim().is_empty() {
        anyhow::bail!("shelp daemon closed the connection without answering");
    }
    serde_json::from_str(reply.trim_end()).context("bad reply from shelp daemon")
}

/// Spawn a detached daemon and connect to it.
fn start_daemon(idle_timeout: Duration) -> anyhow::Result<UnixStream> {
    let dir = daemon::ensure_runtime_dir()?;
    let log = daemon::open_log(&dir)?;
    let exe = std::env::current_exe().context("locating the shelp executable")?;
    let mut cmd = Command::new(exe);
    cmd.arg("daemon")
        .arg("--idle-timeout")
        .arg(idle_timeout.as_secs().max(1).to_string())
        .current_dir("/")
        .stdin(Stdio::null())
        .stdout(log.try_clone()?)
        .stderr(log);
    // New session: no controlling terminal, survives the shell closing.
    unsafe {
        cmd.pre_exec(|| {
            if libc::setsid() < 0 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        });
    }
    let mut child = cmd.spawn().context("starting shelp daemon")?;

    let sock = protocol::socket_path();
    let t0 = Instant::now();
    loop {
        if let Ok(s) = UnixStream::connect(&sock) {
            return Ok(s);
        }
        // A nonzero exit means it failed; zero means another daemon won the race, keep polling.
        if let Ok(Some(status)) = child.try_wait()
            && !status.success()
        {
            anyhow::bail!(
                "shelp daemon failed to start ({status}); see {}",
                daemon::log_path(&dir).display()
            );
        }
        if t0.elapsed() > START_TIMEOUT {
            anyhow::bail!(
                "shelp daemon did not start within {}s; see {}",
                START_TIMEOUT.as_secs(),
                daemon::log_path(&dir).display()
            );
        }
        std::thread::sleep(Duration::from_millis(20));
    }
}
