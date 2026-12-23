# Agent skill install and print

Verify `xplico skill install` for `claude` and `codex` into an isolated `--dest` directory under a temporary folder, and `xplico skill print`. Never install into real user config for verification.

## Drive the CLI

Seed surrounding Codex content first, so preservation is observable:

```sh
TMP=$(mktemp -d)
PRINT_DIR=$(mktemp -d)
mkdir -p "$TMP/codex"
printf '# My project\n\nNotes before.\n' > "$TMP/codex/AGENTS.md"
(cd "$PRINT_DIR" && xplico skill print) > "$TMP/printed.md"
xplico skill install claude --dest "$TMP/claude"
xplico skill install codex --dest "$TMP/codex"
```

Confirm:

- `xplico skill print` exits 0, leaves `$PRINT_DIR` empty, and prints the canonical instructions: YAML frontmatter (`name: xplico-explain`), `Require independent review before handoff`, `## 9.`, and a trailing newline. `$TMP/printed.md` matches `$TMP/claude/xplico-explain/SKILL.md` byte for byte.
- `claude` writes `<TMP>/claude/xplico-explain/SKILL.md` with YAML frontmatter intact, and prints that path.
- `codex` writes or updates `<TMP>/codex/AGENTS.md` between `xplico-explain:start` and `xplico-explain:end` markers without leaking YAML frontmatter, and prints that path.
- The surrounding Codex content survives: `# My project` and `Notes before.` stay verbatim outside the markers. After the first Codex install, append a line after the end marker, repeat both installs, and confirm the before/after content is still preserved with exactly one start and one end marker; Claude reinstall leaves only `SKILL.md` in `xplico-explain/`.

## Cancellation

Running without `--dest` prompts before touching user config. Check cancellation only in an isolated `HOME` (Claude) or temporary working directory (Codex): answer `no`, empty, or EOF and require exit 2 with nothing written under that isolated default. Without `--dest`, Claude defaults to `~/.claude/skills` and Codex defaults to `./AGENTS.md`.
