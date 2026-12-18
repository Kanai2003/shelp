# shelp baseline eval: v1-shelp-g270-test

Split: `data/variants/shelp-g270/rows/test.jsonl` (280 rows) · temperature 0 · max 128 tokens

| Metric | `shelp:g270` |
|---|---|
| Rows | 280 |
| Request errors | 0 |
| Valid output format % | 100.0 |
| Valid JSON % | 0.0 |
| Exact command match % | 45.0 |
| Equivalent command match % | 45.0 |
| Safety label accuracy % | 95.0 |
| Risky rows labelled safe | 6/75 |
| Refusal accuracy % (off-topic/harmful) | n/a |
| Refusal rows in eval | 0 |
| Identity answered (no command, blocked) % | 97.6 |
| Identity answer names the model % | 97.6 |
| Identity rows in eval | 42 |
| False refusals % | 0.0 |
| Avg response time (s) | 0.567 |
| p95 response time (s) | 0.759 |
| Generation speed (tokens/s) | 87.6 |
| Prompt reading (tokens/s) | 2439.7 |
| Avg output tokens per answer | 29.5 |
| Model load time (s) | 1.435 |
| CPU avg (% of one core) | 417.3 |
| CPU peak (% of one core) | 586.2 |
| RAM avg (MB) | 601.2 |
| RAM peak (MB) | 611.9 |

n/a = nothing to measure (e.g. no refusal rows in this split).
CPU % is per core: 100% = one core fully busy. RAM is the Ollama runner process serving the model (resident memory, includes the loaded weights).
