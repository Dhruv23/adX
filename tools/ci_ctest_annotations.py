"""Turn a ctest log into GitHub annotations.

GitHub keeps at most 10 error and 10 warning annotations per step, so one line per
annotation loses the Catch2 expansions behind the first few failures. Here each failed
test is one error, and each FAILED: block (expression, expansion, INFO) is one warning
with its lines joined.

    python tools/ci_ctest_annotations.py ctest.log "mac ctest"
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_LIMIT = 10
_WIDTH = 1500


def _escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")


def main(argv: list[str]) -> int:
    log = Path(argv[1]).read_text(encoding="utf-8", errors="replace").splitlines()
    title = argv[2] if len(argv) > 2 else "ctest"

    failed = [line.strip() for line in log if re.search(r"\*\*\*(Failed|Timeout|Exception)", line)]
    if failed:
        summary = "\n".join(failed)
        print(f"::error title={title}::{_escape(summary[:_WIDTH])}")

    blocks: list[str] = []
    for i, line in enumerate(log):
        if "FAILED:" not in line:
            continue
        # Catch2 prints the test case name between two dashed rules above the failure.
        name = ""
        for k in range(i - 1, max(0, i - 40), -1):
            if log[k].startswith("----"):
                name = log[k - 1].strip()
                break
        end = i + 1
        while end < len(log) and end - i <= 12 and log[end].strip() and "----" not in log[end]:
            end += 1
        blocks.append("\n".join([name, *log[i:end]]))
    for block in blocks[:_LIMIT]:
        print(f"::warning title={title} detail::{_escape(block[:_WIDTH])}")
    if len(blocks) > _LIMIT:
        hidden = len(blocks) - _LIMIT
        print(f"::warning title={title} detail::{hidden} more FAILED blocks not shown")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
