"""Strict README link parsing and local repository target resolution."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

RAW = "https://raw.githubusercontent.com/komaksym/xplico/main/"
BLOB = "https://github.com/komaksym/xplico/blob/main/"
REPO_PREFIXES = (RAW, BLOB)
SAFE_RELATIVE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")


class UnsafeLink(ValueError):
    """A README link is relative, not HTTPS, or escapes the repository root."""


class HTMLTargets(HTMLParser):
    """Collect URL-bearing HTML attributes, including every srcset candidate."""

    def __init__(self) -> None:
        super().__init__()
        self.targets: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if name not in ("href", "src", "srcset") or value is None:
                continue
            candidates = value.split(",") if name == "srcset" else [value]
            for candidate in candidates:
                target = candidate.strip().split()[0]
                if target:
                    self.targets.append((tag, name, target))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def require_https_target(target: str) -> None:
    try:
        parsed = urlsplit(target)
        _ = parsed.port
    except ValueError as error:
        raise UnsafeLink(f"README link must be absolute HTTPS: {target}") from error
    hostname = parsed.hostname
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or not hostname
        or any(character.isspace() for character in target + hostname)
    ):
        raise UnsafeLink(f"README link must be absolute HTTPS: {target}")


def resolve_repo_target(target: str, root: Path) -> Path | None:
    """Map a GitHub blob/raw URL to a file path inside root, or None if external."""
    prefix = next((item for item in REPO_PREFIXES if target.startswith(item)), None)
    if prefix is None:
        return None
    encoded = target.removeprefix(prefix).split("#", 1)[0].split("?", 1)[0]
    relative = unquote(encoded)
    if not SAFE_RELATIVE.fullmatch(relative):
        raise UnsafeLink(f"unsafe repository path: {target}")
    parts = relative.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise UnsafeLink(f"unsafe repository path segment: {target}")
    resolved_root = root.resolve()
    try:
        candidate = resolved_root.joinpath(*parts).resolve(strict=False)
    except RuntimeError as error:
        raise UnsafeLink(f"unresolvable repository link: {target}") from error
    if candidate == resolved_root or not candidate.is_relative_to(resolved_root):
        raise UnsafeLink(f"repository link escapes root: {target}")
    return candidate


def require_readme_target(target: str, root: Path) -> Path | None:
    """Require an absolute HTTPS link and an existing local file for repo links."""
    require_https_target(target)
    local = resolve_repo_target(target, root)
    if local is not None and not local.is_file():
        raise UnsafeLink(f"README link target does not exist: {target}")
    return local
