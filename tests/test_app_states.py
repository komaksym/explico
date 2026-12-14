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
    assert {"sorting", "paper", "basic", "hostile", "damaged"} == set(report["states"])
    assert "Missing hunk" in report["states"]["damaged"]
    for theme in ("sorting", "paper"):
        assert {"Change map", "Source hunk", "Summary", "Infographic"} <= set(
            report["states"][theme]
        )
    assert "Missing check" in report["states"]["hostile"]
    assert "Evidence" in report["states"]["basic"]
    shots = list(tmp_path.glob("*/*.png"))
    assert len(shots) == sum(map(len, report["states"].values()))
    assert len({shot.read_bytes() for shot in shots}) == len(shots)
    assert (tmp_path / "sheet.jpg").read_bytes().startswith(b"\xff\xd8")
