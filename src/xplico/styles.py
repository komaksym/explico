"""Single typed source of truth for the unified Option 1 Stripe Editorial visual style."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

InfographicLayout = Literal["structural-breakdown", "binary-comparison"]


@dataclass(frozen=True, slots=True)
class SyntaxPalette:
    """Syntax-highlighting token colors for Stripe Editorial code blocks."""

    keyword: str = "#533afd"
    function: str = "#0b4f8a"
    string: str = "#0a6640"
    comment: str = "#5a6c84"
    number: str = "#9a3412"


@dataclass(frozen=True, slots=True)
class EditorialPalette:
    """Canonical light Stripe Editorial palette and typography tokens."""

    name: str = "stripe-editorial"
    color_scheme: str = "light"
    sans: str = '"Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif'
    mono: str = '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, monospace'
    canvas: str = "#ffffff"
    canvas_soft: str = "#f6f9fc"
    hairline: str = "#e3e8ee"
    hairline_strong: str = "#cbd5e1"
    ink: str = "#0a2540"
    ink_2: str = "#273951"
    ink_mute: str = "#596980"
    primary: str = "#635bff"
    primary_deep: str = "#533afd"
    primary_tint: str = "rgba(99, 91, 255, 0.08)"
    part_blue: str = "#0b4f8a"
    part_blue_soft: str = "#f0f7ff"
    add_ink: str = "#0f6938"
    add_bg: str = "#eefaf3"
    del_ink: str = "#b42334"
    del_bg: str = "#fdf1f2"
    syntax: SyntaxPalette = SyntaxPalette()

    def css_custom_properties(self) -> dict[str, str]:
        """Return the canonical ``:root`` CSS custom property mapping."""
        return {
            "--canvas": self.canvas,
            "--canvas-soft": self.canvas_soft,
            "--hairline": self.hairline,
            "--hairline-strong": self.hairline_strong,
            "--ink": self.ink,
            "--ink-2": self.ink_2,
            "--ink-mute": self.ink_mute,
            "--primary": self.primary,
            "--primary-deep": self.primary_deep,
            "--primary-tint": self.primary_tint,
            "--part-blue": self.part_blue,
            "--part-blue-soft": self.part_blue_soft,
            "--add-ink": self.add_ink,
            "--add-bg": self.add_bg,
            "--del-ink": self.del_ink,
            "--del-bg": self.del_bg,
            "--sans": self.sans,
            "--mono": self.mono,
        }

    def css_root_block(self) -> str:
        """Render the canonical ``:root`` CSS declaration block."""
        lines = [f"  color-scheme: {self.color_scheme};"]
        lines.extend(f"  {key}: {value};" for key, value in self.css_custom_properties().items())
        return ":root {\n" + "\n".join(lines) + "\n}"

    def as_dict(self) -> dict[str, object]:
        """Serialize the palette for JSON inspection or downstream tooling."""
        return {
            "name": self.name,
            "color_scheme": self.color_scheme,
            "sans": self.sans,
            "mono": self.mono,
            "canvas": self.canvas,
            "canvas_soft": self.canvas_soft,
            "hairline": self.hairline,
            "hairline_strong": self.hairline_strong,
            "ink": self.ink,
            "ink_2": self.ink_2,
            "ink_mute": self.ink_mute,
            "primary": self.primary,
            "primary_deep": self.primary_deep,
            "primary_tint": self.primary_tint,
            "part_blue": self.part_blue,
            "part_blue_soft": self.part_blue_soft,
            "add_ink": self.add_ink,
            "add_bg": self.add_bg,
            "del_ink": self.del_ink,
            "del_bg": self.del_bg,
            "syntax": {
                "keyword": self.syntax.keyword,
                "function": self.syntax.function,
                "string": self.syntax.string,
                "comment": self.syntax.comment,
                "number": self.syntax.number,
            },
        }


STRIPE_EDITORIAL = EditorialPalette()
CSS_TOKENS: dict[str, str] = STRIPE_EDITORIAL.css_custom_properties()


def select_infographic_layout(
    *,
    subsystem_count: int = 0,
    file_count: int = 0,
    single_axis: bool = False,
    comparison_mode: bool = False,
) -> InfographicLayout:
    """Choose the infographic layout family for a pull request.

    Defaults to ``structural-breakdown`` (multi-layer architecture breakdown).
    Chooses ``binary-comparison`` for focused single-axis behavior diffs
    (at most two subsystems and six files) or when ``comparison_mode`` is set.
    """
    if comparison_mode:
        return "binary-comparison"
    if single_axis and subsystem_count <= 2 and file_count <= 6:
        return "binary-comparison"
    return "structural-breakdown"
