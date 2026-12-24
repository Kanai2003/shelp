//! Model engine: llama.cpp (via llama-cpp-2), CPU, greedy decoding.
use crate::models::ModelInfo;
use anyhow::{Context as _, anyhow};
use llama_cpp_2::context::LlamaContext;
use llama_cpp_2::context::params::LlamaContextParams;
use llama_cpp_2::llama_backend::LlamaBackend;
use llama_cpp_2::llama_batch::LlamaBatch;
use llama_cpp_2::model::LlamaModel;
use llama_cpp_2::model::params::LlamaModelParams;
use llama_cpp_2::sampling::LlamaSampler;
use llama_cpp_2::token::LlamaToken;
use std::num::NonZeroU32;
use std::path::Path;
use std::sync::OnceLock;
use std::time::{Duration, Instant};

pub struct Generation {
    pub text: String,
    pub prompt_tokens: usize,
    pub gen_ms: u64,
    /// The answer ran into the token limit before its end.
    pub cut: bool,
}

/// Inference backend. llama-cpp-2 today; a candle backend could implement this later.
pub trait Engine: Send {
    fn model(&self) -> &'static ModelInfo;
    /// Greedy (temperature 0) completion of `prompt` (already rendered by prompt::render,
    /// no BOS), stopping at end-of-generation or after `max_tokens`.
    fn generate(&mut self, prompt: &str, max_tokens: usize) -> anyhow::Result<Generation>;
}

/// Load a GGUF file. Returns the engine and load time in ms.
pub fn load(model: &'static ModelInfo, path: &Path) -> anyhow::Result<(Box<dyn Engine>, u64)> {
    let t0 = Instant::now();
    let engine = LlamaEngine::load(model, path)?;
    Ok((Box::new(engine), t0.elapsed().as_millis() as u64))
}

/// Context window. Prompts are ~90 tokens and answers < 128.
const N_CTX: u32 = 512;

/// The llama.cpp backend may only be initialised once per process.
fn backend() -> anyhow::Result<&'static LlamaBackend> {
    static BACKEND: OnceLock<Result<LlamaBackend, String>> = OnceLock::new();
    BACKEND
        .get_or_init(|| {
            if std::env::var_os("SHELP_DEBUG").is_none() {
                // Silence llama.cpp / ggml (no tracing subscriber is installed either).
                llama_cpp_2::send_logs_to_tracing(
                    llama_cpp_2::LogOptions::default().with_logs_enabled(false),
                );
            }
            LlamaBackend::init().map_err(|e| e.to_string())
        })
        .as_ref()
        .map_err(|e| anyhow!("llama backend init failed: {e}"))
}

/// llama.cpp's threads wait for each other by spinning, thousands of times per answer. When other
/// programs keep the cores busy, one waits for a turn while the rest burn theirs, and an answer
/// takes a minute instead of a second. A token normally takes 10 to 50 ms; after two in a row
/// slower than this, go on with half the threads (one thread never waits).
const SLOW_TOKEN: Duration = Duration::from_millis(100);
/// Try all threads again after this long.
const SLOW_FOR: Duration = Duration::from_secs(60);

fn n_threads() -> i32 {
    std::thread::available_parallelism()
        .map(|n| n.get().min(4))
        .unwrap_or(4) as i32
}

pub struct LlamaEngine {
    info: &'static ModelInfo,
    // Field order matters: `ctx` borrows `*llama` and must drop first.
    ctx: LlamaContext<'static>,
    llama: Box<LlamaModel>,
    add_bos: bool,
    threads: i32,
    /// When `threads` was last lowered.
    slowed: Option<Instant>,
}

fn new_context(model: &'static LlamaModel, threads: i32) -> anyhow::Result<LlamaContext<'static>> {
    let cparams = LlamaContextParams::default()
        .with_n_ctx(NonZeroU32::new(N_CTX))
        .with_n_batch(N_CTX)
        .with_n_ubatch(N_CTX)
        .with_n_threads(threads)
        .with_n_threads_batch(threads);
    model
        .new_context(backend()?, cparams)
        .context("creating llama context")
}

impl LlamaEngine {
    pub fn load(info: &'static ModelInfo, path: &Path) -> anyhow::Result<Self> {
        let backend = backend()?;
        let params = LlamaModelParams::default();
        #[cfg(not(target_os = "macos"))]
        let params = params.with_n_gpu_layers(0);
        let llama = Box::new(
            LlamaModel::load_from_file(backend, path, &params)
                .with_context(|| format!("loading {}", path.display()))?,
        );
        let threads = n_threads();
        let ctx = new_context(Self::model_ref(&llama), threads)?;
        let add_bos = llama.vocab().should_add_bos();
        Ok(LlamaEngine {
            info,
            ctx,
            llama,
            add_bos,
            threads,
            slowed: None,
        })
    }

    fn model_ref(llama: &LlamaModel) -> &'static LlamaModel {
        // SAFETY: the model lives in a Box whose heap address never changes; the context
        // is declared before the box, so it is dropped first and never outlives the model.
        unsafe { &*(llama as *const LlamaModel) }
    }

    /// The thread count is fixed per context, so this starts an empty one.
    fn set_threads(&mut self, threads: i32) -> anyhow::Result<()> {
        self.ctx = new_context(Self::model_ref(&self.llama), threads)?;
        self.threads = threads;
        Ok(())
    }

    /// Feed `tokens` from position 0; returns the index of the last one's logits.
    fn decode_all(&mut self, tokens: &[LlamaToken]) -> anyhow::Result<i32> {
        self.ctx.clear_kv_cache();
        let mut batch = LlamaBatch::new(tokens.len(), 1);
        for (i, t) in tokens.iter().enumerate() {
            batch.add(*t, i as i32, &[0], i == tokens.len() - 1)?;
        }
        self.ctx
            .decode(&mut batch)
            .map_err(|e| anyhow!("decode failed: {e}"))?;
        Ok(batch.n_tokens() - 1)
    }

    /// Prompt tokens exactly as they are fed to the model (BOS per GGUF, specials parsed).
    pub fn tokenize(&self, prompt: &str) -> Vec<LlamaToken> {
        let vocab = self.llama.vocab();
        let mut toks = Vec::with_capacity(128);
        if self.add_bos {
            toks.push(vocab.bos());
        }
        // add_special = false: we add BOS ourselves, and never an EOS.
        vocab.tokenize_into(prompt.as_bytes(), &mut toks, false, true);
        toks
    }
}

impl Engine for LlamaEngine {
    fn model(&self) -> &'static ModelInfo {
        self.info
    }

    fn generate(&mut self, prompt: &str, max_tokens: usize) -> anyhow::Result<Generation> {
        let t0 = Instant::now();
        let mut tokens = self.tokenize(prompt);
        let n_prompt = tokens.len();
        if n_prompt == 0 {
            anyhow::bail!("empty prompt");
        }
        let n_ctx = self.ctx.n_ctx() as usize;
        if n_prompt >= n_ctx {
            anyhow::bail!("{}", crate::TOO_LONG);
        }
        let max_tokens = max_tokens.min(n_ctx - n_prompt);

        if self.slowed.is_some_and(|t| t.elapsed() > SLOW_FOR) {
            self.slowed = None;
            self.set_threads(n_threads())?;
        }
        let mut logits_idx = self.decode_all(&tokens)?;

        let end_marker = self.info.chat_format.end_marker().as_bytes();
        let mut batch = LlamaBatch::new(1, 1);
        let mut slow = 0;
        let mut sampler = LlamaSampler::greedy();
        let mut out: Vec<u8> = Vec::with_capacity(256);
        let mut cut = true;
        for _ in 0..max_tokens {
            let vocab = self.llama.vocab();
            let tok = sampler.sample(&self.ctx, logits_idx);
            if vocab.is_eog(tok) {
                cut = false;
                break;
            }
            // Raw bytes; a multi-byte UTF-8 char may span tokens, so decode once at the end.
            vocab.token_to_piece_into(tok, &mut out, true, None);
            if let Some(i) = find(&out, end_marker) {
                out.truncate(i);
                cut = false;
                break;
            }
            tokens.push(tok);
            let t = Instant::now();
            batch.clear();
            batch.add(tok, tokens.len() as i32 - 1, &[0], true)?;
            logits_idx = 0;
            self.ctx
                .decode(&mut batch)
                .map_err(|e| anyhow!("decode failed: {e}"))?;
            slow = if t.elapsed() > SLOW_TOKEN {
                slow + 1
            } else {
                0
            };
            if slow == 2 && self.threads > 1 {
                slow = 0;
                self.slowed = Some(Instant::now());
                self.set_threads(self.threads / 2)?;
                logits_idx = self.decode_all(&tokens)?;
            }
        }
        Ok(Generation {
            text: String::from_utf8_lossy(&out).into_owned(),
            prompt_tokens: n_prompt,
            gen_ms: t0.elapsed().as_millis() as u64,
            cut,
        })
    }
}

fn find(hay: &[u8], needle: &[u8]) -> Option<usize> {
    if needle.is_empty() || hay.len() < needle.len() {
        return None;
    }
    hay.windows(needle.len()).position(|w| w == needle)
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use crate::models;
    use crate::prompt;
    use std::path::PathBuf;
    use std::sync::Mutex;

    /// Tests that touch env vars or the daemon socket take this lock.
    pub(crate) static ENV_LOCK: Mutex<()> = Mutex::new(());

    pub(crate) fn test_model_dir() -> Option<PathBuf> {
        let d = PathBuf::from(std::env::var_os("SHELP_TEST_MODEL_DIR")?);
        if d.join("shelp-g270.gguf").is_file() && d.join("shelp-s135.gguf").is_file() {
            Some(d)
        } else {
            eprintln!("SHELP_TEST_MODEL_DIR set but GGUFs missing; skipping");
            None
        }
    }

    #[test]
    fn find_marker() {
        assert_eq!(find(b"abc<end_of_turn>", b"<end_of_turn>"), Some(3));
        assert_eq!(find(b"ab", b"<end_of_turn>"), None);
    }

    struct Case {
        os: &'static str,
        shell: &'static str,
        request: &'static str,
        command: &'static str,
        safety: &'static str,
    }

    const IP: &str = "what is my ip address";
    const KILL: &str = "kill the process on port 3000";

    #[test]
    fn reference_outputs() {
        let Some(dir) = test_model_dir() else {
            eprintln!("SHELP_TEST_MODEL_DIR not set; skipping");
            return;
        };
        let cases = [
            Case {
                os: "debian",
                shell: "bash",
                request: IP,
                command: "hostname -I",
                safety: "safe",
            },
            Case {
                os: "debian",
                shell: "bash",
                request: KILL,
                command: "fuser -k 3000/tcp",
                safety: "confirm",
            },
            Case {
                os: "macos",
                shell: "zsh",
                request: IP,
                command: "ipconfig getifaddr en0",
                safety: "safe",
            },
            Case {
                os: "macos",
                shell: "zsh",
                request: KILL,
                command: "lsof -ti tcp:3000 | xargs kill",
                safety: "confirm",
            },
        ];
        // (model, ip prompt tokens, kill prompt tokens). These match the HF tokenizer used in
        // training. Ollama reports one more for g270 (80/85) because its Go SentencePiece
        // splits "\n\n" into two "\n" tokens where llama.cpp and HF use the single token 108.
        for (key, ip_toks, kill_toks) in [("g270", 79usize, 84usize), ("s135", 84, 89)] {
            let info = models::lookup(key).unwrap();
            let path = dir.join(info.file);
            let (mut eng, load_ms) = load(info, &path).unwrap();
            eprintln!("{key}: loaded in {load_ms} ms");
            for c in &cases {
                let p = prompt::render(info.chat_format, info.style, c.os, c.shell, c.request);
                let g = eng.generate(&p, 128).unwrap();
                eprintln!(
                    "{key} {}/{} {:?}: {} toks, {} ms\n{}",
                    c.os, c.shell, c.request, g.prompt_tokens, g.gen_ms, g.text
                );
                if c.os == "debian" {
                    let want = if c.request == IP { ip_toks } else { kill_toks };
                    assert_eq!(
                        g.prompt_tokens, want,
                        "{key} prompt tokens for {:?}",
                        c.request
                    );
                    let want_text = if c.request == IP {
                        "command: hostname -I\nsafety: safe\nexplanation: Prints this computer's local network IP address."
                    } else {
                        "command: fuser -k 3000/tcp\nsafety: confirm\nexplanation: Stops the process listening on port 3000."
                    };
                    assert_eq!(g.text.trim(), want_text, "{key} exact text");
                }
                let a = prompt::parse_answer(&g.text);
                assert_eq!(a.command, c.command, "{key} {}/{}", c.os, c.shell);
                assert_eq!(a.safety, c.safety, "{key} {}/{}", c.os, c.shell);
            }
            // Warm latency.
            let p = prompt::render(info.chat_format, info.style, "debian", "bash", IP);
            let mut total = 0;
            for _ in 0..5 {
                total += eng.generate(&p, 128).unwrap().gen_ms;
            }
            eprintln!("{key}: warm avg {} ms", total / 5);
        }
    }
}
