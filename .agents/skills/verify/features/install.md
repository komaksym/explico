# Skill installation

Verify `explico skill install` for `claude` and `codex` into an isolated `--dest` directory.

## Drive the CLI

```sh
explico skill install claude --dest <TMP>/claude
explico skill install codex --dest <TMP>/codex
```

Confirm:
- `claude` writes `<TMP>/claude/explico-explain/SKILL.md` with YAML frontmatter intact.
- `codex` writes or updates `<TMP>/codex/AGENTS.md` between `explico-explain:start` and `explico-explain:end` markers without leaking YAML frontmatter.
- Re-running either command is idempotent.
- Running without `--dest` prompts before touching user config and exits 2 on EOF / "no".
