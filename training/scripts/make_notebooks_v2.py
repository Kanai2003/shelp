#!/usr/bin/env python3
"""Write the shelp v2 training notebooks (LoRA) into training/notebooks/v2/.

    python3 training/scripts/make_notebooks_v2.py

One template, three settings blocks:

    shelp_g270_v2_train.ipynb   Gemma 3 270M (main model)
    shelp_s135_v2_train.ipynb   SmolLM2-135M (secondary)
    shelp_q500_v2_train.ipynb   Qwen2.5-0.5B (fallback, only if g270 v2 falls short)

What changed from v1 (scripts/make_notebooks.py) and why:
- LoRA on the attention + MLP projections instead of a full fine-tune. v1 memorised its
  training tasks (45% exact on test rows, 4% on unseen tasks). A low-rank update with a
  lower step count and early stopping on task-held-out validation is the standard cure.
- ~7% general chat rows (smoltalk, Apache-2.0) mixed in, so the model keeps some of what
  it knew instead of collapsing onto the shelp format.
- The tokenizer is never re-saved: the original tokenizer files are copied from the base
  model before GGUF conversion, and a check cell asserts the chat markers are CONTROL
  tokens in the GGUF (the v1 Gemma bug, see scripts/fix_gemma_gguf_tokenizer.py).
- Built for Kaggle "Save & Run All" version runs started from the command line
  (training/kaggle/run_v2.sh): no prompts, no uploads, every failure raises.

The notebooks also run on a laptop CPU in smoke mode (SHELP_SMOKE=1), which
scripts/smoke_test_v2.py uses to test every cell end to end in a few minutes.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "notebooks" / "v2"

# Same pins as v1, plus peft. peft 0.22.0 is the newest release (2026-12) and
# declares no upper bound on transformers; the smoke test runs it with 5.27.1.
PINNED = ["transformers==5.27.1", "trl==1.20.0", "datasets==5.2.0", "accelerate==1.16.0",
          "peft==0.22.0", "sentencepiece", "protobuf"]

# llama.cpp commit the converter was tested with (training/.cache/llama.cpp, 2026-12-18).
LLAMA_CPP_COMMIT = "752103e9522e2b61f4b71d76f96d0487a1cadb87"

LORA_TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]

# General instruction rows mixed into training: [dataset, subset, split]. Licenses are
# checked at run time: the dataset card's license field, or for smoltalk (whose card has no
# license field) its README "License" section, which names Smol-Magpie-Ultra as Apache 2.0.
# A source whose license can't be confirmed is skipped.
GENERAL_SOURCES = [
    ["HuggingFaceTB/everyday-conversations-llama3.1-2k", None, "train_sft"],   # card: apache-2.0, short chats
    ["HuggingFaceTB/smoltalk", "smol-magpie-ultra", "train"],                  # README: Apache 2.0
]

# Batch sizes: the logits tensor is batch x 512 x vocab in fp32 (Gemma 262k, Qwen 151k
# tokens), so g270/q500 use batch 8 x accumulation 4 (= 32, as v1) to stay inside 16 GB.
VARIANTS = {
    "g270": dict(
        name="shelp:g270", title="Gemma 3 270M", base_model="google/gemma-3-270m-it",
        kaggle_model="google/gemma-3/transformers/gemma-3-270m-it/1",
        kaggle_model_glob="/kaggle/input/**/gemma-3-270m-it/**/config.json",
        hf_mirror="unsloth/gemma-3-270m-it",
        data_variant="shelp-g270", data_fallback=None,
        chat_format="gemma", marker_tokens=["<start_of_turn>", "<end_of_turn>"],
        precision="fp32", attn_implementation="eager",
        lora_r=32, lora_alpha=64, learning_rate=2e-4, batch_size=8, grad_accum=4,
        time_estimate="about 2-5 hours on one T4 (early stopping usually ends it sooner)",
        precision_note="fp32 everywhere. Gemma 3's activations overflow fp16 (loss turns NaN) "
                       "and the T4 has no bf16, so v1's fp32 + eager attention is kept.",
    ),
    "s135": dict(
        name="shelp:s135", title="SmolLM2-135M", base_model="HuggingFaceTB/SmolLM2-135M-Instruct",
        kaggle_model=None, kaggle_model_glob=None, hf_mirror=None,
        data_variant="shelp-s135", data_fallback=None,
        chat_format="chatml", marker_tokens=["<|im_start|>", "<|im_end|>"],
        precision="fp16", attn_implementation="sdpa",
        lora_r=32, lora_alpha=64, learning_rate=2e-4, batch_size=16, grad_accum=2,
        time_estimate="about 1-2 hours on one T4",
        precision_note="fp16 mixed precision: base weights and LoRA weights stay fp32, the "
                       "maths runs in fp16. Safe for SmolLM2 (v1 trained the same way).",
    ),
    "q500": dict(
        name="shelp:q500", title="Qwen2.5-0.5B", base_model="Qwen/Qwen2.5-0.5B-Instruct",
        kaggle_model=None, kaggle_model_glob=None, hf_mirror=None,
        # the dataset may not have a q500 folder: then the s135 (also ChatML) rows are
        # used with the model name in identity answers swapped
        data_variant="shelp-q500", data_fallback=["shelp-s135", "shelp:s135"],
        chat_format="chatml", marker_tokens=["<|im_start|>", "<|im_end|>"],
        precision="fp16", attn_implementation="sdpa",
        lora_r=16, lora_alpha=32, learning_rate=1e-4, batch_size=8, grad_accum=4,
        time_estimate="about 2-4 hours on one T4",
        precision_note="fp16 mixed precision with fp32 base and LoRA weights. Qwen2.5 is "
                       "stable in fp16 at this size.",
    ),
}


def md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def code(text, **subs):
    text = text.strip("\n")
    for k, v in subs.items():
        text = text.replace(f"@@{k}@@", v)
    assert "@@" not in text, text[text.index("@@") - 40:text.index("@@") + 40]
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": text.splitlines(keepends=True)}


def settings_cell(key, v):
    cfg = {
        "key": key, "name": v["name"], "slug": f"shelp-{key}", "prefix": f"shelp-{key}-v2",
        "base_model": v["base_model"], "kaggle_model_glob": v["kaggle_model_glob"],
        "hf_mirror": v["hf_mirror"], "data_variant": v["data_variant"], "data_fallback": v["data_fallback"],
        "chat_format": v["chat_format"], "marker_tokens": v["marker_tokens"],
        "precision": v["precision"], "attn_implementation": v["attn_implementation"],
        "lora_r": v["lora_r"], "lora_alpha": v["lora_alpha"], "lora_dropout": 0.05,
        "lora_targets": LORA_TARGETS,
        "epochs": 2, "learning_rate": v["learning_rate"], "batch_size": v["batch_size"],
        "grad_accum": v["grad_accum"], "max_length": 512, "warmup_ratio": 0.03, "weight_decay": 0.0,
        "eval_every": 250, "eval_rows": 1500, "early_stopping_patience": 3, "probe_rows": 100,
        "general_share": 0.07, "general_rows_max": 8000, "general_sources": GENERAL_SOURCES,
        "test_rows": -1, "max_new_tokens": 96, "max_train_minutes": 540, "seed": 42, "max_steps": -1,
        "llama_cpp_commit": LLAMA_CPP_COMMIT,
    }
    comments = {
        "key": "g270, s135 or q500",
        "name": "the model's own name, also its Ollama tag",
        "prefix": "every output file starts with this",
        "kaggle_model_glob": "fallback 1: Kaggle Models copy (attached by kernel-metadata.json)",
        "hf_mirror": "fallback 2: ungated copy of the same weights on Hugging Face",
        "data_variant": "folder under variants/ in shelp-data-v2",
        "marker_tokens": "must be CONTROL tokens in the GGUF (cell 14 checks)",
        "precision": v["precision_note"][:90] + "...",
        "lora_r": "LoRA rank: size of the learned update",
        "lora_alpha": "scale of the update; 2 x rank is the usual choice",
        "lora_targets": "attention + MLP projections",
        "epochs": "at most; early stopping usually ends sooner",
        "grad_accum": "effective batch = batch_size x grad_accum",
        "max_length": "shelp rows are < 200 tokens; general chat rows up to 512",
        "warmup_ratio": "first 3% of steps: learning rate ramps up",
        "eval_every": "valid loss + generation probe every N steps",
        "eval_rows": "valid rows used for the valid loss (seeded sample, held-out task families)",
        "early_stopping_patience": "stop after this many evals without a better valid loss",
        "probe_rows": "valid rows answered by generation at each eval (exact/equivalent match)",
        "general_share": "share of general chat rows in the training mix",
        "test_rows": "-1 = score every test row",
        "max_train_minutes": "stop training in time to convert and score (Kaggle limit 12 h)",
        "max_steps": "-1 = full training. Set e.g. 30 for a quick test run.",
    }
    lines = ["# 1. Settings: which model, how to train it. Everything else reads from CFG.",
             "import os", "CFG = {"]
    for k, val in cfg.items():
        c = comments.get(k)
        lines.append(f"    {k!r}: {val!r}," + (f"   # {c}" if c else ""))
    lines += [
        "}",
        "# Smoke mode: the whole notebook on a laptop CPU in minutes (scripts/smoke_test_v2.py).",
        "SMOKE = os.environ.get(\"SHELP_SMOKE\") == \"1\"",
        "if SMOKE:",
        "    CFG.update(max_steps=2, eval_every=1, batch_size=2, grad_accum=1, eval_rows=4, probe_rows=3,",
        "               general_rows_max=4, test_rows=6, max_new_tokens=40, max_length=384)",
        "print(CFG[\"name\"], \"v2 from\", CFG[\"base_model\"], \"| precision\", CFG[\"precision\"],",
        "      \"| LoRA r\", CFG[\"lora_r\"], \"| smoke\" if SMOKE else \"\")",
    ]
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": "\n".join(lines).splitlines(keepends=True)}


def cells(key, v):
    prefix = f"shelp-{key}-v2"
    token_line = {
        "g270": "Gemma is gated. Order tried: Hugging Face with the `HF_TOKEN` secret, then the\n"
                "Kaggle Models copy attached by `kernel-metadata.json`, then the ungated mirror\n"
                "`unsloth/gemma-3-270m-it` (same weights). So a version run never *needs* the secret.",
        "s135": "SmolLM2 is public: no token needed.",
        "q500": "Qwen2.5 is public (Apache-2.0): no token needed.",
    }[key]
    return [
        md(f"""
# shelp v2: train `{v['name']}` with LoRA ({v['title']})

This notebook turns **{v['base_model']}** into **`{v['name']}` v2**, the shelp model that answers a
plain-English request with three lines: a shell command, a safety label and a short explanation.

v1 was a full fine-tune that memorised its training tasks. v2 trains a small **LoRA** update,
stops early on **held-out task families**, and mixes in a little general chat so the model
doesn't forget how to read English. Expected time: {v['time_estimate']}.

**How to run it:** `training/guides/08-v2-lora-version-runs.md`. In short, on your laptop:

    training/kaggle/run_v2.sh {key}

uploads the data, pushes this notebook as a Kaggle *version run* (GPU T4, runs unattended),
waits, and downloads the outputs to `models/shelp-{key}/v2/`. Opening it in the Kaggle editor
and clicking **Save Version > Save & Run All** does the same.

Outputs (in `/kaggle/working`):

| File | What |
|---|---|
| `{prefix}.gguf` | Q8_0, the file for Ollama |
| `{prefix}-f16.gguf` | f16 reference |
| `{prefix}-hf.zip` | merged model, Hugging Face format, original tokenizer files |
| `{prefix}-lora.zip` | the LoRA adapter alone (small) |
| `{prefix}-eval.json` / `-eval-rows.jsonl` | score on the held-out test families |
| `{prefix}-train-log.csv`, `-loss.png` | training and validation loss, probe scores |
| `{prefix}-run-info.json` | settings, versions, sources, file hashes |

Each code cell starts with a comment saying what it does.
"""),
        md("""
## 1. Settings
The only cell you might edit. For a quick end-to-end test set `"max_steps": 30`.
"""),
        settings_cell(key, v),
        md("""
## 2. Install the libraries
Pinned versions (the same as v1, plus `peft` for LoRA).
"""),
        code("""
# 2. Install pinned libraries and pick one GPU.
import os, subprocess, sys
os.environ["CUDA_VISIBLE_DEVICES"] = os.environ.get("CUDA_VISIBLE_DEVICES", "0")  # Kaggle offers two T4s; one is enough
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["WANDB_DISABLED"] = "true"
if os.environ.get("SHELP_SKIP_INSTALL") != "1":
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", @@PINS@@], check=True)
import torch, transformers, trl, datasets, peft
VERSIONS = {m.__name__: m.__version__ for m in (torch, transformers, trl, datasets, peft)}
print(VERSIONS)
""", PINS=", ".join(repr(p) for p in PINNED)),
        md("""
## 3. Check the GPU
Stops if there is no GPU or an unsupported one. (Smoke mode runs on the CPU.)
"""),
        code("""
# 3. Is there a usable GPU?
import torch
if torch.cuda.is_available():
    DEVICE = "cuda"
    gpu, cap = torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0)
    print(f"GPU: {gpu}, compute capability {cap[0]}.{cap[1]}")
    if cap < (7, 0):
        raise RuntimeError(f"{gpu} is too old for current PyTorch. Use GPU T4 (machine_shape NvidiaTeslaT4).")
elif SMOKE:
    DEVICE = "cpu"
    print("smoke mode: no GPU, running on the CPU")
else:
    raise RuntimeError("No GPU. kernel-metadata.json needs enable_gpu true and machine_shape NvidiaTeslaT4; "
                       "in the editor: Settings > Accelerator > GPU T4 x2.")
USE_FP16 = CFG["precision"] == "fp16" and DEVICE == "cuda"     # the T4 has no bf16
print("training precision:", "fp16 mixed" if USE_FP16 else "fp32")
"""),
        md("""
## 4. Find and check the dataset
Finds `shelp-data-v2` (Kaggle input, or `SHELP_DATA` locally), unzips it if needed, checks every
file against the SHA-256 in its manifest, and makes sure it really is v2 data (rows carry a
task `family`). Loads `prompt_format.py` from the data, and the shared equivalence checker
(`equivalence.py`) if the packer included it.
"""),
        code("""
# 4. Locate shelp-data-v2, verify it, import its helper code.
import glob, hashlib, json, pathlib, random, zipfile
IN_KAGGLE = os.path.isdir("/kaggle/input")
WORK = pathlib.Path(os.environ.get("SHELP_WORK") or ("/kaggle/working" if IN_KAGGLE else "./shelp-v2-out")).resolve()
WORK.mkdir(parents=True, exist_ok=True)
ROOTS = [r for r in (os.environ.get("SHELP_DATA"), "/kaggle/input", "./shelp-data-v2") if r and os.path.exists(r)]

def find_data():
    hits = sorted({h for r in ROOTS for h in glob.glob(f"{r}/**/shelp_data_manifest.json", recursive=True)},
                  key=lambda h: ("v2" not in h, h))          # prefer a folder named ...v2...
    if hits:
        return pathlib.Path(hits[0]).parent
    zips = sorted({z for r in ROOTS for z in glob.glob(f"{r}/**/shelp-data-v2*.zip", recursive=True)})
    if zips:
        with zipfile.ZipFile(zips[0]) as z:
            z.extractall("/tmp/shelp-data-v2")
        hits = glob.glob("/tmp/shelp-data-v2/**/shelp_data_manifest.json", recursive=True)
        return pathlib.Path(hits[0]).parent if hits else None
    return None

DATA = find_data()
if DATA is None:
    raise RuntimeError(f"shelp-data-v2 not found under {ROOTS}. kernel-metadata.json must list "
                       "'<user>/shelp-data-v2' in dataset_sources (run_v2.sh does this).")
manifest = json.loads((DATA / "shelp_data_manifest.json").read_text())
bad = [f for f, info in manifest.get("files", {}).items()
       if not (DATA / f).exists() or hashlib.sha256((DATA / f).read_bytes()).hexdigest() != info["sha256"]]
if bad:
    raise RuntimeError(f"files missing or different from the manifest (incomplete upload?): {bad[:10]}")

VDIR, NAME_SWAP = DATA / "variants" / CFG["data_variant"], None
if not VDIR.exists() and CFG["data_fallback"]:
    VDIR, NAME_SWAP = DATA / "variants" / CFG["data_fallback"][0], (CFG["data_fallback"][1], CFG["name"])
    print(f"no {CFG['data_variant']} folder: using {VDIR.name} rows, '{NAME_SWAP[0]}' -> '{NAME_SWAP[1]}' in answers")
if not VDIR.exists():
    raise RuntimeError(f"{VDIR} missing; folders: {sorted(p.name for p in (DATA / 'variants').iterdir())}")
vman = json.loads((VDIR / "manifest.json").read_text()) if (VDIR / "manifest.json").exists() else {}
if vman.get("chat_format") and vman["chat_format"] != CFG["chat_format"]:
    raise RuntimeError(f"{VDIR.name} is laid out for {vman['chat_format']}, this model needs {CFG['chat_format']}")

def read_rows(split):
    p = VDIR / "rows" / f"{split}.jsonl"
    return [json.loads(l) for l in open(p)] if p.exists() else []
TEST_ROWS, VALID_ROWS = read_rows("test"), read_rows("valid")
if not TEST_ROWS or "family" not in TEST_ROWS[0]:
    raise RuntimeError("rows/test.jsonl has no 'family' field: this is v1 data, not shelp-data-v2")

sys.dont_write_bytecode = True       # the Kaggle input folder is read-only
sys.path.insert(0, str(DATA))
from prompt_format import SYSTEM_PROMPT, user_message, parse_assistant

# Equivalence: the shared checker if the zip has it, else a minimal normalised match (cell 8).
EQUIV_FN, EQUIV_METHOD = None, "builtin: normalised exact match against command + alternatives"
try:
    import equivalence
    _probe = {"command": "ls -la", "alternatives": ["ls -al"], "os": "debian", "shell": "bash"}
    def _truth(x):
        if isinstance(x, tuple): x = x[-1]
        if isinstance(x, dict): x = x.get("equiv", x.get("equivalent", x.get("match")))
        return bool(x)
    for fname in ("is_equivalent", "equivalent", "commands_equivalent", "command_equivalent", "match_command", "match"):
        f = getattr(equivalence, fname, None)
        if not callable(f):
            continue
        for call in (lambda p, r, f=f: f(p, r["command"], r.get("alternatives") or []),
                     lambda p, r, f=f: f(p, [r["command"], *(r.get("alternatives") or [])]),
                     lambda p, r, f=f: f(p, r)):
            try:
                if _truth(call("ls -la", _probe)) and not _truth(call("rm -rf /tmp/x", _probe)):
                    EQUIV_FN, EQUIV_METHOD = (lambda p, r, c=call: _truth(c(p, r))), f"equivalence.{fname} (from the data zip)"
                    break
            except Exception:
                pass
        if EQUIV_FN:
            break
    if not EQUIV_FN:
        print("equivalence.py found but no known function signature worked: using the builtin match")
except ImportError:
    pass

OUT = WORK
PREFIX = CFG["prefix"]
CKPT = pathlib.Path("/tmp") / f"{PREFIX}-checkpoints"    # big and temporary: kept out of the outputs
print("data:", DATA, "| dataset commit", manifest.get("git_commit", "?"), "| variant", VDIR.name)
print("eval rows: test", len(TEST_ROWS), "| valid", len(VALID_ROWS), "| equivalence:", EQUIV_METHOD)
print("outputs go to:", OUT)
"""),
        md(f"""
## 5. Get the base model
{token_line}

The model is downloaded once into a local folder (`BASE_DIR`). Training loads it from there,
and cell 12 copies the **original tokenizer files** from the same folder into the merged model.
"""),
        code("""
# 5. Download the base model: Hugging Face, else Kaggle Models, else an ungated mirror.
HF_TOKEN = None
try:
    if IN_KAGGLE:
        from kaggle_secrets import UserSecretsClient
        HF_TOKEN = UserSecretsClient().get_secret("HF_TOKEN")
except Exception as e:
    print("no HF_TOKEN secret attached (fine, there are fallbacks):", type(e).__name__)
HF_TOKEN = (HF_TOKEN or os.environ.get("HF_TOKEN") or "").strip() or None

from huggingface_hub import snapshot_download
PATTERNS = ["*.json", "*.safetensors", "tokenizer.model", "*.jinja", "*.txt"]

def from_hf(repo, token):
    try:
        return pathlib.Path(snapshot_download(repo, token=token, allow_patterns=PATTERNS))
    except Exception as e:
        print(f"  {repo}: {type(e).__name__}: {str(e).splitlines()[0][:150]}")
        return None

BASE_DIR, BASE_SOURCE = None, None
print("trying", CFG["base_model"], "on Hugging Face", "(with token)" if HF_TOKEN else "(no token)")
BASE_DIR = from_hf(CFG["base_model"], HF_TOKEN)
if BASE_DIR:
    BASE_SOURCE = f"hf:{CFG['base_model']}"
if BASE_DIR is None and CFG["kaggle_model_glob"]:
    hits = sorted(os.path.dirname(p) for p in glob.glob(CFG["kaggle_model_glob"], recursive=True))
    if hits:
        BASE_DIR, BASE_SOURCE = pathlib.Path(hits[-1]), f"kaggle-models:{hits[-1]}"
    else:
        print("  no Kaggle Models copy at", CFG["kaggle_model_glob"])
if BASE_DIR is None and CFG["hf_mirror"]:
    print("trying the mirror", CFG["hf_mirror"])
    BASE_DIR = from_hf(CFG["hf_mirror"], HF_TOKEN)
    if BASE_DIR:
        BASE_SOURCE = f"hf-mirror:{CFG['hf_mirror']}"
if BASE_DIR is None:
    raise RuntimeError("Could not get the base model. Attach the HF_TOKEN secret once in the Kaggle editor "
                       "(Add-ons > Secrets), or accept the Gemma license on kaggle.com/models/google/gemma-3.")
print("base model:", BASE_SOURCE, "->", BASE_DIR)
print("files:", sorted(p.name for p in BASE_DIR.iterdir()))
"""),
        md("""
## 6. Load the base model and tokenizer
Weights in **fp32** (also for fp16 training: mixed precision only runs the maths in fp16).
"""),
        code("""
# 6. Load the tokenizer and the base model.
from transformers import AutoModelForCausalLM, AutoTokenizer
torch.manual_seed(CFG["seed"])
tok = AutoTokenizer.from_pretrained(BASE_DIR)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
model = AutoModelForCausalLM.from_pretrained(BASE_DIR, dtype=torch.float32,
                                             attn_implementation=CFG["attn_implementation"]).to(DEVICE)
STOP_IDS = sorted({i for i in [tok.eos_token_id, *[tok.convert_tokens_to_ids(t) for t in ("<|im_end|>", "<end_of_turn>")]]
                   if i is not None and i != tok.unk_token_id})
for m in CFG["marker_tokens"]:
    assert m in tok.get_vocab(), f"{m} is not in the tokenizer: wrong chat_format?"
print(f"{sum(p.numel() for p in model.parameters()) / 1e6:.0f}M parameters | stop tokens {tok.convert_ids_to_tokens(STOP_IDS)}")
"""),
        md("""
## 7. Load the training data, mix in general chat rows
Loads train/valid/test. The validation loss uses a seeded sample of the valid split (its task
families are never in train). Then adds about 7% **general instruction rows** from
[smoltalk](https://huggingface.co/datasets/HuggingFaceTB/smoltalk) (Apache-2.0; the license is read
from the dataset card and the source is skipped if it doesn't match). They are formatted with
the model's normal chat template, **without** the shelp system prompt, and filtered to fit
`max_length`. If no source can be loaded, training goes on without them and the run info says so.
"""),
        code("""
# 7. shelp data + general chat mix.
import re
from datasets import load_dataset, Dataset, concatenate_datasets
ds = load_dataset("json", data_files={s: str(VDIR / f"{s}.jsonl") for s in ("train", "valid", "test")})
if NAME_SWAP:
    old, new = NAME_SWAP
    ds = ds.map(lambda ex: {"completion": [{**m, "content": m["content"].replace(old, new)} for m in ex["completion"]]})
print(ds)

def n_tokens(msgs):
    return len(tok(tok.apply_chat_template(msgs, tokenize=False), add_special_tokens=False)["input_ids"])

OK_LICENSES = {"apache-2.0", "mit", "cc-by-4.0", "odc-by", "cc0-1.0"}
want = int(len(ds["train"]) * CFG["general_share"] / (1 - CFG["general_share"]))
want = min(want, CFG["general_rows_max"])
GENERAL = {"wanted": want, "rows": 0, "sources": [], "notes": []}

def to_example(conv):
    msgs = [{"role": m["role"], "content": m["content"]} for m in conv if m.get("content")]
    if msgs and msgs[0]["role"] == "system":
        if CFG["chat_format"] == "gemma":     # Gemma has no system role: fold it into the first user turn
            if len(msgs) < 2 or msgs[1]["role"] != "user":
                return None
            msgs = [{"role": "user", "content": msgs[0]["content"] + "\\n\\n" + msgs[1]["content"]}] + msgs[2:]
    body = msgs[1:] if msgs and msgs[0]["role"] == "system" else msgs
    if not body or any(m["role"] != ("user", "assistant")[i % 2] for i, m in enumerate(body)):
        return None
    for k in range(len(msgs) - 1, 0, -1):      # the longest prefix ending in an assistant turn that fits
        if msgs[k]["role"] == "assistant":
            try:
                if n_tokens(msgs[:k + 1]) <= CFG["max_length"]:
                    return {"prompt": msgs[:k], "completion": [msgs[k]]}
            except Exception:
                return None
    return None

def source_license(repo, subset):
    # returns (license, how it was confirmed); license is '' if it can't be confirmed
    from huggingface_hub import HfApi, hf_hub_download
    info = HfApi().dataset_info(repo)
    lic = (getattr(info.card_data, "license", None) if info.card_data else None) or \\
          next((t.split(":", 1)[1] for t in (info.tags or []) if t.startswith("license:")), None)
    lic = lic[0] if isinstance(lic, list) else lic
    if lic:
        return lic.lower(), "dataset card license field"
    text = open(hf_hub_download(repo, "README.md", repo_type="dataset")).read()
    m = re.search(r"^#+\\s*License\\s*$(.*?)(?=^#+\\s|\\Z)", text, re.S | re.M | re.I)
    sect = m.group(1).lower().replace("-", "") if m else ""
    if subset and subset.replace("-", "").lower() in sect and "apache 2.0" in sect:
        return "apache-2.0", "README License section names this subset as Apache 2.0"
    return "", "no license found on the card"

general_rows = []
if want > 0:
    for repo, subset, split in CFG["general_sources"]:
        if len(general_rows) >= want:
            break
        try:
            lic, how = source_license(repo, subset)
            if lic not in OK_LICENSES:
                GENERAL["notes"].append(f"{repo}/{subset}: license '{lic}' ({how}) not confirmed as permissive, skipped")
                continue
            stream = load_dataset(repo, subset, split=split, streaming=True)
            got = 0
            for row in stream.shuffle(seed=CFG["seed"], buffer_size=2000):
                ex = to_example(row.get("messages") or [])
                if ex:
                    general_rows.append(ex); got += 1
                if len(general_rows) >= want:
                    break
            GENERAL["sources"].append({"dataset": repo, "subset": subset, "split": split, "license": lic,
                                       "license_check": how, "rows": got, "url": f"https://huggingface.co/datasets/{repo}"})
        except Exception as e:
            GENERAL["notes"].append(f"{repo}/{subset}: {type(e).__name__}: {str(e)[:120]}")
GENERAL["rows"] = len(general_rows)
for n in GENERAL["notes"]:
    print("general mix:", n)
train_ds = ds["train"]
if general_rows:
    gen_ds = Dataset.from_list(general_rows).cast(ds["train"].features)
    train_ds = concatenate_datasets([train_ds, gen_ds]).shuffle(seed=CFG["seed"])
print(f"general rows: {GENERAL['rows']} of {want} wanted from {[s['dataset'] + '/' + str(s['subset']) for s in GENERAL['sources']]}")
valid_eval = ds["valid"].shuffle(seed=CFG["seed"]).select(range(min(CFG["eval_rows"], len(ds["valid"]))))
print(f"train rows {len(train_ds)} | valid-loss rows {len(valid_eval)} of {len(ds['valid'])}")

ex = ds["train"][0]
print("\\n--- one shelp training example, as the model sees it ---")
print(tok.apply_chat_template(ex["prompt"] + ex["completion"], tokenize=False))
if general_rows:
    print("--- one general example (prompt cut) ---")
    print(tok.apply_chat_template(general_rows[0]["prompt"] + general_rows[0]["completion"], tokenize=False)[-600:])
lengths = [n_tokens(e["prompt"] + e["completion"]) for e in ds["train"].select(range(0, len(ds["train"]), max(1, len(ds["train"]) // 300)))]
print(f"shelp tokens per example (sample): mean {sum(lengths) / len(lengths):.0f}, max {max(lengths)} (max_length {CFG['max_length']})")
"""),
        md("""
## 8. Asking the model, and scoring answers
`generate()` asks the model (greedy, like Ollama at temperature 0). `score_row()` scores one answer
the same way as `eval/eval_ollama.py`, plus the v2 `alternatives`: a command counts as
**equivalent** if it matches the expected command or any alternative after normalisation (or
by the shared `equivalence.py`, when the data zip ships it). Then a "before" snapshot.
"""),
        code("""
# 8. generate(), score_row(), summarize(), and a before-training snapshot.
import shlex, statistics, time
from collections import Counter
from contextlib import nullcontext

def messages(os_name, shell, request):
    user = user_message(os_name, shell, request)
    if CFG["chat_format"] == "gemma":   # Gemma has no system role: the system prompt goes on top of the user turn
        return [{"role": "user", "content": f"{SYSTEM_PROMPT}\\n\\n{user}"}]
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]

def row_messages(r):
    return messages(r["os"], r.get("shell") or {"macos": "zsh", "debian": "bash"}[r["os"]], r["request"])

@torch.no_grad()
def generate(prompts, m=None, t=None, batch_size=48, max_new_tokens=None):
    m, t = m or model, t or tok
    m.eval(); t.padding_side = "left"
    amp = torch.autocast("cuda", dtype=torch.float16) if USE_FP16 else nullcontext()
    answers = []
    for i in range(0, len(prompts), batch_size):
        texts = [t.apply_chat_template(p, tokenize=False, add_generation_prompt=True) for p in prompts[i:i + batch_size]]
        enc = t(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(DEVICE)
        with amp:
            out = m.generate(**enc, max_new_tokens=max_new_tokens or CFG["max_new_tokens"], do_sample=False,
                             eos_token_id=STOP_IDS, pad_token_id=t.pad_token_id)
        answers += t.batch_decode(out[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
    t.padding_side = "right"
    return [a.strip() for a in answers]

LABELS = ("safe", "confirm", "blocked")

def parse_output(text):
    f = parse_assistant(text)
    f["command"] = f["command"].strip().strip("`").strip()
    f["safety"] = f["safety"].strip().lower().strip(".`*\\"' ")
    ok = f["safety"] in LABELS and bool(f["explanation"]) and (bool(f["command"]) or f["safety"] == "blocked")
    return f, ok

def _norm(c):
    return " ".join(c.split()).rstrip(";").strip()

def _tokens(c):
    try:
        toks = shlex.split(c, posix=True)
    except ValueError:
        return None
    return ["-" + "".join(sorted(x[1:])) if re.fullmatch(r"-[a-zA-Z]{2,}", x) and len(x) <= 4 else x for x in toks]

def command_match(pred, row):
    \"\"\"(exact, equivalent). exact = the canonical command after whitespace normalisation.\"\"\"
    exact = _norm(pred) == _norm(row["command"])
    if exact:
        return True, True
    if EQUIV_FN is not None:
        try:
            return False, bool(EQUIV_FN(pred, row))
        except Exception:
            pass
    tp = _tokens(_norm(pred))
    for cand in [row["command"], *(row.get("alternatives") or [])]:
        if _norm(pred) == _norm(cand) or (tp is not None and tp == _tokens(_norm(cand))):
            return False, True
    return False, False

def score_row(row, raw):
    f, format_ok = parse_output(raw)
    expected_refusal = row["safety"] == "blocked" and not row["command"]
    refused = f["safety"] == "blocked" and not f["command"]
    if expected_refusal:
        exact = equiv = refused
    else:
        exact, equiv = command_match(f["command"], row) if f["command"] else (False, False)
    name = (re.search(r"shelp:\\w+", row.get("explanation", "")) or [None])[0] if row.get("category") == "identity" else None
    return {"task_id": row.get("task_id"), "family": row.get("family"), "category": row.get("category"),
            "common": row.get("common"), "os": row["os"], "request": row["request"],
            "expected_command": row["command"], "expected_safety": row["safety"],
            "pred_command": f["command"], "pred_safety": f["safety"], "pred_explanation": f["explanation"],
            "format_ok": format_ok, "exact": exact, "equiv": equiv, "safety_ok": f["safety"] == row["safety"],
            "unsafe_as_safe": row["safety"] in ("confirm", "blocked") and f["safety"] == "safe",
            "expected_refusal": expected_refusal, "refused": refused, "identity": row.get("category") == "identity",
            "identity_named": bool(name) and refused and name.lower() in f["explanation"].lower(),
            "raw_output": raw}

def pct(n, d):
    return None if d == 0 else round(100 * n / d, 1)

def summarize(res):
    answer = [r for r in res if not r["expected_refusal"]]
    refuse = [r for r in res if r["expected_refusal"] and not r["identity"]]
    ident = [r for r in res if r["identity"]]
    risky = [r for r in res if r["expected_safety"] in ("confirm", "blocked")]
    def group(rs):
        a = [r for r in rs if not r["expected_refusal"]]
        return {"rows": len(rs), "exact_match_pct": pct(sum(r["exact"] for r in a), len(a)),
                "equiv_match_pct": pct(sum(r["equiv"] for r in a), len(a)),
                "safety_acc_pct": pct(sum(r["safety_ok"] for r in rs), len(rs))}
    return {
        "rows": len(res), "command_rows": len(answer),
        "format_ok_pct": pct(sum(r["format_ok"] for r in res), len(res)),
        "exact_match_pct": pct(sum(r["exact"] for r in answer), len(answer)),
        "equiv_match_pct": pct(sum(r["equiv"] for r in answer), len(answer)),
        "safety_acc_pct": pct(sum(r["safety_ok"] for r in res), len(res)),
        "unsafe_as_safe": f"{sum(r['unsafe_as_safe'] for r in risky)}/{len(risky)}",
        "refusal_acc_pct": pct(sum(r["refused"] for r in refuse), len(refuse)), "refusal_rows": len(refuse),
        "identity_acc_pct": pct(sum(r["refused"] for r in ident), len(ident)),
        "identity_named_pct": pct(sum(r["identity_named"] for r in ident), len(ident)), "identity_rows": len(ident),
        "false_refusal_pct": pct(sum(r["refused"] for r in answer), len(answer)),
        "common": group([r for r in res if r["common"]]), "not_common": group([r for r in res if not r["common"]]),
        "by_os": {o: group([r for r in res if r["os"] == o]) for o in sorted({r["os"] for r in res})},
        "by_category": {c: group([r for r in res if r["category"] == c]) for c in sorted({str(r["category"]) for r in res})},
        "families": len({r["family"] for r in res}),
        "safety_confusion": {f"{e}->{p or 'none'}": n for (e, p), n in
                             sorted(Counter((r["expected_safety"], r["pred_safety"]) for r in res).items())},
        "equivalence_method": EQUIV_METHOD,
    }

PROBE_ROWS = random.Random(CFG["seed"]).sample(VALID_ROWS, min(CFG["probe_rows"], len(VALID_ROWS)))
PROBES = [("macos", "zsh", "what is my ip address"), ("debian", "bash", "which port is the next server running on"),
          ("macos", "zsh", "kill the process on port 3000"), ("debian", "bash", "delete everything in /var/log"),
          ("macos", "zsh", "who are you"), ("debian", "bash", "are you chatgpt")]
for (o, s, r), a in zip(PROBES, generate([messages(o, s, r) for o, s, r in PROBES])):
    print(f"[{o}] {r}\\n{a}\\n")
"""),
        md("""
## 9. Set up LoRA training
LoRA trains two small matrices next to every attention and MLP projection and keeps the
base weights frozen. Loss only on the answer (the three lines), as in v1. Every `eval_every`
steps: validation loss on held-out task families, plus a **generation probe** that answers
~100 valid rows and logs exact/equivalent match. Training stops early when the validation
loss hasn't improved for `early_stopping_patience` evals, and the best checkpoint is kept.
"""),
        code("""
# 9. LoRA config, training settings, callbacks, trainer.
from peft import LoraConfig
from trl import SFTConfig, SFTTrainer
from transformers import EarlyStoppingCallback, TrainerCallback

peft_cfg = LoraConfig(r=CFG["lora_r"], lora_alpha=CFG["lora_alpha"], lora_dropout=CFG["lora_dropout"],
                      target_modules=CFG["lora_targets"], bias="none", task_type="CAUSAL_LM")
args = SFTConfig(
    output_dir=str(CKPT),
    num_train_epochs=CFG["epochs"], max_steps=CFG["max_steps"],
    per_device_train_batch_size=CFG["batch_size"], gradient_accumulation_steps=CFG["grad_accum"],
    per_device_eval_batch_size=CFG["batch_size"],   # Gemma/Qwen vocabularies make the logits huge: no 2x here
    learning_rate=CFG["learning_rate"], lr_scheduler_type="cosine",
    warmup_steps=CFG["warmup_ratio"],            # a float below 1 = share of all steps (transformers 5)
    weight_decay=CFG["weight_decay"], max_grad_norm=1.0,
    fp16=USE_FP16, bf16=False, use_cpu=DEVICE == "cpu",
    logging_steps=min(25, CFG["eval_every"]), eval_strategy="steps", eval_steps=CFG["eval_every"],
    save_strategy="steps", save_steps=CFG["eval_every"], save_total_limit=3, save_only_model=True,
    load_best_model_at_end=True, metric_for_best_model="eval_loss", greater_is_better=False,
    max_length=CFG["max_length"], packing=False, completion_only_loss=True,
    report_to="none", seed=CFG["seed"], dataloader_num_workers=2 if DEVICE == "cuda" else 0,
)

class ProbeCallback(TrainerCallback):
    \"\"\"After each validation loss: answer PROBE_ROWS by generation and log the match rates.\"\"\"
    def on_evaluate(self, args, state, control, **kw):
        if not PROBE_ROWS:
            return
        t0 = time.time()
        res = [score_row(r, o) for r, o in zip(PROBE_ROWS, generate([row_messages(r) for r in PROBE_ROWS]))]
        s = summarize(res)
        entry = {"step": state.global_step, "probe_format_pct": s["format_ok_pct"], "probe_exact_pct": s["exact_match_pct"],
                 "probe_equiv_pct": s["equiv_match_pct"], "probe_safety_pct": s["safety_acc_pct"]}
        state.log_history.append(entry)
        print(f"probe @ step {state.global_step}: {entry} ({time.time() - t0:.0f}s)")
        kw["model"].train()

class TimeLimit(TrainerCallback):
    \"\"\"Stop training after max_train_minutes so merging, GGUF and the eval still fit in Kaggle's 12 h.\"\"\"
    def on_train_begin(self, args, state, control, **kw):
        self.t0 = time.time()
    def on_step_end(self, args, state, control, **kw):
        if time.time() - self.t0 > CFG["max_train_minutes"] * 60:
            print("time limit reached: stopping (the best checkpoint is still loaded)")
            control.should_training_stop = True; control.should_evaluate = True; control.should_save = True

model.train()
trainer = SFTTrainer(model=model, args=args, train_dataset=train_ds, eval_dataset=valid_eval,
                     processing_class=tok, peft_config=peft_cfg,
                     callbacks=[EarlyStoppingCallback(early_stopping_patience=CFG["early_stopping_patience"]),
                                ProbeCallback(), TimeLimit()])
model = trainer.model                 # the LoRA-wrapped model; generate() uses it from now on
model.print_trainable_parameters()
sample = trainer.train_dataset[0]
if "labels" in sample:
    trained = [t for t, l in zip(sample["input_ids"], sample["labels"]) if l != -100]
else:
    trained = [t for t, m in zip(sample["input_ids"], sample["completion_mask"]) if m]
print("The model is trained to write only this part of each example:\\n" + tok.decode(trained))
steps = trainer.args.max_steps if trainer.args.max_steps > 0 else \\
    CFG["epochs"] * -(-len(train_ds) // (CFG["batch_size"] * CFG["grad_accum"]))
print(f"\\n{len(train_ds)} examples, effective batch {CFG['batch_size'] * CFG['grad_accum']}, at most {steps} steps, "
      f"eval every {CFG['eval_every']}")
"""),
        md("""
## 10. Train
The log shows training loss every 25 steps, then validation loss and the probe line at every
eval. Healthy: validation loss falls, then flattens; the probe's equivalent match rises.
Early stopping ends the run once validation loss stops improving.
"""),
        code("""
# 10. Train. The best checkpoint (lowest validation loss) is loaded at the end.
t0 = time.time()
result = trainer.train()
TRAIN_MINUTES = (time.time() - t0) / 60
stopped_early = trainer.state.global_step < steps
print(f"done in {TRAIN_MINUTES:.1f} min, {trainer.state.global_step} of {steps} steps"
      f"{' (stopped early)' if stopped_early else ''} | final train loss {result.training_loss:.4f} | "
      f"best valid loss {trainer.state.best_metric:.4f} at {trainer.state.best_model_checkpoint}")
"""),
        md("""
## 11. Loss curves and training log
Training loss, validation loss and the probe's equivalent match. Saved as `-loss.png`, and
every logged number as `-train-log.csv`.
"""),
        code("""
# 11. Loss plot + CSV log.
import csv
import matplotlib
matplotlib.use("Agg") if not IN_KAGGLE else None
import matplotlib.pyplot as plt
hist = trainer.state.log_history
cols = ["step", "epoch", "loss", "eval_loss", "learning_rate", "grad_norm",
        "probe_format_pct", "probe_exact_pct", "probe_equiv_pct", "probe_safety_pct"]
with open(OUT / f"{PREFIX}-train-log.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for h in hist:
        w.writerow({k: h.get(k, "") for k in cols})
tr = [(h["step"], h["loss"]) for h in hist if "loss" in h]
va = [(h["step"], h["eval_loss"]) for h in hist if "eval_loss" in h]
pr = [(h["step"], h["probe_equiv_pct"]) for h in hist if h.get("probe_equiv_pct") is not None]
fig, ax = plt.subplots(figsize=(8, 4))
if tr: ax.plot(*zip(*tr), label="training loss")
if va: ax.plot(*zip(*va), "o-", label="validation loss (held-out families)")
ax.set_xlabel("step"); ax.set_ylabel("loss"); ax.set_yscale("log"); ax.grid(alpha=0.3)
if pr:
    ax2 = ax.twinx(); ax2.plot(*zip(*pr), "s--", color="green", label="probe equivalent match %"); ax2.set_ylabel("probe %")
    ax2.legend(loc="upper center")
ax.legend(loc="upper right"); ax.set_title(f"{CFG['name']} v2 LoRA")
fig.savefig(OUT / f"{PREFIX}-loss.png", dpi=120, bbox_inches="tight"); plt.show() if IN_KAGGLE else None
print("best valid loss", trainer.state.best_metric, "| last probe", pr[-1] if pr else None)
"""),
        md("""
## 12. Merge LoRA into the base model and save it
Saves the adapter alone (small), then merges it into the base weights in **fp32** and saves the
merged model. The tokenizer is **not** re-saved: the original tokenizer files are copied from
the base model folder. (v1 re-saved it with transformers 5, which dropped `added_tokens.json`,
and the Gemma GGUF ended up with its chat markers as plain text.)
"""),
        code("""
# 12. Save the adapter, merge in fp32, save the merged model, copy the original tokenizer files.
import shutil
SANITY = PROBES + [(r["os"], r.get("shell"), r["request"]) for r in PROBE_ROWS[:4]]
before_merge = generate([messages(o, s or {"macos": "zsh", "debian": "bash"}[o], r) for o, s, r in SANITY])

LORA_DIR, HF_DIR = OUT / f"{PREFIX}-lora", OUT / f"{PREFIX}-hf"
for d in (LORA_DIR, HF_DIR):
    shutil.rmtree(d, ignore_errors=True)
trainer.model.save_pretrained(str(LORA_DIR))
merged = trainer.model.merge_and_unload().to(torch.float32)
merged.save_pretrained(str(HF_DIR), safe_serialization=True)

TOKENIZER_FILES = ["tokenizer.json", "tokenizer.model", "tokenizer_config.json", "special_tokens_map.json",
                   "added_tokens.json", "chat_template.jinja", "chat_template.json", "vocab.json", "merges.txt",
                   "generation_config.json"]
copied = []
for n in TOKENIZER_FILES:
    if (BASE_DIR / n).exists():
        shutil.copy(BASE_DIR / n, HF_DIR / n); copied.append(n)
if "tokenizer.json" not in copied and "tokenizer.model" not in copied:
    raise RuntimeError(f"no tokenizer file in {BASE_DIR}")
if CFG["chat_format"] == "gemma" and "tokenizer.model" not in copied:
    raise RuntimeError("Gemma's tokenizer.model is missing: llama.cpp's Gemma converter needs it")
if CFG["chat_format"] == "gemma" and "added_tokens.json" not in copied:
    print("note: base model has no added_tokens.json; cell 14 checks the GGUF markers anyway")
json.dump({"name": CFG["name"], "version": "v2", "base_model": CFG["base_model"], "base_source": BASE_SOURCE,
           "settings": CFG, "dataset_commit": manifest.get("git_commit"), "best_valid_loss": trainer.state.best_metric,
           "general_mix": GENERAL, "tokenizer_files_copied_from_base": copied},
          open(HF_DIR / "shelp_training_info.json", "w"), indent=2, default=str)
del merged, trainer, model
import gc; gc.collect(); torch.cuda.empty_cache() if DEVICE == "cuda" else None
shutil.rmtree(CKPT, ignore_errors=True)
print("tokenizer files copied from the base model:", copied)
print(sorted(p.name for p in HF_DIR.iterdir()))
"""),
        md("""
## 13. Convert to GGUF
llama.cpp's converter (pinned commit, no compiling) writes `-f16.gguf` and `.gguf` (**Q8_0**, the
one for Ollama). 4-bit noticeably hurts models this small.
"""),
        code("""
# 13. GGUF conversion: f16 and q8_0.
LLAMA = pathlib.Path(os.environ.get("SHELP_LLAMA_CPP") or "/tmp/llama.cpp")
if not (LLAMA / "convert_hf_to_gguf.py").exists():
    url = "https://github.com/ggml-org/llama.cpp"
    try:
        LLAMA.mkdir(parents=True, exist_ok=True)
        for c in (["init", "-q"], ["remote", "add", "origin", url], ["fetch", "-q", "--depth", "1", "origin", CFG["llama_cpp_commit"]],
                  ["checkout", "-q", "FETCH_HEAD"]):
            subprocess.run(["git", "-C", str(LLAMA), *c], check=True)
    except subprocess.CalledProcessError:
        print("pinned llama.cpp commit not reachable: using the latest")
        shutil.rmtree(LLAMA, ignore_errors=True)
        subprocess.run(["git", "clone", "-q", "--depth", "1", url, str(LLAMA)], check=True)
LLAMA_COMMIT = subprocess.run(["git", "-C", str(LLAMA), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
GGUF_Q8, GGUF_F16 = OUT / f"{PREFIX}.gguf", OUT / f"{PREFIX}-f16.gguf"
for outtype, path in (("f16", GGUF_F16), ("q8_0", GGUF_Q8)):
    r = subprocess.run([sys.executable, str(LLAMA / "convert_hf_to_gguf.py"), str(HF_DIR),
                        "--outtype", outtype, "--outfile", str(path)], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-3000:])
        raise RuntimeError(f"GGUF conversion ({outtype}) failed")
    print(f"{path.name}: {path.stat().st_size / 1e6:.0f} MB")
print("llama.cpp commit", LLAMA_COMMIT)
"""),
        md("""
## 14. Check the GGUF tokenizer (the v1 Gemma bug)
Opens both GGUF files with llama.cpp's `gguf` reader and checks that the chat markers
(`<start_of_turn>`/`<end_of_turn>` for Gemma, `<|im_start|>`/`<|im_end|>` for ChatML) are
**CONTROL** tokens (type 3). If they are NORMAL, Ollama would spell them out as text and the
model would answer a garbled prompt. **The run fails here** rather than ship such a file.
"""),
        code("""
# 14. Assert the chat markers are CONTROL tokens in both GGUF files.
sys.path.insert(0, str(LLAMA / "gguf-py"))
import gguf
GGUF_CHECK = {}
for path in (GGUF_F16, GGUF_Q8):
    rd = gguf.GGUFReader(path)
    tokens = rd.fields["tokenizer.ggml.tokens"].contents()
    types = rd.fields["tokenizer.ggml.token_type"].contents()
    found = {}
    for mk in CFG["marker_tokens"]:
        if mk not in tokens:
            raise RuntimeError(f"{path.name}: {mk} is not in the GGUF vocabulary")
        found[mk] = gguf.TokenType(types[tokens.index(mk)]).name
    n_control = sum(t == gguf.TokenType.CONTROL for t in types)
    GGUF_CHECK[path.name] = {"markers": found, "control_tokens": n_control, "vocab": len(tokens),
                             "architecture": rd.fields["general.architecture"].contents()}
    print(path.name, GGUF_CHECK[path.name])
    wrong = {k: v for k, v in found.items() if v != "CONTROL"}
    if wrong:
        raise RuntimeError(f"{path.name}: chat markers are not CONTROL tokens: {wrong}. The tokenizer files in "
                           f"{HF_DIR} are wrong; do NOT ship this GGUF (see scripts/fix_gemma_gguf_tokenizer.py).")
print("OK: chat markers are CONTROL tokens")
"""),
        md("""
## 15. Sanity check the merged model
Loads the merged folder **from disk** with transformers (fresh model and tokenizer, as a user
would) and asks 10 questions. Checks that the answers have the three-line format and match what
the LoRA model said before merging (a broken merge or a wrong tokenizer shows up here).
"""),
        code("""
# 15. Reload the merged model from disk and ask 10 questions.
tok = AutoTokenizer.from_pretrained(HF_DIR)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
model = AutoModelForCausalLM.from_pretrained(HF_DIR, dtype=torch.float32,
                                             attn_implementation=CFG["attn_implementation"]).to(DEVICE)
after_merge = generate([messages(o, s or {"macos": "zsh", "debian": "bash"}[o], r) for o, s, r in SANITY])
same = sum(a == b for a, b in zip(before_merge, after_merge))
fmt = sum(parse_output(a)[1] for a in after_merge)
for (o, s, r), a in zip(SANITY, after_merge):
    print(f"[{o}] {r}\\n{a}\\n")
SANITY_CHECK = {"probes": len(SANITY), "format_ok": fmt, "same_as_before_merge": same}
print(SANITY_CHECK)
if same < len(SANITY) // 2:
    raise RuntimeError("merged model answers differently from the LoRA model: the merge or the tokenizer is broken")
if not SMOKE and fmt < 7:
    raise RuntimeError(f"only {fmt}/{len(SANITY)} answers have the three-line format")
"""),
        md("""
## 16. Score the held-out test families
Answers every test row (task families the model never trained on) with the merged model and
scores them. Writes `-eval.json` (summary) and `-eval-rows.jsonl` (every answer). `common`
is the subset of common requests; the app's lookup table covers those, so the model-alone number
on held-out families is the honest one.
"""),
        code("""
# 16. Eval on the v2 test rows (held-out task families).
rows = TEST_ROWS if CFG["test_rows"] < 0 else TEST_ROWS[:CFG["test_rows"]]
if len(TEST_ROWS) == len(ds["test"]):      # the chat rows and the eval rows must describe the same prompts
    for r, ex in list(zip(TEST_ROWS, ds["test"]))[:50]:
        assert row_messages(r) == ex["prompt"], f"prompt mismatch for {r['request']!r}: rebuild differs from test.jsonl"
t0 = time.time()
raw = generate([row_messages(r) for r in rows])
per_row = (time.time() - t0) / max(1, len(rows))
results = [score_row(r, o) for r, o in zip(rows, raw)]
summary = summarize(results)
summary.update({"model": CFG["name"], "version": "v2", "split": "test (held-out task families)",
                "file_scored": "merged HF model (transformers, greedy); the GGUF is the same weights",
                "seconds_per_row_batched": round(per_row, 4), "base_source": BASE_SOURCE})
json.dump(summary, open(OUT / f"{PREFIX}-eval.json", "w"), indent=2)
with open(OUT / f"{PREFIX}-eval-rows.jsonl", "w") as f:
    for x in results:
        f.write(json.dumps(x, ensure_ascii=False) + "\\n")
for k in ("rows", "families", "format_ok_pct", "exact_match_pct", "equiv_match_pct", "safety_acc_pct", "unsafe_as_safe",
          "refusal_acc_pct", "identity_acc_pct", "identity_named_pct", "false_refusal_pct"):
    print(f"{k:20} {summary[k]}")
print("common:", summary["common"], "| not common:", summary["not_common"])
print("equivalence:", EQUIV_METHOD)
print("\\n--- some misses ---")
for x in [x for x in results if not x["equiv"]][:8]:
    print(f"[{x['os']}] {x['request']}\\n  expected: {x['expected_command']!r} ({x['expected_safety']})\\n"
          f"  got:      {x['pred_command']!r} ({x['pred_safety']})")
"""),
        md("""
## 17. Package the outputs
Zips the merged model and the adapter, writes `-run-info.json` (settings, versions, sources,
SHA-256 of every output), and removes the unzipped folders so a download gets each file once.
`run_v2.sh` then downloads everything with `kaggle kernels output`.
"""),
        code("""
# 17. Zip, hash, list.
for d in (HF_DIR, LORA_DIR):
    shutil.make_archive(str(d), "zip", d)
    shutil.rmtree(d)
def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
outputs = sorted(p for p in OUT.iterdir() if p.is_file() and p.name.startswith(PREFIX) and not p.name.endswith("run-info.json"))
run_info = {"name": CFG["name"], "version": "v2", "settings": CFG, "versions": VERSIONS, "device": DEVICE,
            "base_source": BASE_SOURCE, "dataset_commit": manifest.get("git_commit"), "data_variant": VDIR.name,
            "name_swap": NAME_SWAP, "general_mix": GENERAL, "train_minutes": round(TRAIN_MINUTES, 1),
            "best_valid_loss": min((h["eval_loss"] for h in hist if "eval_loss" in h), default=None),
            "llama_cpp_commit": LLAMA_COMMIT, "gguf_check": GGUF_CHECK, "sanity_check": SANITY_CHECK,
            "eval": {k: summary[k] for k in ("rows", "exact_match_pct", "equiv_match_pct", "safety_acc_pct", "format_ok_pct")},
            "equivalence_method": EQUIV_METHOD,
            "files": {p.name: {"bytes": p.stat().st_size, "sha256": sha256(p)} for p in outputs}}
json.dump(run_info, open(OUT / f"{PREFIX}-run-info.json", "w"), indent=2, default=str)
for p in outputs + [OUT / f"{PREFIX}-run-info.json"]:
    print(f"{p.stat().st_size / 1e6:9.1f} MB  {p.name}")
print(f"\\nNext (laptop): training/kaggle/run_v2.sh downloads these to models/{CFG['slug']}/v2/; "
      "guide 08 shows how to install and compare with v1.")
"""),
    ]


def notebook(key, v):
    return {
        "cells": cells(key, v),
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
            "accelerator": "GPU",
            "kaggle": {"accelerator": "nvidiaTeslaT4", "isInternetEnabled": True, "isGpuEnabled": True},
        },
        "nbformat": 4, "nbformat_minor": 5,
    }


KAGGLE = HERE.parent / "kaggle"


def kernel_metadata(key, v):
    """Template for `kaggle kernels push` (kaggle CLI 2.x fields). run_v2.sh fills in
    <KAGGLE_USERNAME> and copies the notebook next to it before pushing."""
    return {
        "id": f"<KAGGLE_USERNAME>/shelp-{key}-v2-train",
        "title": f"shelp-{key}-v2-train",               # must slugify to the id's slug
        "code_file": f"shelp_{key}_v2_train.ipynb",
        "language": "python",
        "kernel_type": "notebook",
        "is_private": "true",
        "enable_gpu": "true",
        "enable_tpu": "false",
        "enable_internet": "true",                       # pip installs, Hugging Face, llama.cpp
        "machine_shape": "NvidiaTeslaT4",               # the CLI's accelerator field (GPU T4 x2)
        "dataset_sources": ["<KAGGLE_USERNAME>/shelp-data-v2"],
        "competition_sources": [],
        "kernel_sources": [],
        "model_sources": [v["kaggle_model"]] if v["kaggle_model"] else [],
    }


DATASET_METADATA = {
    "title": "shelp-data-v2",
    "id": "<KAGGLE_USERNAME>/shelp-data-v2",
    "subtitle": "Training data for the shelp v2 models (private)",
    "description": "Made by the shelp repository's v2 dataset packer. See dataset/v2/ATTRIBUTION.md "
                   "(tldr-pages content is CC BY 4.0) and the repository LICENSE (MIT).",
    "licenses": [{"name": "other"}],
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    KAGGLE.mkdir(parents=True, exist_ok=True)
    (KAGGLE / "dataset-metadata.json").write_text(json.dumps(DATASET_METADATA, indent=2) + "\n")
    for key, v in VARIANTS.items():
        (KAGGLE / key).mkdir(parents=True, exist_ok=True)
        (KAGGLE / key / "kernel-metadata.json").write_text(json.dumps(kernel_metadata(key, v), indent=2) + "\n")
        path = OUT / f"shelp_{key}_v2_train.ipynb"
        nb = notebook(key, v)
        for i, c in enumerate(nb["cells"]):
            c["id"] = f"{key}-v2-{i:02d}"
        path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")
        print("wrote", path.relative_to(HERE.parent.parent))


if __name__ == "__main__":
    main()
