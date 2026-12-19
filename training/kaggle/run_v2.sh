#!/usr/bin/env bash
# Train a shelp v2 model on Kaggle from the command line (no Kaggle editor, no clicks).
#
#   training/kaggle/run_v2.sh g270            # main model
#   training/kaggle/run_v2.sh s135            # secondary
#   training/kaggle/run_v2.sh q500            # fallback, only if g270 v2 falls short
#
# Options (after the model key):
#   --skip-data    don't upload training/upload/shelp-data-v2.zip (use what's on Kaggle)
#   --no-wait      push the run and exit; later: training/kaggle/run_v2.sh g270 --fetch
#   --fetch        only wait for the latest run and download its outputs
#
# Steps: (a) create or version the private Kaggle dataset <user>/shelp-data-v2 from the zip
# (skipped when the zip hasn't changed since the last upload), (b) push the notebook as a
# private kernel <user>/shelp-<key>-v2-train, which starts a version run on a T4,
# (c) poll its status until it finishes, (d) download the outputs to models/shelp-<key>/v2/.
#
# Env: KAGGLE (path to the kaggle CLI), POLL_SECONDS (default 120),
#      SHELP_KAGGLE_GEMMA=0 to push g270 without the Kaggle Models Gemma source.
# Guide: training/guides/08-v2-lora-version-runs.md
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
HERE="$ROOT/training/kaggle"
BUILD="$ROOT/training/.cache/kaggle"
ZIP="$ROOT/training/upload/shelp-data-v2.zip"
POLL_SECONDS="${POLL_SECONDS:-120}"

KEY="${1:-}"
case "$KEY" in g270|s135|q500) ;; *) sed -n '2,20p' "$0"; exit 2 ;; esac
shift
SKIP_DATA=0; NO_WAIT=0; FETCH_ONLY=0
for a in "$@"; do
  case "$a" in
    --skip-data) SKIP_DATA=1 ;;
    --no-wait) NO_WAIT=1 ;;
    --fetch) FETCH_ONLY=1 ;;
    *) echo "unknown option: $a"; exit 2 ;;
  esac
done

# --- the kaggle CLI -------------------------------------------------------------
KAGGLE="${KAGGLE:-}"
if [ -z "$KAGGLE" ]; then
  if command -v kaggle >/dev/null 2>&1; then KAGGLE="$(command -v kaggle)"
  elif [ -x "$ROOT/training/.cache/kaggle-venv/bin/kaggle" ]; then KAGGLE="$ROOT/training/.cache/kaggle-venv/bin/kaggle"
  else
    cat <<EOF
The kaggle CLI is not installed. Install it into the (gitignored) training cache:

    python3 -m venv training/.cache/kaggle-venv
    training/.cache/kaggle-venv/bin/pip install kaggle==2.2.5 six   # 2.2.5 imports six without declaring it

then run this script again (it finds training/.cache/kaggle-venv/bin/kaggle by itself).
EOF
    exit 2
  fi
fi

# --- credentials ------------------------------------------------------------------
have_creds=0
[ -f "$HOME/.kaggle/kaggle.json" ] && have_creds=1
[ -n "${KAGGLE_USERNAME:-}" ] && [ -n "${KAGGLE_KEY:-}" ] && have_creds=1
[ -n "${KAGGLE_API_TOKEN:-}" ] && have_creds=1
[ -f "$HOME/.kaggle/access_token" ] && have_creds=1
[ -f "$HOME/.kaggle/credentials.json" ] && have_creds=1      # from `kaggle auth login` (OAuth)
if [ "$have_creds" = 0 ]; then
  cat <<'EOF'
No Kaggle credentials found. Set them up once:

  1. Sign in at https://www.kaggle.com (phone-verified account: needed for GPUs and internet).
  2. Easiest: run  kaggle auth login  (browser sign-in, cached in ~/.kaggle/credentials.json).
     Or open https://www.kaggle.com/settings  ->  "API"  ->  "Create New Token".
     - If it downloads kaggle.json (legacy key):
           mkdir -p ~/.kaggle && mv ~/Downloads/kaggle.json ~/.kaggle/ && chmod 600 ~/.kaggle/kaggle.json
     - If it shows an API token (KGAT_...):
           mkdir -p ~/.kaggle && printf '%s' 'KGAT_...' > ~/.kaggle/access_token && chmod 600 ~/.kaggle/access_token
       (or export KAGGLE_API_TOKEN=KGAT_... in this shell)
  3. Check:  kaggle config view   (shows your username)

Then run this script again. Never commit these files.
EOF
  exit 2
fi

# --- username (fills <KAGGLE_USERNAME> in the metadata templates) -------------------
USERNAME="${KAGGLE_USERNAME:-}"
if [ -z "$USERNAME" ] && [ -f "$HOME/.kaggle/kaggle.json" ]; then
  USERNAME="$(python3 -c 'import json,os;print(json.load(open(os.path.expanduser("~/.kaggle/kaggle.json")))["username"])')"
fi
if [ -z "$USERNAME" ]; then
  USERNAME="$("$KAGGLE" config view 2>/dev/null | awk -F': ' '/username/ {print $2; exit}' | tr -d ' ')"
fi
if [ -z "$USERNAME" ] || [ "$USERNAME" = "None" ]; then
  echo "Could not work out your Kaggle username: export KAGGLE_USERNAME=<your username> and run again."; exit 2
fi
DATASET="$USERNAME/shelp-data-v2"
KERNEL="$USERNAME/shelp-$KEY-v2-train"
DEST="$ROOT/models/shelp-$KEY/v2"
echo "kaggle user: $USERNAME | dataset: $DATASET | kernel: $KERNEL"

render() {   # render <template> <output>: replace the username placeholder
  sed "s|<KAGGLE_USERNAME>|$USERNAME|g" "$1" > "$2"
}

dataset_status() { "$KAGGLE" datasets status "$DATASET" 2>&1 | tail -1 | tr -d '"' ; }

# --- (a) dataset ----------------------------------------------------------------------
if [ "$FETCH_ONLY" = 0 ] && [ "$SKIP_DATA" = 0 ]; then
  if [ ! -f "$ZIP" ]; then
    echo "Missing $ZIP: build it with the v2 dataset packer first (see dataset/v2/README.md)."; exit 1
  fi
  mkdir -p "$BUILD/dataset"
  SUM="$(sha256sum "$ZIP" | cut -d' ' -f1)"
  if [ -f "$BUILD/dataset.sha256" ] && [ "$(cat "$BUILD/dataset.sha256")" = "$SUM" ] && \
     dataset_status | grep -qi ready; then
    echo "(a) dataset unchanged since the last upload (sha256 ${SUM:0:12}…): not uploading again"
  else
    rm -f "$BUILD/dataset/"*
    ln "$ZIP" "$BUILD/dataset/shelp-data-v2.zip" 2>/dev/null || cp "$ZIP" "$BUILD/dataset/shelp-data-v2.zip"
    render "$HERE/dataset-metadata.json" "$BUILD/dataset/dataset-metadata.json"
    if "$KAGGLE" datasets status "$DATASET" >/dev/null 2>&1; then
      echo "(a) new version of $DATASET"
      "$KAGGLE" datasets version -p "$BUILD/dataset" -m "shelp-data-v2 sha256 ${SUM:0:12}"
    else
      echo "(a) creating private dataset $DATASET"
      "$KAGGLE" datasets create -p "$BUILD/dataset"           # private unless --public
    fi
    for _ in $(seq 1 60); do
      s="$(dataset_status)"; echo "    dataset status: $s"
      echo "$s" | grep -qi ready && break
      sleep 15
    done
    echo "$s" | grep -qi ready || { echo "dataset did not become ready; check https://www.kaggle.com/datasets/$DATASET"; exit 1; }
    echo "$SUM" > "$BUILD/dataset.sha256"
  fi
fi

# --- (b) push = start a version run ---------------------------------------------------
if [ "$FETCH_ONLY" = 0 ]; then
  K="$BUILD/$KEY"; rm -rf "$K"; mkdir -p "$K"
  cp "$ROOT/training/notebooks/v2/shelp_${KEY}_v2_train.ipynb" "$K/"
  render "$HERE/$KEY/kernel-metadata.json" "$K/kernel-metadata.json"
  if [ "${SHELP_KAGGLE_GEMMA:-1}" = 0 ]; then
    python3 - "$K/kernel-metadata.json" <<'EOF'
import json, sys
p = sys.argv[1]; m = json.load(open(p)); m["model_sources"] = []; json.dump(m, open(p, "w"), indent=2)
EOF
  fi
  echo "(b) pushing $KERNEL (starts a version run on a T4)"
  out="$("$KAGGLE" kernels push -p "$K" 2>&1)"; echo "$out"
  if echo "$out" | grep -qiE "error|not valid|could not be resolved|invalid"; then
    echo "Push failed. Common causes: dataset not ready yet (run again in a minute); for g270 the Gemma"
    echo "license not accepted on https://www.kaggle.com/models/google/gemma-3 (accept it, or run with"
    echo "SHELP_KAGGLE_GEMMA=0); phone verification missing (GPU/internet need it)."
    exit 1
  fi
  [ "$NO_WAIT" = 1 ] && { echo "pushed. Later: training/kaggle/run_v2.sh $KEY --fetch"; exit 0; }
fi

# --- (c) wait -------------------------------------------------------------------------
# Right after a push the status can still describe the previous version, so a finished
# status only counts after the new run has been seen queued/running (or after 10 minutes).
echo "(c) waiting for $KERNEL (status every ${POLL_SECONDS}s; Ctrl-C is safe, resume with --fetch)"
seen_running=$FETCH_ONLY; start=$(date +%s)
while true; do
  s="$("$KAGGLE" kernels status "$KERNEL" 2>&1 | tail -2 | tr '\n' ' ')"
  low="$(echo "$s" | tr '[:upper:]' '[:lower:]')"
  echo "    $(date +%H:%M) $s"
  case "$low" in *queued*|*running*) seen_running=1 ;; esac
  waited=$(( $(date +%s) - start ))
  if [ "$seen_running" = 1 ] || [ "$waited" -gt 600 ]; then
    case "$low" in
      *complete*) break ;;
      *error*|*cancel*)
        mkdir -p "$DEST"
        "$KAGGLE" kernels output "$KERNEL" -p "$DEST" -o -q || true
        "$KAGGLE" kernels logs "$KERNEL" > "$DEST/kaggle-run.log" 2>&1 || true
        echo "The run failed. Log: $DEST/kaggle-run.log (search for 'RuntimeError'), and"
        echo "https://www.kaggle.com/code/$KERNEL (Logs tab). Guide 08 lists the usual causes."
        exit 1 ;;
    esac
  fi
  sleep "$POLL_SECONDS"
done

# --- (d) download ---------------------------------------------------------------------
mkdir -p "$DEST"
echo "(d) downloading outputs to ${DEST#$ROOT/}"
"$KAGGLE" kernels output "$KERNEL" -p "$DEST" -o
"$KAGGLE" kernels logs "$KERNEL" > "$DEST/kaggle-run.log" 2>&1 || true
P="$DEST/shelp-$KEY-v2"
[ -f "$P.gguf" ] || { echo "no shelp-$KEY-v2.gguf in the outputs: see $DEST/kaggle-run.log"; exit 1; }
python3 - "$P" <<'EOF'
import hashlib, json, sys
p = sys.argv[1]
info = json.load(open(p + "-run-info.json"))
ev = json.load(open(p + "-eval.json"))
want = info["files"].get(p.rsplit("/", 1)[1] + ".gguf", {}).get("sha256")
got = hashlib.sha256(open(p + ".gguf", "rb").read()).hexdigest()
print(f"gguf sha256 {got[:16]}… {'matches run-info' if got == want else 'DOES NOT MATCH run-info (re-download)'}")
print("GGUF tokenizer check:", info.get("gguf_check", {}).get(p.rsplit('/', 1)[1] + ".gguf", {}).get("markers"))
print("general mix rows:", info["general_mix"]["rows"], "| base:", info["base_source"], "| train min:", info["train_minutes"])
print("held-out test families:", {k: ev[k] for k in ("rows", "families", "format_ok_pct", "exact_match_pct",
      "equiv_match_pct", "safety_acc_pct", "unsafe_as_safe")})
print("  common:", ev["common"], "\n  not common:", ev["not_common"])
EOF
echo "Done. Next: guide 08, 'Install and compare with v1'."
