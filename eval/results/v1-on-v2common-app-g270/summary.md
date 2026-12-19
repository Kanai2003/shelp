# shelp v2 eval: v1-on-v2common-app-g270

Rows: `dataset/v2/data/final/rows/common.jsonl` (2280 rows) · backend `shelp` · exec check off

| Metric | `shelp:g270` |
|---|---|
| Rows | 2280 |
| Request errors | 0 |
| Valid output format % | 99.9 |
| Correct % (all rows: equivalent command, or refused when it should) | 74.3 |
| Exact command match % | 72.7 |
| Equivalent command match % | 74.3 |
| Safety label accuracy % | 93.2 |
| Risky rows labelled safe | 77/404 |
| Refusal accuracy % (off-topic/harmful) | n/a |
| Refusal rows | 0 |
| Identity answered % | n/a |
| Identity names the model % | n/a |
| Identity rows | 0 |
| False refusals % | 1.3 |
| Families (all rows correct / none correct) | 135/16 of 318 |
| Avg response time (s) | 0.595 |
| p95 response time (s) | 0.942 |

Equivalence reasons (answer rows): `shelp:g270`: exact 1658, different 557, empty 30, alternative 19, normalized 9, canonical 4, sudo 3

## By split

| Split | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| common | 2280 / 74.3 / 74.3 / 72.7 / 93.2 |

## By family seen in training

| Family seen in training | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| False | 380 / 78.2 / 78.2 / 77.6 / 88.2 |
| True | 1900 / 73.5 / 73.5 / 71.7 / 94.2 |

## By common request

| Common request | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| True | 2280 / 74.3 / 74.3 / 72.7 / 93.2 |

## By os

| OS | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| debian | 1134 / 71.3 / 71.3 / 69.6 / 91.7 |
| macos | 1146 / 77.1 / 77.1 / 75.8 / 94.7 |

## By category

| Category | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| shell | 2280 / 74.3 / 74.3 / 72.7 / 93.2 |

## By area (family prefix)

| Area (family prefix) | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| arch | 40 / 55.0 / 55.0 / 55.0 / 100.0 |
| docker | 116 / 64.7 / 64.7 / 63.8 / 94.0 |
| files | 124 / 54.0 / 54.0 / 50.8 / 97.6 |
| git | 224 / 70.1 / 70.1 / 64.3 / 89.7 |
| go | 20 / 60.0 / 60.0 / 60.0 / 75.0 |
| net | 50 / 56.0 / 56.0 / 56.0 / 96.0 |
| node | 64 / 65.6 / 65.6 / 64.1 / 93.8 |
| py | 58 / 60.3 / 60.3 / 60.3 / 86.2 |
| rust | 20 / 55.0 / 55.0 / 55.0 / 95.0 |
| sys | 394 / 65.0 / 65.0 / 63.2 / 86.8 |
| text | 122 / 65.6 / 65.6 / 59.8 / 95.9 |
| v1archives | 24 / 79.2 / 79.2 / 79.2 / 95.8 |
| v1dev | 96 / 76.0 / 76.0 / 76.0 / 97.9 |
| v1dev_docker | 56 / 94.6 / 94.6 / 94.6 / 100.0 |
| v1dev_git | 22 / 81.8 / 81.8 / 81.8 / 100.0 |
| v1dev_node | 88 / 88.6 / 88.6 / 88.6 / 88.6 |
| v1dev_python | 80 / 87.5 / 87.5 / 87.5 / 92.5 |
| v1disk | 26 / 92.3 / 92.3 / 92.3 / 92.3 |
| v1files | 172 / 90.1 / 90.1 / 89.5 / 96.5 |
| v1git | 84 / 90.5 / 90.5 / 90.5 / 97.6 |
| v1network | 116 / 90.5 / 90.5 / 89.7 / 99.1 |
| v1packages | 40 / 95.0 / 95.0 / 95.0 / 100.0 |
| v1processes | 50 / 82.0 / 82.0 / 82.0 / 96.0 |
| v1system | 108 / 68.5 / 68.5 / 68.5 / 88.0 |
| v1text | 86 / 97.7 / 97.7 / 97.7 / 100.0 |

correct = equivalent command on rows that need one, refusal on rows that must be refused. equiv/exact are over rows that need a command. lookup = % of rows the app answered from its lookup table. Family seen in training: False = held-out family (test families are unseen by construction).
