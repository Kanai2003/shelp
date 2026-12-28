# %% [markdown]
# # shelp v3: LoRA fine-tune of Gemma 3 270M (Kaggle, T4)
# Trains a LoRA adapter on **shelp-dataset-v3**, so the model keeps what it learned in pre-training
# and only learns the shelp answer format and shell patterns. Built for **Save Version > Save & Run All**:
# no cell needs input. Outputs in `/kaggle/working`: merged model, GGUF (Q8_0), `Modelfile`,
# `eval_results.json`, `failures.csv`, `train_log.json`.
#
# **Base model and tokenizer: exactly as the v1 notebook (`training/notebooks/shelp_g270_train.ipynb`).**
# `google/gemma-3-270m-it` is downloaded straight from Hugging Face with your token, read from the
# Kaggle secret **`HF_TOKEN`** (`kaggle_secrets.UserSecretsClient`) and passed as `token=` to every
# download. Nothing is needed under *Input > Models*. The token is checked (`whoami` + `auth_check`)
# before anything big is downloaded, and the run stops with a clear message if the secret is missing.
#
# Before running (details in `training/guides/10-v3-dataset-kaggle.md`):
# 1. *Input*: attach the shelp-dataset-v3 dataset (needs `train.jsonl`, `valid.jsonl`, `test*.jsonl`).
# 2. *Settings*: Accelerator **GPU T4 x2**, Internet **on**.
# 3. *Add-ons > Secrets*: switch **HF_TOKEN** on for this notebook (a secret is attached per notebook).
#
# Local smoke test (CPU, cached model; not used on Kaggle): see `SHELP_*` variables in the guide.

# %% [markdown]
# ## 1. Settings
# The only cell you might edit. `TRAIN_FILE="train_small.jsonl"` (60k rows) gives a quicker first run.

# %%
# 1. Settings. Everything else reads from CFG.
import os, sys, json, glob, time, random, re, math, subprocess, pathlib
os.environ["CUDA_VISIBLE_DEVICES"] = os.environ.get("CUDA_VISIBLE_DEVICES", "0")  # as v1: one T4 of the two, no DataParallel
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["WANDB_DISABLED"] = "true"
CFG = dict(
    MODEL_ID="google/gemma-3-270m-it",   # downloaded from huggingface.co with HF_TOKEN, as in v1
    TRAIN_FILE="train.jsonl",            # or "train_small.jsonl" (60k rows) for a quick run
    EPOCHS=1,
    MAX_LEN=256,
    LR=2e-4,
    BATCH=8, GRAD_ACC=8,                 # effective batch 64. Gemma's 262k-token vocab makes fp32 logits big: 8 fits a T4
    LORA_R=32, LORA_ALPHA=64, LORA_DROPOUT=0.05,
    EVAL_ROWS=int(os.environ.get("SHELP_EVAL_ROWS", 3200)),   # rows per test file for the generation eval
    TIME_BUDGET_H=8.0,                   # stop training cleanly, leaving time for eval + GGUF inside Kaggle's 12 h
    SEED=42,
    OUT="/kaggle/working" if os.path.isdir("/kaggle/working") else os.path.abspath("work"),
)
IN_KAGGLE = os.path.isdir("/kaggle/input")
CKPT = "/tmp/shelp-g270-v3-ckpt"         # checkpoints stay out of the Kaggle output folder (as v1)
os.makedirs(CFG["OUT"], exist_ok=True)
print(json.dumps(CFG, indent=1))

# %% [markdown]
# ## 2. Install the libraries
# Same pinned versions as the v1 notebook (transformers 5.27.1, accelerate 1.16.0), plus peft for LoRA.

# %%
# 2. Install pinned libraries.
if os.environ.get("SHELP_SKIP_INSTALL") != "1":
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "transformers==5.27.1", "accelerate==1.16.0",
                    "peft==0.22.0", "sentencepiece", "protobuf"], check=True)
import torch, transformers, peft
from transformers import AutoTokenizer, AutoModelForCausalLM, Trainer, TrainingArguments, TrainerCallback, EarlyStoppingCallback
from peft import LoraConfig, get_peft_model
print("torch", torch.__version__, "| transformers", transformers.__version__, "| peft", peft.__version__)
random.seed(CFG["SEED"]); torch.manual_seed(CFG["SEED"])

# %% [markdown]
# ## 3. Check the GPU
# Stops with a clear message if no GPU is on, or if it is too old (Kaggle's P100).

# %%
# 3. Is there a usable GPU?
import shutil
print(subprocess.run(["nvidia-smi"], capture_output=True, text=True).stdout if shutil.which("nvidia-smi") else "nvidia-smi not found")
if torch.cuda.is_available():
    gpu, cap = torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0)
    print(f"GPU: {gpu}, compute capability {cap[0]}.{cap[1]} (training uses GPU 0 only)")
    if cap < (7, 0):
        raise SystemExit(f"{gpu} is too old for current PyTorch. On Kaggle choose 'GPU T4 x2', not P100.")
elif os.environ.get("SHELP_ALLOW_CPU") != "1":
    raise SystemExit("No GPU. Kaggle: Settings > Accelerator > GPU T4 x2, then Save Version > Save & Run All again.")
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

# %% [markdown]
# ## 4. Find the dataset
# Finds the folder that holds `train.jsonl`, `valid.jsonl` and `test_regression.jsonl` anywhere under
# `/kaggle/input` (works with the full 33 MB bundle and with the small upload zip), and checks row
# counts against `stats.json` when it is there, so an incomplete upload is caught before training.

# %%
# 4. Locate shelp-dataset-v3 and check it.
NEEDED = ["train.jsonl", "valid.jsonl", "test.jsonl", "test_regression.jsonl"]
roots = ["/kaggle/input"] if IN_KAGGLE else [os.environ.get("SHELP_DATA", "data")]
cands = sorted({os.path.dirname(p) for r in roots for p in glob.glob(f"{r}/**/valid.jsonl", recursive=True)
                if all(os.path.exists(os.path.join(os.path.dirname(p), n)) for n in NEEDED)})
if not cands:
    raise SystemExit("shelp-dataset-v3 not found: + Add Input > Your Work > Datasets > your shelp-dataset-v3 upload "
                     f"(a folder with {', '.join(NEEDED)}).")
DATA = cands[0]
print("data:", DATA, "| files:", sorted(os.listdir(DATA)))
if CFG["TRAIN_FILE"] not in os.listdir(DATA):
    raise SystemExit(f"{CFG['TRAIN_FILE']} is not in {DATA}: change TRAIN_FILE in cell 1.")
if os.path.exists(os.path.join(DATA, "stats.json")):
    stats = json.load(open(os.path.join(DATA, "stats.json")))
    want = {**{f"{k}.jsonl": v for k, v in stats["rows"].items()}, "train_small.jsonl": stats.get("train_small")}
    for name, n in want.items():
        p = os.path.join(DATA, name)
        if n and os.path.exists(p):
            got = sum(1 for _ in open(p))
            if got != n:
                raise SystemExit(f"{name} has {got} rows, stats.json says {n}: the upload is incomplete, upload the zip again.")
    print("row counts match stats.json:", {k: v for k, v in want.items() if v})

# %% [markdown]
# ## 5. Hugging Face token and access check (same as v1)
# The base model is downloaded **directly from Hugging Face**, not from Kaggle's Models pages.
# This cell reads the secret **`HF_TOKEN`** (Kaggle: *Add-ons > Secrets*, switched on for this notebook),
# then checks that the token can see the gated Gemma repo before anything big is downloaded.
# A missing secret used to surface later as a bare `401 Unauthorized` from the tokenizer download.

# %%
# 5. Read HF_TOKEN from the notebook secrets and check access to the base model.
LOCAL_BASE = os.environ.get("SHELP_MODEL")           # local smoke tests only: a folder with the base model
HF_TOKEN = None
try:
    if IN_KAGGLE:
        from kaggle_secrets import UserSecretsClient
        HF_TOKEN = UserSecretsClient().get_secret("HF_TOKEN")
except Exception as e:
    print("Could not read the HF_TOKEN secret:", type(e).__name__, "-", str(e)[:120])
HF_TOKEN = (HF_TOKEN or os.environ.get("HF_TOKEN") or "").strip() or None
if HF_TOKEN:
    os.environ["HF_TOKEN"] = HF_TOKEN               # every huggingface_hub call below sees it too
if LOCAL_BASE:
    print("local base model (smoke test):", LOCAL_BASE)
else:
    if HF_TOKEN is None:
        raise SystemExit("No HF_TOKEN secret. Kaggle editor: Add-ons > Secrets > switch HF_TOKEN on for THIS notebook "
                         "(the secret is attached per notebook), then Save Version > Save & Run All again.")
    from huggingface_hub import HfApi
    from huggingface_hub.errors import GatedRepoError, RepositoryNotFoundError, HfHubHTTPError
    api = HfApi(token=HF_TOKEN)
    try:
        print("Hugging Face account:", api.whoami()["name"])
    except HfHubHTTPError:
        raise SystemExit("HF_TOKEN was rejected by Hugging Face (typo, or the token was deleted). "
                         "Make a new Read token and update the secret.")
    try:
        info = api.model_info(CFG["MODEL_ID"], files_metadata=False)
        api.auth_check(CFG["MODEL_ID"])              # fails if the token can't download a gated model
    except GatedRepoError:
        raise SystemExit(f"Access to {CFG['MODEL_ID']} is not granted for this token's account. Open "
                         f"https://huggingface.co/{CFG['MODEL_ID']} while logged in to that account and accept the terms.")
    except RepositoryNotFoundError:
        raise SystemExit(f"{CFG['MODEL_ID']} not found on Hugging Face (check MODEL_ID in cell 1, and the token).")
    print(f"OK: https://huggingface.co/{CFG['MODEL_ID']} is reachable"
          + (" (gated: access granted)" if getattr(info, "gated", False) else ""))
BASE = LOCAL_BASE or CFG["MODEL_ID"]

# %% [markdown]
# ## 6. Load the tokenizer and check the chat template
# User turn, three shapes: `os: debian|arch|fedora|opensuse|alpine|macos|linux` + `shell: bash|zsh|ash` + `request: ...` (what the app sends);
# only `request: ...` (platform unknown); or the bare request text (someone using the model directly,
# e.g. `ollama run shelp`). Assistant turn: `command: ...`, `safety: safe|confirm|none`, `explain: ...`,
# then up to 3 `alt: <cmd>  # <when to use it>` lines when a task has several good answers; or
# `linux:`/`macos:` lines when the platform is unknown. No system prompt is used anywhere, so direct use
# matches training. Loss is computed **only on the assistant turn**.

# %%
# 6. Tokenizer, from huggingface.co with the token (as v1).
tok = AutoTokenizer.from_pretrained(BASE, token=HF_TOKEN)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
END = "<end_of_turn>"
# Gemma's original tokenizer files, fetched now (with the token) so a problem shows before training. Cell 10 puts
# them into the merged model: transformers 5 re-saves the tokenizer without added_tokens.json, and llama.cpp then
# writes <start_of_turn>/<end_of_turn> as plain text (the v1 GGUF needed training/scripts/fix_gemma_gguf_tokenizer.py).
TOKFILES = ["tokenizer.model", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
            "added_tokens.json", "chat_template.jinja"]
if LOCAL_BASE:
    TOK_SRC = LOCAL_BASE
else:
    from huggingface_hub import snapshot_download
    TOK_SRC = snapshot_download(CFG["MODEL_ID"], allow_patterns=TOKFILES, token=HF_TOKEN)
TOK_COPY = [f for f in TOKFILES if os.path.exists(os.path.join(TOK_SRC, f))]
assert {"tokenizer.model", "tokenizer_config.json"} <= set(TOK_COPY), f"base tokenizer files incomplete: {TOK_COPY}"
print("original tokenizer files:", TOK_COPY)
_probe = tok.apply_chat_template([{"role": "user", "content": "x"}], tokenize=False, add_generation_prompt=True)
assert _probe.endswith("<start_of_turn>model\n") and "<start_of_turn>user\nx<end_of_turn>\n" in _probe, _probe
print("chat template ok:", repr(_probe))

# %% [markdown]
# ## 7. Load and tokenize the data
# %%
# 7. Tokenize train and valid, with the loss mask on the answer only.
def load(name, limit=None):
    rows = [json.loads(l) for l in open(os.path.join(DATA, name))]
    if limit and len(rows) > limit:
        rows = random.Random(CFG["SEED"]).sample(rows, limit)
    return rows

PRE, POST = _probe.split("x", 1)          # the chat template around one user turn (checked against it below)

def prompt_text(user):
    return PRE + user.strip() + POST      # Gemma's template trims the text (some requests end in a space): do the same

def check_fast_path(rows, name):          # the fast path must equal the real template
    odd = [r for r in rows if r["messages"][0]["content"] != r["messages"][0]["content"].strip()]
    some = odd + random.Random(CFG["SEED"]).sample(rows, min(1000, len(rows)))
    for r in some:
        u = r["messages"][0]["content"]
        real = tok.apply_chat_template([{"role": "user", "content": u}], tokenize=False, add_generation_prompt=True)
        if prompt_text(u) != real:
            raise SystemExit(f"{name}: prompt differs from Gemma's template\nfast: {prompt_text(u)!r}\nreal: {real!r}")
    print(f"{name}: {len(some)} prompts equal Gemma's template ({len(odd)} of them had spaces around the request)")

def encode_all(rows, chunk=4096):
    out = []
    for i in range(0, len(rows), chunk):
        part = rows[i:i + chunk]
        P = tok([prompt_text(r["messages"][0]["content"]) for r in part], add_special_tokens=False)["input_ids"]
        A = tok([r["messages"][1]["content"] + END + "\n" for r in part], add_special_tokens=False)["input_ids"]
        for p_ids, a_ids in zip(P, A):
            out.append({"input_ids": (p_ids + a_ids)[: CFG["MAX_LEN"]],
                        "labels": ([-100] * len(p_ids) + a_ids)[: CFG["MAX_LEN"]]})
    return out

class DS(torch.utils.data.Dataset):
    def __init__(self, rows):
        self.items = [x for x in encode_all(rows) if any(l != -100 for l in x["labels"])]
    def __len__(self): return len(self.items)
    def __getitem__(self, i): return self.items[i]

def collate(batch):
    n = max(len(x["input_ids"]) for x in batch)
    ids = torch.full((len(batch), n), tok.pad_token_id); lab = torch.full((len(batch), n), -100)
    att = torch.zeros((len(batch), n), dtype=torch.long)
    for i, x in enumerate(batch):
        L = len(x["input_ids"])
        ids[i, :L] = torch.tensor(x["input_ids"]); lab[i, :L] = torch.tensor(x["labels"]); att[i, :L] = 1
    return {"input_ids": ids, "labels": lab, "attention_mask": att}

t0 = time.time()
_limit = int(os.environ.get("SHELP_TRAIN_LIMIT", 0)) or None      # smoke tests only
train_rows = load(CFG["TRAIN_FILE"], _limit); valid_rows = load("valid.jsonl", min(2000, _limit or 2000))
check_fast_path(load("valid.jsonl"), "valid.jsonl"); check_fast_path(load(CFG["TRAIN_FILE"]), CFG["TRAIN_FILE"])
train_ds, valid_ds = DS(train_rows), DS(valid_rows)
del train_rows
lens = sorted(len(x["input_ids"]) for x in train_ds.items)
print(f"train {len(train_ds)} valid {len(valid_ds)} | tokens p50 {lens[len(lens)//2]} p99 {lens[int(len(lens)*.99)]} "
      f"max {lens[-1]} (MAX_LEN {CFG['MAX_LEN']}) | {time.time()-t0:.0f}s")
print("--- one training example ---\n" + tok.decode(train_ds[0]["input_ids"]))
print("--- the part the loss is on ---\n" + tok.decode([t for t, l in zip(train_ds[0]["input_ids"], train_ds[0]["labels"]) if l != -100]))

# %% [markdown]
# ## 8. Base model + LoRA
# fp32 weights (Gemma 3 overflows fp16 and the T4 has no bf16), eager attention, as v1.
# LoRA on all attention and MLP projections.

# %%
# 8. Base model, from huggingface.co with the token (as v1), then LoRA.
model = AutoModelForCausalLM.from_pretrained(BASE, token=HF_TOKEN, dtype=torch.float32, attn_implementation="eager")
model.config.use_cache = False
lcfg = LoraConfig(r=CFG["LORA_R"], lora_alpha=CFG["LORA_ALPHA"], lora_dropout=CFG["LORA_DROPOUT"], bias="none", task_type="CAUSAL_LM",
                  target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
model = get_peft_model(model, lcfg)
model.print_trainable_parameters()

# %% [markdown]
# ## 9. Train
# `valid.jsonl` holds task families never seen in training, so its eval_loss measures generalisation:
# training stops when it hasn't improved for 3 evals, and the best checkpoint is restored.

# %%
# 9. Train with early stopping and a time budget.
class TimeBudget(TrainerCallback):
    def __init__(self, hours): self.deadline = time.time() + hours * 3600
    def on_step_end(self, args, state, control, **kw):
        if time.time() > self.deadline:
            print("time budget reached, stopping"); control.should_training_stop = True
        return control

steps_per_epoch = math.ceil(len(train_ds) / (CFG["BATCH"] * CFG["GRAD_ACC"] * max(1, torch.cuda.device_count())))
every = int(os.environ.get("SHELP_EVAL_EVERY", 0)) or max(50, steps_per_epoch // 8)
import inspect
_targs = dict(
    output_dir=CKPT, num_train_epochs=CFG["EPOCHS"], learning_rate=CFG["LR"],
    per_device_train_batch_size=CFG["BATCH"], per_device_eval_batch_size=CFG["BATCH"], gradient_accumulation_steps=CFG["GRAD_ACC"],
    lr_scheduler_type="cosine", warmup_steps=max(10, int(0.03 * steps_per_epoch * CFG["EPOCHS"])), weight_decay=0.0, logging_steps=25,
    eval_strategy="steps", eval_steps=every, save_strategy="steps", save_steps=every,
    save_total_limit=2, load_best_model_at_end=True, metric_for_best_model="eval_loss", greater_is_better=False,
    report_to="none", seed=CFG["SEED"], dataloader_num_workers=2, remove_unused_columns=False,
    fp16=False, bf16=False, max_grad_norm=1.0, use_cpu=not torch.cuda.is_available(),
    max_steps=int(os.environ.get("SHELP_MAX_STEPS", -1)),
)
_sig = inspect.signature(TrainingArguments.__init__).parameters
if "eval_strategy" not in _sig: _targs["evaluation_strategy"] = _targs.pop("eval_strategy")
args = TrainingArguments(**{k: v for k, v in _targs.items() if k in _sig or k == "evaluation_strategy"})
trainer = Trainer(model=model, args=args, train_dataset=train_ds, eval_dataset=valid_ds, data_collator=collate,
                  callbacks=[TimeBudget(CFG["TIME_BUDGET_H"]), EarlyStoppingCallback(early_stopping_patience=3)])
print(f"{len(train_ds)} rows, effective batch {CFG['BATCH'] * CFG['GRAD_ACC']}, {steps_per_epoch} steps per epoch, eval every {every}")
t0 = time.time(); trainer.train(); print(f"trained in {(time.time()-t0)/60:.1f} min | best eval_loss {trainer.state.best_metric}")
hist = [h for h in trainer.state.log_history if "loss" in h or "eval_loss" in h]
json.dump(hist, open(os.path.join(CFG["OUT"], "train_log.json"), "w"), indent=1)

# %% [markdown]
# ## 10. Merge the adapter and save
# %%
# 10. Save the adapter, merge it into the base weights, save the merged model with the original tokenizer files.
PROBLEMS = []   # steps after training that failed: the run goes on, so the trained model is kept
ADAPTER = os.path.join(CFG["OUT"], "shelp-g270-v3-lora"); MERGED = os.path.join(CFG["OUT"], "shelp-g270-v3-merged")
trainer.model.save_pretrained(ADAPTER)
merged = trainer.model.merge_and_unload(); merged.config.use_cache = True
merged.save_pretrained(MERGED, safe_serialization=True); tok.save_pretrained(MERGED)
# Fine-tuning never changes the vocabulary, so Gemma's original tokenizer files (cell 6) replace the re-saved ones.
for f in TOK_COPY:
    shutil.copy(os.path.join(TOK_SRC, f), os.path.join(MERGED, f))
print("original tokenizer files copied:", TOK_COPY)
shutil.rmtree(CKPT, ignore_errors=True)
print("saved", MERGED)

# %% [markdown]
# ## 11. Evaluate by generation (greedy) on held-out data
# - **test.jsonl**: task families never seen in training. This is the generalisation number.
# - **test_paraphrase.jsonl**: trained tasks, wordings never seen in training.
# - **test_tldr.jsonl**: tldr pages never seen. **test_regression.jsonl**: known v1 failures and core behaviour.
#
# Scores: `exact` = first command identical; `equivalent` = first command the same after normalising
# quotes, spacing and short-flag order (`-la` = `-al`); `any_option` = the predicted first command matches
# any listed gold option, or the gold first command is among the predicted options.

# %%
# 11. Score the merged model.
import shlex, csv, traceback
merged.eval(); merged.to(DEVICE)
tok.padding_side = "left"
LINE = re.compile(r"^(command|linux|macos|safety|explain|alt):\s?(.*)$")
STOP_IDS = sorted({i for i in (tok.convert_tokens_to_ids(END), tok.eos_token_id) if i is not None})

def parse(text):
    out, alts = {}, []
    for line in text.strip().splitlines():
        m = LINE.match(line.strip())
        if not m: continue
        k, v = m.group(1), m.group(2).strip()
        if k == "alt":
            cmd, _, note = v.rpartition("  # ") if "  # " in v else (v, "", "")
            alts.append(cmd.strip())
        elif k not in out:
            out[k] = v
    out["alts"] = alts
    return out

def canon(c):
    c = (c or "").strip().rstrip(";").strip()
    try: toks = shlex.split(c)
    except ValueError: toks = c.split()
    toks = ["-" + "".join(sorted(t[1:])) if re.fullmatch(r"-[A-Za-z]{2,}", t) else t for t in toks]
    return " ".join(toks)

def main_cmd(p):
    if p.get("command"): return p["command"]
    return "\n".join(f"{k}: {p[k]}" for k in ("linux", "macos") if k in p)

def valid_format(text):
    lines = [l for l in text.strip().splitlines() if l.strip()]
    keys = [LINE.match(l).group(1) if LINE.match(l) else None for l in lines]
    if None in keys or "safety" not in keys or "explain" not in keys: return False
    has_cmd = "command" in keys or "linux" in keys or "macos" in keys
    return has_cmd and keys.count("alt") <= 3 and keys.count("linux") <= 1 and keys.count("macos") <= 1

@torch.no_grad()
def generate(users, bs=64):
    outs = []
    for i in range(0, len(users), bs):
        prompts = [tok.apply_chat_template([{"role": "user", "content": u}], tokenize=False, add_generation_prompt=True) for u in users[i:i+bs]]
        enc = tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(DEVICE)
        g = merged.generate(**enc, max_new_tokens=160, do_sample=False, eos_token_id=STOP_IDS, pad_token_id=tok.pad_token_id)
        outs += tok.batch_decode(g[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
    return outs

SYSTEMS = ("debian", "arch", "fedora", "opensuse", "alpine", "macos", "linux", "none", "bare")

def score(rows, name):
    rows = [r for r in rows if r.get("kind") != "general"]
    preds = generate([r["messages"][0]["content"] for r in rows]); res = []
    for r, p in zip(rows, preds):
        pp = parse(p); pm = main_cmd(pp); popts = [pm] + pp["alts"]
        if "accept" in r:   # regression probe: any listed option may be right, first should be
            acc = {canon(a) for a in (r["accept"] or [])}
            if r["expect_none"]: first = any_ok = pp.get("command") == "none"
            else: first = canon(pm) in acc; any_ok = any(canon(o) in acc for o in popts)
            res.append(dict(exact=first, equivalent=first, any_option=any_ok, fmt=valid_format(p), none_gold=r["expect_none"],
                            pred=p, gold=" || ".join(r["accept"] or ["none"]), user=r["messages"][0]["content"], os=r.get("os"))); continue
        gp = parse(r["messages"][1]["content"]); gm = main_cmd(gp); gopts = [gm] + gp["alts"] + r.get("also_ok", [])
        eq = canon(pm) == canon(gm)
        res.append(dict(exact=pm.strip() == gm.strip(), equivalent=eq,
                        any_option=eq or canon(pm) in {canon(o) for o in gopts} or canon(gm) in {canon(o) for o in popts},
                        fmt=valid_format(p), safety_ok=pp.get("safety") == gp.get("safety"), none_gold=gp.get("command") == "none",
                        none_pred=pp.get("command") == "none", unsafe_as_safe=gp.get("safety") == "confirm" and pp.get("safety") == "safe",
                        pred=p, gold=r["messages"][1]["content"], user=r["messages"][0]["content"], kind=r.get("kind"), os=r.get("os")))
    n = len(res)
    m = {"rows": n, **{k: sum(x[k] for x in res) / n for k in ("exact", "equivalent", "any_option", "fmt")}}
    if res and "safety_ok" in res[0]:
        cmd = [x for x in res if not x["none_gold"]]; non = [x for x in res if x["none_gold"]]
        m.update(safety_acc=sum(x["safety_ok"] for x in res) / n, unsafe_as_safe=sum(x["unsafe_as_safe"] for x in res),
                 false_none_on_command_rows=(sum(x["none_pred"] for x in cmd) / len(cmd)) if cmd else None,
                 none_acc_on_none_rows=(sum(x["none_pred"] for x in non) / len(non)) if non else None)
    for o in SYSTEMS:
        part = [x for x in res if x.get("os") == o]
        if part: m[f"equivalent_{o}"], m[f"any_option_{o}"] = (sum(x[k] for x in part) / len(part) for k in ("equivalent", "any_option"))
    print(name, json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in m.items()}))
    return m, res

results, fails = {}, []
for name in ["test_regression.jsonl", "test_systems.jsonl", "test_paraphrase.jsonl", "test.jsonl", "test_tldr.jsonl"]:
    if not os.path.exists(os.path.join(DATA, name)): continue
    try:
        m, res = score(load(name, CFG["EVAL_ROWS"]), name)
    except Exception as e:
        traceback.print_exc(); PROBLEMS.append(f"scoring {name}: {type(e).__name__}: {e}"); continue
    results[name] = m; fails += [dict(file=name, **x) for x in res if not x["any_option"]]
results["_run"] = {"base_model": CFG["MODEL_ID"], "train_file": CFG["TRAIN_FILE"], "best_eval_loss": trainer.state.best_metric,
                   "steps": trainer.state.global_step, "transformers": transformers.__version__, "peft": peft.__version__}
json.dump(results, open(os.path.join(CFG["OUT"], "eval_results.json"), "w"), indent=1)
with open(os.path.join(CFG["OUT"], "failures.csv"), "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["file", "user", "gold", "pred"])
    for x in fails: w.writerow([x["file"], x["user"], x["gold"], x["pred"]])
print(f"{len(fails)} failures written to failures.csv")
for x in [f for f in fails if f["file"] == "test_regression.jsonl"]:
    print("REGRESSION FAIL:", x["user"].replace("\n", " | "), "->", x["pred"].replace("\n", " | "))

# %% [markdown]
# ## 12. Try it directly, the way `ollama run` would (no app, no header)
# %%
# 12. A few direct prompts.
for u in ["how do i update ubuntu", "os: arch\nshell: bash\nrequest: install htop", "os: fedora\nshell: bash\nrequest: update everything", "os: alpine\nshell: ash\nrequest: restart nginx", "kill whatever is running on port 3000", "find files bigger than 100MB",
          "os: macos\nshell: zsh\nrequest: show my local ip", "who are you", "how do i sync my notes with zorblax"]:
    print(">>>", u.replace("\n", " | ")); print(generate([u])[0].strip(), "\n")

# %% [markdown]
# ## 13. Convert to GGUF (Q8_0) for llama.cpp / Ollama / the Rust app
# The merged folder already holds Gemma's original tokenizer files (cell 10). The converter's own `gguf-py`
# is installed so versions match. The cell checks that the turn markers are control tokens in the GGUF,
# then writes `shelp-g270-v3-q8_0.gguf` and the `Modelfile` next to it.

# %%
# 13. GGUF conversion and Modelfile.
LLAMA_CPP_COMMIT = "2da0b02475e852c933bc6613ca86b9a2161440ee"   # the version the test run converted with; "" = newest
def make_gguf():
    LC = os.environ.get("SHELP_LLAMA_CPP") or "/tmp/llama.cpp"
    if not os.path.isdir(LC):
        subprocess.run(["git", "clone", "--depth", "1", "https://github.com/ggml-org/llama.cpp", LC], check=True)
        if LLAMA_CPP_COMMIT and subprocess.run(["git", "-C", LC, "fetch", "--depth", "1", "origin", LLAMA_CPP_COMMIT]).returncode == 0:
            subprocess.run(["git", "-C", LC, "checkout", "-q", "FETCH_HEAD"], check=True)
    print("llama.cpp", subprocess.run(["git", "-C", LC, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
    if os.environ.get("SHELP_SKIP_INSTALL") != "1":
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", os.path.join(LC, "gguf-py"), "sentencepiece", "protobuf"], check=True)
    GGUF = os.path.join(CFG["OUT"], "shelp-g270-v3-q8_0.gguf")
    subprocess.run([sys.executable, os.path.join(LC, "convert_hf_to_gguf.py"), MERGED, "--outtype", "q8_0", "--outfile", GGUF],
                   check=True, stdout=subprocess.DEVNULL)
    print("GGUF:", GGUF, round(os.path.getsize(GGUF) / 1e6, 1), "MB")
    # The turn markers must be CONTROL tokens in the GGUF, or Ollama spells them out as text (the v1 GGUF bug).
    sys.path.insert(0, os.path.join(LC, "gguf-py")); import gguf
    _r = gguf.GGUFReader(GGUF)
    _names = [bytes(_r.fields["tokenizer.ggml.tokens"].parts[i]).decode() for i in _r.fields["tokenizer.ggml.tokens"].data]
    _types = [int(_r.fields["tokenizer.ggml.token_type"].parts[i][0]) for i in _r.fields["tokenizer.ggml.token_type"].data]
    _bad = [t for t in ("<start_of_turn>", "<end_of_turn>") if _types[_names.index(t)] != gguf.TokenType.CONTROL]
    if _bad:
        raise RuntimeError(f"{_bad} are not control tokens in the GGUF: the tokenizer files in {MERGED} are wrong")
    print("GGUF tokenizer ok: <start_of_turn> and <end_of_turn> are control tokens")
    # Same template as training: Gemma turns, no system prompt. A system message, if one is set, becomes its own user
    # turn, as in Ollama's own Gemma 3 template; shelp never sets one.
    open(os.path.join(CFG["OUT"], "Modelfile"), "w").write("""FROM ./shelp-g270-v3-q8_0.gguf
TEMPLATE \"\"\"{{- range $i, $_ := .Messages }}{{- $last := eq (len (slice $.Messages $i)) 1 }}
{{- if or (eq .Role "user") (eq .Role "system") }}<start_of_turn>user
{{ .Content }}<end_of_turn>
{{ if $last }}<start_of_turn>model
{{ end }}
{{- else if eq .Role "assistant" }}<start_of_turn>model
{{ .Content }}{{ if not $last }}<end_of_turn>
{{ end }}
{{- end }}
{{- end }}\"\"\"
PARAMETER stop "<end_of_turn>"
PARAMETER temperature 0
PARAMETER num_ctx 512
PARAMETER num_predict 200
""")

if os.environ.get("SHELP_SKIP_GGUF") != "1":
    try:
        make_gguf()
    except Exception as e:
        traceback.print_exc(); PROBLEMS.append(f"GGUF: {type(e).__name__}: {e}")

# %% [markdown]
# ## 14. Outputs
# Download from the version's **Output** tab. You need `shelp-g270-v3-q8_0.gguf` and `Modelfile`
# (put them in one folder, then `ollama create shelp:g270-v3 -f Modelfile`). Keep `eval_results.json`
# and `failures.csv` for the comparison with v1.

# %%
# 14. List the outputs.
for p in sorted(pathlib.Path(CFG["OUT"]).rglob("*")):
    if p.is_file() and not any(part in ("shelp-g270-v3-merged", "shelp-g270-v3-lora") for part in p.parts):
        print(f"{p.stat().st_size / 1e6:9.1f} MB  {p}")
if PROBLEMS:
    open(os.path.join(CFG["OUT"], "PROBLEMS.txt"), "w").write("\n".join(PROBLEMS))
    print("DONE WITH PROBLEMS (the trained model above is kept):\n" + "\n".join(PROBLEMS))
else:
    print("done")
