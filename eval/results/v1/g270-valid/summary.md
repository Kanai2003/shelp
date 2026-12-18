# shelp baseline eval: v1-shelp-g270-valid

Split: `data/variants/shelp-g270/rows/valid.jsonl` (205 rows) · temperature 0 · max 128 tokens

| Metric | `shelp:g270` |
|---|---|
| Rows | 205 |
| Request errors | 0 |
| Valid output format % | 100.0 |
| Valid JSON % | 0.0 |
| Exact command match % | 65.0 |
| Equivalent command match % | 65.0 |
| Safety label accuracy % | 91.7 |
| Risky rows labelled safe | 10/60 |
| Refusal accuracy % (off-topic/harmful) | n/a |
| Refusal rows in eval | 0 |
| Identity answered (no command, blocked) % | 85.7 |
| Identity answer names the model % | 78.6 |
| Identity rows in eval | 42 |
| False refusals % | 0.6 |
| Avg response time (s) | 0.574 |
| p95 response time (s) | 0.746 |
| Generation speed (tokens/s) | 87.9 |
| Prompt reading (tokens/s) | 2346.9 |
| Avg output tokens per answer | 30.0 |
| Model load time (s) | 1.431 |
| CPU avg (% of one core) | 418.3 |
| CPU peak (% of one core) | 590.1 |
| RAM avg (MB) | 600.3 |
| RAM peak (MB) | 608.4 |

n/a = nothing to measure (e.g. no refusal rows in this split).
CPU % is per core: 100% = one core fully busy. RAM is the Ollama runner process serving the model (resident memory, includes the loaded weights).
