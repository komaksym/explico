import base64
import json
import subprocess
import sys
from pathlib import Path


def test_app_state_evidence(tmp_path: Path) -> None:
    subprocess.run(
        [sys.executable, "scripts/app_states.py", str(tmp_path), "--capture"],
        check=True,
    )
    report = json.loads((tmp_path / "report.json").read_text())
    assert {"sorting", "paper", "basic", "hostile", "damaged", "playback"} == set(report["states"])
    assert report["scroll_targets"] == {"basic": ["Change surface"]}
    assert "Change surface" not in report["states"]["basic"]
    assert report["states"]["playback"] == [
        "Play",
        "Pause",
        "Resume",
        "Auto-advance",
        "Replay",
        "Normal motion",
        "Reading fold",
    ]
    graphic = base64.b64encode((tmp_path / "date-added.png").read_bytes())
    assert "Missing hunk" in report["states"]["damaged"]
    for theme in ("sorting", "paper"):
        assert graphic in (tmp_path / theme / "page.html").read_bytes()
        assert {"Change map", "Source hunk", "Summary", "Infographic"} <= set(
            report["states"][theme]
        )
    assert "Missing check" in report["states"]["hostile"]
    assert "Evidence" in report["states"]["basic"]
    shots = list(tmp_path.glob("*/*.png"))
    assert len(shots) == sum(map(len, report["states"].values())) + 1
    assert len({shot.read_bytes() for shot in shots}) == len(shots)
    assert (tmp_path / "sheet.jpg").read_bytes().startswith(b"\xff\xd8")
