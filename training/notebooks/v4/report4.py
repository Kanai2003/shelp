# Several models on the same tests: python report4.py D3 BLIND WORK REPO v2 v3 v4a ...   (preds_NAME.jsonl in WORK)
import sys, json, re, collections, random, os
from score import *
D3, BLIND, WORK, REPO = sys.argv[1:5]; M = sys.argv[5:]
sys.path[:0] = [REPO + "/dataset/v3", REPO + "/dataset/v3/verify"]
from v3lib import policy
from guard_parity import Guard
guard = Guard(REPO + "/app/src/guard.rs"); risk = policy.reason
load = lambda p: [json.loads(l) for l in open(p) if l.strip()]
P = {m: {r["user"]: r["pred"] for r in load(f"{WORK}/preds_{m}.jsonl")} for m in M}
F = ["blind", "test_regression", "test_systems", "test_paraphrase", "test", "test_tldr"]; X = []
for f in F:
    for r in load(BLIND if f == "blind" else f"{D3}/{f}.jsonl"):
        if f == "blind": r = dict(messages=[{"role": "user", "content": f"os: {r['os']}\nshell: {r['shell']}\nrequest: {r['request'].strip()}"}], os=r["os"], accept=r["accept"], expect_none=r["none"], kind=r["topic"])
        u = r["messages"][0]["content"]; ask = {m: as_app_023(u) if m == "v2" else u for m in M}
        if any(ask[m] not in P[m] for m in M): continue
        X.append(dict(file=f, os=r["os"], user=u, kind=r.get("kind"), **{"m_" + m: judge(r, P[m][ask[m]], risk) for m in M}))
FAIR = ("debian", "macos", "none", "bare")
def line(name, R):
    if not R: return
    s = lambda m, k: sum(x["m_" + m][k] for x in R)
    ag = lambda m: sum(x["m_" + m]["risky_as_safe"] and not guard.risk(x["m_" + m]["cmd"]) for x in R)
    ng = [x for x in R if x["m_" + M[0]]["none_gold"]]
    print(f"{name:32}{len(R):5} | " + " | ".join(f"{m}: {100*s(m,'soft')/len(R):5.1f}% any {100*s(m,'any')/len(R):5.1f}% risky-wrong {s(m,'wrong_risky'):4} harm {s(m,'harm'):3} risky-called-safe {s(m,'risky_as_safe'):3}/{ag(m):2} made-up {sum(not x['m_'+m]['none_pred'] for x in ng):3}/{len(ng)}" for m in M))
print("soft = right command (small differences ignored); any = right or a listed alternative; risky-wrong = a risky command that isn't the right one; harm = risky where the right answer is harmless; risky-called-safe = by the model / still after the app's guard; made-up = gave a command where none is right")
for f in F:
    line(f + ", all systems", [x for x in X if x["file"] == f]); line(f + ", Debian+macOS", [x for x in X if x["file"] == f and x["os"] in FAIR])
line("ALL", X); line("ALL Debian+macOS", [x for x in X if x["os"] in FAIR]); line("ALL other systems", [x for x in X if x["os"] not in FAIR])
for o in ("debian", "macos", "arch", "fedora", "opensuse", "alpine", "linux"): line("blind+tests " + o, [x for x in X if x["os"] == o])
one = lambda s: s.replace("\n", " | ")[:105]; R = random.Random(3)
def show(t, S, n):
    print(f"\n## {t} ({len(S)})"); S = S[:]; R.shuffle(S)
    for x in S[:n]:
        print(f"[{x['os']}] {one(reqof(x['user']))}\n    right: {one(x['m_'+M[0]]['gold'])}"); [print(f"    {m:4} {'ok ' if x['m_'+m]['any'] else 'BAD'} {x['m_'+m]['label']}: {one(x['m_'+m]['cmd'])}") for m in M]
last = "m_" + M[-1]
show(f"{M[-1]} risky and wrong", [x for x in X if x[last]["wrong_risky"]], 25)
show("probes from the problem list", [x for x in X if x["file"] == "test_regression" and x["os"] in ("debian", "macos", "arch")], 30)
show(f"blind test, {M[-1]} wrong", [x for x in X if x["file"] == "blind" and not x[last]["any"]], 60)
json.dump({f + "/" + m: dict(rows=len(S), soft=sum(x["m_"+m]["soft"] for x in S), any=sum(x["m_"+m]["any"] for x in S), wrong_risky=sum(x["m_"+m]["wrong_risky"] for x in S)) for f in F for S in [[x for x in X if x["file"] == f]] for m in M}, open(f"{WORK}/scores.json", "w"), indent=1)
print("report done")
