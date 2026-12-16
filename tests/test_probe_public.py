import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "probe-public.sh"


@pytest.mark.parametrize(
    ("diagnostic", "exit_code"),
    [
        ("explico explain: no gated infographic published (status: missing).", 0),
        ("board check failed", 1),
    ],
)
def test_public_probe_distinguishes_missing_candidate_from_failed_board(
    tmp_path: Path, diagnostic: str, exit_code: int
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    git = bin_dir / "git"
    git.write_text(
        '#!/bin/bash\nif [[ $1 == clone ]]; then mkdir -p "${@: -1}"; else echo head; fi\n'
    )
    uv = bin_dir / "uv"
    uv.write_text(
        '#!/bin/bash\nif [[ $* == *"--board"* ]]; then\n'
        '  echo "$PROBE_DIAGNOSTIC" >&2; exit 2\n'
        "fi\n"
    )
    for tool in (git, uv):
        tool.chmod(0o755)
    proof = tmp_path / "proof"
    result = subprocess.run(
        ["bash", str(SCRIPT), str(proof), "https://example.invalid/pr/1"],
        env={
            **os.environ,
            "PATH": str(bin_dir) + os.pathsep + os.environ["PATH"],
            "PROBE_DIAGNOSTIC": diagnostic,
            "TMPDIR": str(tmp_path),
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == exit_code, result.stderr
    rows = (proof / "results.tsv").read_text().splitlines()
    assert any(row.startswith("example\t2\t") for row in rows)
    assert any(row.startswith("pr1\t0\t") for row in rows)
