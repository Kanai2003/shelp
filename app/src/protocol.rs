//! CLI <-> daemon protocol: one JSON object per line over a Unix socket.
//! The client writes one Request line, the daemon answers with one Response line
//! and closes the connection.

use serde::{Deserialize, Serialize};
use std::path::PathBuf;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(tag = "op", rename_all = "snake_case")]
pub enum Request {
    /// Turn a request into a command.
    Ask {
        model: String,
        os: String,
        shell: String,
        request: String,
    },
    /// Daemon version, pid, loaded model, idle timeout.
    Status,
    /// Unload the model and exit.
    Stop,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq)]
pub struct Response {
    pub ok: bool,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub error: String,
    // --- Ask ---
    #[serde(default)]
    pub command: String,
    #[serde(default)]
    pub safety: String,
    #[serde(default)]
    pub explanation: String,
    /// The model's raw text (for --raw / debugging).
    #[serde(default)]
    pub raw: String,
    /// "shelp:g270"
    #[serde(default)]
    pub model: String,
    /// Time spent loading the model for this request (0 when it was warm).
    #[serde(default)]
    pub load_ms: u64,
    #[serde(default)]
    pub gen_ms: u64,
    /// Where the answer came from: "lookup" (verified table) or "model".
    /// Defaults to "" so replies from older daemons still parse (the client fills in "model").
    #[serde(default)]
    pub source: String,
    /// Lookup table entry id when source is "lookup".
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub lookup_id: String,
    /// "high" or "low" (set by the client: lookup hits are high, model answers are checked).
    #[serde(default)]
    pub confidence: String,
    /// Why confidence is low.
    #[serde(default)]
    pub warnings: Vec<String>,
    // --- Status ---
    #[serde(default)]
    pub version: String,
    #[serde(default)]
    pub pid: u32,
    /// Loaded model name, "" if none.
    #[serde(default)]
    pub loaded: String,
    #[serde(default)]
    pub idle_timeout_s: u64,
}

impl Response {
    pub fn err(msg: impl Into<String>) -> Self {
        Response {
            ok: false,
            error: msg.into(),
            ..Default::default()
        }
    }
}

/// Per-user private directory for the socket (mode 0700):
/// `$XDG_RUNTIME_DIR/shelp`, else `$TMPDIR/shelp-<uid>`, else `/tmp/shelp-<uid>`.
/// `$SHELP_RUNTIME_DIR` overrides (tests use it).
pub fn runtime_dir() -> PathBuf {
    if let Some(d) = std::env::var_os("SHELP_RUNTIME_DIR") {
        return PathBuf::from(d);
    }
    if let Some(d) = std::env::var_os("XDG_RUNTIME_DIR") {
        return PathBuf::from(d).join("shelp");
    }
    let uid = unsafe { libc::getuid() };
    let tmp = std::env::var_os("TMPDIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/tmp"));
    tmp.join(format!("shelp-{uid}"))
}

pub fn socket_path() -> PathBuf {
    runtime_dir().join("daemon.sock")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn request_wire_format() {
        let r = Request::Ask {
            model: "g270".into(),
            os: "debian".into(),
            shell: "bash".into(),
            request: "ip".into(),
        };
        let s = serde_json::to_string(&r).unwrap();
        assert_eq!(
            s,
            r#"{"op":"ask","model":"g270","os":"debian","shell":"bash","request":"ip"}"#
        );
        assert_eq!(
            serde_json::from_str::<Request>(r#"{"op":"status"}"#).unwrap(),
            Request::Status
        );
    }

    #[test]
    fn old_daemon_reply_parses() {
        let r: Response = serde_json::from_str(r#"{"ok":true,"command":"ls","safety":"safe","explanation":"x","raw":"","model":"shelp:g270","load_ms":0,"gen_ms":5,"version":"","pid":0,"loaded":"","idle_timeout_s":0}"#).unwrap();
        assert_eq!(
            (r.source.as_str(), r.confidence.as_str(), r.warnings.len()),
            ("", "", 0)
        );
    }
}
