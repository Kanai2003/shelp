# Third-party content in the shelp v2 dataset

## tldr-pages

Part of the v2 task catalog (`catalog/*.jsonl` entries with `"source": "tldr:<platform>/<page>"`)
and the training rows generated from it are derived from **tldr-pages**:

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
whole-system destructive commands) and safety labels were added. The original
description and command are kept next to each derived entry in the catalog
(`"tldr": {"description", "command"}`).

If the app's lookup table uses catalog entries from tldr-pages, the same notice
belongs in the app's third-party notes.
