# Latency: shelp 0.3.0, g270-v4

Full command time, one request at a time, model already loaded. `blind_test.jsonl`, AMD Ryzen 5 5500U with Radeon Graphics, 4 threads, 2027-01-02T20:48:02.

| | Requests | Median | p95 | p99 | Max |
|---|---|---|---|---|---|
| Default: lookup table, then model | 422 | 374 ms | 706 ms | 1,051 ms | 1,400 ms |
| Model only (`--no-lookup`), both passes | 844 | 388 ms | 693 ms | 1,094 ms | 1,505 ms |
| Default, answered by the lookup table | 93 | 7 ms | 13 ms | 14 ms | 16 ms |
| Default, answered by the model | 329 | 410 ms | 728 ms | 1,194 ms | 1,400 ms |
| Pass `model-1` | 422 | 361 ms | 633 ms | 961 ms | 1,293 ms |
| Pass `default` | 422 | 374 ms | 706 ms | 1,051 ms | 1,400 ms |
| Pass `model-2` | 422 | 416 ms | 729 ms | 1,124 ms | 1,505 ms |

Timed on a laptop in normal use, with the installed 0.3.0 package, by the script that `eval/latency.py` was made from: same passes and same timing, but using the normal shelp daemon instead of a private one. With 422 requests, p99 rests on the 4 or 5 slowest answers.
