"""Board-writer skill installers for Claude and Codex.

Both installers adapt the packaged board instructions to the local CLI workflow.
"""

from __future__ import annotations

from pathlib import Path

from prc.explainer.boards import LOCAL_RENDER, SYSTEM_VIEW

SKILL_NAME = "prc-explain"
SECTION_START = "<!-- prc-explain:start -->"
SECTION_END = "<!-- prc-explain:end -->"

PRODUCT_OUTPUTS = ("video.mp4", "page.html", "infographic.png")


def skill_source() -> Path:
    """The SKILL.md shipped inside this package."""
    return Path(__file__).resolve().parent / "SKILL.md"


INDEPENDENT_REVIEW = """### Require independent review before handoff

For each successful render, start a fresh independent reviewer in a separate session.
Give it the output folder and pinned source, including the original diff. Do not supply your conclusions.
Have it copy review.json to a separate response file outside the folder. Preserve round and sha256.
Set reviewer to its actual session ID. A pending independent_review still blocks handoff even when check_passed is true.
For passed, describe what you observed in each field using at least three words beyond citations and times.
Never use placeholders.

- claims — check narration, captions, labels and page text against the pinned source. Cite each claim with the exact changed path:line in map.json. Use new lines for additions and old lines for deletions.
- omissions — compare all changed files and behavior with the explanation. Identify missing risks and scope exclusions.
- links — open page controls and source links. Confirm the commit, file and line match each claim.
- motion — watch video.mp4 and step through page transitions. Cite video times (MM:SS or 12.5s) for overlaps, timing and readability.
- graphics — inspect infographic.png and page scenes for clipping, arrow direction, endpoints and legibility.

Use status changes_requested with actionable findings for any error or missing check. Leave unavailable evidence fields as empty strings.
Use passed with an empty findings list only when every check succeeds.
Submit the reviewer's response with your own session ID as author.

```sh
prc audit "$out" --submit "$response" --author "$writer_session"
prc audit "$out"
```

On changes_requested, fix the board or inputs and repeat steps 5 through 8 in the same output folder.
Rerender all three artifacts. Send the new round to a different reviewer. Never reuse an earlier verdict.
If the reviewer is unavailable or either command fails, withhold handoff and report the blocker.
Proceed to step 9 only after both commands exit zero. Include review.json as evidence."""


def _canonical_text() -> str:
    source = skill_source().read_text().split("## 10.", 1)[0]
    render = f"""## 7. Render the checked board locally

Use the same source and map as in step 1. Set an absolute output path.
Pass `--git-dir` when you have the pinned Git history for files without captured hunks.

```sh
{LOCAL_RENDER} --out /absolute/output
```

PRC draws the overview locally. Require a passing infographic verdict in `run.json`.
If it fails, inspect `infographic/check.json`, shorten the board labels, and repeat steps 5 to 7.
"""
    return (
        "\n\n".join(
            (
                source[: source.index("Shape the story")].rstrip(),
                SYSTEM_VIEW.strip(),
                source[source.index("Open on behavior") : source.index("- The diff scene must")]
                .rstrip()
                .replace("introduction or diff scene", "introduction"),
                source[source.index("- Name the rule") : source.index("## 7.")].rstrip(),
                render.strip(),
                source[source.index("## 8.") : source.index("## 9.")].strip(),
                INDEPENDENT_REVIEW,
                source[source.index("## 9.") :].strip(),
            )
        )
        + "\n"
    )


def codex_body_for(canonical: str) -> str:
    """The Codex section body derived from canonical SKILL.md text."""
    lines = canonical.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                lines = lines[i + 1 :]
                break
    return "\n".join(lines).strip() + "\n"


def default_skills_dir() -> Path:
    """Where Claude skills live. The caller's own configuration."""
    return Path.home() / ".claude" / "skills"


def default_dest(agent: str) -> Path:
    """The folder the installer suggests when ``--dest`` is omitted."""
    if agent == "codex":
        return Path.cwd()

    return default_skills_dir()


def install_claude(dest: Path) -> Path:
    """Copy SKILL.md to ``dest/prc-explain/SKILL.md``. Returns the path written."""
    written = dest / SKILL_NAME / "SKILL.md"
    written.parent.mkdir(parents=True, exist_ok=True)
    written.write_text(_canonical_text())

    return written


def codex_section() -> str:
    """The AGENTS.md section for Codex, derived from the canonical SKILL.md."""
    return f"{SECTION_START}\n{codex_body_for(_canonical_text())}{SECTION_END}\n"


def install_codex(dest: Path) -> Path:
    """Write the prc-explain section into ``dest/AGENTS.md``. Returns the path."""
    written = dest / "AGENTS.md"
    section = codex_section().strip() + "\n"
    if written.is_file():
        text = written.read_text()
        if SECTION_START in text and SECTION_END in text:
            before, _, rest = text.partition(SECTION_START)
            _, _, after = rest.partition(SECTION_END)
            written.write_text(before + section + after.lstrip("\n"))
        else:
            if not text.endswith("\n"):
                text += "\n"
            written.write_text(text + "\n" + section)
    else:
        dest.mkdir(parents=True, exist_ok=True)
        written.write_text("# Agent notes\n\n" + section)

    return written


def install(agent: str, dest: Path) -> Path:
    """Install the skill for ``agent`` into ``dest``. Returns the path written."""
    if agent == "claude":
        return install_claude(dest)
    if agent == "codex":
        return install_codex(dest)

    raise ValueError(f"unknown agent {agent!r}; choose claude or codex")
