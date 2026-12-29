# Third-party content in the shelp v3 dataset

## tldr-pages

The rows with `"kind": "tldr"` (their `task` names the page, `tldr.<platform>.<page>.<number>`) are derived
from **tldr-pages**:

- Project: https://github.com/tldr-pages/tldr
- Copyright © 2014–present the tldr-pages team (https://github.com/orgs/tldr-pages/people)
  and contributors (https://github.com/tldr-pages/tldr/graphs/contributors).
- License: **Creative Commons Attribution 4.0 International (CC BY 4.0)**,
  https://creativecommons.org/licenses/by/4.0/ (the page content; checked in the
  repository's `LICENSE.md` by `fetch_tldr.py`).
- Version used: commit `05bc9770b4da88407ddec298cd313fc71c10d3c6` (main, 2026-12-18),
  English pages from `pages/common`, `pages/linux` and `pages/osx` only.

**Changes made.** The pages were transformed, not copied: each example's
`{{placeholder}}` values were replaced with concrete example values (file names,
ports, users, ...); option alternatives such as `{{[-o|--output]}}` were resolved
to one form; descriptions were cleaned (mnemonic brackets, backticks and
parentheticals removed), rewritten to mention the concrete values, turned into
third-person explanations and expanded into many request wordings by templates;
examples were filtered (help/version, interactive, secrets, unknown placeholders,
whole-system destructive commands) and safety labels were added. For v3, natural requests were added for part of the
examples, subcommands were written out, sudo was added where an ordinary user needs it, and commands that the
tools refused were left out.

Everything else (tasks, wordings, combinations, answers) was written for shelp. Manual pages, package lists and the
systems themselves were used to check commands; no text was copied from them.

Keep this file with the data, and carry the tldr-pages notice into the model card of a model trained on it.
