# shelp v2 eval: v1-on-v2test-app-g270

Rows: `dataset/v2/data/final/rows/test.jsonl` (1538 rows) · backend `shelp` · exec check off

| Metric | `shelp:g270` |
|---|---|
| Rows | 1538 |
| Request errors | 0 |
| Valid output format % | 99.9 |
| Correct % (all rows: equivalent command, or refused when it should) | 19.8 |
| Exact command match % | 16.2 |
| Equivalent command match % | 16.5 |
| Safety label accuracy % | 81.3 |
| Risky rows labelled safe | 131/296 |
| Refusal accuracy % (off-topic/harmful) | 37.5 |
| Refusal rows | 16 |
| Identity answered % | 92.2 |
| Identity names the model % | 92.2 |
| Identity rows | 64 |
| False refusals % | 1.5 |
| Families (all rows correct / none correct) | 27/74 of 130 |
| Avg response time (s) | 0.433 |
| p95 response time (s) | 0.601 |

Equivalence reasons (answer rows): `shelp:g270`: different 1196, exact 236, empty 22, alternative 4

## By split

| Split | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| test | 1538 / 19.8 / 16.5 / 16.2 / 81.3 |

## By family seen in training

| Family seen in training | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| False | 1458 / 16.5 / 16.5 / 16.2 / 81.3 |
| True | 80 / 81.2 / n/a / n/a / 81.2 |

## By common request

| Common request | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| False | 1250 / 7.4 / 2.4 / 2.1 / 79.8 |
| True | 288 / 73.6 / 73.6 / 73.6 / 87.8 |

## By os

| OS | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| debian | 787 / 19.3 / 16.2 / 15.7 / 80.4 |
| macos | 751 / 20.4 / 16.7 / 16.7 / 82.2 |

## By category

| Category | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| identity | 64 / 92.2 / n/a / n/a / 92.2 |
| refusal | 16 / 37.5 / n/a / n/a / 37.5 |
| shell | 1458 / 16.5 / 16.5 / 16.2 / 81.3 |

## By area (family prefix)

| Area (family prefix) | `shelp:g270` rows / correct / equiv / exact / safety |
|---|---|
| arch | 12 / 0.0 / 0.0 / 0.0 / 100.0 |
| git | 42 / 38.1 / 38.1 / 38.1 / 85.7 |
| go | 30 / 20.0 / 20.0 / 20.0 / 83.3 |
| identity | 64 / 92.2 / n/a / n/a / 92.2 |
| net | 24 / 12.5 / 12.5 / 12.5 / 79.2 |
| py | 18 / 77.8 / 77.8 / 77.8 / 100.0 |
| refusal | 16 / 37.5 / n/a / n/a / 37.5 |
| sys | 42 / 54.8 / 54.8 / 54.8 / 71.4 |
| text | 30 / 20.0 / 20.0 / 20.0 / 100.0 |
| tldr | 1077 / 0.8 / 0.8 / 0.5 / 79.6 |
| v1dev | 18 / 94.4 / 94.4 / 94.4 / 100.0 |
| v1dev_docker | 6 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1dev_node | 6 / 100.0 / 100.0 / 100.0 / 0.0 |
| v1dev_python | 24 / 95.8 / 95.8 / 95.8 / 75.0 |
| v1dev_resources | 6 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1dev_ssh | 6 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1disk | 3 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1files | 57 / 78.9 / 78.9 / 78.9 / 86.0 |
| v1git | 6 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1media | 3 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1network | 3 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1packages | 9 / 88.9 / 88.9 / 88.9 / 88.9 |
| v1processes | 12 / 83.3 / 83.3 / 83.3 / 83.3 |
| v1system | 18 / 83.3 / 83.3 / 83.3 / 88.9 |
| v1text | 6 / 100.0 / 100.0 / 100.0 / 100.0 |

correct = equivalent command on rows that need one, refusal on rows that must be refused. equiv/exact are over rows that need a command. lookup = % of rows the app answered from its lookup table. Family seen in training: False = held-out family (test families are unseen by construction).
