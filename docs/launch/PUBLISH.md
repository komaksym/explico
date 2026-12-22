# Publishing Xplico: the operator checklist

Public writes require the owner's explicit approval under decision D21. This checklist targets the existing [komaksym/xplico](https://github.com/komaksym/xplico) repository. Read-only checks and local preparation can run before approval. No repository push, PyPI upload, or promotional post is authorized by this checklist.

1. **Check for private content.** Before any push:
   - `docs/internal/` holds nine tracked historical planning and research records. Keep new internal material out. The [evidence retention policy](../HYGIENE-RETENTION.md) lists the exact files and retention rule.
   - `prototypes/` is ignored by git, but check the working tree and the Git history for anything copied out of it.
   - New `.codex-pr-infographics/` paths are ignored; three tracked historical PR visuals remain for prior PR links. Do not add new visuals there or restore the retired sets.
   - Editable published docs and provenance records use portable or relative paths. Remaining local path strings are limited to the exact public historical and active-tooling exceptions in the [evidence retention policy](../HYGIENE-RETENTION.md). Review new tracked docs and media for captured code, private paths, tokens, emails, and other non-public content. An ignore match does not hide edits to tracked files.
   - Run `git log --stat` over the full history and look for credentials and private details.
   - Run `bash scripts/check-hygiene.sh` and `uv run pytest tests/test_hygiene_guard.py tests/test_repo_hygiene_policy.py`.

2. **Confirm the license.** Xplico is MIT licensed in [LICENSE](../../LICENSE) and `pyproject.toml`. Confirm the owner approves that license before release.

3. **Use the existing repository.** Confirm that `git remote -v` has an `origin` that identifies the `komaksym/xplico` repository and that `main` is the default branch. Publish approved work through a pull request against `origin/main`.

4. **Verify PyPI ownership and metadata before recommending a PyPI install.**
   - On 2026-12-21, `https://pypi.org/pypi/xplico/json` returned 404 and `https://pypi.org/simple/xplico/` returned 404. No Python package named `xplico` resolves there, so no PyPI owner or release can be verified. Do not recommend `pip install xplico` or claim the name is owned until the owner configures the PyPI project and publishes; keep the GitHub install in `README.md`.
   - Build and validate the local distributions:

     ```sh
     rm -rf dist
     uv build
     uvx twine check --strict dist/*
     ```

   - Confirm both the wheel `METADATA` and the sdist `PKG-INFO` contain the `Summary` from `[project].description`, `Description-Content-Type: text/markdown`, the full long description from `README.md`, `License-Expression: MIT`, and the project URLs.
   - Confirm every README link and image uses an absolute `https://` URL that works on GitHub and PyPI. PyPI does not resolve relative links, repository blobs, or README images from the uploaded archive. Relative links are for GitHub only; use `https://github.com/komaksym/xplico/blob/main/...` and `https://raw.githubusercontent.com/komaksym/xplico/main/...` for PyPI-compatible targets. See the [PyPA README guide](https://packaging.python.org/en/latest/guides/making-a-pypi-friendly-readme/).
   - If the owner approves publishing, configure the PyPI project and trusted publisher or token, upload the checked artifacts with `uv publish` or `uvx twine upload dist/*`, then verify the live project description before changing the README install command.

5. **Merge through the approved pull request flow.** Add README media only after its public URL resolves. The local example frame is `docs/media/explain-pr12-diff.png`.

6. **Post the promo.** The thread draft is `docs/launch/TWEET.md`; the cut video is `docs/launch/promo.mp4`.

## What is checked locally

- `bash scripts/verify-release.sh` runs the isolated repository verification, including the installed-wheel smoke test.
- `bash scripts/check-hygiene.sh` and the dedicated hygiene tests check tracked paths and keep this checklist separate from owner acceptance.
- `uv build` produces the wheel and source distribution; `uvx twine check --strict dist/*` checks both descriptions render.
- `xplico doctor` reports each dependency, its state, and its install command.
- README commands use the current `xplico` CLI, exact product filenames (`video.mp4`, `page.html`, `infographic.png`), and verified agent paths: Claude Code writes `xplico-explain/SKILL.md` under its skills directory; Codex writes or updates `AGENTS.md` in the target project folder via `--dest "$PWD"`.
- README documents the separate `xplico audit` approval and per-scene `review_question` requirements for local infographics.
