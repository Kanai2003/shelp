import json, sys, gzip, base64, ast
SMOKE = sys.argv[1] == "smoke"; out = sys.argv[2]
S = {f: open(f).read() for f in ("score.py", "mix.py", "train.py", "gen.py", "report4.py")}
b64 = lambda p: base64.b64encode(gzip.compress(open(p, "rb").read(), 9)).decode()
cells = [("markdown", """# shelp v4: which way to train, then the full run
v3 has few kinds of task repeated many times; v2 had four times as many kinds but only Debian and macOS. This run mixes both, tries six ways to train on short runs,
gives the two best a full run each, and scores them next to v2 and v3 on the same tests. The choice is made on a separate dev set, never on the tests. Private."""),
("code", f"""SMOKE = {SMOKE}   # True: a few steps on the CPU, only to see that every step works
import os, sys, glob, json, subprocess, time, shutil, base64, gzip, threading, queue
WORK = "/kaggle/working"; TMP = "/tmp/v4"; os.makedirs(TMP, exist_ok=True); os.environ["TOKENIZERS_PARALLELISM"] = "false"; T0 = time.time()
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "transformers==5.27.1", "accelerate==1.16.0", "peft==0.22.0"], check=True)
import torch; GPUS = torch.cuda.device_count(); print("GPUs:", [torch.cuda.get_device_name(i) for i in range(GPUS)], "| torch", torch.__version__)
assert SMOKE or GPUS >= 1, "No GPU: Settings > Accelerator > GPU T4 x2"
REPO = "/tmp/shelp"
subprocess.run(["git", "clone", "-q", "-b", "dataset-v3", "https://github.com/Kanai2003/shelp", REPO], check=True, env={{**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"}})
subprocess.run(["git", "-C", REPO, "checkout", "-q", "7b61308"], check=True)
from kaggle_secrets import UserSecretsClient
from huggingface_hub import snapshot_download
os.environ["HF_TOKEN"] = UserSecretsClient().get_secret("HF_TOKEN").strip()
GEMMA = snapshot_download("google/gemma-3-270m-it", local_dir="/tmp/gemma-270m-it"); print("base model ready")
def one(p):
    h = sorted(glob.glob("/kaggle/input/**/" + p, recursive=True)); assert h, "missing input: " + p; return h[0]
M2 = os.path.dirname(one("shelp-g270-v2-merged/config.json")); M3 = os.path.dirname(one("shelp-g270-v3-merged/config.json"))
D3 = os.path.dirname(one("test_systems.jsonl")); T3 = ",".join(sorted(glob.glob("/kaggle/input/**/train-part-*.jsonl", recursive=True))); assert T3.count(",") == 5
D2 = [os.path.dirname(p) for p in glob.glob("/kaggle/input/**/train.jsonl", recursive=True) if "v2" in p][0]; print(D2, D3, M2, M3, sep="\\n")
os.chdir(TMP)""")]
for f in S: cells.append(("code", f"%%writefile /tmp/v4/{f}\n" + S[f]))
cells += [("code", f"""DEV = "{b64('dev_words.json')}"
BLIND = "{b64('../../../eval/blind/blind_test.jsonl')}"
open(TMP + "/dev_words.json", "wb").write(gzip.decompress(base64.b64decode(DEV))); open(TMP + "/blind.jsonl", "wb").write(gzip.decompress(base64.b64decode(BLIND)))
subprocess.run([sys.executable, "mix.py", D3, T3, D2, REPO, TMP + "/dev_words.json", TMP + "/data"], check=True)"""),
("code", """MIX, V3 = TMP + "/data/mix.jsonl", TMP + "/data/v3only.jsonl"
WAYS = dict(   # name: settings
    as_v3=dict(data=V3, init=GEMMA, mode="lora", rank=32, drop=0.05, lr=2e-4),
    mix_lora=dict(data=MIX, init=GEMMA, mode="lora", rank=32, drop=0.05, lr=2e-4),
    mix_full_low=dict(data=MIX, init=GEMMA, mode="full", lr=5e-5),
    mix_full_high=dict(data=MIX, init=GEMMA, mode="full", lr=1.5e-4),
    mix_from_v2=dict(data=MIX, init=M2, mode="full", lr=5e-5),
    mix_lora_big=dict(data=MIX, init=GEMMA, mode="lora", rank=128, drop=0.05, lr=3e-4))
if SMOKE: WAYS = {"mix_from_v2": dict(WAYS["mix_from_v2"], check_first=1), "from_v3": dict(data=V3, init=M3, mode="full", lr=5e-5, check_first=1), "mix_full_low": WAYS["mix_full_low"]}
def run_all(jobs):
    q = queue.Queue(); [q.put(j) for j in jobs]; res = {}
    def work(g):
        while True:
            try: c = q.get_nowait()
            except queue.Empty: return
            json.dump(c, open(f"{TMP}/{c['name']}.json", "w"))
            p = subprocess.Popen([sys.executable, "train.py", f"{TMP}/{c['name']}.json"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": str(g) if GPUS else ""})
            tail = []
            for l in p.stdout:
                if l.startswith("["): print(l, end="", flush=True)
                tail = (tail + [l])[-25:]
            if p.wait(): print(f"!! {c['name']} FAILED\\n" + "".join(tail), flush=True)
            else: res[c["name"]] = json.load(open(c["out"] + "/result.json"))
    ts = [threading.Thread(target=work, args=(g,)) for g in range(max(1, GPUS))]; [t.start() for t in ts]; [t.join() for t in ts]; return res
common = dict(dev=TMP + "/data/dev.jsonl", repo=REPO)
short = dict(steps=24, bs=8, micro=4, limit=400, dev_rows=40, warmup=8) if SMOKE else dict(steps=1000, warmup=80, limit=64000)
lab = run_all([dict(name="try_" + k, out=f"{TMP}/try_{k}", **common, **short, **v) for k, v in WAYS.items()])
rank = sorted(lab, key=lambda k: -lab[k]["best"]); print("\\nshort runs, best first:")
for k in rank: print(f"  {k:20} score {lab[k]['best']:.4f}  {lab[k]['minutes']:.0f} min  {json.dumps(lab[k]['history'][-1]['dev'])}")
json.dump(lab, open(WORK + "/short_runs.json", "w"), indent=1); print("hours so far", round((time.time() - T0) / 3600, 2)); assert rank, "every short run failed"
for k in rank: shutil.rmtree(f"{TMP}/{k}/best", ignore_errors=True)"""),
("code", """pick = [k[4:] for k in rank if k != "try_as_v3"][:2]; print("full runs:", pick)
long = dict(steps=4, bs=8, micro=4, limit=96, dev_rows=12, warmup=1, evals=2) if SMOKE else dict(epochs=1.0, warmup=200, evals=6, hours=3.6)
full = run_all([dict(name="full_" + k, out=f"{TMP}/full_{k}", **common, **long, **WAYS[k]) for k in pick]); assert full, "both full runs failed"
order = sorted(full, key=lambda k: -full[k]["best"]); json.dump(full, open(WORK + "/full_runs.json", "w"), indent=1)
for k in order:
    print(k, [(h["step"], round(h["score"], 4)) for h in full[k]["history"]]); dst = f"{WORK}/{k}"; shutil.copytree(f"{TMP}/{k}/best", dst, dirs_exist_ok=True)
    for f in ("tokenizer.model", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "added_tokens.json", "chat_template.jinja"):
        if os.path.exists(f"{GEMMA}/{f}"): shutil.copy(f"{GEMMA}/{f}", dst)      # Gemma's original tokenizer files, as in v2 and v3
print("best on the dev set:", order[0], "| hours so far", round((time.time() - T0) / 3600, 2))"""),
("code", """from score import as_app_023
u3 = [json.loads(l)["messages"][0]["content"] for f in ("test_regression", "test_systems", "test_paraphrase", "test", "test_tldr") for l in open(f"{D3}/{f}.jsonl")]
ub = [f"os: {r['os']}\\nshell: {r['shell']}\\nrequest: {r['request'].strip()}" for r in map(json.loads, open(TMP + "/blind.jsonl"))]
if SMOKE: u3, ub = u3[::400], ub[::40]
models = {"v2": M2, "v3": M3, **{f"v4{'abc'[i]}": f"{WORK}/{k}" for i, k in enumerate(order[::-1])}}; print(models)     # the last one is the best on the dev set
q = queue.Queue()
for m, p in models.items():
    us = list(dict.fromkeys(as_app_023(u) if m == "v2" else u for u in u3 + ub)); json.dump(us, open(f"{TMP}/prompts_{m}.json", "w")); q.put((m, p))
def answer(g):
    while True:
        try: m, p = q.get_nowait()
        except queue.Empty: return
        r = subprocess.run([sys.executable, "gen.py", p, f"{TMP}/prompts_{m}.json", f"{WORK}/preds_{m}.jsonl", "4", "0"], capture_output=True, text=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": str(g) if GPUS else ""}); print(m, r.stdout.strip().split("\\n")[-1], r.stderr[-1500:] if r.returncode else "", flush=True)
ts = [threading.Thread(target=answer, args=(g,)) for g in range(max(1, GPUS))]; [t.start() for t in ts]; [t.join() for t in ts]
r = subprocess.run([sys.executable, "report4.py", D3, TMP + "/blind.jsonl", WORK, REPO, *models], capture_output=True, text=True); open(WORK + "/report.txt", "w").write(r.stdout + r.stderr); print(r.stdout[:14000]); print(r.stderr[-1500:])
print("hours", round((time.time() - T0) / 3600, 2)); print("ALL DONE")"""),
("code", """print(r.stdout[14000:])""")]
nb = {"cells": [dict(cell_type=t, metadata={}, source=s.splitlines(True), **({} if t == "markdown" else dict(outputs=[], execution_count=None))) for t, s in cells],
      "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 4}
for t, s in cells:
    if t == "code" and not s.startswith("%%"): ast.parse(s)
json.dump(nb, open(out, "w"), indent=1)
