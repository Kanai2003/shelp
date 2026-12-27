#!/usr/bin/env python3
"""Convert data/*.jsonl into the shape a trainer consumes.

    python3 export.py                     # chat "messages" format (default)
    python3 export.py --format completion # plain prompt/completion pairs

Output goes to data/export/{train,eval}.jsonl.

"messages" is what Hugging Face TRL's SFTTrainer expects. The trainer then
applies the model's own chat template (for SmolLM2 that is the
<|im_start|>role ... <|im_end|> style), so this file stays the same if you
switch to Gemma later. Always pass our own system prompt: SmolLM2's template
otherwise inserts a generic default one.
"""

import argparse
import json
import sys
from pathlib import Path

# prompt_format.py (the training prompt layout, shared with the app) lives in training/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "training"))
from prompt_format import SYSTEM_PROMPT, assistant_message, user_message

DATA = Path(__file__).parent / "data"


def convert(row, fmt):
    user = user_message(row["os"], row["shell"], row["request"])
    answer = assistant_message(row["command"], row["safety"], row["explanation"])
    if fmt == "messages":
        return {"messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
            {"role": "assistant", "content": answer},
        ]}
    return {"prompt": f"{SYSTEM_PROMPT}\n\n{user}\n", "completion": answer}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--format", choices=["messages", "completion"], default="messages")
    args = ap.parse_args()
    out_dir = DATA / "export"
    out_dir.mkdir(exist_ok=True)
    for split in ("train", "eval"):
        rows = [json.loads(line) for line in open(DATA / f"{split}.jsonl")]
        with open(out_dir / f"{split}.jsonl", "w") as f:
            for r in rows:
                f.write(json.dumps(convert(r, args.format), ensure_ascii=False) + "\n")
        print(f"{split}: {len(rows)} rows -> {out_dir / f'{split}.jsonl'}")


if __name__ == "__main__":
    main()
