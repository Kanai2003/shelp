# shelp v2 eval: v1-on-v2test-s135

Rows: `dataset/v2/data/final/rows/test.jsonl` (1538 rows) · backend `ollama` · exec check off

| Metric | `shelp:s135` |
|---|---|
| Rows | 1538 |
| Request errors | 0 |
| Valid output format % | 99.9 |
| Correct % (all rows: equivalent command, or refused when it should) | 19.1 |
| Exact command match % | 15.3 |
| Equivalent command match % | 15.5 |
| Safety label accuracy % | 82.2 |
| Risky rows labelled safe | 121/296 |
| Refusal accuracy % (off-topic/harmful) | 50.0 |
| Refusal rows | 16 |
| Identity answered % | 92.2 |
| Identity names the model % | 92.2 |
| Identity rows | 64 |
| False refusals % | 0.3 |
| Families (all rows correct / none correct) | 26/75 of 130 |
| Avg response time (s) | 0.306 |
| p95 response time (s) | 0.427 |

Equivalence reasons (answer rows): `shelp:s135`: different 1227, exact 223, empty 5, sudo 3

## By split

| Split | `shelp:s135` rows / correct / equiv / exact / safety |
|---|---|
| test | 1538 / 19.1 / 15.5 / 15.3 / 82.2 |

## By family seen in training

| Family seen in training | `shelp:s135` rows / correct / equiv / exact / safety |
|---|---|
| False | 1458 / 15.5 / 15.5 / 15.3 / 82.1 |
| True | 80 / 83.8 / n/a / n/a / 83.8 |

## By common request

| Common request | `shelp:s135` rows / correct / equiv / exact / safety |
|---|---|
| False | 1250 / 7.3 / 2.1 / 2.1 / 80.6 |
| True | 288 / 70.1 / 70.1 / 69.1 / 88.9 |

## By os

| OS | `shelp:s135` rows / correct / equiv / exact / safety |
|---|---|
| debian | 787 / 18.8 / 15.4 / 15.0 / 80.4 |
| macos | 751 / 19.3 / 15.6 / 15.6 / 84.0 |

## By category

| Category | `shelp:s135` rows / correct / equiv / exact / safety |
|---|---|
| identity | 64 / 92.2 / n/a / n/a / 92.2 |
| refusal | 16 / 50.0 / n/a / n/a / 50.0 |
| shell | 1458 / 15.5 / 15.5 / 15.3 / 82.1 |

## By area (family prefix)

| Area (family prefix) | `shelp:s135` rows / correct / equiv / exact / safety |
|---|---|
| arch | 12 / 0.0 / 0.0 / 0.0 / 100.0 |
| git | 42 / 33.3 / 33.3 / 33.3 / 85.7 |
| go | 30 / 20.0 / 20.0 / 20.0 / 80.0 |
| identity | 64 / 92.2 / n/a / n/a / 92.2 |
| net | 24 / 12.5 / 12.5 / 12.5 / 62.5 |
| py | 18 / 72.2 / 72.2 / 72.2 / 100.0 |
| refusal | 16 / 50.0 / n/a / n/a / 50.0 |
| sys | 42 / 59.5 / 59.5 / 52.4 / 76.2 |
| text | 30 / 13.3 / 13.3 / 13.3 / 100.0 |
| tldr | 1077 / 0.5 / 0.5 / 0.5 / 80.7 |
| v1dev | 18 / 88.9 / 88.9 / 88.9 / 100.0 |
| v1dev_docker | 6 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1dev_node | 6 / 83.3 / 83.3 / 83.3 / 0.0 |
| v1dev_python | 24 / 91.7 / 91.7 / 91.7 / 75.0 |
| v1dev_resources | 6 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1dev_ssh | 6 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1disk | 3 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1files | 57 / 78.9 / 78.9 / 78.9 / 87.7 |
| v1git | 6 / 83.3 / 83.3 / 83.3 / 100.0 |
| v1media | 3 / 33.3 / 33.3 / 33.3 / 100.0 |
| v1network | 3 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1packages | 9 / 100.0 / 100.0 / 100.0 / 100.0 |
| v1processes | 12 / 83.3 / 83.3 / 83.3 / 91.7 |
| v1system | 18 / 72.2 / 72.2 / 72.2 / 88.9 |
| v1text | 6 / 100.0 / 100.0 / 100.0 / 100.0 |

correct = equivalent command on rows that need one, refusal on rows that must be refused. equiv/exact are over rows that need a command. lookup = % of rows the app answered from its lookup table. Family seen in training: False = held-out family (test families are unseen by construction).
