//! The exact text layout the models were trained on.
//!
//! Mirrors `training/prompt_format.py` and the chat layout in
//! `dataset/v1/make_variants.py`. Any change here must be made there too, or the
//! model sees a prompt it was never taught.

/// Training system prompt, byte for byte.
pub const SYSTEM_PROMPT: &str = "You are shelp. Turn the request into one shell command for the given OS and shell. Answer with three lines: command, safety (safe, confirm or blocked), explanation. If it is not a shell task, leave command empty and set safety to blocked.";

/// Which training recipe a model's prompt follows.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum PromptStyle {
    /// v1 models: SYSTEM_PROMPT, answer lines `command` / `safety` / `explanation`.
    V1,
    /// v2 models (shelp-dataset-v2, LoRA): no system prompt at all; answer lines `command` / `safety` /
    /// `explain`, then up to 3 `alt:` lines; `command: none` + `safety: none` when there is no command.
    V2,
}

/// How a model lays out its chat turns.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ChatFormat {
    /// SmolLM2: system turn, user turn, assistant turn.
    ChatMl,
    /// Gemma 3: no system role; system prompt on top of the user turn, blank line between.
    Gemma,
}

impl ChatFormat {
    /// Text that ends the model's answer (also an end-of-generation token in the GGUF).
    pub fn end_marker(self) -> &'static str {
        match self {
            ChatFormat::ChatMl => "<|im_end|>",
            ChatFormat::Gemma => "<end_of_turn>",
        }
    }
}

/// `user_message(os, shell, request)` from prompt_format.py.
pub fn user_message(os: &str, shell: &str, request: &str) -> String {
    format!("os: {os}\nshell: {shell}\nrequest: {request}")
}

/// Full prompt text, up to and including the assistant/model turn header.
/// BOS is NOT included: the engine adds it when the GGUF says so
/// (`tokenizer.ggml.add_bos_token`), exactly as Ollama and training do.
pub fn render(
    format: ChatFormat,
    style: PromptStyle,
    os: &str,
    shell: &str,
    request: &str,
) -> String {
    let user = user_message(os, shell, request.trim());
    if style == PromptStyle::V2 {
        // shelp-dataset-v2 / notebooks/v2/shelp_g270_lora_v2: one user turn, no system prompt.
        return match format {
            ChatFormat::ChatMl => {
                format!("<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n")
            }
            ChatFormat::Gemma => {
                format!("<start_of_turn>user\n{user}<end_of_turn>\n<start_of_turn>model\n")
            }
        };
    }
    match format {
        ChatFormat::ChatMl => format!(
            "<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n"
        ),
        ChatFormat::Gemma => format!(
            "<start_of_turn>user\n{SYSTEM_PROMPT}\n\n{user}<end_of_turn>\n<start_of_turn>model\n"
        ),
    }
}

/// The model's three-line answer.
#[derive(Debug, Clone, Default, PartialEq, Eq, serde::Serialize, serde::Deserialize)]
pub struct Answer {
    pub command: String,
    pub safety: String,
    pub explanation: String,
}

/// `parse_assistant` from prompt_format.py: first value of each key wins, missing keys are "".
/// Also reads v2 answers: `explain:` is the explanation, `command: none` means no command
/// (the guard then labels it blocked), and `alt:` options are skipped (they stay in `raw`).
pub fn parse_answer(text: &str) -> Answer {
    let mut a = Answer::default();
    for line in text.trim().lines() {
        let Some((key, value)) = line.split_once(':') else {
            continue;
        };
        let slot = match key.trim().to_ascii_lowercase().as_str() {
            "command" => &mut a.command,
            "safety" => &mut a.safety,
            "explanation" | "explain" => &mut a.explanation,
            _ => continue,
        };
        if slot.is_empty() {
            *slot = value.trim().to_string();
        }
    }
    if a.command.eq_ignore_ascii_case("none") {
        a.command.clear();
    }
    a
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn gemma_layout_matches_training() {
        let p = render(
            ChatFormat::Gemma,
            PromptStyle::V1,
            "debian",
            "bash",
            "what is my ip address",
        );
        assert_eq!(
            p,
            format!(
                "<start_of_turn>user\n{SYSTEM_PROMPT}\n\nos: debian\nshell: bash\nrequest: what is my ip address<end_of_turn>\n<start_of_turn>model\n"
            )
        );
    }

    #[test]
    fn chatml_layout_matches_training() {
        let p = render(
            ChatFormat::ChatMl,
            PromptStyle::V1,
            "macos",
            "zsh",
            "kill the process on port 3000",
        );
        assert_eq!(
            p,
            format!(
                "<|im_start|>system\n{SYSTEM_PROMPT}<|im_end|>\n<|im_start|>user\nos: macos\nshell: zsh\nrequest: kill the process on port 3000<|im_end|>\n<|im_start|>assistant\n"
            )
        );
    }

    #[test]
    fn parse_first_value_wins_and_colons_in_command_survive() {
        let a = parse_answer(
            "command: lsof -ti tcp:3000 | xargs kill\nsafety: confirm\nexplanation: Stops it.\ncommand: other",
        );
        assert_eq!(a.command, "lsof -ti tcp:3000 | xargs kill");
        assert_eq!(a.safety, "confirm");
        assert_eq!(a.explanation, "Stops it.");
    }

    #[test]
    fn v2_gemma_layout_has_no_system_prompt() {
        assert_eq!(
            render(
                ChatFormat::Gemma,
                PromptStyle::V2,
                "debian",
                "bash",
                " what is my ip address "
            ),
            "<start_of_turn>user\nos: debian\nshell: bash\nrequest: what is my ip address<end_of_turn>\n<start_of_turn>model\n"
        );
    }

    #[test]
    fn parse_v2_answers() {
        let a = parse_answer(
            "command: find . -type f -size +100M\nsafety: safe\nexplain: Lists big files.\nalt: du -ah . | sort -rh | head  # sizes too",
        );
        assert_eq!(
            (
                a.command.as_str(),
                a.safety.as_str(),
                a.explanation.as_str()
            ),
            ("find . -type f -size +100M", "safe", "Lists big files.")
        );
        let a = parse_answer("command: none\nsafety: none\nexplain: I'm shelp, made by Kanai.");
        assert_eq!(
            (a.command.as_str(), a.explanation.as_str()),
            ("", "I'm shelp, made by Kanai.")
        );
    }

    #[test]
    fn parse_empty_command() {
        let a = parse_answer("command:\nsafety: blocked\nexplanation: I'm shelp:g270.");
        assert_eq!(a.command, "");
        assert_eq!(a.safety, "blocked");
    }
}
