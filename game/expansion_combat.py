"""What the expansion adds to the single combat of ``0x08046AD8``: two people who are stronger than their martial, and the words of the winner.

The combats of the title have a mode of their own beside those of the cartridge; ``expansion_duels`` puts them together.
"""

from __future__ import annotations

from ..data import expansion_data
from ..data.rom_rng import rng
from . import commands as c
from .commands import GameState

TITLE = 3  # the mode; the cartridge has 0 on the map and 2 in the tournament
_HUANG_ZHONG, _LI_KUI = 22, 361  # their keys at +0x14 of the profile


def strength_o6_2ee4(state: GameState, officer: int, strength: int, wounded_martial: int) -> int:
    """The strength of a fighter: above sixty age makes the one stronger, the other needs no weapon. Everybody else keeps what he has."""
    key = c.gba_profile_value_080082ac(state, officer)
    if key == _LI_KUI:
        return wounded_martial + 15
    if key != _HUANG_ZHONG:
        return strength
    martial, years = c.gba_officer_effective_martial_08006af4(state, officer), min(100, c._gba_age_08008a30(state, officer)) - 60
    return martial + years // 5 + 1 if years > 0 else martial


def winner_o6_2e22(state: GameState, winner: int, loser: int) -> int:
    """The message of the winner of a combat of the title, 15.15 of the Power-Up Kit; to his child or his parent it may be 15.16 or 15.17."""
    key, parent = c.gba_profile_value_080082ac, c._gba_parent_key_080082d0
    if parent(state, loser) == key(state, winner) and rng.chance(30):
        return expansion_data.WINNERS + 1
    if parent(state, winner) == key(state, loser) and rng.chance(20):
        return expansion_data.WINNERS + 2
    return expansion_data.WINNERS
