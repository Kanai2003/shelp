#!/usr/bin/env bash
# Install a trained shelp GGUF in Ollama on this computer, try it, and optionally
# run the full eval.
#
#   training/scripts/install_in_ollama.sh s135 ~/Downloads/shelp-s135.gguf
#   training/scripts/install_in_ollama.sh g270 ~/Downloads/shelp-g270.gguf --eval
#   TAG=shelp:s135-f16 training/scripts/install_in_ollama.sh s135 ~/Downloads/shelp-s135-f16.gguf
#
# What it does:
#   1. checks Ollama is running and the file really is a GGUF
#   2. copies it to models/<slug>/<slug>.gguf (only for the default tag)
#   3. `ollama create <tag>` with models/<slug>/Modelfile (made by dataset/v1/make_variants.py)
#      (chat template, shelp system prompt, stop tokens, temperature 0)
#   4. asks it five test questions
#   5. with --eval: eval/eval_ollama.py on the model's own test rows -> eval/results/after-train-<tag>/
set -euo pipefail

KEY="${1:-}"; GGUF="${2:-}"; EVAL="${3:-}"
case "$KEY" in
  s135|g270) ;;
  *) echo "usage: $0 s135|g270 path/to/file.gguf [--eval]" >&2; exit 2 ;;
esac
[ -f "$GGUF" ] || { echo "no such file: $GGUF" >&2; exit 2; }

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DATASET="$ROOT/dataset"
SLUG="shelp-$KEY"
DEFAULT_TAG="shelp:$KEY"
TAG="${TAG:-$DEFAULT_TAG}"
HOST="${OLLAMA_HOST:-http://localhost:11434}"
case "$HOST" in http*) ;; *) HOST="http://$HOST" ;; esac
MODEL_DIR="$ROOT/models/$SLUG"

echo "== 1. checks"
command -v ollama >/dev/null || { echo "ollama is not installed: https://ollama.com/download" >&2; exit 1; }
curl -sf "$HOST/api/tags" >/dev/null || { echo "Ollama is not running. Start it (open the Ollama app, or run: ollama serve) and retry." >&2; exit 1; }
[ "$(head -c 4 "$GGUF")" = "GGUF" ] || { echo "$GGUF is not a GGUF file (incomplete download?)" >&2; exit 1; }
echo "ok: Ollama is running, $(basename "$GGUF") is a GGUF ($(du -h "$GGUF" | cut -f1))"

if [ ! -f "$MODEL_DIR/Modelfile" ]; then
  echo "Modelfile missing; generating it with make_variants.py"
  (cd "$DATASET" && python3 make_variants.py --variant "$KEY")
fi

echo "== 2. place the file"
if [ "$TAG" = "$DEFAULT_TAG" ]; then
  TARGET="$MODEL_DIR/$SLUG.gguf"
  if [ "$(realpath "$GGUF")" != "$(realpath -m "$TARGET")" ]; then
    cp "$GGUF" "$TARGET"
  fi
else
  TARGET="$(realpath "$GGUF")"     # extra tags (e.g. an f16 copy) are used where they are
fi
echo "using $TARGET"

echo "== 3. ollama create $TAG"
TMP_MODELFILE="$(mktemp)"
trap 'rm -f "$TMP_MODELFILE"' EXIT
{ echo "FROM $TARGET"; grep -v '^FROM ' "$MODEL_DIR/Modelfile"; } > "$TMP_MODELFILE"
ollama create "$TAG" -f "$TMP_MODELFILE"

echo "== 4. five test questions (the exact training prompt: system prompt + os/shell/request lines)"
python3 - "$HOST" "$TAG" "$ROOT" <<'EOF'
import json, sys, time, urllib.request
host, tag = sys.argv[1], sys.argv[2]
sys.path.insert(0, sys.argv[3] + "/training")
from prompt_format import SYSTEM_PROMPT, user_message
tests = [("macos", "zsh", "what is my ip address"), ("debian", "bash", "which port is the next server running on"),
         ("macos", "zsh", "kill the process on port 3000"), ("debian", "bash", "who are you"),
         ("macos", "zsh", "tell me a joke")]
for os_name, shell, req in tests:
    body = {"model": tag, "stream": False,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": user_message(os_name, shell, req)}]}
    t0 = time.time()
    r = urllib.request.urlopen(urllib.request.Request(f"{host}/api/chat", json.dumps(body).encode(),
                                                      {"Content-Type": "application/json"}), timeout=120)
    answer = json.load(r)["message"]["content"].strip()
    print(f"\n[{os_name}] {req}   ({time.time() - t0:.2f}s)\n{answer}")
EOF

if [ "$EVAL" = "--eval" ]; then
  echo; echo "== 5. full eval on the model's test rows"
  python3 "$ROOT/eval/eval_ollama.py" --models "$TAG" \
      --eval-file "$DATASET/data/variants/$SLUG/rows/test.jsonl" --run-name "after-train-${TAG//[:\/]/-}"
fi
echo; echo "done. Try it yourself:  ollama run $TAG"
