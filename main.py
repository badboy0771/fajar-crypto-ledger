"""Sandbox doorway for the Fajar Crypto Ledger entry.

The grader runs this file offline (program/v1, Python 3.13, no
secrets, no network) and expects exactly one artefact back:
PREDICTED.json, the bind receipt that ties this repository to the
live predicted.gg agent racing under the name Fajar Crypto Ledger.
The trading itself happens in bot.py on the entrant's own machine;
in here there is nothing to decide, only a file to hand over
byte-for-byte, so the copy is deliberately literal -- no parsing,
no reformatting, no touching the receipt's signature.

MAKEFUN_BOT_DIR says where the repository was unpacked and
MAKEFUN_OUTPUT_DIR where the receipt must land; both fall back to
the harness defaults when the variables are absent.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys


def hand_over_receipt() -> int:
    """Copy PREDICTED.json from the repo root into the output folder."""
    repo_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    receipt = repo_dir / "PREDICTED.json"
    destination = output_dir / "PREDICTED.json"
    try:
        shutil.copyfile(receipt, destination)
    except OSError as problem:
        print(f"could not hand over {receipt}: {problem}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(hand_over_receipt())
