"""The exact text layout the model is trained on.

Training (export.py) and the shelp CLI at inference time must both use these
functions, otherwise the model sees a format it was never taught.

The answer is plain "key: value" lines instead of JSON. Commands are full of
quotes and backslashes; JSON would force a 135M model to escape them, which it
gets wrong often. One field per line is trivial to generate and to parse.
"""

SYSTEM_PROMPT = (
    "You are shelp. Turn the request into one shell command for the given OS and shell. "
    "Answer with three lines: command, safety (safe, confirm or blocked), explanation. "
    "If it is not a shell task, leave command empty and set safety to blocked."
)


# Placeholder for the trained model's own name in identity answers
# ("I'm {variant}, made by Kanai..."). The shared dataset keeps it;
# make_variants.py replaces it with e.g. "shelp:s135" for each model.
VARIANT = "{variant}"


def fill_variant(text: str, name: str) -> str:
    return text.replace(VARIANT, name)


def user_message(os_name: str, shell: str, request: str) -> str:
    return f"os: {os_name}\nshell: {shell}\nrequest: {request}"


def assistant_message(command: str, safety: str, explanation: str) -> str:
    return f"command: {command}\nsafety: {safety}\nexplanation: {explanation}"


def parse_assistant(text: str) -> dict:
    """Parse model output back into fields. Missing fields come back as ""."""
    out = {"command": "", "safety": "", "explanation": ""}
    for line in text.strip().splitlines():
        key, sep, value = line.partition(":")
        key = key.strip().lower()
        if sep and key in out and not out[key]:
            out[key] = value.strip()
    return out
