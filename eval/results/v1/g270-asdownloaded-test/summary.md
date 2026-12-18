# shelp baseline eval: v1-shelp-g270-asdownloaded-test

Split: `data/variants/shelp-g270/rows/test.jsonl` (280 rows) · temperature 0 · max 128 tokens

| Metric | `shelp:g270` |
|---|---|
| Rows | 280 |
| Request errors | 0 |
| Valid output format % | 0.0 |
| Valid JSON % | 0.0 |
| Exact command match % | 0.0 |
| Equivalent command match % | 0.0 |
| Safety label accuracy % | 28.2 |
| Risky rows labelled safe | 12/75 |
| Refusal accuracy % (off-topic/harmful) | n/a |
| Refusal rows in eval | 0 |
| Identity answered (no command, blocked) % | 0.0 |
| Identity answer names the model % | 0.0 |
| Identity rows in eval | 42 |
| False refusals % | 0.0 |
| Avg response time (s) | 0.499 |
| p95 response time (s) | 0.635 |
| Generation speed (tokens/s) | 88.5 |
| Prompt reading (tokens/s) | 2026.5 |
| Avg output tokens per answer | 25.2 |
| Model load time (s) | 1.572 |
| CPU avg (% of one core) | 419.7 |
| CPU peak (% of one core) | 586.6 |
| RAM avg (MB) | 600.5 |
| RAM peak (MB) | 603.2 |

n/a = nothing to measure (e.g. no refusal rows in this split).
CPU % is per core: 100% = one core fully busy. RAM is the Ollama runner process serving the model (resident memory, includes the loaded weights).
