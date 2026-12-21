"""The color key: one meaning per color, shared by the video, the page and the infographic.

This module is the only owner of the key words and colors. The video engine reads
them from `key_script()`, the page header renders `key_html()`, and the
infographic brief names them, so a key word cannot differ between outputs.
"""

from __future__ import annotations

import html
import json

from xplico.styles import STRIPE_EDITORIAL as _S

# Okabe-Ito shades. Each tone: key word, color name, full color, pale tint for fills behind dark text.
TONES: dict[str, tuple[str, str, str, str]] = {
    "problem": ("Problem", "vermillion", "#D55E00", "#FBE3D3"),
    "change": ("Change", "orange", "#E69F00", "#FDF0D2"),
    "part": ("Part", "sky blue", "#56B4E9", "#DDF0FB"),
    "proof": ("Proof", "bluish green", "#009E73", "#D5F1E8"),
    "context": ("Context", "grey", "#8A93A6", "#ECEEF2"),
}

# 3Blue1Brown-inspired sorting palette on a pure black canvas.
SORTING: dict[str, str] = {
    "problem": "#FC6255",
    "change": "#F0C65A",
    "part": "#58C4DD",
    "proof": "#83C167",
    "context": "#9A9A9A",
}

# Stripe Editorial light palette: problem/del, change/primary, part blue, proof/add, context.
STRIPE: dict[str, str] = {
    "problem": _S.del_ink,
    "change": _S.primary,
    "part": _S.part_blue,
    "proof": _S.add_ink,
    "context": _S.ink_mute,
}

INKS: dict[str, dict[str, str]] = {"sorting": SORTING, "stripe-editorial": STRIPE}


def key_pairs(ink: str = "dark") -> list[tuple[str, str]]:
    """Key word and color of each tone, in key order, for the chosen ink set."""
    if ink != "dark" and ink not in INKS:
        raise ValueError(f"ink {ink!r} is not dark, sorting, or stripe-editorial")
    palette = INKS.get(ink)
    return [
        (word, palette[tone] if palette is not None else color)
        for tone, (word, _, color, _) in TONES.items()
    ]


def key_script(ink: str = "dark") -> str:
    """The script tag that gives engine.js its key; engine.js has no key of its own."""
    return "<script>window.XPLICO_KEY=" + json.dumps(key_pairs(ink)) + ";</script>"


def key_html(ink: str = "dark") -> str:
    return (
        "<p class='pg-key' aria-label='Color key'>"
        + "".join(
            f"<span class='pg-key-i'><i style='background:{color}'></i>{html.escape(word)}</span>"
            for word, color in key_pairs(ink)
        )
        + "</p>"
    )
