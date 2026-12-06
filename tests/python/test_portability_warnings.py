"""Opening a project made elsewhere (phase_20.md 4.11 4 and 6)."""

from __future__ import annotations

from adx.engine_bridge import Project
from adx.missing_plugins import portability_warnings

TEXT = """[PROJECT]
ADX_VERSION=2

[CHANNEL Piano]
INSTRUMENT=gm
BANK="system:gm.dls"
OUTPUT=insert.1

[MIXER]
INSERT 1 name="Master"

[MIDI]
ROUTE Piano device="PC Keys"
"""


def project() -> Project:
    loaded, diagnostics = Project.loads(TEXT)
    assert not [d for d in diagnostics if d["severity"] == "error"], diagnostics
    return loaded


def test_gm_bank_warns_off_windows() -> None:
    assert any("GeneralUser" in w for w in portability_warnings(project(), [], "darwin"))
    assert not any("GeneralUser" in w for w in portability_warnings(project(), [], "win32"))


def test_unknown_midi_device_warns() -> None:
    assert any("'PC Keys'" in w for w in portability_warnings(project(), [], "win32"))
    assert not portability_warnings(project(), ["PC Keys"], "win32")
