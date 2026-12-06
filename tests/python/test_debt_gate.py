"""debt_gate_fires (phase_21.md 4): an xfail or an unconditional skip names an open
STATE.md id. The gate fails on planted ones and passes on the tree."""

from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LINT = ROOT / "tools" / "lint.py"

STATE = """# State

- **P9-1** · Something still wrong. Fixed when: it is not.
- **P9-2** · **Fixed in Phase 10** · Was wrong once.
"""

PLANTED = """import pytest


@pytest.mark.XF(reason="flaky")
def test_a() -> None: ...


@pytest.mark.XF(reason="STATE.md P9-2")
def test_b() -> None: ...


@pytest.mark.XF(reason="STATE.md P9-1")
def test_c() -> None: ...


@pytest.mark.SK(reason="later")
def test_d() -> None: ...


def test_e() -> None:
    if not pathlib.Path("x").exists():
        pytest.skip(reason="no x here")
""".replace("XF", "xfail").replace("SK", "skip")  # spelled so the gate skips this file


def lint_debt(*extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(LINT), "debt", *extra],
        capture_output=True,
        text=True,
        check=False,
        cwd=ROOT,
    )


def test_debt_gate_fires(tmp_path: pathlib.Path) -> None:
    (tmp_path / "STATE.md").write_text(STATE, encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_planted.py").write_text(PLANTED, encoding="utf-8")
    result = lint_debt("--root", str(tests), "--state", str(tmp_path / "STATE.md"))
    assert result.returncode != 0
    lines = [line for line in result.stderr.splitlines() if ".py:" in line]
    flagged = sorted(int(line.rsplit(":", 2)[1]) for line in lines)
    # test_a (no id), test_b (closed id), test_d (no id); test_c names an open id and
    # test_e's skip is under a condition.
    assert flagged == [4, 8, 16], result.stderr


def test_debt_gate_passes_on_tree() -> None:
    result = lint_debt()
    assert result.returncode == 0, result.stderr
