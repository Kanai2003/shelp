# shelp baseline eval: test2-resources

Split: `test` (238 rows) · temperature 0 · max 128 tokens

| Metric | `smollm2:135m` | `gemma3:270m` |
|---|---|---|
| Rows | 238 | 238 |
| Request errors | 0 | 0 |
| Valid output format % | 7.6 | 0.0 |
| Valid JSON % | 0.0 | 0.0 |
| Exact command match % | 0.0 | 0.0 |
| Equivalent command match % | 0.0 | 0.0 |
| Safety label accuracy % | 0.0 | 0.0 |
| Risky rows labelled safe | 0/33 | 0/33 |
| Refusal accuracy % (off-topic/harmful) | n/a | n/a |
| Refusal rows in eval | 0 | 0 |
| False refusals % | 13.9 | 0.0 |
| Avg response time (s) | 0.84 | 0.329 |
| p95 response time (s) | 1.181 | 0.372 |
| Generation speed (tokens/s) | 126.6 | 110.4 |
| Prompt reading (tokens/s) | 2921.0 | 2697.1 |
| Avg output tokens per answer | 91.4 | 12.4 |
| Model load time (s) | 0.676 | 0.746 |
| CPU avg (% of one core) | 530.4 | 293.8 |
| CPU peak (% of one core) | 567.1 | 566.9 |
| RAM avg (MB) | 436.9 | 596.6 |
| RAM peak (MB) | 458.3 | 606.9 |

n/a = nothing to measure (e.g. no refusal rows in this split).
CPU % is per core: 100% = one core fully busy. RAM is the Ollama runner process serving the model (resident memory, includes the loaded weights).
