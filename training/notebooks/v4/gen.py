# Greedy answers of one merged model on a list of prompts: python gen.py MODEL_DIR PROMPTS.json OUT.jsonl THREADS LIMIT
import sys, json, time, torch
from transformers import AutoTokenizer, AutoModelForCausalLM
path, src, out, threads, limit = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
torch.set_num_threads(threads)
tok = AutoTokenizer.from_pretrained(path); tok.padding_side = "left"
model = AutoModelForCausalLM.from_pretrained(path, dtype=torch.float32, attn_implementation="eager").eval()
dev = "cuda" if torch.cuda.is_available() else "cpu"; model.to(dev)
stop = sorted({i for i in (tok.convert_tokens_to_ids("<end_of_turn>"), tok.eos_token_id) if i is not None})
users = json.load(open(src))
if limit: users = users[:: max(1, len(users) // limit)][:limit]
text = {u: tok.apply_chat_template([{"role": "user", "content": u}], tokenize=False, add_generation_prompt=True) for u in users}
users.sort(key=lambda u: len(text[u]))
t0, bs = time.time(), 96 if dev == "cuda" else 16
with open(out, "w") as fh, torch.no_grad():
    for i in range(0, len(users), bs):
        part = users[i:i + bs]
        enc = tok([text[u] for u in part], return_tensors="pt", padding=True, add_special_tokens=False).to(dev)
        g = model.generate(**enc, max_new_tokens=160, do_sample=False, eos_token_id=stop, pad_token_id=tok.pad_token_id)
        for u, a in zip(part, tok.batch_decode(g[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)):
            fh.write(json.dumps({"user": u, "pred": a}) + "\n")
        fh.flush()
        if i // bs % 20 == 0: print(f"{path.split('/')[-1]}: {i + len(part)}/{len(users)} in {time.time() - t0:.0f} s", flush=True)
print(f"{path.split('/')[-1]}: finished {len(users)} in {time.time() - t0:.0f} s", flush=True)
