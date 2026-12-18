# shelp baseline eval: baseline-test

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
| Avg response time (s) | 0.982 | 0.325 |
| p95 response time (s) | 1.666 | 0.371 |

n/a = nothing to measure (e.g. no refusal rows in this split).
