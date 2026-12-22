"""Bundle the Stripe Editorial fonts for offline HTML, video, and infographic renders."""

from __future__ import annotations

import base64
import html
from functools import lru_cache
from pathlib import Path

FONTS_DIR = Path(__file__).resolve().parent / "explainer" / "assets" / "fonts"

# Latin variable subsets from Google Fonts, redistributed under the SIL Open Font License 1.1.
# License copies sit beside the files in FONTS_DIR so every wheel and sdist carries them.
FONT_WEIGHTS = {
    "Plus Jakarta Sans": ("plus-jakarta-sans-latin.woff2", "200 800"),
    "JetBrains Mono": ("jetbrains-mono-latin.woff2", "100 800"),
}
FONT_LICENSES = {
    "Plus Jakarta Sans": "OFL-PlusJakartaSans.txt",
    "JetBrains Mono": "OFL-JetBrainsMono.txt",
}

FONT_BOOTSTRAP_JS = """Promise.all([
  document.fonts.load("300 38px 'Plus Jakarta Sans'", "Xplico"),
  document.fonts.load("400 16px 'Plus Jakarta Sans'", "Xplico"),
  document.fonts.load("500 16px 'Plus Jakarta Sans'", "Xplico"),
  document.fonts.load("600 22px 'Plus Jakarta Sans'", "Xplico"),
  document.fonts.load("400 16px 'JetBrains Mono'", "code"),
  document.fonts.load("500 16px 'JetBrains Mono'", "code"),
]).then(() => document.fonts.ready)"""

FONT_WAIT_JS = """async () => {
  const specs = [
    ["300 38px 'Plus Jakarta Sans'", "Xplico"],
    ["400 16px 'Plus Jakarta Sans'", "Xplico"],
    ["500 16px 'Plus Jakarta Sans'", "Xplico"],
    ["600 22px 'Plus Jakarta Sans'", "Xplico"],
    ["400 16px 'JetBrains Mono'", "code"],
    ["500 16px 'JetBrains Mono'", "code"],
  ];
  await Promise.all(specs.map(([spec, sample]) => document.fonts.load(spec, sample)));
  await document.fonts.ready;
  const loaded = [...document.fonts]
    .filter((face) => face.status === "loaded")
    .map((face) => face.family.replace(/['"]/g, ""));
  for (const family of ["Plus Jakarta Sans", "JetBrains Mono"]) {
    if (!loaded.includes(family)) throw new Error(`Xplico font failed to load: ${family}`);
  }
  return loaded;
}"""


@lru_cache(maxsize=1)
def font_face_css() -> str:
    """Return inline ``@font-face`` rules for both editorial families.

    Data URIs keep generated pages, players, and review graphics self-contained
    and make them independent of network access.
    """
    rules = ["/* Bundled offline fonts under SIL Open Font License 1.1; full notices follow. */"]
    for family, (filename, weight) in FONT_WEIGHTS.items():
        data = base64.b64encode((FONTS_DIR / filename).read_bytes()).decode("ascii")
        rules.append(
            "@font-face {\n"
            f'  font-family: "{family}";\n'
            "  font-style: normal;\n"
            f"  font-weight: {weight};\n"
            "  font-display: swap;\n"
            f'  src: url(data:font/woff2;base64,{data}) format("woff2");\n'
            "}"
        )
    return "\n".join(rules)


@lru_cache(maxsize=1)
def font_license_notice() -> str:
    """Return the bundled OFL copyright notices and complete license text for generated HTML."""
    blocks = []
    for family, license_file in FONT_LICENSES.items():
        text = (FONTS_DIR / license_file).read_text(encoding="utf-8").strip()
        blocks.append(f"[{family}]\n{text}")
    body = html.escape("\n\n".join(blocks), quote=False)
    return f'<template id="xplico-font-licenses">\n{body}\n</template>'
