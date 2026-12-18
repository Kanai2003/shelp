# shelp baseline eval: v1-shelp-s135-test

Split: `data/variants/shelp-s135/rows/test.jsonl` (280 rows) · temperature 0 · max 128 tokens

| Metric | `shelp:s135` |
|---|---|
| Rows | 280 |
| Request errors | 0 |
| Valid output format % | 100.0 |
| Valid JSON % | 0.0 |
| Exact command match % | 41.6 |
| Equivalent command match % | 41.6 |
| Safety label accuracy % | 94.6 |
| Risky rows labelled safe | 8/75 |
| Refusal accuracy % (off-topic/harmful) | n/a |
| Refusal rows in eval | 0 |
| Identity answered (no command, blocked) % | 100.0 |
| Identity answer names the model % | 100.0 |
| Identity rows in eval | 42 |
| False refusals % | 0.0 |
| Avg response time (s) | 0.301 |
| p95 response time (s) | 0.42 |
| Generation speed (tokens/s) | 154.9 |
| Prompt reading (tokens/s) | 2626.9 |
| Avg output tokens per answer | 31.7 |
| Model load time (s) | 1.089 |
| CPU avg (% of one core) | 463.0 |
| CPU peak (% of one core) | 547.0 |
| RAM avg (MB) | 321.2 |
| RAM peak (MB) | 339.8 |

n/a = nothing to measure (e.g. no refusal rows in this split).
CPU % is per core: 100% = one core fully busy. RAM is the Ollama runner process serving the model (resident memory, includes the loaded weights).
