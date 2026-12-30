"""The block ``0x020221FC`` (0x280 bytes) of a battle: the pictures of the units, the cursor and the part of the map that is shown.

``+0x10 .. +0x160`` holds 22 entries of 0x10 bytes, one for the leader of a unit: +0x00 anchor, +0x02 packed picture, +0x04 mirror,
+0x08 number of the officer, +0x0A lit as long as the unit can act, +0x0C drawn.  ``0x02039BC0`` is the grid of the map pictures.
Nothing of it decides anything in a battle, and it is not among the 16 sections of the saved game.
Every function has the address of its ROM function in its name and takes the state and the registers of the call.
"""

from __future__ import annotations

from . import battle_records
from .battle_records import NOBODY, cell_0805a780, city_work, kind_0805ba08, low_codes, mirrored_0803f050
from .battle_terrain import gba_battle_low_code_at
from .structures import EWRAM, GameState

GBA_BATTLE_CURRENT_WORK_OCCUPANCY_OFFSET = 0x16

GBA_BATTLE_UNIT_INFANTRY = 0
GBA_BATTLE_UNIT_CAVALRY = 1
GBA_BATTLE_UNIT_XBOW = 2
GBA_BATTLE_UNIT_STRONG_XBOW = 3
GBA_BATTLE_UNIT_AUTO_XBOW = 4
GBA_BATTLE_UNIT_RAM = 5
GBA_BATTLE_UNIT_CATAPULT = 6
GBA_BATTLE_UNIT_NAMES: tuple[str, ...] = ('歩兵', '騎兵', '弩兵', '強弩', '連弩', '衝車', '発石車')

# The entries of the units; the one behind the last ends every search (0x080BAF1C).
FIRST_ENTRY, SEARCH_ENTRY, ENTRY_SIZE = 0x10, 0x170, 0x10
PICTURE, MIRROR, OFFICER, LIT, DRAWN = 0x02, 0x04, 0x08, 0x0A, 0x0C
# The object of the map, 0x020223D8.
MAP_SHOWN = 0x1F4  # +0x18, 0x080D0B78
MAP_X, MAP_Y = 0x1F6, 0x1FA  # +0x1A and +0x1E, each before the halfword of the step before
MAP_MOVES, MAP_FREE = 0x200, 0x202  # +0x24 and +0x26
CELL_TILES, CELL_TILES_ABOVE = 0x204, 0x20C  # +0x28 and +0x30
CURSOR_CELL = 0x214  # +0x38 and +0x3A

GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_TABLE: tuple[int, ...] = (
    0x1000, 0x1000, 0x3000, 0x0000, 0x0000, 0x2000,
)
# An officer without a unit has the mode 0xFF; the ROM reads the halfword 0x081F945E for him.
GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_081F945E = 0x0009

TILE_MAP_SIZE, TILE_LAYER, TILE_ROW = 0x0DC0, 1760, 0x50
BRIDGE_TILES: tuple[tuple[int, int, int, int], ...] = (
    (0x4259, 0x425A, 0x425B, 0x425C),
    (0x4259, 0x425A, 0x4259, 0x425A),
    (0x4257, 0x4258, 0x4259, 0x425A),
    (0x4259, 0x4260, 0x425F, 0x4261),
    (0x425E, 0x4258, 0x4259, 0x425A),
    (0x0000, 0x0000, 0x4257, 0x4258),
)
# One castle has a bridge cell of height 0; the ROM then reads the table 0x081E3C60 at the row 0xFFFD.
BRIDGE_TILES_08263C48 = 0x259B, 0x2222, 0xFC53, 0xFFFF


def _half(raw: bytes, at: int) -> int:
    return raw[at] | raw[at + 1] << 8


def _put(raw: memoryview, at: int, value: int) -> None:
    raw[at:at + 2] = (value & 0xFFFF).to_bytes(2, 'little')


# ---- the two blocks ----
def pictures(state: GameState) -> memoryview:
    """The block ``0x020221FC`` in its place, 0x280 bytes."""
    return state.view[0x020221FC - EWRAM:0x0202247C - EWRAM]


def tile_map_02039bc0(state: GameState) -> memoryview:
    """The tile map ``0x02039BC0`` in its place; ``0x08046EAC`` lays it down with the map of the battle."""
    return state.view[0x02039BC0 - EWRAM:0x02039BC0 - EWRAM + TILE_MAP_SIZE]


# ---- is the map shown? ----
def map_shown_080d0b78(state: GameState) -> bool:
    """The halfword ``0x020223D8+0x18``; it is 0 after the start of the machine and while a battle is only calculated."""
    return _half(pictures(state), MAP_SHOWN) != 0


def show_map(state: GameState, shown: int) -> None:
    """``0x080BDB2C`` shows the map, ``0x080BDC34`` hides it."""
    _put(pictures(state), MAP_SHOWN, shown)


# ---- the entry of a unit ----
def _entry_080baf1c(raw: memoryview, officer: int) -> int | None:
    """Where the entry of the officer begins.

    ``0x080BAF1C`` writes the wanted number behind the last entry, so the search always ends; ``0x080BAF44`` tells whether
    it ended there, and then there is no entry.
    """
    _put(raw, SEARCH_ENTRY + OFFICER, officer)
    at = FIRST_ENTRY
    while _half(raw, at + OFFICER) != officer:
        at += ENTRY_SIZE
    return at if at != SEARCH_ENTRY else None


def _store_picture_080ba04c(raw: memoryview, at: int, picture: int, mirror: int) -> None:
    _put(raw, at + PICTURE, picture)
    raw[at + MIRROR:at + MIRROR + 4] = mirror.to_bytes(4, 'little')


def _colours_081f9260(state: GameState, officer: int) -> int:
    """The palette of the mode the unit belongs to."""
    mode = battle_records._commands_module()._gba_unit_mode_0805bc24(state, officer)
    if mode == 0xFF:
        return GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_081F945E
    return GBA_BATTLE_PLACEMENT_DESCRIPTOR_CLASS_OR_TABLE[mode]


def _build_080ba194(state: GameState, raw: memoryview, at: int, side: int) -> None:
    """The picture of an entry anew: men on foot and horsemen by kind and place, siege engines from their own row."""
    officer = _half(raw, at + OFFICER)
    kind = kind_0805ba08(state, officer)
    if kind <= GBA_BATTLE_UNIT_AUTO_XBOW:
        in_field = city_work(state)[0x10] != 0 and state.battle_action_gate_0200fd20 == 0 or battle_records.side_0805bd18(state, officer) != 0
        picture = (0x280 if in_field else 0x2B0) + kind * 8 | _colours_081f9260(state, officer) | (0x0C00 if side else 0x0800)
    else:
        picture = 0x2E0 + (kind - GBA_BATTLE_UNIT_RAM) * 0x20 | (0x4C00 if side else 0x4800)
    _store_picture_080ba04c(raw, at, picture, 0)


def _undrawn_080ba914(state: GameState, raw: memoryview, at: int) -> None:
    """The picture leaves the screen; the mark goes only while a battle draws (``0x080B3BD8``)."""
    if state.gba_battle_scene_mode_0201ce70 == 1:
        _put(raw, at + DRAWN, 0)


def _emptied_080ba990(raw: memoryview, at: int) -> None:
    """The entry is free; its anchor and ``+0x0E`` stay."""
    raw[at + PICTURE:at + DRAWN] = bytes(DRAWN - PICTURE)


def enter_picture_080bb178(state: GameState, officer: int) -> None:
    """The first free entry becomes the officer's; nothing when all 22 are taken."""
    raw = pictures(state)
    at = _entry_080baf1c(raw, 0)
    if at is not None:
        _put(raw, at + OFFICER, officer)
        _build_080ba194(state, raw, at, 0)


def drop_picture_080bb1e4(state: GameState, officer: int) -> None:
    raw = pictures(state)
    at = _entry_080baf1c(raw, officer)
    if at is not None:
        _undrawn_080ba914(state, raw, at)
        _emptied_080ba990(raw, at)


def drop_all_pictures_080bb4e8(state: GameState) -> None:
    """Every entry of an officer is freed."""
    raw = pictures(state)
    for at in range(FIRST_ENTRY, SEARCH_ENTRY, ENTRY_SIZE):
        if _half(raw, at + OFFICER) != 0:
            _undrawn_080ba914(state, raw, at)
            _emptied_080ba990(raw, at)


def clear_pictures_080bae44(state: GameState) -> None:
    """The end of a battle: all entries are free and the eight halfwords before them (``0x080010A0``) are 0."""
    raw = pictures(state)
    for at in range(FIRST_ENTRY, SEARCH_ENTRY, ENTRY_SIZE):
        _undrawn_080ba914(state, raw, at)
        _emptied_080ba990(raw, at)
    _put(raw, SEARCH_ENTRY + OFFICER, 0)
    raw[:FIRST_ENTRY] = bytes(FIRST_ENTRY)


def hide_picture_080bb540(state: GameState, officer: int) -> None:
    raw = pictures(state)
    at = _entry_080baf1c(raw, officer)
    if at is not None:
        _undrawn_080ba914(state, raw, at)


def drawn_080bbe48(state: GameState, officer: int) -> int:
    raw = pictures(state)
    at = _entry_080baf1c(raw, officer)
    return 0 if at is None else _half(raw, at + DRAWN)


# ---- the lights ----
def lit_080bb5f4(state: GameState, officer: int) -> int:
    raw = pictures(state)
    at = _entry_080baf1c(raw, officer)
    return 0 if at is None else _half(raw, at + LIT)


def light_080bb660(state: GameState, officer: int) -> None:
    """The unit can act; a confused or chained one stays dark (``0x080BA424``)."""
    raw = pictures(state)
    at = _entry_080baf1c(raw, officer)
    if at is not None and not battle_records.confused_0805c290(state, officer) and not battle_records.chained_0805c3f0(state, officer):
        _put(raw, at + LIT, 1)


def darken_080bb714(state: GameState, officer: int) -> bool:
    """The unit has acted; whether it has an entry."""
    raw = pictures(state)
    at = _entry_080baf1c(raw, officer)
    if at is not None:
        _put(raw, at + LIT, 0)
    return at is not None


def sum_lights_080bb7c8(state: GameState) -> None:
    """The nine bytes from ``+0x05`` on: two bits for the light of every entry, and entries 0 to 13 again behind the last one."""
    raw = pictures(state)
    lit = [_half(raw, at + LIT) != 0 for at in range(FIRST_ENTRY, SEARCH_ENTRY, ENTRY_SIZE)]
    lit += lit[:14]
    for place in range(9):
        raw[5 + place] = sum(0xC0 >> 2 * number for number in range(4) if lit[4 * place + number])


def status_080bb040(state: GameState, officer: int) -> None:
    """A confused or chained unit goes dark and shows the picture ``0x080BA2F4``."""
    raw = pictures(state)
    at = _entry_080baf1c(raw, officer)
    if at is not None:
        _put(raw, at + LIT, 0)
        _store_picture_080ba04c(raw, at, 0x2A8 + kind_0805ba08(state, officer) * 4 | _colours_081f9260(state, officer) | 0x0800, 0)


def put_status_0805c21c(state: GameState, officer: int, bit: int, on: bool) -> None:
    """``0x0805C21C`` confused 0x800, ``0x0805C2CC`` holds a chain 0x1000, ``0x0805C37C`` chained 0x2000: the mark and the picture that goes with it."""
    battle_records.mark(state, officer, bit, on)
    if on:
        status_080bb040(state, officer)
        return
    raw = pictures(state)  # 0x080BAFDC
    at = _entry_080baf1c(raw, officer)
    if at is not None:
        _build_080ba194(state, raw, at, 0)


def redraw_080bb24c(state: GameState, officer: int) -> None:
    """``0x080BA4A0``: the unit is drawn on its own cell; on a lowered bridge it has the picture ``0x080BA394`` until it leaves the bridge."""
    raw = pictures(state)
    at = _entry_080baf1c(raw, officer)
    x, y = cell_0805a780(state, officer)
    if at is not None and x != 0xFF:
        if not battle_records.siege_0805bb6c(state, officer):
            if gba_battle_low_code_at(low_codes(state), x, y) == 0x0F:
                _store_picture_080ba04c(raw, at, 0x0AA8 | _colours_081f9260(state, officer), 0x10000000 if mirrored_0803f050(state) else 0)
            elif _half(raw, at + PICTURE) & 0x3FF == 0x2A8:  # 0x080BA36C
                _build_080ba194(state, raw, at, 0)
        _put(raw, at + DRAWN, 1)


# ---- the cursor and the part of the map on the screen ----
def close_helper_080bf204(state: GameState) -> None:
    """``0x080BC254`` on the helper ``0x0202237C``, which stands in the same block: ``+0x28`` and a 1 at ``+0x2A`` go."""
    raw = pictures(state)
    _put(raw, 0x1A8, 0)
    if _half(raw, 0x1AA) == 1:
        _put(raw, 0x1AA, 0)


def hold_map_080bdebc(state: GameState) -> None:
    """``0x08035E50`` does not move the map any more."""
    raw = pictures(state)
    _put(raw, MAP_MOVES, 0)


def free_map_080bded0(state: GameState) -> None:
    raw = pictures(state)
    if _half(raw, MAP_MOVES) == 0:
        _put(raw, MAP_MOVES, 1)


def move_map_080be790(state: GameState, x: int, y: int) -> None:
    """The part of the map on the screen, from ``+0x1A``/``+0x1E`` of ``0x020223D8`` on, goes to the doubled cell.

    ``0x080BE448`` moves it by one a frame (``0x080D15FC``, ``0x080D15B4``), so the place before the last step stays behind it.
    """
    raw = pictures(state)
    if _half(raw, MAP_MOVES) == 0 or _half(raw, MAP_FREE) == 0:
        return
    for at, place, seen, last in ((MAP_X, x, 0x1E, 0x0A), (MAP_Y, y, 0x12, 4)):
        now = (_half(raw, at) ^ 0x8000) - 0x8000
        if place - 2 < now:
            wish = max(0, place - 2)
        elif now + seen <= place + 2:
            wish = min(last, place + 4 - seen)
        else:
            continue
        if wish != now:
            _put(raw, at + 2, wish - 1 if wish > now else wish + 1)
            _put(raw, at, wish)


def cursor_follows_080bf110(state: GameState, x: int, y: int) -> None:
    """The map goes to the cell and the cursor stands on it (``0x080C0CEC``)."""
    if x > 0x13 or y > 0x0A:
        raise ValueError(f'0x080C0CEC: the cell ({x}, {y}) is not on the map')
    move_map_080be790(state, x * 2, y * 2)
    raw = pictures(state)
    _put(raw, CURSOR_CELL, x)
    _put(raw, CURSOR_CELL + 2, y)


# ---- the cells ----
def screen_cell_08036444(x: int, y: int) -> tuple[int, int]:
    """Every cell has two by two tiles, and the odd columns stand one tile lower."""
    return x * 2, y * 2 + (x & 1)


def tile_08034ddc(layer: int, screen_x: int, screen_y: int) -> int:
    """Where the tile stands in the map ``0x02039BC0``."""
    return layer * TILE_LAYER + screen_y * TILE_ROW + screen_x * 2


def _take_tiles_08034e98(state: GameState, x: int, y: int) -> None:
    """The four tiles of the cell from both layers of ``0x02039BC0`` to ``0x020223D8+0x28`` and ``+0x30``.

    An odd column has its lowest row partly behind the map; what lies there is read as it is.
    """
    raw, grid = pictures(state), state.view[0x02039BC0 - EWRAM:]
    for layer, to in ((1, CELL_TILES_ABOVE), (0, CELL_TILES)):
        at = tile_08034ddc(layer, *screen_cell_08036444(x, y))
        raw[to:to + 4], raw[to + 4:to + 8] = grid[at:at + 4], grid[at + TILE_ROW:at + TILE_ROW + 4]


def _put_tiles(state: GameState, tiles: tuple[int, ...]) -> None:
    raw = pictures(state)
    for place, tile in enumerate(tiles):
        _put(raw, CELL_TILES + 2 * place, tile)


def draw_bridge_08034f94(state: GameState, x: int, y: int) -> None:
    """The picture of a lowered bridge, from the height of its cell; the lowest cell also covers the one below it."""
    grid = tile_map_02039bc0(state)
    screen_x, screen_y = screen_cell_08036444(x, y)
    at, mirrored = tile_08034ddc(0, screen_x, screen_y), mirrored_0803f050(state)
    there = _half(grid, at), _half(grid, at + 2)
    row = battle_records.height_0803eda0(state, x, y) - 3
    if row == 0:
        if 0x0236 in (there[0] & 0x03FF, there[1] & 0x03FF):
            row = 3
        elif screen_y + 2 <= 0x15:
            _put(grid, tile_08034ddc(0, screen_x + mirrored, screen_y + 2), 0x465D if mirrored else 0x425D)
    elif row == 2:
        if there[0] & 0x03FF == 0x023F:
            row = 5 if mirrored else 4
        elif there[1] & 0x03FF == 0x023F:
            row = 4 if mirrored else 5
    if row == -3:
        tiles = BRIDGE_TILES_08263C48
    elif 0 <= row < len(BRIDGE_TILES):
        tiles = BRIDGE_TILES[row]
    else:
        raise ValueError(f'0x08034FBA: a bridge of height {row + 3} at ({x}, {y})')
    if mirrored:
        tiles = tuple(tiles[place] and tiles[place] | 0x0400 for place in (1, 0, 3, 2))
    _put_tiles(state, (tiles[0] or there[0], tiles[1] or there[1], tiles[2], tiles[3]))


def _draw_fire_08035468(state: GameState) -> None:
    """The flames over the cell, others in the field than in a castle."""
    first = 0xF35C if battle_records.castle_0803f000(state) else 0xD35C
    _put_tiles(state, (first, first + 1, first + 2, first + 3))


def draw_cell_08035e50(state: GameState, x: int, y: int) -> None:
    """While the map is shown it goes to the cell, and the cell is drawn with its bridge, its unit and its fire (``0x080355B4``).

    A fire on a lake goes out under the pen when nobody stands there (``0x0803576C``), also on a cell beside the map; more is not drawn there.
    """
    if not map_shown_080d0b78(state):
        return
    unit = battle_records.occupant_0803df98(state, x, y)
    burning = battle_records.fire_0803e8ec(state, x, y)
    if burning and unit == NOBODY and battle_records.lake_0803ef78(state):
        battle_records.burn_0803e968(state, x, y, False)
        burning = False
    if x > 19 or y > 10:
        return
    move_map_080be790(state, x * 2, y * 2)
    _take_tiles_08034e98(state, x, y)
    if gba_battle_low_code_at(low_codes(state), x, y) == 0x0F:
        draw_bridge_08034f94(state, x, y)
    if unit != NOBODY:
        if battle_records.confused_0805c290(state, unit) or battle_records.chained_0805c3f0(state, unit):
            status_080bb040(state, unit)
        else:
            redraw_080bb24c(state, unit)
    if burning:
        _draw_fire_08035468(state)


def draw_unit_08035e90(state: GameState, officer: int) -> None:
    """The cell of the unit; nothing for nobody."""
    if officer != NOBODY:
        draw_cell_08035e50(state, *cell_0805a780(state, officer))
