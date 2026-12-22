"""Looks: one CSS file per look on top of the editorial engine and page CSS.

This module is the only owner of the look names. A look changes paper, ink, type and
card shape. It never changes the storyboard, the narration, the timing or the color
meanings, so every look of one pull request tells the same story.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / "assets"


@dataclass(frozen=True)
class Look:
    name: str
    label: str
    ink: str  # "dark", "sorting", or "stripe-editorial": which tones ink set the key uses
    scheme: str = "dark"

    @property
    def color_scheme(self) -> str:
        return self.scheme

    def css(self) -> str:
        """The look's CSS overrides on top of the light editorial base."""
        path = ASSETS / "themes" / f"{self.name}.css"
        return path.read_text() if path.is_file() else ""


LOOKS: dict[str, Look] = {
    look.name: look
    for look in (
        Look("dark", "Baseline (dark)", "dark"),
        Look("sorting", "Sorting (3Blue1Brown)", "sorting"),
        Look("stripe-editorial", "Stripe Editorial", "stripe-editorial", "light"),
    )
}

DEFAULT_LOOK = "stripe-editorial"


def look(name: str) -> Look:
    if name not in LOOKS:
        raise ValueError(f"look {name!r} is not one of {', '.join(LOOKS)}")
    return LOOKS[name]
