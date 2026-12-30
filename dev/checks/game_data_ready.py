"""The game with its data, for every script that cannot do without them.

``game_data`` is made from the ROM of the cartridge and is no part of the repository.  A script that brings this module in ends
as one that has left out all of its work when they are not there, or were made by another ``rom_import.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

import audit_result
import game_folder  # the folders on the path
import run_game

try:
    run_game._validate_game_data_pack(run_game._assets.default_asset_dir())
except (run_game.DataNotMade, run_game.DataOutdated) as why:
    without = audit_result.LocalFileMissing("game/game_data", f"python play.py PATH, with the place of your own {audit_result.ROM_NAME!r}")
    print(why)
    raise SystemExit(audit_result.finish(Path(sys.argv[0]).stem, "", (audit_result.left_out("everything", without),), ()))
