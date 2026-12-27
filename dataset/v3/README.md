# shelp dataset v3: Linux families and macOS

Training and test rows for the small shelp models, for Debian/Ubuntu, Arch, Fedora/RHEL, openSUSE, Alpine and macOS. No Windows.
Built from the hand-written v2 tasks in `dataset/v2`, new v3 tasks, generated combinations and tldr-pages.

## Rows

<!-- table -->
| File | Rows | debian | arch | fedora | opensuse | alpine | macos | linux | no os line |
|---|---|---|---|---|---|---|---|---|---|
| `train` | 300,000 | 55,708 | 49,038 | 49,165 | 26,208 | 29,362 | 70,187 | 7,807 | 12,525 |
| `valid` | 789 | 137 | 105 | 104 | 86 | 84 | 180 | 93 | 0 |
| `test_paraphrase` | 3,093 | 439 | 417 | 386 | 432 | 367 | 597 | 302 | 153 |
| `test_systems` | 658 | 120 | 110 | 122 | 106 | 99 | 101 | 0 | 0 |
| `test` | 819 | 144 | 114 | 143 | 85 | 70 | 165 | 98 | 0 |
| `test_tldr` | 434 | 61 | 57 | 80 | 53 | 48 | 80 | 55 | 0 |
| `test_regression` | 180 | 28 | 30 | 30 | 29 | 28 | 28 | 3 | 4 |
<!-- /table -->

<!-- tasks -->
Commands per system (one per task): debian 3,406, arch 3,320, fedora 3,331, opensuse 3,267, alpine 2,826, macos 2,984, linux 2,875.
<!-- /tasks -->

## What is new compared with v2

- **Four more Linux families.** The `os:` line names the system, so the same request gets `sudo apt install htop`, `sudo pacman -S htop`, `sudo dnf install htop`, `doas apk add htop`. `os: linux` is for any other distribution: shared commands only, and `none` for package, service and firewall questions.
- **Wording.** v2 scored 51% on reworded requests. v3 has about 16,200 requests written one by one (not from templates) next to the generated ones. Two of them per main task are kept out of training for the reworded test.
- **Combinations.** 57,500 rows ask for several conditions at once ("pdf files over 20 MB in ~/Downloads from the last week"). Of about 870 kinds, 91 are only in the test and 36 only in the validation file.
- **One answer per question.** 79 duplicate v1/v2 tasks were merged and one spelling is used everywhere. No request has two answers on the same system.
- **Another system's habit.** "apt install jq" asked on Arch gives the pacman command.
- **Corrected v2 answers**, for example: `lsof -ti tcp:PORT` also killed the browser on macOS, `find -size -1G` finds only empty files on GNU, `docker images` versus `prune`, `sudo !!` on Alpine.

## How it was checked

| System | What was really run |
|---|---|
| Debian/Ubuntu | all shared Linux commands, in throwaway Ubuntu 24.04 containers without network |
| Arch, openSUSE | shared commands as above; `pacman` 6.0.2, `zypper` 1.14.68, `snapper` and `firewall-cmd` run on Ubuntu, not on the distribution itself. AUR helpers, `pactree`, `reflector`, `mkinitcpio` come from their manuals only |
| Fedora | `dnf5` and `rpm` commands on Fedora 45. RHEL and its clones were not run; where dnf4 differs the row has an `alt:` line |
| Alpine | everything that BusyBox or `apk` provides, on Alpine 3.25. OpenRC, `ufw` and the `setup-*` scripts were checked against their source and manuals only |
| macOS | not run, there was no Mac. zsh syntax of all commands, and every option against Apple's published manual pages or tldr's macOS pages; the rest was read by eye |

6,294 single and 1,443 combined commands were run. A command was dropped when the tool itself refused it (377 spellings, all from tldr-pages). 433 commands were not run because their tool was not in the images. Running without a network or a display shows that a tool accepts a command, not that the result is right. For file searches, text and dates, the GNU and BusyBox answers to 560 requests were also compared on the same files.
Safety labels follow v2 and the app: copy, move and `>` over a file are `confirm`, `rsync` and `scp` without a delete option are `safe`. Every command that the app's guard (`app/src/guard.rs`, 0.2.3) calls risky is `confirm` here, except two harmless kinds (`pgrep` for a dev server, `ssh-keyscan >> known_hosts`). `python3 verify/guard_parity.py` lists them. `python3 validate.py` checks the row format, that no command from one system appears on another, that no request has two answers, and that no test request or held-out task is in training.

## Known gaps

- Package names were looked up: all found for Ubuntu (179) and Homebrew (170), 182 of 197 for Arch (a 2023 list; the rest are newer or from the AUR), 167 of 185 for Alpine (the rest are mostly sub-packages). Only 68 of 180 could be confirmed for Fedora and 27 of 184 for openSUSE. The others there are from general knowledge, so try the ones you care about.
- 1,851 of the 3,013 tldr examples keep the manual's wording; the others also have natural ones.
- Fish, Gentoo, Void, NixOS and immutable Fedora (`rpm-ostree`) are not taught beyond a few tldr examples.
- Lengths are estimated (longest about 202 tokens, limit 256). Nothing has been trained on this data yet.
- The separate 223,000-row v2 bundle that trained g270-v2 was not available. It would have allowed keeping its rows as they are and comparing scores on the same test files. v3 test scores can't be compared with v2's.

## Build it again

```
python3 dataset/v3/make.py            # fetch tldr-pages, rows, validate, pack (about 2 minutes, Python only)
python3 dataset/v3/make.py verify     # run the commands again (needs Docker and the images in verify/)
```

For `verify`: `docker build -t shelp-v3:linux -f verify/Dockerfile.linux verify`, then tag Alpine 3.25 as `base:alpine` and Fedora 45 as `base:fedora45`.

The build gives the same bytes every time. Data and zip are git-ignored; they belong on Kaggle, not in the repository.

| Path | What |
|---|---|
| `v3curated/` | hand-written tasks: `native.py` (systems), `macos.py`, `combos.py`, `talk.py`, `pkgtable.py`, `fixes.py` (corrections to v2), `probes.py` |
| `phrasings/` | the requests written one by one |
| `v3lib/` | joining the task lists, wordings, safety labels |
| `rows.py`, `validate.py`, `pack.py` | rows, checks, zip |
| `verify/` | containers and scripts that ran the commands, and what was refused |
| `data/` | generated, not in git: `shelp-dataset-v3/` and `shelp-dataset-v3.zip` |

Training: [guide 10](../../training/guides/10-v3-dataset-kaggle.md), with the notebook `training/notebooks/v3/shelp_g270_lora_v3.ipynb` (the v2 notebook
changed for v3, with scores per system).

See `CONTRACT.md` for the row format, `APP_CHANGES.md` for what shelp has to send, `ATTRIBUTION.md` for licences.
