# Re-scored with eval/equivalence.py: v1-rescored

Exec check off. Same model answers as the source runs; only the scoring changed.

| Run | rows needing a command | exact % (old) | old equiv % (quotes + flag order) | **equivalent % (new)** | correct % (all rows) | safety % |
|---|---|---|---|---|---|---|
| `g270-test:shelp_g270` | 238 | 45.0 | 45.0 | **45.4** | 53.2 | 95.0 |
| `g270-valid:shelp_g270` | 163 | 65.0 | 65.0 | **66.3** | 70.2 | 91.7 |
| `s135-test:shelp_s135` | 238 | 41.6 | 41.6 | **41.6** | 50.4 | 94.6 |
| `s135-valid:shelp_s135` | 163 | 49.1 | 49.1 | **50.3** | 60.0 | 96.6 |
| `g270-asdownloaded-test:shelp_g270` | 238 | 0.0 | 0.0 | **0.0** | 0.0 | 28.2 |

Why rows counted as equivalent (answer rows):

- `g270-test:shelp_g270`: different 130, exact 107, canonical 1
- `g270-valid:shelp_g270`: exact 106, different 54, canonical 2, empty 1
- `s135-test:shelp_s135`: different 139, exact 99
- `s135-valid:shelp_s135`: different 81, exact 80, canonical 2
- `g270-asdownloaded-test:shelp_g270`: empty 238
