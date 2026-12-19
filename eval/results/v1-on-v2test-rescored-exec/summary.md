# Re-scored with eval/equivalence.py: v1-on-v2test-rescored-exec

Exec check on. Same model answers as the source runs; only the scoring changed.

| Run | rows needing a command | exact % (old) | old equiv % (quotes + flag order) | **equivalent % (new)** | correct % (all rows) | safety % |
|---|---|---|---|---|---|---|
| `v1-on-v2test-s135:shelp_s135` | 1458 | 15.3 | 0.0 | **15.5** | 19.1 | 82.2 |
| `v1-on-v2test-app-g270:shelp_g270` | 1458 | 16.2 | 0.0 | **16.5** | 19.8 | 81.3 |

Why rows counted as equivalent (answer rows):

- `v1-on-v2test-s135:shelp_s135`: different 1227, exact 223, empty 5, sudo 3
- `v1-on-v2test-app-g270:shelp_g270`: different 1196, exact 236, empty 22, alternative 4
