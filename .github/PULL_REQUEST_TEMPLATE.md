## What changed

<!-- One topic per pull request. Link the issue it fixes, if any (Fixes #123). -->

## How it was tested

<!-- Commands you ran and what they printed: cargo test, validate.py, eval numbers, ... -->

## Checklist

- [ ] `cd app && cargo fmt --all && cargo test` pass
- [ ] Unit tests added or updated for app changes
- [ ] Nothing in the app runs the suggested command (shelp only prints it or puts it on the prompt line)
- [ ] `training/prompt_format.py` and `app/src/prompt.rs` still match (if either changed)
- [ ] `app/THIRD_PARTY_LICENSES.md` regenerated (if Rust dependencies changed)
- [ ] No model weights, generated datasets or per-row eval output added
- [ ] `CHANGELOG.md` updated under **Unreleased** for user-visible changes
