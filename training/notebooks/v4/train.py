# One training run. python train.py CONFIG.json   (config: name, data, dev, out, init, mode, lr, steps|epochs, evals, limit...)
import sys, json, os, time, math, random, re, collections, shutil, torch
import torch.nn.functional as F
from transformers import AutoTokenizer, AutoModelForCausalLM
from score import judge
c = dict(mode="full", lr=1e-4, rank=32, drop=0.0, wd=0.01, epochs=1.0, steps=0, bs=64, micro=32, warmup=100, evals=1, seed=42, hours=9.0, dev_rows=0, token=None, smooth=0.0)
c.update(json.load(open(sys.argv[1]))); name = c["name"]; os.makedirs(c["out"], exist_ok=True)
sys.path[:0] = [c["repo"] + "/dataset/v3"]
from v3lib import policy
risk = policy.reason; t0 = time.time(); random.seed(c["seed"]); torch.manual_seed(c["seed"])
dev_ = "cuda" if torch.cuda.is_available() else "cpu"
def say(*a): print(f"[{name} {(time.time() - t0) / 60:5.1f} min]", *a, flush=True)
tok = AutoTokenizer.from_pretrained(c["init"], token=os.environ.get("HF_TOKEN")); END = "<end_of_turn>"
model = AutoModelForCausalLM.from_pretrained(c["init"], token=os.environ.get("HF_TOKEN"), dtype=torch.float32, attn_implementation="sdpa").to(dev_)
probe = tok.apply_chat_template([{"role": "user", "content": "x"}], tokenize=False, add_generation_prompt=True); PRE, POST = probe.split("x", 1)
prompt = lambda u: PRE + u.strip() + POST
rows = [json.loads(l) for l in open(c["data"])]
random.Random(c["seed"]).shuffle(rows)
if c.get("limit"): rows = rows[:c["limit"]]
for r in rows[:300]:
    u = r["messages"][0]["content"]; assert prompt(u) == tok.apply_chat_template([{"role": "user", "content": u}], tokenize=False, add_generation_prompt=True), u
P = tok([prompt(r["messages"][0]["content"]) for r in rows], add_special_tokens=False)["input_ids"]
A = tok([r["messages"][1]["content"] + END + "\n" for r in rows], add_special_tokens=False)["input_ids"]
items = [(p + a, len(p)) for p, a in zip(P, A) if len(p) + len(a) <= 256]; del P, A
total = c["steps"] if c["steps"] else int(len(items) * c["epochs"] / c["bs"])
say(f"{len(items)} rows, {total} steps of {c['bs']}, {c['mode']}, lr {c['lr']}, from {c['init'].split('/')[-1]}, data {os.path.basename(c['data'])}")
if c["mode"] == "lora":
    from peft import LoraConfig, get_peft_model
    model = get_peft_model(model, LoraConfig(r=c["rank"], lora_alpha=2 * c["rank"], lora_dropout=c["drop"], task_type="CAUSAL_LM", target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    core = model.base_model.model
else:
    core = model
    for n, p in model.named_parameters(): p.requires_grad = "embed" not in n and "lm_head" not in n      # the word table (170M of 270M) stays as Google trained it
W = core.lm_head.weight
params = [p for p in model.parameters() if p.requires_grad]; say(f"trains {sum(p.numel() for p in params) / 1e6:.1f}M of {sum(p.numel() for p in model.parameters()) / 1e6:.1f}M weights")
opt = torch.optim.AdamW([{"params": [p for p in params if p.dim() > 1], "weight_decay": c["wd"]}, {"params": [p for p in params if p.dim() <= 1], "weight_decay": 0.0}], lr=c["lr"], betas=(0.9, 0.98))
lr_at = lambda s: c["lr"] * min(1, (s + 1) / c["warmup"]) * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * min(1, s / total))))
def order(epoch):
    R = random.Random(c["seed"] + epoch); ix = list(range(len(items))); R.shuffle(ix); out = []
    for i in range(0, len(ix), c["bs"] * 50):
        part = sorted(ix[i:i + c["bs"] * 50], key=lambda j: len(items[j][0])); b = [part[k:k + c["bs"]] for k in range(0, len(part), c["bs"])]; out += [x for x in b if len(x) == c["bs"]]
    R.shuffle(out); return out
def loss_sum(batch):
    n = max(len(x[0]) for x in batch); ids = torch.full((len(batch), n), tok.pad_token_id); att = torch.zeros(len(batch), n, dtype=torch.long); lab = torch.full((len(batch), n), -100)
    for i, (t, p) in enumerate(batch): ids[i, :len(t)] = torch.tensor(t); att[i, :len(t)] = 1; lab[i, p - 1:len(t) - 1] = torch.tensor(t[p:])
    ids, att, lab = ids.to(dev_), att.to(dev_), lab.to(dev_)
    h = core.model(input_ids=ids, attention_mask=att, use_cache=False).last_hidden_state[lab != -100]; y = lab[lab != -100]
    with torch.autocast("cuda", dtype=torch.float16, enabled=dev_ == "cuda"): z = h @ W.T
    return F.cross_entropy(z.float(), y, reduction="sum", label_smoothing=c["smooth"]), y.numel()
stop = sorted({i for i in (tok.convert_tokens_to_ids(END), tok.eos_token_id) if i is not None})
@torch.no_grad()
def answers(users, bs=96):
    model.eval(); tok.padding_side = "left"; out = {}; us = sorted(set(users), key=len)
    for i in range(0, len(us), bs):
        enc = tok([prompt(u) for u in us[i:i + bs]], return_tensors="pt", padding=True, add_special_tokens=False).to(dev_)
        g = model.generate(**enc, max_new_tokens=110, do_sample=False, eos_token_id=stop, pad_token_id=tok.pad_token_id)
        out.update(zip(us[i:i + bs], tok.batch_decode(g[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)))
    model.train(); return out
devrows = [json.loads(l) for l in open(c["dev"])]
if c["dev_rows"]: devrows = random.Random(1).sample(devrows, c["dev_rows"])
def check(step):
    ans = answers([r["messages"][0]["content"] for r in devrows]); by = collections.defaultdict(list)
    for r in devrows: by[r["set"]].append(judge(r, ans[r["messages"][0]["content"]], risk))
    f = lambda X, k: sum(x[k] for x in X) / max(1, len(X)); allr = [x for X in by.values() for x in X]
    s = {k: dict(rows=len(X), same=round(f(X, "same"), 4), close=round(f(X, "soft"), 4), wrong_risky=round(f(X, "wrong_risky"), 4)) for k, X in by.items()}
    w = {"words": 0.5, "valid3": 0.25, "valid2": 0.25}; tot = sum(w[k] for k in s)
    score = sum(w[k] * s[k]["close"] for k in s) / tot - 0.5 * f(allr, "wrong_risky") - 0.5 * f(allr, "gold_risky_as_safe")
    say(f"DEV step {step}: score {score:.4f} | " + " | ".join(f"{k} close {v['close']:.3f} same {v['same']:.3f} wrong risky {v['wrong_risky']:.3f}" for k, v in s.items()) + f" | risky called safe {sum(x['gold_risky_as_safe'] for x in allr)}")
    for r in devrows[:: max(1, len(devrows) // 4)][:4]: say("   sample:", r["messages"][0]["content"].replace("\n", " | ")[:110], "=>", ans[r["messages"][0]["content"]].replace("\n", " | ")[:170])
    return score, s
def save(path):
    if c["mode"] == "lora":
        import copy; m = copy.deepcopy(model).merge_and_unload()
    else: m = model
    m.config.use_cache = True; m.save_pretrained(path, safe_serialization=True); tok.save_pretrained(path)
if c.get("check_first"): check(0)
best, hist, step, run_loss, seen, epoch = None, [], 0, 0.0, 0, 0; marks = {round(total * (i + 1) / c["evals"]) for i in range(c["evals"])}; model.train(); done = False
while step < total and not done:
    for b in order(epoch):
        lr = lr_at(step)
        for g in opt.param_groups: g["lr"] = lr
        batch = [items[j] for j in b]; ntok = 0
        try:
            for k in range(0, len(batch), c["micro"]):
                L, m = loss_sum(batch[k:k + c["micro"]]); L.backward(); ntok += m; run_loss += L.item()
        except torch.cuda.OutOfMemoryError:
            opt.zero_grad(); torch.cuda.empty_cache(); c["micro"] = max(4, c["micro"] // 2); say("out of memory: smaller pieces of", c["micro"]); continue
        for p in params: p.grad.div_(ntok)
        gn = torch.nn.utils.clip_grad_norm_(params, 1.0); seen += ntok
        if not torch.isfinite(gn): say("skipped a broken step", step); opt.zero_grad(); step += 1; continue
        opt.step(); opt.zero_grad(set_to_none=True); step += 1
        if step in (10, 50) or step % 200 == 0: say(f"step {step}/{total} loss {run_loss / max(1, seen):.4f}"); run_loss, seen = 0.0, 0
        if (time.time() - t0) / 3600 > c["hours"]: say("time limit reached"); done = True
        if step in marks or step >= total or done:
            s, d = check(step); hist.append(dict(step=step, score=s, dev=d))
            if best is None or s > best: best = s; save(c["out"] + "/best")
        if step >= total or done: break
    epoch += 1
json.dump(dict(config={k: v for k, v in c.items() if k != "token"}, best=best, history=hist, minutes=(time.time() - t0) / 60), open(c["out"] + "/result.json", "w"), indent=1); say("done, best", best)
