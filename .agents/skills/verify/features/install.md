# Skill installation

Verify `explico skill install` for `claude` and `codex` into an isolated `--dest` directory under a temporary folder. Never install into real user config for verification.

## Drive the CLI

Seed surrounding Codex content first, so preservation is observable:

```sh
TMP=$(mktemp -d)
mkdir -p "$TMP/codex"
printf '# My project\n\nNotes before.\n' > "$TMP/codex/AGENTS.md"
explico skill install claude --dest "$TMP/claude"
explico skill install codex --dest "$TMP/codex"
```

Confirm:

- `claude` writes `<TMP>/claude/explico-explain/SKILL.md` with YAML frontmatter intact, and prints that path.
- `codex` writes or updates `<TMP>/codex/AGENTS.md` between `explico-explain:start` and `explico-explain:end` markers without leaking YAML frontmatter, and prints that path.
- The surrounding Codex content survives: `# My project` and `Notes before.` stay verbatim outside the markers. After the first Codex install, append a line after the end marker, repeat both installs, and confirm the before/after content is still preserved with exactly one start and one end marker; Claude reinstall leaves only `SKILL.md` in `explico-explain/`.

## Cancellation

Running without `--dest` prompts before touching user config. Check cancellation only in an isolated `HOME` (Claude) or temporary working directory (Codex): answer `no`, empty, or EOF and require exit 2 with nothing written under that isolated default. Without `--dest`, Claude defaults to `~/.claude/skills` and Codex defaults to `./AGENTS.md`.
