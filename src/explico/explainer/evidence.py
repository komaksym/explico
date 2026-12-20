"""Load prepared local UI evidence and publish its raster screenshots."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

UI_EXTS = frozenset({".html", ".css", ".scss", ".sass", ".less", ".svelte", ".tsx", ".jsx", ".vue"})

# Folders that hold one screen each: web widgets, game states and scenes, desktop GUIs.
UI_DIRS = (
    "widgets/",
    "elements/",
    "templates/",
    "states/",
    "screens/",
    "scenes/",
    "menus/",
    "ui/",
    "gui/",
)


def is_ui_path(path: str) -> bool:
    """A changed path that shows a screen: template, web or style file, snapshot image, widget, game state."""
    low = path.lower()
    if "template" in low:
        return True
    ext = "." + low.rsplit(".", 1)[1] if "." in low.rsplit("/", 1)[-1] else ""
    if ext in UI_EXTS:
        return True
    if ext in (".svg", ".png") and "snapshot" in low:
        return True
    return any(f"/{d}" in f"/{low}" for d in UI_DIRS)


def ui_reasons(files: list[dict[str, Any]]) -> list[str]:
    """Changed paths that make the pull request a UI change, in diff order."""
    out: list[str] = []
    for f in files:
        path = str(f.get("path", ""))
        if f.get("status") == "deleted":
            continue
        if is_ui_path(path):
            out.append(path)
    return out


_RASTER_HEADERS = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".gif": (b"GIF87a", b"GIF89a"),
}


def _check_raster(path: Path) -> None:
    with path.open("rb") as file:
        header = file.read(12)
    suffix = path.suffix.lower()
    if suffix == ".webp":
        valid = header.startswith(b"RIFF") and header[8:12] == b"WEBP"
    else:
        valid = header.startswith(_RASTER_HEADERS.get(suffix, ()))
    if not valid:
        raise ValueError(f"Expected a PNG, JPEG, GIF, or WebP screenshot: {path}")


def load_beside(map_path: Path | None) -> dict[str, Any] | None:
    """Read the prepared evidence.json beside the map, if present."""
    if map_path is None:
        return None
    return load_evidence(Path(map_path).parent)


def load_evidence(folder: Path) -> dict[str, Any] | None:
    """Read the prepared evidence.json in a PR folder, if present."""
    path = folder / "evidence.json"
    if not path.is_file():
        return None
    data: dict[str, Any] = json.loads(path.read_text())
    return data


def copy_shots(board: dict[str, Any], src_root: Path, out: Path) -> None:
    """Copy every screens image beside the page and video, and point it at evidence/<file>.

    src_root is the prepared PR folder that holds evidence/ (or the evidence folder itself).
    A missing file is left unset so the render gate fails on the unloaded image.
    Present files must have a supported raster extension and matching header.
    A shot that evidence.json marks as not from the PR body keeps its own source link,
    so the page never credits an archive copy to the PR description.
    """
    shots: dict[str, dict[str, Any]] = {}
    for ev_path in (src_root / "evidence.json", src_root.parent / "evidence.json"):
        if ev_path.is_file():
            shots = {
                str(sh.get("path")): sh
                for sh in json.loads(ev_path.read_text()).get("shots", [])
                if isinstance(sh, dict)
            }
            break
    for s in board.get("scenes", []):
        if s.get("type") != "screens":
            continue
        for img in s.get("images", []):
            if not isinstance(img, dict) or not isinstance(img.get("path"), str):
                continue
            name = Path(img["path"]).name
            found = next(
                (c for c in (src_root / "evidence" / name, src_root / name) if c.is_file()), None
            )
            if found is None:
                continue
            _check_raster(found)
            dest = out / "evidence" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if found.resolve() != dest.resolve():
                shutil.copyfile(found, dest)
            img["src"] = f"evidence/{name}"
            label = source_label(shots.get(img["path"], {}))
            if label:
                img["source_label"] = label
                img["source_url"] = shots[img["path"]]["source_url"]


def source_label(shot: dict[str, Any]) -> str | None:
    """The link text for a shot that does not come from the PR description, else None."""
    url = str(shot.get("source_url", ""))
    if shot.get("source") == "archive":
        stamp = re.search(r"/web/(\d{8})", url)
        if stamp:
            day = datetime.strptime(stamp.group(1), "%Y%m%d")
            return f"Web archive copy, {day.day} {day:%b %Y}"
        return "Web archive copy"
    if shot.get("source") == "preview":
        return "Preview link"
    return None
