# shelp baseline eval: v1-shelp-s135-valid

Split: `data/variants/shelp-s135/rows/valid.jsonl` (205 rows) · temperature 0 · max 128 tokens

| Metric | `shelp:s135` |
|---|---|
| Rows | 205 |
| Request errors | 0 |
| Valid output format % | 100.0 |
| Valid JSON % | 0.0 |
| Exact command match % | 49.1 |
| Equivalent command match % | 49.1 |
| Safety label accuracy % | 96.6 |
| Risky rows labelled safe | 3/60 |
| Refusal accuracy % (off-topic/harmful) | n/a |
| Refusal rows in eval | 0 |
| Identity answered (no command, blocked) % | 97.6 |
| Identity answer names the model % | 88.1 |
| Identity rows in eval | 42 |
| False refusals % | 0.0 |
| Avg response time (s) | 0.29 |
| p95 response time (s) | 0.392 |
| Generation speed (tokens/s) | 162.5 |
| Prompt reading (tokens/s) | 3016.4 |
| Avg output tokens per answer | 32.5 |
| Model load time (s) | 0.823 |
| CPU avg (% of one core) | 464.2 |
| CPU peak (% of one core) | 546.9 |
| RAM avg (MB) | 318.1 |
| RAM peak (MB) | 336.6 |

n/a = nothing to measure (e.g. no refusal rows in this split).
CPU % is per core: 100% = one core fully busy. RAM is the Ollama runner process serving the model (resident memory, includes the loaded weights).
