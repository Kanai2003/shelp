#!/usr/bin/env python3
"""Write training/notebooks/shelp_s135_train.ipynb and shelp_g270_train.ipynb.

Both notebooks come from the one template below, so they can never drift
apart. Only the SETTINGS differ (base model, precision, learning rate...).
Edit this file, then run it again:

    python3 training/scripts/make_notebooks.py
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "notebooks"

# Library versions the notebooks were tested with. Pinned so a library
# update next month can't silently change training.
PINNED = ["transformers==5.27.1", "trl==1.20.0", "datasets==5.2.0", "accelerate==1.16.0",
          "sentencepiece", "protobuf"]

VARIANTS = {
    "s135": dict(
        name="shelp:s135", slug="shelp-s135", title="SmolLM2-135M",
        base_model="HuggingFaceTB/SmolLM2-135M-Instruct", chat_format="chatml",
        precision="fp16", needs_hf_token=False, attn_implementation="sdpa",
        epochs=3, learning_rate=1e-4, batch_size=16, grad_accum=2,
        time_estimate="about 15-30 minutes on one T4",
        precision_note="fp16 mixed precision: the weights stay in fp32, the heavy maths runs in "
                       "fp16. Fast on a T4 and safe for SmolLM2.",
    ),
    "g270": dict(
        name="shelp:g270", slug="shelp-g270", title="Gemma 3 270M",
        base_model="google/gemma-3-270m-it", chat_format="gemma",
        precision="fp32", needs_hf_token=True, attn_implementation="eager",
        epochs=3, learning_rate=5e-5, batch_size=8, grad_accum=4,
        time_estimate="about 45-90 minutes on one T4",
        precision_note="fp32 (full precision). Gemma's activations can exceed fp16's range and turn "
                       "the loss into NaN, and the T4 has no bf16, so fp32 is the safe choice. "
                       "It is slower, but a 270M model still fits easily.",
    ),
}


def md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def code(text):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": text.strip("\n").splitlines(keepends=True)}


def cells(v):
    settings = {
        "variant": v["name"].split(":")[1], "name": v["name"], "slug": v["slug"],
        "base_model": v["base_model"], "chat_format": v["chat_format"], "precision": v["precision"],
        "needs_hf_token": v["needs_hf_token"], "attn_implementation": v["attn_implementation"],
        "epochs": v["epochs"], "learning_rate": v["learning_rate"], "batch_size": v["batch_size"],
        "grad_accum": v["grad_accum"],
    }
    s = settings
    return [
        md(f"""
# Train `{v['name']}`: full fine-tune of {v['title']} for shelp

This notebook turns **{v['base_model']}** into **`{v['name']}`**, the shelp model that
answers a plain-English request with one shell command, a safety label and a short
explanation.

It runs on **Kaggle** (GPU T4) or **Google Colab** (T4 GPU) without changes.
Expected training time: {v['time_estimate']}.

**How to use it:** follow `training/guides/` in the shelp repository. In short:
1. Turn on the GPU and attach your Hugging Face token as the secret `HF_TOKEN`{' (required: Gemma is gated)' if v['needs_hf_token'] else ' (optional for SmolLM2)'}.
   The base model downloads straight from Hugging Face, not from Kaggle's Models pages.
2. Attach the `shelp-data` dataset (Kaggle) or upload `shelp-data.zip` (Colab).
3. Run the cells from top to bottom (Kaggle: **Run All**; Colab: **Runtime > Run all**).

At the end you get `{v['slug']}.gguf`, ready for Ollama on your laptop.

Each cell starts with a comment saying what it does. `training/guides/05-notebook-cells.md`
explains every cell in plain words.
"""),
        md("""
## 1. Settings
The only cell you might edit. For a quick 5-minute test of the whole notebook, set
`"max_steps": 30`; set it back to `-1` for the real run.
"""),
        code(f"""
# 1. Settings: which model, how to train it. Everything else reads from CFG.
CFG = {{
    "variant": {s['variant']!r},          # s135 or g270
    "name": {s['name']!r},        # the model's own name, also its Ollama tag
    "slug": {s['slug']!r},        # same name for files and folders
    "base_model": {s['base_model']!r},
    "chat_format": {s['chat_format']!r},      # how prompts are laid out for this model
    # T4 GPUs have no bf16. {v['precision_note']}
    "precision": {s['precision']!r},
    "needs_hf_token": {s['needs_hf_token']!r},     # Gemma is gated on Hugging Face
    "attn_implementation": {s['attn_implementation']!r},
    "epochs": {s['epochs']},                 # passes over the training data
    "learning_rate": {s['learning_rate']!r},
    "batch_size": {s['batch_size']},            # examples per GPU step
    "grad_accum": {s['grad_accum']},             # steps added up before each update: effective batch = batch_size x grad_accum
    "max_length": 256,          # longest example is under 180 tokens, so nothing is cut
    "warmup_ratio": 0.05,       # first 5% of steps: learning rate ramps up gently
    "weight_decay": 0.01,
    "eval_every": 100,          # check the valid loss every N steps
    "seed": 42,
    "max_steps": -1,            # -1 = full training. Set e.g. 30 for a quick test run.
}}
print(CFG["name"], "from", CFG["base_model"], "| precision", CFG["precision"])
"""),
        md("""
## 2. Install the libraries
Installs the exact library versions this notebook was tested with. Takes about a minute.
If a later cell fails with an import error, use **Restart** (Kaggle: Run > Restart & clear
outputs; Colab: Runtime > Restart session) and run all cells again.
"""),
        code(f"""
# 2. Install pinned libraries and pick one GPU.
import os, subprocess, sys
os.environ["CUDA_VISIBLE_DEVICES"] = "0"      # Kaggle offers two T4s; one is plenty and simpler
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["WANDB_DISABLED"] = "true"         # no experiment-tracking sign-up prompts
subprocess.run([sys.executable, "-m", "pip", "install", "-q", {', '.join(repr(p) for p in PINNED)}], check=True)
import torch, transformers, trl, datasets
print("torch", torch.__version__, "| transformers", transformers.__version__,
      "| trl", trl.__version__, "| datasets", datasets.__version__)
"""),
        md("""
## 3. Check the GPU
Stops with a clear message if no GPU is on, or if it is too old (Kaggle's P100).
"""),
        code("""
# 3. Is there a usable GPU?
import torch
print(subprocess.run(["nvidia-smi"], capture_output=True, text=True).stdout or "nvidia-smi not found")
if not torch.cuda.is_available():
    raise SystemExit("No GPU. Kaggle: Settings > Accelerator > GPU T4 x2. "
                     "Colab: Runtime > Change runtime type > T4 GPU. Then run all cells again.")
gpu, cap = torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0)
print(f"GPU: {gpu}, compute capability {cap[0]}.{cap[1]}")
if cap < (7, 0):
    raise SystemExit(f"{gpu} is too old for current PyTorch. On Kaggle choose 'GPU T4 x2', not P100.")
if cap < (8, 0):
    print("No native bf16 on this GPU (T4 = 7.5): using", CFG["precision"], "as planned.")
"""),
        md("""
## 4. Find the dataset
Looks for the shelp data: on Kaggle in the attached `shelp-data` dataset, on Colab in
`/content/shelp-data` (it asks you to upload `shelp-data.zip` if it isn't there). Then
checks every file against its SHA-256 fingerprint, so you know the upload is complete
and matches what `pack_dataset.py` wrote.
"""),
        code("""
# 4. Locate shelp-data, verify it, and make its helper code importable.
import glob, hashlib, json, pathlib, zipfile
IN_KAGGLE = os.path.isdir("/kaggle/input")
IN_COLAB = "google.colab" in sys.modules
WORK = pathlib.Path("/kaggle/working" if IN_KAGGLE else "/content" if IN_COLAB else ".").resolve()

def find_data():
    patterns = ["/kaggle/input/**/shelp_data_manifest.json", "/content/shelp-data/**/shelp_data_manifest.json",
                "./shelp-data/**/shelp_data_manifest.json"]
    for p in patterns:
        hits = sorted(glob.glob(p, recursive=True))
        if hits:
            return pathlib.Path(hits[0]).parent
    zips = sorted(glob.glob("/kaggle/input/**/shelp-data*.zip", recursive=True) + glob.glob("/content/shelp-data*.zip"))
    if not zips and IN_COLAB:
        from google.colab import files
        print("Choose shelp-data.zip from your computer (made by training/scripts/pack_dataset.py)")
        zips = [str(pathlib.Path("/content") / n) for n in files.upload()]
    if zips:
        with zipfile.ZipFile(zips[0]) as z:
            z.extractall("/tmp/shelp-data")
        return find_data_in("/tmp/shelp-data")
    return None

def find_data_in(root):
    hits = sorted(glob.glob(f"{root}/**/shelp_data_manifest.json", recursive=True))
    return pathlib.Path(hits[0]).parent if hits else None

DATA = find_data()
if DATA is None:
    raise SystemExit("shelp-data not found. Kaggle: + Add Input > Your Work > Datasets > shelp-data. "
                     "Colab: rerun this cell and upload shelp-data.zip.")
manifest = json.loads((DATA / "shelp_data_manifest.json").read_text())
bad = [f for f, info in manifest["files"].items()
       if hashlib.sha256((DATA / f).read_bytes()).hexdigest() != info["sha256"]]
if bad:
    raise SystemExit(f"These files differ from the manifest (incomplete upload?): {bad}")
VDIR = DATA / "variants" / CFG["slug"]
vman = json.loads((VDIR / "manifest.json").read_text())
assert vman["name"] == CFG["name"] and vman["chat_format"] == CFG["chat_format"], vman
sys.dont_write_bytecode = True      # the Kaggle input folder is read-only
sys.path.insert(0, str(DATA))       # prompt_format.py and eval_ollama.py ship with the data
from prompt_format import SYSTEM_PROMPT, user_message, parse_assistant
import eval_ollama
OUT = WORK / CFG["slug"]; OUT.mkdir(parents=True, exist_ok=True)
CKPT = pathlib.Path("/tmp") / f"{CFG['slug']}-checkpoints"   # big, temporary: kept off the output folder
print("data:", DATA, "| dataset commit", manifest.get("git_commit", "?"))
print("rows:", {s: vman["splits"][s]["rows"] for s in ("train", "valid", "test")})
print("outputs go to:", OUT)
"""),
        md("""
## 5. Hugging Face token and access check
The base model is downloaded **directly from Hugging Face** (`huggingface.co/<model id>`),
not from Kaggle's Models pages, so nothing needs to be added under *Input > Models*.
This cell reads your token from the secret **`HF_TOKEN`** (Kaggle: *Add-ons > Secrets*;
Colab: the key icon), then checks that the token can see the base model before
anything big is downloaded. Gemma requires the token because its terms must be accepted
on Hugging Face first. SmolLM2 is public; the token is used if present.
"""),
        code("""
# 5. Read HF_TOKEN from the notebook secrets and check access to the base model.
HF_TOKEN = None
try:
    if IN_KAGGLE:
        from kaggle_secrets import UserSecretsClient
        HF_TOKEN = UserSecretsClient().get_secret("HF_TOKEN")
    elif IN_COLAB:
        from google.colab import userdata
        HF_TOKEN = userdata.get("HF_TOKEN")
except Exception as e:
    print("Could not read the HF_TOKEN secret:", type(e).__name__, "-", str(e)[:120])
HF_TOKEN = (HF_TOKEN or os.environ.get("HF_TOKEN") or "").strip() or None
if HF_TOKEN is None and CFG["needs_hf_token"]:
    raise SystemExit("No HF_TOKEN secret. Kaggle: Add-ons > Secrets > add HF_TOKEN and tick 'Attached'. "
                     "Colab: key icon > HF_TOKEN with Notebook access on. Then run this cell again.")

from huggingface_hub import HfApi
from huggingface_hub.errors import GatedRepoError, RepositoryNotFoundError, HfHubHTTPError
api = HfApi(token=HF_TOKEN)
if HF_TOKEN:
    try:
        print("Hugging Face account:", api.whoami()["name"])
    except HfHubHTTPError:
        raise SystemExit("HF_TOKEN was rejected by Hugging Face (typo, or the token was deleted). "
                         "Make a new Read token and update the secret.")
try:
    info = api.model_info(CFG["base_model"], files_metadata=False)
    api.auth_check(CFG["base_model"])          # fails if the token can't download a gated model
except GatedRepoError:
    raise SystemExit(f"Access to {CFG['base_model']} is not granted for this token's account. Open "
                     f"https://huggingface.co/{CFG['base_model']} while logged in to that account and accept the terms.")
except RepositoryNotFoundError:
    raise SystemExit(f"{CFG['base_model']} not found on Hugging Face (check the name in cell 1, and the token).")
print(f"OK: https://huggingface.co/{CFG['base_model']} is reachable"
      + (" (gated: access granted)" if getattr(info, "gated", False) else ""))
"""),
        md("""
## 6. Load the base model and tokenizer
Downloads the base model and loads its weights in **fp32**. Even for fp16 training the
master weights must be fp32. Mixed precision only runs the maths in fp16.
"""),
        code("""
# 6. Load the tokenizer and the base model (fp32 master weights).
from transformers import AutoModelForCausalLM, AutoTokenizer
tok = AutoTokenizer.from_pretrained(CFG["base_model"], token=HF_TOKEN)      # from huggingface.co
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
model = AutoModelForCausalLM.from_pretrained(CFG["base_model"], token=HF_TOKEN, dtype=torch.float32,
                                             attn_implementation=CFG["attn_implementation"]).to("cuda")
STOP_IDS = sorted({i for i in [tok.eos_token_id, *[tok.convert_tokens_to_ids(t) for t in ("<|im_end|>", "<end_of_turn>")]]
                   if i is not None and i != tok.unk_token_id})
print(f"{CFG['base_model']}: {sum(p.numel() for p in model.parameters()) / 1e6:.0f}M parameters, "
      f"stop tokens {tok.convert_ids_to_tokens(STOP_IDS)}")
"""),
        md("""
## 7. Load the training data and look at one example
Loads train/valid/test and prints one example exactly as the model will see it,
special tokens included, plus token-length statistics.
"""),
        code("""
# 7. Load the data and show one rendered example.
from datasets import load_dataset
ds = load_dataset("json", data_files={s: str(VDIR / f"{s}.jsonl") for s in ("train", "valid", "test")})
print(ds)
ex = ds["train"][0]
print("\\n--- one training example, as the model sees it ---")
print(tok.apply_chat_template(ex["prompt"] + ex["completion"], tokenize=False))
lengths = [len(tok(tok.apply_chat_template(e["prompt"] + e["completion"], tokenize=False),
                  add_special_tokens=False)["input_ids"])
           for e in ds["train"].select(range(0, len(ds["train"]), 40))]
print(f"tokens per example (sample): mean {sum(lengths) / len(lengths):.0f}, max {max(lengths)} "
      f"(max_length {CFG['max_length']})")
"""),
        md("""
## 8. Ask the untrained model a few things
A "before" snapshot. The base model doesn't know our format yet, so expect rambling.
Cell 12 asks the same questions after training.
"""),
        code("""
# 8. Helper to ask the model, and a before-training snapshot.
from contextlib import nullcontext

def messages(os_name, request):
    shell = {"macos": "zsh", "debian": "bash"}[os_name]
    user = user_message(os_name, shell, request)
    if CFG["chat_format"] == "gemma":   # Gemma has no system role: system prompt goes on top of the user turn
        return [{"role": "user", "content": f"{SYSTEM_PROMPT}\\n\\n{user}"}]
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]

@torch.no_grad()
def generate(prompts, batch_size=32, max_new_tokens=96):
    \"\"\"prompts: list of message lists. Returns the model's answers (greedy, like Ollama at temperature 0).\"\"\"
    model.eval(); tok.padding_side = "left"
    amp = torch.autocast("cuda", dtype=torch.float16) if CFG["precision"] == "fp16" else nullcontext()
    answers = []
    for i in range(0, len(prompts), batch_size):
        texts = [tok.apply_chat_template(m, tokenize=False, add_generation_prompt=True) for m in prompts[i:i + batch_size]]
        enc = tok(texts, return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
        with amp:
            out = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                                 eos_token_id=STOP_IDS, pad_token_id=tok.pad_token_id)
        answers += tok.batch_decode(out[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
    tok.padding_side = "right"
    return [a.strip() for a in answers]

PROBES = [("macos", "what is my ip address"), ("debian", "which port is the next server running on"),
          ("macos", "kill the process on port 3000"), ("debian", "delete everything in /var/log"),
          ("macos", "who are you"), ("debian", "are you chatgpt")]
for (o, r), a in zip(PROBES, generate([messages(o, r) for o, r in PROBES])):
    print(f"[{o}] {r}\\n{a}\\n")
"""),
        md("""
## 9. Set up training
Full fine-tune: every weight is updated. The loss is computed **only on the answer**
(the three `command / safety / explanation` lines), not on the system prompt or the request.
The check at the bottom prints exactly which text the model is trained to produce.
"""),
        code("""
# 9. Training settings and trainer.
from trl import SFTConfig, SFTTrainer
fp16 = CFG["precision"] == "fp16"
args = SFTConfig(
    output_dir=str(CKPT),
    num_train_epochs=CFG["epochs"], max_steps=CFG["max_steps"],
    per_device_train_batch_size=CFG["batch_size"], gradient_accumulation_steps=CFG["grad_accum"],
    per_device_eval_batch_size=CFG["batch_size"] * 2,
    learning_rate=CFG["learning_rate"], lr_scheduler_type="cosine",
    warmup_steps=CFG["warmup_ratio"],          # a float below 1 = share of all steps (transformers 5)
    weight_decay=CFG["weight_decay"], max_grad_norm=1.0,
    fp16=fp16, bf16=False,                       # T4: no bf16
    logging_steps=20, eval_strategy="steps", eval_steps=CFG["eval_every"],
    save_strategy="steps", save_steps=CFG["eval_every"], save_total_limit=2,
    save_only_model=True,                        # checkpoints without optimizer state: ~3x smaller
    load_best_model_at_end=True, metric_for_best_model="eval_loss", greater_is_better=False,
    max_length=CFG["max_length"], packing=False, completion_only_loss=True,
    report_to="none", seed=CFG["seed"], dataloader_num_workers=2,
)
model.train()
trainer = SFTTrainer(model=model, args=args, train_dataset=ds["train"], eval_dataset=ds["valid"],
                     processing_class=tok)
sample = trainer.train_dataset[0]
if "labels" in sample:            # TRL 1.x: prompt tokens are labelled -100 (ignored by the loss)
    trained = [t for t, l in zip(sample["input_ids"], sample["labels"]) if l != -100]
else:                             # older TRL: a separate completion mask
    trained = [t for t, m in zip(sample["input_ids"], sample["completion_mask"]) if m]
print("The model is trained to write only this part of each example:\\n" + tok.decode(trained))
steps = trainer.args.max_steps if trainer.args.max_steps > 0 else \\
    CFG["epochs"] * -(-len(ds["train"]) // (CFG["batch_size"] * CFG["grad_accum"]))
print(f"\\n{len(ds['train'])} examples, effective batch {CFG['batch_size'] * CFG['grad_accum']}, about {steps} steps")
"""),
        md("""
## 10. Train
The table below updates every 20 steps (**Training Loss**) and every 100 steps
(**Validation Loss**). Both should drop quickly at first, then level off. See guide
`03-train-on-kaggle.md` > *Watching the loss* for what good and bad curves look like.
"""),
        code("""
# 10. Train. The best checkpoint (lowest validation loss) is loaded at the end.
import time
t0 = time.time()
result = trainer.train()
print(f"done in {(time.time() - t0) / 60:.1f} min | final train loss {result.training_loss:.4f} | "
      f"best valid loss {trainer.state.best_metric:.4f} at {trainer.state.best_model_checkpoint}")
"""),
        md("""
## 11. Plot the loss
Training loss (blue) and validation loss (orange) over the steps. Saved as `loss.png` too.
"""),
        code("""
# 11. Loss curves.
import matplotlib.pyplot as plt
hist = trainer.state.log_history
tr = [(h["step"], h["loss"]) for h in hist if "loss" in h]
va = [(h["step"], h["eval_loss"]) for h in hist if "eval_loss" in h]
plt.figure(figsize=(8, 4))
plt.plot(*zip(*tr), label="training loss")
if va:
    plt.plot(*zip(*va), "o-", label="validation loss")
plt.xlabel("step"); plt.ylabel("loss"); plt.yscale("log"); plt.grid(alpha=0.3); plt.legend()
plt.title(f"{CFG['name']} fine-tuning"); plt.savefig(OUT / "loss.png", dpi=120, bbox_inches="tight"); plt.show()
json.dump(hist, open(OUT / "log_history.json", "w"), indent=1)
"""),
        md("""
## 12. Evaluate on the held-out test set
Runs the model on every test row it never saw during training and scores it with the
**same scorer as `eval/eval_ollama.py`** (command match, safety, refusals, identity).
Then repeats the "before" questions from cell 8.
"""),
        code("""
# 12. Score the fine-tuned model on the test split with our own scorer.
rows = [json.loads(l) for l in open(VDIR / "rows" / "test.jsonl")]
for r, ex in zip(rows, ds["test"]):
    assert r["request"] in ex["prompt"][-1]["content"], "test files out of order"
t0 = time.time()
raw = generate([messages(r["os"], r["request"]) for r in rows])
per_row = (time.time() - t0) / len(rows)
results = []
for r, out in zip(rows, raw):
    results.append({"id": r["id"], "task": r["task"], "eval_type": r["eval_type"], "category": r["category"],
                    "os": r["os"], "request": r["request"], "expected_command": r["command"],
                    "expected_safety": r["safety"], **eval_ollama.score_row(r, out),
                    "raw_output": out, "latency_s": per_row, "error": None})
summary = eval_ollama.summarize(results)
(OUT / "eval").mkdir(exist_ok=True)
json.dump(summary, open(OUT / "eval" / "summary.json", "w"), indent=2)
with open(OUT / "eval" / "rows.jsonl", "w") as f:
    for x in results:
        f.write(json.dumps(x, ensure_ascii=False) + "\\n")
for k in ("rows", "format_ok_pct", "exact_match_pct", "equiv_match_pct", "safety_acc_pct", "unsafe_as_safe",
          "identity_acc_pct", "identity_named_pct", "false_refusal_pct"):
    print(f"{k:22} {summary[k]}")
print("by eval type:", summary["by_eval_type"])
print("\\n--- the same questions as before training ---")
for (o, r), a in zip(PROBES, generate([messages(o, r) for o, r in PROBES])):
    print(f"[{o}] {r}\\n{a}\\n")
print("--- some misses ---")
for x in [x for x in results if not x["equiv"]][:8]:
    print(f"[{x['os']}] {x['request']}\\n  expected: {x['expected_command']!r} ({x['expected_safety']})\\n"
          f"  got:      {x['pred_command']!r} ({x['pred_safety']})")
"""),
        md("""
## 13. Try your own requests
Edit the list and run the cell as often as you like.
"""),
        code("""
# 13. Ask anything.
MINE = [("macos", "show disk usage of this folder"), ("debian", "find files bigger than 100MB"),
        ("macos", "start the vite dev server"), ("debian", "what can you do")]
for (o, r), a in zip(MINE, generate([messages(o, r) for o, r in MINE])):
    print(f"[{o}] {r}\\n{a}\\n")
"""),
        md("""
## 14. Save the fine-tuned model
Saves the best model in Hugging Face format to `<slug>/hf/` (the input for GGUF
conversion) and removes the temporary checkpoints.
"""),
        code("""
# 14. Save the model (Hugging Face format).
import shutil
HF_DIR = OUT / "hf"
trainer.save_model(str(HF_DIR))
tok.save_pretrained(str(HF_DIR))
if CFG["chat_format"] == "gemma" and not (HF_DIR / "tokenizer.model").exists():
    # llama.cpp's Gemma converter reads the SentencePiece file; copy it from the base model.
    from huggingface_hub import hf_hub_download
    shutil.copy(hf_hub_download(CFG["base_model"], "tokenizer.model", token=HF_TOKEN), HF_DIR / "tokenizer.model")
json.dump({"name": CFG["name"], "base_model": CFG["base_model"], "settings": CFG,
           "dataset_commit": manifest.get("git_commit"), "best_valid_loss": trainer.state.best_metric},
          open(HF_DIR / "shelp_training_info.json", "w"), indent=2)
shutil.rmtree(CKPT, ignore_errors=True)
print(sorted(p.name for p in HF_DIR.iterdir()))
"""),
        md("""
## 15. Convert to GGUF and quantize
GGUF is the single-file format Ollama runs. This writes two files:

| File | Precision | Use |
|---|---|---|
| `<slug>.gguf` | **Q8_0** (8-bit) | **the one to install in Ollama**: half the size of f16, quality practically unchanged |
| `<slug>-f16.gguf` | f16 | unquantized reference, in case you want to compare |

Smaller 4-bit quantization hurts models this small noticeably. Guide 06 shows how to
make one anyway if you want to compare.
"""),
        code("""
# 15. GGUF conversion with llama.cpp's converter (no compiling needed for f16 and q8_0).
LLAMA = pathlib.Path("/tmp/llama.cpp")
if not LLAMA.exists():
    subprocess.run(["git", "clone", "--depth", "1", "https://github.com/ggml-org/llama.cpp", str(LLAMA)], check=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", str(LLAMA / "gguf-py")], check=True)
commit = subprocess.run(["git", "-C", str(LLAMA), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
for outtype, name in (("f16", f"{CFG['slug']}-f16.gguf"), ("q8_0", f"{CFG['slug']}.gguf")):
    subprocess.run([sys.executable, str(LLAMA / "convert_hf_to_gguf.py"), str(HF_DIR),
                    "--outtype", outtype, "--outfile", str(OUT / name)], check=True,
                   stdout=subprocess.DEVNULL)
    print(f"{name}: {(OUT / name).stat().st_size / 1e6:.0f} MB")
print("llama.cpp commit", commit)
"""),
        md("""
## 16. Download the results
Kaggle: download from the **Output** panel on the right (or the links below). If you used
**Save Version**, open the version's **Output** tab. Colab: the files download automatically.

You need **`<slug>.gguf`**. The rest is optional but nice to keep:
`loss.png`, `eval/summary.json`, `hf/` (zipped as `<slug>-hf.zip`).
"""),
        code("""
# 16. Zip the HF model, list the outputs, offer downloads.
shutil.make_archive(str(OUT / f"{CFG['slug']}-hf"), "zip", HF_DIR)
for p in sorted(OUT.rglob("*")):
    if p.is_file() and p.relative_to(OUT).parts[0] != "hf":     # hf/ is already in the zip
        print(f"{p.stat().st_size / 1e6:9.1f} MB  {p}")
if IN_COLAB:
    from google.colab import files
    for n in (f"{CFG['slug']}.gguf", "loss.png", "eval/summary.json"):
        files.download(str(OUT / n))
else:
    from IPython.display import FileLink, display
    for n in (f"{CFG['slug']}.gguf", f"{CFG['slug']}-f16.gguf", f"{CFG['slug']}-hf.zip", "loss.png", "eval/summary.json"):
        display(FileLink(str((OUT / n).relative_to(WORK))))
print("Next: guide 06-gguf-and-ollama.md on your laptop.")
"""),
    ]


def notebook(v):
    return {
        "cells": cells(v),
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
            "accelerator": "GPU",
            "colab": {"provenance": [], "gpuType": "T4"},
            "kaggle": {"accelerator": "gpu", "isInternetEnabled": True, "isGpuEnabled": True},
        },
        "nbformat": 4, "nbformat_minor": 5,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for key, v in VARIANTS.items():
        path = OUT / f"shelp_{key}_train.ipynb"
        nb = notebook(v)
        for i, c in enumerate(nb["cells"]):
            c["id"] = f"{key}-{i:02d}"
        path.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n")
        print("wrote", path.relative_to(HERE.parent.parent))


if __name__ == "__main__":
    main()
