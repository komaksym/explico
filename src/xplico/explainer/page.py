"""page.html: the clickable version of the video, built from the same filled board.

The stage mounts one scene with the video engine (engine.js and engine.css), so
each frame is a frame of the video. Narration is the video's own audio track,
played over the current scene's time window; at the scene end the next scene
takes over. Code rows, list items and group boxes on the stage open their hunk
in a side panel with an Open on GitHub link to the captured source line.

Below the stage, the reading path goes deeper than the video: when the board has
a reading list, every changed unit (function, method, class, module lines, CI
step, other file) gets its sentences, its GitHub link and its changed code.
"""

from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from collections import Counter
from collections.abc import Callable
from copy import deepcopy
from functools import partial
from pathlib import Path
from typing import Any

from xplico.explainer.check import shown_files
from xplico.explainer.evidence import copy_shots
from xplico.explainer.highlight import TOKEN_CLASSES, _git_reader, git_blob_size, paint_map
from xplico.explainer.preflight import line_coverage
from xplico.explainer.review import review
from xplico.explainer.themes import DEFAULT_LOOK, look
from xplico.explainer.units import Unit, units
from xplico.explainer.units import key as unit_key
from xplico.fonts import FONT_BOOTSTRAP_JS, font_face_css, font_license_notice
from xplico.presentation.urlpolicy import github_blob_url
from xplico.tones import key_html, key_script

_URL = re.compile(r"https?://[^\s'\"<>`]+[^\s'\"<>`.,;:)\]}]")
# Reference-shaped tokens in a code line: a URL, a file:line, a commit SHA, or owner/repo#N.
# The page links each one to its line on GitHub, so no reference shows as bare text.
_REF = re.compile(
    _URL.pattern
    + r"|\b[\w+./~-]+\.(?:py|js|jsx|ts|tsx|mts|cts|rb|go|rs|java|kt|swift|md|markdown|html|css"
    r"|scss|json|yaml|yml|toml|ini|cfg|sh|bash|sql|r|php):\d+\b"
    r"|\b[0-9a-f]{7,40}\b"
    r"|\b[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#\d+\b"
)


def _runs(text: str, tokens: list[dict[str, Any]] | None) -> list[tuple[str, str]]:
    """Highlight tokens merged into runs of one colour; plain text when they do not match it."""
    if not tokens or "".join(t["text"] for t in tokens) != text.expandtabs(4).rstrip():
        return [(text, "")]
    runs: list[tuple[str, str]] = []
    for t in tokens:
        # A stored map is input: only the highlighter's own classes reach the markup.
        c = str(t.get("cls") or "")
        if c not in TOKEN_CLASSES:
            c = ""
        if runs and runs[-1][1] == c:
            runs[-1] = (runs[-1][0] + t["text"], c)
        else:
            runs.append((t["text"], c))
    return runs


def _code_html(text: str, line_url: str, tokens: list[dict[str, Any]] | None = None) -> str:
    """One code line in the video's syntax colours; each reference in it links to the line
    on GitHub, since it is a value. A link may span several colour runs."""
    runs = _runs(text, tokens)
    full = "".join(t for t, _ in runs)
    refs = [(r.start(), r.end()) for r in _REF.finditer(full)]
    starts: list[tuple[int, str]] = []
    cuts = {0, len(full)}
    at = 0
    for t, c in runs:
        starts.append((at, c))
        at += len(t)
        cuts.add(at)
    for ra, rb in refs:
        cuts |= {ra, rb}
    edges = sorted(cuts)
    out: list[str] = []
    open_ref: tuple[int, int] | None = None
    for a, b in zip(edges, edges[1:], strict=False):
        ref = next(((ra, rb) for ra, rb in refs if ra <= a < rb), None)
        if ref != open_ref:
            if open_ref is not None:
                out.append("</a>")
            if ref is not None:
                out.append(f"<a href='{html.escape(line_url)}' target='_blank' rel='noopener'>")
            open_ref = ref
        c = next(c for s0, c in reversed(starts) if s0 <= a)
        piece = html.escape(full[a:b])
        out.append(f"<span class='t-{c}'>{piece}</span>" if c else piece)
    if open_ref is not None:
        out.append("</a>")
    return "".join(out)


ASSETS = Path(__file__).resolve().parent / "assets"
FILES_LISTED = 6
ROLE_TITLES = {
    "code": "Code",
    "ci": "CI workflows",
    "config": "Configuration",
    "test": "Tests",
    "docs": "Docs",
    "data": "Other files",
}
# A unit's color says what the unit is, in the key's words: tests are proof, docs and
# other files are context, code, CI and configuration are the change. The status word
# (added, removed, modified) and the diff signs say what happened to its lines.
ROLE_TONE = {"test": "proof", "docs": "context", "data": "context"}


def files_url(
    owner_repo: str, number: str, path: str, line: int | None = None, removed: bool = False
) -> str:
    anchor = hashlib.sha256(path.encode()).hexdigest()
    side = "" if line is None else ("L" if removed else "R") + str(line)
    return f"https://github.com/{owner_repo}/pull/{number}/files#diff-{anchor}{side}"


def _key(op: str, n: int) -> str:
    return ("-" if op == "-" else "+") + str(n)


LineLink = Callable[[str, int, bool], str]


def _line_link(owner_repo: str, number: str, base_sha: str = "", head_sha: str = "") -> LineLink:
    def link(path: str, line: int, removed: bool) -> str:
        try:
            return f"{github_blob_url(owner_repo, base_sha if removed else head_sha, path)}#L{line}"
        except ValueError:
            return files_url(owner_repo, number, path, line, removed)

    return link


def _row(ln: dict[str, Any], link: LineLink, path: str, dim: bool = False) -> str:
    """One diff row the way GitHub draws it: old line number, new line number, sign, text."""
    op = ln.get("op") or " "
    num = int(ln["old"] if op == "-" else ln["new"])
    line_url = link(path, num, op == "-")
    cls = {"+": "hk-add", "-": "hk-del"}.get(op, "hk-ctx") + (" hk-dim" if dim else "")
    sign = {"+": "+", "-": "−"}.get(op, "")

    def cell(n: Any, removed: bool) -> str:
        if n is None:
            return "<td class='hk-n'></td>"
        return (
            f"<td class='hk-n'><a href='{html.escape(link(path, n, removed))}' target='_blank' rel='noopener'>"
            f"{n}</a></td>"
        )

    old = ln.get("old") if op != "+" else None
    new = ln.get("new") if op != "-" else None
    return (
        f"<tr class='{cls}' data-k='{_key(op, num)}'>{cell(old, True)}{cell(new, False)}"
        f"<td class='hk-s'>{sign}</td>"
        f"<td class='hk-t'>{_code_html(str(ln.get('text', '')), line_url, ln.get('tokens'))}</td></tr>"
    )


def _gap(count: int | None, say: str = "unchanged") -> str:
    """A folded run of lines, with its count; None marks a jump of unknown size."""
    if count is None:
        text = "⋯"
    elif say == "unchanged":
        text = f"⋯ {count} unchanged " + ("line" if count == 1 else "lines")
    else:
        text = f"⋯ {count} " + ("line" if count == 1 else "lines") + " " + say
    return (
        "<tr class='hk-gap'><td class='hk-n'></td><td class='hk-n'></td><td class='hk-s'></td>"
        f"<td class='hk-t'>{text}</td></tr>"
    )


def _hunk_html(h: dict[str, Any], link: LineLink, path: str) -> str:
    rows = [_row(ln, link, path) for ln in h.get("lines", [])]
    head = f"@@ −{h.get('old_start', '?')} +{h.get('new_start', '?')} @@"
    return f"<p class='hk-head'>{head}</p><table class='hk'><tbody>{''.join(rows)}</tbody></table>"


CONTEXT = 3


def _num(ln: dict[str, Any]) -> int | None:
    """The new-side line number, else the old one: where the line sits in the file."""
    n = ln.get("new") if ln.get("op") != "-" else ln.get("old")
    return None if n is None else int(n)


def fold_rows(
    u: Unit,
    f: dict[str, Any],
    owner_repo: str,
    number: str,
    inside: frozenset[str] = frozenset(),
    *,
    link: LineLink | None = None,
) -> list[str]:
    """The unit's lines in diff order, as GitHub shows them.

    Each hunk that holds a unit line contributes the span from the unit's first line to its
    last one, plus up to CONTEXT lines on each side, so the reader sees what the first line
    belongs to. Inside the span, a run of other lines longer than two CONTEXT windows keeps
    CONTEXT lines at each end and folds the rest to one counted gap row. Lines of nested
    helpers (keys in inside) draw as the unit's own; changed lines of other units draw grey.
    The jump between two hunks is a gap row with the count of lines it skips.
    """
    mine = {unit_key(ln) for ln in u["lines"]} | set(inside)
    path = str(f["path"])
    source = link or partial(files_url, owner_repo, number)

    def own(ln: dict[str, Any]) -> bool:
        return (
            ln.get("op") in ("+", "-")
            and bool(str(ln.get("text", "")).strip())
            and unit_key(ln) in mine
        )

    def draw(ln: dict[str, Any]) -> str:
        # Blank lines belong to no unit, so they never draw grey as another card's lines.
        other = (
            ln.get("op") in ("+", "-")
            and bool(str(ln.get("text", "")).strip())
            and unit_key(ln) not in mine
        )
        return _row(ln, source, path, dim=other)

    def fold(run: list[dict[str, Any]]) -> str:
        changed = sum(1 for ln in run if ln.get("op") in ("+", "-"))
        if not changed:
            return _gap(len(run))
        return _gap(
            len(run), "from other cards" if changed == len(run) else "unchanged or in other cards"
        )

    rows: list[str] = []
    last: int | None = None
    tail: list[dict[str, Any]] = []
    for h in f.get("hunks", []):
        lines = h.get("lines", [])
        at = [i for i, ln in enumerate(lines) if own(ln)]
        if not at:
            continue
        lo, hi = max(0, at[0] - CONTEXT), at[-1] + 1 + CONTEXT
        span = lines[lo:hi]
        if rows:
            start = _num(span[0])
            hidden = None if start is None or last is None else start - last - 1
            # Lines between two hunks are unchanged; trimmed hunk ends may hold other cards' lines.
            trimmed = [*tail, *lines[:lo]]
            say = (
                "unchanged or in other cards"
                if any(x.get("op") in ("+", "-") for x in trimmed)
                else "unchanged"
            )
            rows.append(_gap(hidden, say) if hidden and hidden > 0 else _gap(None))
        tail = lines[hi:]
        run: list[dict[str, Any]] = []
        for ln in [*span, None]:
            if ln is not None and not own(ln):
                run.append(ln)
                continue
            if len(run) > 2 * CONTEXT:
                rows.extend(draw(x) for x in run[:CONTEXT])
                rows.append(fold(run[CONTEXT:-CONTEXT]))
                rows.extend(draw(x) for x in run[-CONTEXT:])
            else:
                rows.extend(draw(x) for x in run)
            run = []
            if ln is not None:
                rows.append(draw(ln))
        nums = [n for n in (_num(x) for x in span) if n is not None]
        last = nums[-1] if nums else last
    return rows


def _hunks(m: dict[str, Any], link: LineLink) -> tuple[list[str], dict[tuple[str, str], int]]:
    hunks: list[str] = []
    where: dict[tuple[str, str], int] = {}
    for f in m.get("files", []):
        for h in f.get("hunks", []):
            for ln in h.get("lines", []):
                op = ln.get("op") or " "
                where[(f["path"], _key(op, ln.get("old") if op == "-" else ln.get("new")))] = len(
                    hunks
                )
            hunks.append(_hunk_html(h, link, f["path"]))
    return hunks, where


Ref = tuple[str, int, bool, str | None]


def _refs(scene: dict[str, Any]) -> list[Ref]:
    """Code refs of the scene's clickable regions: diff rows and list items in DOM order,
    group boxes by their element id."""
    if scene.get("type") == "diff":
        return [
            (scene["file"], int(row["num"]), row.get("op") == "-", None)
            for row in scene.get("rows", [])
            if not row.get("gap") and "text" in row
        ]
    if scene.get("type") == "groups":
        boxes: list[Ref] = []
        for g in scene.get("groups", []):
            for it in g.get("items", []):
                if "line" in it:
                    path, n = str(it["line"]).rsplit(":", 1)
                    boxes.append((path, abs(int(n)), int(n) < 0, str(it["id"])))
        return boxes
    if scene.get("type") == "screens":
        return []
    refs: list[Ref] = []
    for item in scene.get("items", []):
        path, n = str(item["cite"]).rsplit(":", 1)
        refs.append((path, abs(int(n)), int(n) < 0, None))
    return refs


def _targets(
    board: dict[str, Any], link: LineLink, where: dict[tuple[str, str], int]
) -> list[list[dict[str, Any]]]:
    out = []
    for scene in board["scenes"]:
        entries = []
        for path, n, removed, box in _refs(scene):
            key = ("-" if removed else "+") + str(n)
            entry = {
                "label": f"{path} line {n}" + (" (removed)" if removed else ""),
                "url": link(path, n, removed),
                "hunk": where.get((path, key), -1),
                "key": key,
            }
            if box is not None:
                entry["id"] = box
            entries.append(entry)
        out.append(entries)
    return out


def _cite_url(link: LineLink, ref: str) -> str:
    path, n = ref.rsplit(":", 1)
    return link(path, abs(int(n)), int(n) < 0)


def _receipts(board: dict[str, Any], link: LineLink) -> list[list[dict[str, str]]]:
    """Every cite of each scene as a link; the video footer has room for four, the page shows all."""
    out = []
    for scene in board["scenes"]:
        links = []
        for c in scene.get("cite", []):
            path, n = str(c["line"]).rsplit(":", 1)
            links.append(
                {
                    "label": f"{path.rsplit('/', 1)[-1]}:{abs(int(n))}"
                    + (" (old)" if int(n) < 0 else ""),
                    "url": _cite_url(link, c["line"]),
                }
            )
        out.append(links)
    return out


def _page_board(board: dict[str, Any], link: LineLink, diff: LineLink) -> dict[str, Any]:
    """Pin source links in the page's copy of the filled video board."""
    page_board = deepcopy(board)
    for scene in page_board["scenes"]:
        replacements = {}
        for path, n, removed, _ in _refs(scene):
            replacements[diff(path, n, removed)] = link(path, n, removed)
        for cite in scene.get("cite", []):
            ref = cite["line"]
            replacements[_cite_url(diff, ref)] = _cite_url(link, ref)
        for row in scene.get("rows", []) if scene["type"] == "receipt" else []:
            if "line" in row:
                ref = row["line"]
                replacements[_cite_url(diff, ref)] = _cite_url(link, ref)
        parts = [*scene.get("footer_parts", []), *scene.get("rows", []), *scene.get("items", [])]
        for part in parts:
            if part.get("url") in replacements:
                part["url"] = replacements[part["url"]]
    return page_board


def _say_html(say: Any) -> str:
    sentences = [say] if isinstance(say, str) else list(say)
    return " ".join(
        re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(str(s))) for s in sentences
    )


# The full name goes in the tab tooltip; the tab itself ellipsizes at its CSS width.
TAB = 100


def _shorten(text: str, limit: int = TAB) -> str:
    # A code span that is a plain word keeps quotes, so "the text `old`" never reads as prose.
    text = re.sub(r"`([a-z]+)`", "“\\1”", text)
    text = re.sub(r"\s+", " ", text.replace("`", "")).strip().rstrip(".")
    if len(text) <= limit:
        return text
    # End before the last clause that does not fit, so the tab keeps a whole phrase.
    # Plain commas can sit inside a list, so only clause openers count as breaks.
    opener = r", (?:which|that|so|because|while|then) |; |: | — "
    breaks = [m.start() for m in re.finditer(opener, text[:limit])]
    if breaks and breaks[-1] >= limit // 3:
        return text[: breaks[-1]]
    cut = text[: limit - 1].rsplit(" ", 1)[0]
    return cut.rstrip(",;:") + "…"


def scene_names(board: dict[str, Any]) -> list[str]:
    """The tab name of each scene: what the scene shows, never its scene type.

    A scene label wins. Otherwise the first narration sentence names the scene, so two
    scenes over the same boxes still get different names.
    """
    names: list[str] = []
    used: set[str] = set()
    for s in board["scenes"]:
        say = [x.get("show", "") if isinstance(x, dict) else str(x) for x in s.get("say", [])]
        counts = s.get("type") in ("list", "bars", "stats")
        if counts and say and say[0].strip():
            # A count scene's label captions its number ("lines added"); the narration names it.
            name = _shorten(say[0])
        elif isinstance(s.get("label"), str) and s["label"].strip():
            name = _shorten(s["label"])
        elif s.get("type") == "title":
            name = "Title"
        elif s.get("type") == "outro":
            name = "Summary"
        elif say and say[0].strip():
            name = _shorten(say[0])
        elif s.get("type") == "diff":
            name = str(s.get("file", "")).rsplit("/", 1)[-1] or "Changed lines"
        else:
            name = _shorten(" · ".join(str(g.get("title", "")) for g in s.get("groups", [])))
        name = name or "Scene"
        # A plain lowercase first word reads as a fragment; a code name keeps its case.
        if re.match(r"[a-z]+\b(?![_.(])", name):
            name = name[0].upper() + name[1:]
        base, n = name, 2
        while name in used:
            name = f"{base} ({n})"
            n += 1
        used.add(name)
        names.append(name)
    return names


GREY_KEY = (
    "<p class='hk-key'>Bright rows are this card's lines. Grey rows are nearby lines that "
    "another card explains.</p>"
)


def _anchor(uid: str) -> str:
    return "u-" + hashlib.sha256(uid.encode()).hexdigest()[:12]


def nesting(found: list[Unit]) -> dict[str, Unit]:
    """Each nested helper's enclosing function: a def inside a def, named parent.child.

    The page draws the helper's lines inside its parent's fold, so its own card only
    points there. A method under a class keeps its own card: classes own no method lines.
    """
    funcs = {
        (u["path"], u["name"]): u for u in found if u["kind"] in ("function", "method", "test")
    }
    out: dict[str, Unit] = {}
    for u in found:
        parent = funcs.get((u["path"], str(u["name"]).rsplit(".", 1)[0]))
        if "." in str(u["name"]) and parent is not None and parent["id"] != u["id"]:
            out[u["id"]] = parent
    return out


IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}
IMAGE_LIMIT = 2 * 1024 * 1024


def _image_html(
    path: str,
    status: str,
    file_url: str,
    git_dir: str | None,
    head_sha: str,
    base_sha: str,
) -> str | None:
    """An added or modified image file shown inline, or a one-line note linking to GitHub.

    Returns None when the path is not an image the page inlines. Bytes come from the PR
    head commit through git_dir, capped at IMAGE_LIMIT; a missing git_dir, a failed read,
    or an oversized file keeps the one-line GitHub note.
    """
    mime = IMAGE_MIME.get(Path(path).suffix.lower())
    if mime is None or status not in ("added", "modified"):
        return None
    link = f"<a href='{html.escape(file_url)}' target='_blank' rel='noopener'>open it on GitHub</a>"
    data = b""
    if git_dir:
        try:
            if git_blob_size(git_dir, head_sha, path) <= IMAGE_LIMIT:
                data = _git_reader(git_dir, head_sha, base_sha)("new", path)
        except (RuntimeError, OSError):
            data = b""
    if data and len(data) <= IMAGE_LIMIT:
        b64 = base64.b64encode(data).decode("ascii")
        return (
            f"<p class='rd-img'><a href='{html.escape(file_url)}' target='_blank' rel='noopener'>"
            f"<img src='data:{mime};base64,{b64}' alt='{html.escape(path)}' "
            f"style='max-width:100%'></a></p>"
        )
    return f"<p class='rd-bin'>Image file; {link}</p>"


def _unit_html(
    u: Unit,
    f: dict[str, Any],
    owner_repo: str,
    number: str,
    parent: Unit | None = None,
    inside: frozenset[str] = frozenset(),
    git_dir: str | None = None,
    head_sha: str = "",
    base_sha: str = "",
) -> str:
    link = _line_link(owner_repo, number, base_sha, head_sha)
    line = u["line"]
    url = link(u["path"], line, u["removed"]) if line else files_url(owner_repo, number, u["path"])
    tone = ROLE_TONE.get(str(u["role"]), "change")
    name = u["name"] if u["kind"] != "module" else f"{u['path'].rsplit('/', 1)[-1]} module lines"
    where = f"{u['path']}:{u['line']}" if u["line"] else u["path"]
    count = len(u["lines"])
    rows = [] if parent is not None else fold_rows(u, f, owner_repo, number, inside, link=link)
    if parent is not None:
        code = (
            f"<p class='rd-in'>Its {count} "
            + ("line" if count == 1 else "lines")
            + " show inside the fold of "
            f"<a href='#{_anchor(parent['id'])}'><code>{html.escape(str(parent['name']))}</code></a>.</p>"
        )
    elif rows:
        joined = "".join(rows)
        # The reader sees every bright row as this card's lines (own lines, nested helper
        # lines, and blank lines, which belong to no card and never dim), so the summary
        # counts the bright changed rows actually drawn, not just the unit's own lines.
        shown = sum(
            1
            for r in rows
            if r.startswith("<tr class='hk-add'") or r.startswith("<tr class='hk-del'")
        )
        code = (
            f"<details class='rd-code'><summary>{shown} changed "
            + ("line" if shown == 1 else "lines")
            + "</summary>"
            + (GREY_KEY if "hk-dim" in joined else "")
            + f"<table class='hk'><tbody>{joined}</tbody></table></details>"
        )
    else:
        changed = int(f.get("added") or 0) + int(f.get("removed") or 0)
        unread = (
            f"<p class='rd-bin'>{changed} changed "
            + ("line is" if changed == 1 else "lines are")
            + " not shown here: the file is too large or not text. "
            f"<a href='{html.escape(files_url(owner_repo, number, str(u['path'])))}' "
            "target='_blank' rel='noopener'>Read them on GitHub</a>.</p>"
            if changed
            else "<p class='rd-bin'>No text lines (binary or empty file).</p>"
        )
        code = (
            _image_html(
                str(u["path"]),
                str(f.get("status", "")),
                files_url(owner_repo, number, str(u["path"])),
                git_dir,
                head_sha,
                base_sha,
            )
            or unread
        )
    return (
        f"<li class='rd-u tone-{tone}' id='{_anchor(u['id'])}' data-unit='{html.escape(u['id'])}'>"
        f"<a class='rd-name' href='{html.escape(url)}' target='_blank' rel='noopener'>"
        f"<code>{html.escape(name)}</code></a> <span class='rd-st'>{html.escape(str(u['status']))}"
        f"</span> <a class='rd-p' href='{html.escape(url)}' target='_blank' rel='noopener'>"
        f"{html.escape(where)}</a>{code}</li>"
    )


READING_FIRST = 3


def reading_html(board: dict[str, Any], m: dict[str, Any], git_dir: str | None = None) -> str:
    """The reading path: each role's entries in board order, each unit linked to its line.

    Each role shows its first entries and folds the rest behind one counted disclosure, so
    large PRs stay readable without removing any unit or link from the page.
    """
    entries = board.get("reading")
    if not isinstance(entries, list):
        return ""
    owner_repo, number = str(m["pr"]).split("#")
    known = {u["id"]: u for u in units(m)}
    files = {str(f["path"]): f for f in m.get("files", [])}
    shown = [known[x] for e in entries for x in e.get("units", []) if x in known]
    parents = nesting(shown)
    inside: dict[str, set[str]] = {}
    for child, parent in parents.items():
        inside.setdefault(parent["id"], set()).update(unit_key(ln) for ln in known[child]["lines"])
    head_sha = str(m.get("head_sha", ""))
    base_sha = str(m.get("base_sha", ""))
    by_role: dict[str, list[tuple[str, int]]] = {}
    for e in entries:
        found = [known[x] for x in e.get("units", []) if x in known]
        if not found:
            continue
        items = "".join(
            _unit_html(
                u,
                files[u["path"]],
                owner_repo,
                number,
                parents.get(u["id"]),
                frozenset(inside.get(u["id"], set())),
                git_dir,
                head_sha,
                base_sha,
            )
            for u in found
        )
        article = (
            f"<article class='rd'><p class='rd-say'>{_say_html(e.get('say', ''))}</p>"
            f"<ul class='rd-units'>{items}</ul></article>"
        )
        by_role.setdefault(found[0]["role"], []).append((article, len(found)))
    sections: list[str] = []
    for role in ROLE_TITLES:
        records = by_role.get(role)
        if not records:
            continue
        first, rest = records[:READING_FIRST], records[READING_FIRST:]
        role_units = sum(count for _, count in records)
        more = ""
        if rest:
            more_units = sum(count for _, count in rest)
            entries_word = "entry" if len(rest) == 1 else "entries"
            units_word = "unit" if more_units == 1 else "units"
            more = (
                "<details class='rd-more'><summary>"
                f"Show {len(rest)} more {ROLE_TITLES[role].lower()} {entries_word} · "
                f"{more_units} {units_word}</summary>"
                f"<div class='rd-more-body'>{''.join(a for a, _ in rest)}</div></details>"
            )
        sections.append(
            f"<section class='rd-role' id='reading-{role}'>"
            f"<div class='rd-role-head'><h3>{ROLE_TITLES[role]}</h3>"
            f"<span class='rd-count'>{role_units} "
            f"{'unit' if role_units == 1 else 'units'}</span></div>"
            + "".join(a for a, _ in first)
            + more
            + "</section>"
        )
    return (
        "<section id='reading' class='pg-read' tabindex='0' aria-label='Reading path'>"
        "<h2>The reading path: every change, in order</h2>"
        f"<p class='rd-lead'>{len(known)} changed units across {len(files)} changed files. "
        f"{len(entries)} reading entries. Each name opens its line on GitHub; "
        "open a fold to inspect its diff.</p>" + "".join(sections) + "</section>"
    )


def _system_view_coverage(
    board: dict[str, Any], m: dict[str, Any], owner_repo: str, number: str
) -> str:
    """A System View shows no code lines by design, so it reports the changed files it cites."""
    changed = [str(f["path"]) for f in m.get("files", []) if "path" in f]
    cited = shown_files(board)
    for scene in board.get("scenes", []):
        if scene.get("type") == "groups":
            cited.update(path for path, _, _, _ in _refs(scene))
    uncited = [p for p in changed if p not in cited]
    summary = (
        f"System view: no code lines on screen. Scenes cite {len(changed) - len(uncited)} "
        f"of {len(changed)} changed files."
    )
    if not uncited:
        return f"<p id='not-covered' class='pg-nc'>{html.escape(summary)}</p>"
    rows = [
        f"<li><a href='{html.escape(files_url(owner_repo, number, path))}' target='_blank' "
        f"rel='noopener'><code>{html.escape(path)}</code></a> not cited</li>"
        for path in uncited
    ]
    return (
        "<details id='not-covered' class='pg-nc'>"
        f"<summary>{html.escape(summary)}</summary><ul>{''.join(rows)}</ul></details>"
    )


def not_covered(board: dict[str, Any], m: dict[str, Any]) -> str:
    """One summary line; opening it lists a count per file, never raw line links."""
    reading = board.get("reading")
    if isinstance(reading, list):
        listed = {x for e in reading if isinstance(e, dict) for x in e.get("units", [])}
        if all(u["id"] in listed for u in units(m)):
            return (
                "<p id='not-covered' class='pg-nc'>Every changed unit has an entry in "
                "<a href='#reading'>the reading path</a>.</p>"
            )
    owner_repo, number = str(m["pr"]).split("#")
    if not any(s.get("type") == "diff" for s in board.get("scenes", [])):
        return _system_view_coverage(board, m, owner_repo, number)
    cov = line_coverage(board, m)
    total = int(cov["total"])
    hidden = max(0, total - int(cov["shown"]))
    if hidden == 0:
        return "<p id='not-covered' class='pg-nc'>Everything changed is on screen.</p>"
    per_file = Counter(ref.rsplit(":", 1)[0] for ref in cov["missing"])
    rows = [
        f"<li><a href='{html.escape(files_url(owner_repo, number, path))}' target='_blank' "
        f"rel='noopener'><code>{html.escape(path)}</code></a> {count} "
        + ("line" if count == 1 else "lines")
        + "</li>"
        for path, count in per_file.most_common(FILES_LISTED)
    ]
    more = len(per_file) - FILES_LISTED
    if more > 0:
        rows.append(
            f"<li class='pg-more'>{more} more " + ("file" if more == 1 else "files") + "</li>"
        )
    if cov["unavailable"]:
        rows.append(
            f"<li class='pg-more'>{cov['unavailable']} lines have no line numbers in the diff</li>"
        )
    return (
        "<details id='not-covered' class='pg-nc'>"
        f"<summary>Not covered: {hidden} of {total} changed lines</summary>"
        f"<ul>{''.join(rows)}</ul></details>"
    )


def _header(
    m: dict[str, Any],
    has_video: bool,
    has_info: bool,
    ink: str = "dark",
    page_title: str | None = None,
) -> str:
    owner_repo = str(m["pr"]).split("#")[0]
    pr = html.escape(str(m["pr"]))
    pr_link = f"<a href='{html.escape(m['url'])}'>{pr}</a>" if m.get("url") else pr
    head = str(m.get("head_sha") or "")
    commit = f"https://github.com/{owner_repo}/commit/{html.escape(head)}"
    head_link = (
        f" · head <a href='{commit}'><code>{html.escape(head[:7])}</code></a>" if head else ""
    )
    # An override leads the page; the captured PR title then shows only as labelled metadata.
    original_title = (
        f" · Original PR title (metadata): {html.escape(str(m['title']))}" if page_title else ""
    )
    actions = ""
    if has_info:
        actions += "<button id='info-open' type='button'>Infographic</button>"
    if has_video:
        actions += "<a class='pg-btn' href='video.mp4'>Video file</a>"
    heading = (
        html.escape(page_title)
        if page_title
        else re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(str(m["title"])))
    )
    files = [f for f in m.get("files", []) if isinstance(f, dict)]
    stats = ""
    if files and any("added" in f or "removed" in f for f in files):
        added = sum(int(f.get("added") or 0) for f in files)
        removed = sum(int(f.get("removed") or 0) for f in files)
        stats = (
            f"<span class='pg-artifact-stats'><b class='pg-add'>+{added:,}</b> "
            f"<b class='pg-del'>−{removed:,}</b> · {len(files)} changed files</span>"
        )
    artifact = (
        "<p class='pg-artifact'><span class='pg-file-pill'><i></i>page.html</span>"
        f"<span class='pg-artifact-kind'>Interactive source review</span>{stats}</p>"
    )
    return (
        "<header class='pg-head'><div class='pg-id'>"
        f"{artifact}<h1>{heading}</h1>"
        f"<p class='pg-meta'>{pr_link} · {html.escape(str(m['author']))}{head_link}{original_title}</p>"
        f"{key_html(ink)}</div>"
        f"<div class='pg-actions'>{actions}</div></header>"
    )


def _json(value: Any) -> str:
    return json.dumps(value).replace("</", "<\\/")


def _scene_question(scene: dict[str, Any]) -> str:
    value = scene.get("review_question")
    return value.strip() if isinstance(value, str) and value.strip() else ""


def _scene_heading(scene: dict[str, Any]) -> str:
    value = scene.get("heading")
    return value.strip() if isinstance(value, str) and value.strip() else ""


def _scene_summary(scene: dict[str, Any]) -> str:
    return " ".join(str(s["show"] if isinstance(s, dict) else s) for s in scene.get("say", []))


def _range_label(rows: list[dict[str, Any]]) -> str:
    nums = [int(r["new"]) for r in rows if r.get("new") is not None]
    if not nums:
        nums = [abs(int(r["old"])) for r in rows if r.get("old") is not None]
    if not nums:
        return ""
    lo, hi = min(nums), max(nums)
    return f"L{lo}" if lo == hi else f"L{lo}–L{hi}"


def _review_workspace(
    board: dict[str, Any], m: dict[str, Any], link: LineLink, git_dir: str | None
) -> tuple[str, list[dict[str, Any]]]:
    """The split source-review workspace: real questions, files and a live diff preview."""
    plan = review(board, m, Path(git_dir) if git_dir else None)
    if not plan.stops:
        return "", []
    owner_repo, number = str(m["pr"]).split("#")

    def source(path: str, line: int) -> str:
        url = html.escape(link(path, abs(line), line < 0))
        return (
            f"<a href='{url}' target='_blank' rel='noopener'><code>"
            f"{html.escape(path)}:{abs(line)}</code></a>"
        )

    nav: list[str] = []
    cards: list[str] = []
    panels: list[str] = []
    stops_data: list[dict[str, Any]] = []
    stop_scenes: set[int] = set()
    for index, stop in enumerate(plan.stops):
        number_one = index + 1
        stop_scenes.add(stop.scene)
        scene = board["scenes"][stop.scene]
        title = html.escape(stop.title)
        heading = _scene_heading(scene)
        question = _scene_question(scene) or _scene_summary(scene)
        summary = _scene_summary(scene)
        question_html = _say_html(question)
        tests = " · ".join(source(path, n) for path, n in stop.tests)
        n_lines = len(stop.excerpt)
        line_word = "line" if n_lines == 1 else "lines"
        detail_rows = "".join(_row(row, link, stop.path) for row in stop.excerpt)
        hit_key = ("-" if stop.line < 0 else "+") + str(abs(stop.line))
        diff_rows = []
        for row in stop.excerpt:
            rendered = _row(row, link, stop.path)
            if f"data-k='{hit_key}'" in rendered:
                rendered = rendered.replace("<tr class='", "<tr class='hk-hit ", 1)
            diff_rows.append(rendered)
        range_label = _range_label(stop.excerpt)
        source_label = f"{stop.path}:{abs(stop.line)}"
        source_url = link(stop.path, abs(stop.line), stop.line < 0)
        stats = ""
        if stop.added or stop.removed:
            stats = (
                f"<span class='pg-file-stat'><b class='pg-add'>+{stop.added:,}</b> "
                f"<b class='pg-del'>−{stop.removed:,}</b></span>"
            )
        nav.append(f"<a href='#priority-{number_one}'>{number_one}. {title}</a>")
        cards.append(
            f"<article id='priority-{number_one}' class='pg-qcard{' on' if index == 0 else ''}' "
            f"data-stop='{index}' data-scene='{stop.scene}' tabindex='0' "
            f"aria-label='Inspect diff for {html.escape(stop.title)}'"
            + (" aria-current='true'" if index == 0 else "")
            + ">"
            f"<div class='pg-qtop'><span class='pg-qpath'><code>{html.escape(stop.path)}</code></span>"
            f"<span class='pg-qbadge'>L{abs(stop.line)}</span></div>"
            + (f"<p class='pg-qkicker'>{html.escape(heading)}</p>" if heading else "")
            + f"<h3>{number_one}. {title}</h3>"
            f"<div class='pg-qmeta'><a class='pg-inspect' href='#pg-diff' data-stop='{index}'>Inspect diff</a>"
            f"{source(stop.path, stop.line)}{stats}"
            f"<button type='button' data-scene='{stop.scene}'>View scene {stop.scene + 1}</button></div>"
            f"<details class='pr-code'><summary>Show highlighted code excerpt "
            f"({n_lines} {line_word} around line {abs(stop.line)})</summary>"
            f"<div class='excerpt'><table class='hk'><tbody>{detail_rows}</tbody></table></div>"
            f"<p class='pg-qtests'>Related test lines · {tests or 'No matching test line found'}</p>"
            "</details>"
            "</article>"
        )
        panels.append(
            f"<div class='pg-diff-panel' data-stop='{index}'"
            + (" hidden" if index else "")
            + f"><table class='hk'><tbody>{''.join(diff_rows)}</tbody></table></div>"
        )
        stops_data.append(
            {
                "scene": stop.scene,
                "title": stop.title,
                "path": stop.path,
                "line": abs(stop.line),
                "range": range_label,
                "url": source_url,
                "receipt": source_label,
                "question": question,
                "question_html": question_html,
                "heading": heading,
                "summary": summary,
            }
        )
    notes: list[str] = []
    questions: list[tuple[str, str]] = []
    for idx, scene in enumerate(board.get("scenes", [])):
        heading = _scene_heading(scene)
        question = _scene_question(scene)
        if not heading and not question:
            continue
        text = question or _scene_summary(scene)
        label = heading or f"Scene {idx + 1}"
        questions.append((label, _say_html(text)))
        if idx not in stop_scenes:
            suffix = f" · Scene {idx + 1}" if heading else ""
            notes.append(
                f"<div class='pg-scene-note'><p class='pg-kicker'>{html.escape(label)}"
                f"{suffix}</p><p>{_say_html(text)}</p></div>"
            )
    all_questions = ""
    if questions:
        all_questions = (
            f"<details class='pg-allq'><summary>All {len(questions)} review questions</summary>"
            "<ul>"
            + "".join(
                f"<li><span class='pg-kicker'>{html.escape(label)}</span><p>{text}</p></li>"
                for label, text in questions
            )
            + "</ul></details>"
        )
    files = [f for f in m.get("files", []) if isinstance(f, dict) and f.get("path")]
    changed_list = []
    for f in files:
        path = str(f["path"])
        url = html.escape(files_url(owner_repo, number, path))
        stat = ""
        if "added" in f or "removed" in f:
            stat = (
                f"<span class='pg-file-stat'><b class='pg-add'>+{int(f.get('added') or 0):,}</b> "
                f"<b class='pg-del'>−{int(f.get('removed') or 0):,}</b></span>"
            )
        changed_list.append(
            f"<li><a href='{url}' target='_blank' rel='noopener'><code>{html.escape(path)}</code></a>{stat}</li>"
        )
    changed = (
        f"<details class='pg-files'><summary>{len(files)} changed files</summary><ul>"
        + "".join(changed_list)
        + "</ul></details>"
        if files
        else ""
    )
    first_stop = stops_data[0]
    first_heading = first_stop["heading"]
    head_sha = str(m.get("head_sha") or "")
    commit = f"<span>commit {html.escape(head_sha[:7])}</span>" if head_sha else ""
    notes_html = f"<div class='pg-scene-notes'>{''.join(notes)}</div>" if notes else ""
    html_out = (
        "<section id='priorities'><div class='pg-review' aria-label='Source review'>"
        "<div class='pg-review-bar'><div class='pg-review-head'>"
        "<span class='pg-kicker'>Source review</span><h2>Review priorities</h2></div>"
        f"<div class='pg-review-tools'><span id='pg-now' class='pg-now'>Scene 1 of {len(board.get('scenes', []))}</span>"
        f"<span class='pg-coverage'>{html.escape(plan.coverage)}</span>"
        "<a class='pg-btn pg-watch' href='#stage'>Watch the walkthrough</a></div></div>"
        "<div class='pg-split'>"
        "<div class='pg-pane-left'>"
        "<div class='pg-pane-head'><span class='pg-pane-kicker'>Review questions</span>"
        f"<span class='pg-pane-note'>{len(plan.stops)} stops · {len(files)} changed files</span></div>"
        f"<nav class='pg-qnav' aria-label='Review priorities'>{''.join(nav)}</nav>"
        f"<div class='pg-qlist'>{''.join(cards)}</div>"
        "<div class='pg-question' aria-live='polite'>"
        "<p class='pg-kicker'>Review question "
        f"<span id='pg-q-scene' class='pg-qscene'>· Scene {plan.stops[0].scene + 1}</span></p>"
        f"<p id='pg-q-text' class='pg-qtext'>{first_stop['question_html']}</p>"
        f"<p id='pg-q-heading' class='pg-qheading'"
        + ("" if first_heading else " hidden")
        + f">{html.escape(first_heading)}</p></div>"
        f"{notes_html}{all_questions}{changed}"
        "</div>"
        "<div class='pg-pane-right' id='pg-diff' tabindex='0' aria-label='Selected source diff'>"
        "<div class='pg-diff-head'><div class='pg-diff-file'>"
        f"<code id='pg-diff-path'>{html.escape(first_stop['path'])}</code>"
        f"<span id='pg-diff-range' class='pg-diff-range'>{html.escape(first_stop['range'])}</span>"
        "</div>"
        f"<a id='pg-diff-gh' class='pg-btn pg-gh' href='{html.escape(first_stop['url'])}' "
        "target='_blank' rel='noopener'>Open on GitHub</a></div>"
        f"<div id='pg-diff-body' class='pg-diff-body'>{''.join(panels)}</div>"
        "<div class='pg-diff-foot'><span>receipt · "
        f"<a id='pg-diff-receipt' href='{html.escape(first_stop['url'])}' target='_blank' "
        f"rel='noopener'>{html.escape(first_stop['receipt'])}</a></span>{commit}</div>"
        "</div></div></div></section>"
    )
    return html_out, stops_data


def render_page(
    board: dict[str, Any],
    m: dict[str, Any],
    out_dir: Path,
    duration: float,
    has_video: bool,
    infographic: bytes | None = None,
    git_dir: str | None = None,
    look_name: str = DEFAULT_LOOK,
    evidence_dir: Path | str | None = None,
) -> str:
    theme = look(look_name)
    out_dir.mkdir(parents=True, exist_ok=True)
    copy_shots(board, Path(evidence_dir) if evidence_dir is not None else out_dir, out_dir)
    m = paint_map(m, git_dir)
    # Optional plain-text lead for the page; the captured map title stays untouched.
    raw_title = board.get("page_title")
    page_title = raw_title.strip() if isinstance(raw_title, str) and raw_title.strip() else None
    notice_html = ""
    notice = board.get("notice")
    if isinstance(notice, str) and notice.strip():
        notice_html = f"<p class='pg-notice'>{html.escape(notice)}</p>"
    owner_repo, number = str(m["pr"]).split("#")
    link = _line_link(owner_repo, number, str(m.get("base_sha", "")), str(m.get("head_sha", "")))
    hunks, where = _hunks(m, link)
    data: dict[str, Any] = {
        "board": _page_board(board, link, partial(files_url, owner_repo, number)),
        "hunks": hunks,
        "targets": _targets(board, link, where),
        "receipts": _receipts(board, link),
        "names": scene_names(board),
    }
    audio_src = ""
    if has_video:
        narration = out_dir / "narration.wav"
        audio_src = " src=video.mp4"
        if narration.is_file():
            wav = base64.b64encode(narration.read_bytes()).decode("ascii")
            audio_src = f" src='data:audio/wav;base64,{wav}'"
    has_info = infographic is not None
    info = (
        "<dialog id='info' class='pg-info'>"
        "<div class='pg-info-bar'><span class='pg-info-title'>Infographic</span>"
        "<div class='pg-info-tools'>"
        "<button id='info-zoom-out' type='button' aria-label='Zoom out'>−</button>"
        "<button id='info-fit' type='button'>Fit</button>"
        "<button id='info-zoom-in' type='button' aria-label='Zoom in'>+</button>"
        "<form method='dialog'><button id='info-close'>Close</button></form>"
        "</div></div>"
        "<div id='info-view' class='pg-info-view' tabindex='0' role='group' "
        "aria-label='Infographic: drag, scroll or use the zoom buttons to pan and zoom'>"
        f"<img src='data:image/png;base64,{base64.b64encode(infographic).decode('ascii')}' "
        "alt='Infographic of this pull request' draggable='false'></div></dialog>"
        if infographic is not None
        else ""
    )
    review_html, review_stops = _review_workspace(board, m, link, git_dir)
    data["review"] = review_stops
    panel = (
        "<aside id='panel' class='pg-panel' hidden>"
        "<div class='pg-panel-head'><h2 id='panel-title'></h2>"
        "<button id='panel-close' type='button' aria-label='Close hunk'>Close</button></div>"
        "<div id='panel-diff' class='pg-panel-diff'></div>"
        "<a id='panel-gh' class='pg-btn pg-gh' href='#' target='_blank' rel='noopener'>"
        "Open on GitHub</a></aside>"
    )
    walkthrough = (
        "<section class='pg-walk' aria-label='Walkthrough'>"
        "<div class='pg-walk-head'><span class='pg-kicker'>Walkthrough</span>"
        "<span class='pg-walk-note'>Play the scenes, or open any marked source box.</span></div>"
        "<div class='pg-stage-wrap'>"
        "<div id='stage' class='emount pg-stage'><div id='scale' class='escale'></div></div>"
        + panel
        + "</div>"
        + "<div class='pg-controls'><button id='prev' type='button'>Previous</button>"
        + "<button id='play' type='button' class='pg-play'>Play</button>"
        + "<button id='next' type='button'>Next</button>"
        + "<span id='counter' class='pg-counter'></span><span id='hint' class='pg-hint'></span></div>"
        + "<nav id='strip' class='pg-strip' aria-label='Scenes'></nav>"
        + "<p id='receipts' class='pg-rc'></p>"
        + not_covered(board, m)
        + "</section>"
    )
    body = (
        _header(m, has_video, has_info, theme.ink, page_title)
        + notice_html
        + ("<a class='pg-skip' href='#priorities'>Skip to source review</a>" if review_html else "")
        + "<main id='main' class='pg-main'>"
        + walkthrough
        + review_html
        + reading_html(board, m, git_dir)
        + "</main>"
        + info
        + f"<audio id='narr' preload='auto'{audio_src}></audio>"
    )
    page = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<meta name='color-scheme' content='{theme.color_scheme}'><meta name='referrer' content='no-referrer'>"
        "<link rel='icon' href='data:,'>"
        f"<title>{html.escape(page_title or str(m['title']).replace('`', ''))}</title><style>"
        + font_face_css()
        + (ASSETS / "engine.css").read_text()
        + (ASSETS / "page.css").read_text()
        + theme.css()
        + "</style></head><body class='pg'>"
        + font_license_notice()
        + body
        + f"<script>window.XPLICO={_json(data)};</script>"
        + key_script(theme.ink)
        + f"<script>window.xplicoFontsReady = {FONT_BOOTSTRAP_JS};</script><script>"
        + (ASSETS / "engine.js").read_text()
        + "</script><script>"
        + (ASSETS / "page.js").read_text()
        + "</script></body></html>"
    )
    (out_dir / "page.html").write_text(page)
    return page
