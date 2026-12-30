"""通常 and 上級: the same state and the same random numbers at both levels, beside the ROM.

``0x08070CE4`` gives the two level bits of ``0x02013500``, 0 for 通常 and 2 for 上級.  ``SITES`` are its 23 calls.
A case builds one state; its function runs on it twice, and both runs have to be the two rows of ``ROM_PAIRS``: result,
sentences, every changed byte and the seed of the random numbers.  The third entry of a row names every byte that is
different between the two ends, without the level itself.  The rows were recorded: the ROM's own function ran in an
emulated ARM7 (Unicorn) on the same memory with the same seed.  When a row was recorded, a third run of the ROM answered 2 at the
sites of the case alone and 0 at every other call; its end had to be another one than that of 通常.

Where the ROM also asks whether the ruler is a player, a case runs once for a player and once for the computer; ``same``
names the one for whom both levels have to end alike, with the seed at which they differ for the other one.
"""
from __future__ import annotations

import functools
import tempfile
import zlib
from pathlib import Path
from typing import Any, Callable, NamedTuple

import audit_result
import game_data_ready  # the folder of the game on the path, and its data there
import battle_rom_cases_audit as cases
from rotk_game.data import battle_init, battle_loop, battle_orders
from rotk_game.data.rom_rng import rng
from rotk_game.game import commands

SITES = (
    0x08005FBC, 0x0800C25C, 0x08012DF0, 0x08012EAE, 0x08013D22, 0x08013EBE, 0x080159A2, 0x08016AE8, 0x08016E0C, 0x08017B18, 0x08017EDA, 0x08018B7A,
    0x0801CB02, 0x0803404C, 0x08052FF2, 0x08053572, 0x08056980, 0x08069A5E, 0x080752E0, 0x0808A2F4, 0x080AB35C, 0x080AB4CA, 0x080ACB6A,
)
NORMAL, ADVANCED = 0, 2
PLAYER, COMPUTER = "player", "computer"


class End(NamedTuple):
    """What one run leaves."""

    value: Any
    told: int  # zlib.crc32 of the sentences the player has read (``words``)
    changes: str


class Pair(NamedTuple):
    seed: int
    normal: End
    advanced: End
    apart: str


class Case(NamedTuple):
    address: int
    sites: tuple[int, ...]
    build: Callable[[], Any]
    same: bool


CASES: dict[str, Case] = {}


def pair(address: int, *sites: int, same: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """The function below the mark builds ``(fixture, function, arguments)``; ``address`` is the ROM's function.

    ``same`` None: the ROM asks for nothing but the level.  Else the function takes the kind of the ruler; ``""``: both kinds differ.
    """
    def keep(build: Callable[..., Any]) -> Callable[..., Any]:
        if same is None:
            CASES[build.__name__] = Case(address, sites, build, False)
        else:
            for ruler in (PLAYER, COMPUTER):
                CASES[f"{build.__name__}_{ruler}"] = Case(address, sites, functools.partial(build, ruler), ruler == same)
        return build
    return keep


# ---- states ---------------------------------------------------------------------------------------------------------
# Bytes and halves of a city (0x02018588); the soldiers are hundreds, "buying" and "selling" the food for one gold.
STORES = {
    "people": (0x10, 2), "gold": (0x12, 2), "food": (0x14, 2), "soldiers": (0x16, 2), "loyalty": (0x1E, 1), "training": (0x20, 1),
    "selling": (0x2C, 1), "buying": (0x2D, 1), "food_wanted": (0x4C, 2), "food_offered": (0x4E, 2),
}


def played(state: Any, force: int, ruler: str) -> None:
    state.write(0x0201351D + force, bytes((ruler == PLAYER,)))


def country(city: int, force: int, ruler: str = COMPUTER, **stores: int) -> Any:
    """``force`` plans its month (``0x0800FF0C``, ``0x08015E20``) and comes to ``city``; a player has given the city away (委任)."""
    fx = cases.campaign(city, force)
    played(fx.state, force, ruler)
    for name, value in stores.items():
        offset, size = STORES[name]
        if size == 1:
            commands._gba_set_city_field(fx.state, city, offset, value)
        else:
            commands._gba_set_city_field(fx.state, city, offset, value)
    if ruler == PLAYER:
        commands._gba_set_city_flags56_080aa558(fx.state, city, 0x0800)
    fx.state.gba_byte_020106a0 = 0
    commands._gba_rebuild_force_summary_08061b4c(fx.state)
    commands._gba_planner_0800ff0c(fx.state)
    if ruler == COMPUTER:
        commands._gba_profile_prefix_08015e20(fx.state)
    commands._gba_store_current_city_020101b8(fx.state, city)
    return fx


def idle_officers(state: Any, city: int) -> int:
    """``0x0800DC88``: the officers of the city who are free, in the list ``0x020106A8``."""
    return commands._gba_city_candidate_builder_0800dc88(state, city, 0xFF, 0x10, 0xFF, 1)


def done(function: Callable[..., Any], *result: str) -> Callable[..., Any]:
    """Several functions report a result by name."""
    def run(state: Any, *args: Any) -> Any:
        detail = function(state, *args)
        return int(detail[result[0]]) if result else None
    return run


# ---- the month ------------------------------------------------------------------------------------------------------
@pair(0x08005F6C, 0x08005FBC, same=COMPUTER)
def tribe_raids(ruler: str) -> Any:
    """The tribe 0x15 hates the ruler of the city."""
    fx = country(23, 7, ruler)
    commands._gba_store_relation_08060bfc(fx.state, 0x15, 7, 90)

    def raid(state: Any, tribe: int, owner: int, city: int) -> None:  # with 0x080061DC, which tells it
        commands._gba_tribe_plunders_08005f6c(state, tribe, commands._gba_tribe_name_0200e080(state, tribe), owner, city)

    return fx, raid, (0x15, 7, 23)


@pair(0x0800C244, 0x0800C25C)
def mole_chance() -> Any:
    return country(23, 7), commands._gba_mole_chance_0800c244, (26,)


@pair(0x0800C244, 0x0800C25C)
def mole_chance_beside_another_mole() -> Any:
    """Every other officer of his city is a mole of his own ruler; ``0x0800C296`` never looks at them."""
    fx = country(23, 7)
    place, ruler = bytes(fx.state.get_officer(26).gba_runtime_a_raw_record)[9:11]
    for officer in fx.state.officers:
        record = bytes(officer.gba_runtime_a_raw_record)
        if record[9] == place and officer.id != 26:
            commands._gba_unit_put(fx.state, officer.id, 0x01, ruler, 1)
            commands._gba_unit_put(fx.state, officer.id, 0x08, 0x0008, 2)
    return fx, commands._gba_mole_chance_0800c244, (26,)


def _posts(target: int, counsellor: int, governor: int) -> Any:
    """The halves +0x0C and +0x0E of the target's city; a chance that also tells 80 % from 79 % and 81 % at 通常."""
    fx = country(23, 7)
    city = bytes(fx.state.get_officer(target).gba_runtime_a_raw_record)[9]
    commands._gba_set_city_field(fx.state, city, 0x0C, counsellor)
    commands._gba_set_city_field(fx.state, city, 0x0E, governor)
    return fx, commands._gba_mole_chance_0800c244, (target,)


@pair(0x0800C244, 0x0800C25C)
def mole_chance_by_wits() -> Any:
    """The wits of the officer in +0x0C decide."""
    return _posts(50, 73, 35)


@pair(0x0800C244, 0x0800C25C)
def mole_chance_by_politics() -> Any:
    """The politics of the officer in +0x0E decide."""
    return _posts(25, 7, 25)


@pair(0x080699F8, 0x08069A5E)
def tribes_drift() -> Any:
    """The tribes 0x15..0x18 grow more hostile (above 0x31 their raids are the worst); ``0x0200E278`` +0x06 says which of them there are."""
    fx = country(23, 7)
    for slot in (0, 2):
        fx.state.write(0x0200E278 + slot * 0x18 + 6, b"\x01")
    for tribe in (0x15, 0x17):
        for force in range(0x15):
            commands._gba_store_relation_08060bfc(fx.state, tribe, force, 90 + force % 11)
    return fx, done(commands._gba_special_relation_080699f8), ()


@pair(0x0801C9F8, 0x0801CB02, same=PLAYER)
def training_goes_on(ruler: str) -> Any:
    """The officer 0xB6 has begun to drill the soldiers of the city."""
    fx = country(23, 7, ruler, soldiers=60, training=30)
    commands._gba_sanzoku_task_08017ac4(fx.state, 23, idle_officers(fx.state, 23))

    def train(state: Any, city: int, *officers: int) -> Any:  # the text it returns
        return commands._gba_train_month_0801c9f8(state, city, list(officers)) or None

    return fx, train, (23, 0xB6)


# ---- the reports of a city ------------------------------------------------------------------------------------------
@pair(0x080AB27C, 0x080AB35C, same="")
def gold_of_a_year(ruler: str) -> Any:
    return country(23, 7, ruler), commands.gba_city_report_metric_a_calculator_080ab27c, (23,)


@pair(0x080AB43C, 0x080AB4CA, same="")
def food_of_a_year(ruler: str) -> Any:
    return country(23, 7, ruler), commands.gba_city_report_metric_b_calculator_080ab43c, (23,)


@pair(0x080ACAEC, 0x080ACB6A, same=COMPUTER)
def attack_strength(ruler: str) -> Any:
    return country(23, 7, ruler, soldiers=20), commands.gba_city_attack_strength_080acaec, (23, 3)


# ---- the plans of the computer --------------------------------------------------------------------------------------
@pair(0x08012B74, 0x08012DF0)
def city_transfer() -> Any:
    return country(8, 0), commands._gba_city_transfer_08012b74, ()


@pair(0x08012EA4, 0x08012EAE)
def raise_supplies() -> Any:
    return country(8, 0, gold=100, food=200), commands._gba_raise_supplies_08012ea4, (8,)


def attack(src: int, force: int, foe: int, ruler: str, **stores: int) -> Any:
    """``force`` looks from ``src`` at a city of the ruler ``foe``."""
    fx = country(src, force, **stores)
    played(fx.state, foe, ruler)
    return fx


@pair(0x08013C30, 0x08013D22, same=COMPUTER)
def attack_need(ruler: str) -> Any:
    return attack(22, 1, 7, ruler), commands._gba_attack_need_08013c30, (22, 23)


@pair(0x08013C30, 0x08013EBE, same=COMPUTER)
def lowest_attack_need(ruler: str) -> Any:
    """rand(100) + 50 is more than the defence asks for."""
    return attack(23, 7, 1, ruler), commands._gba_attack_need_08013c30, (23, 22)


@pair(0x08015694, 0x080159A2, same=COMPUTER)
def attack_score(ruler: str) -> Any:
    return attack(26, 7, 2, ruler, soldiers=400), commands._gba_attack_score_08015694, (26, 36, 10)


@pair(0x08016AD0, 0x08016AE8)
def buys_food() -> Any:
    fx = country(23, 7, gold=2000, food=300, buying=4, food_offered=9000)
    commands._gba_set_city_flags56_080aa558(fx.state, 23, 0x1000)
    return fx, commands._gba_food_branch_08016ad0, (23, 186, 1000)


@pair(0x08016DF4, 0x08016E0C)
def sells_food() -> Any:
    fx = country(23, 7, gold=100, food=5000, selling=4, food_wanted=9000)
    commands._gba_set_city_flags56_080aa558(fx.state, 23, 0x2000)
    return fx, commands._gba_grain_sale_08016df4, (23, 186, 1000)


@pair(0x08017AC4, 0x08017B18, same=PLAYER)
def training(ruler: str) -> Any:
    fx = country(23, 7, ruler, soldiers=4, training=60)
    return fx, commands._gba_sanzoku_task_08017ac4, (23, idle_officers(fx.state, 23))


@pair(0x08017D30, 0x08017EDA, same=PLAYER)
def food_for_the_people(ruler: str) -> Any:
    fx = country(23, 7, ruler, loyalty=40, food=20000)
    return fx, commands._gba_food_loyalty_08017d30, (23, idle_officers(fx.state, 23))


@pair(0x08018798, 0x08018B7A, same=PLAYER)
def raises_soldiers(ruler: str) -> Any:
    fx = country(32, 2, ruler, people=30000, gold=4000, food=5000, soldiers=50, loyalty=100, training=80)
    return fx, commands._gba_city_planner_08018798, ()


# ---- the battle -----------------------------------------------------------------------------------------------------
@pair(0x08034028, 0x0803404C, same=COMPUTER)
def confusion_ends(ruler: str) -> Any:
    fx = cases.field(human=(1,) if ruler == PLAYER else ())
    battle_init.put_status_0805c21c(fx.state, 187, 0x0800, True)
    return fx, battle_loop.recovers_08034028, (187,)


@pair(0x08053094, 0x08052FF2, same=COMPUTER)
def confuse(ruler: str) -> Any:
    """The player is the one who is to be confused."""
    return cases.field(human=(1,) if ruler == PLAYER else ()), battle_orders.confuse_08053094, (30, 187)


@pair(0x08053610, 0x08053572, same="")
def friendly_fire(ruler: str) -> Any:
    """The player is the one who tries it."""
    fx = cases.wits(80, 1, army=3)
    cases.players(fx, (0,) if ruler == PLAYER else ())
    return fx, battle_orders.friendly_fire_08053610, (30, 187)


@pair(0x08056858, 0x08056980, same=COMPUTER)
def false_report(ruler: str) -> Any:
    """The player is the one who tries it; 99 against a doubt of 60, or 76 at 上級."""
    fx = cases.wits(99, 1, army=3)
    cases.players(fx, (0,) if ruler == PLAYER else ())
    cases.change_mode(fx, 16, 4)
    return fx, battle_orders.false_report_08056858, (30, 16)


# ---- two pages ------------------------------------------------------------------------------------------------------
@pair(0x0808A084, 0x0808A2F4)
def settings_page() -> Any:
    """The words of the four settings on the last page before a new game."""
    fx = cases.campaign()

    def page(state: Any) -> tuple[str, ...]:
        from rotk_game.game import new_game

        state.gba_option_bytes_0201c190, state.gba_byte_0201c189 = bytes(4), 0
        asked = []
        with commands.gba_player_console(lambda detail: asked.append(detail) or 1):
            new_game._agrees_0808a084(new_game._Setup(state))
        return tuple(line.split(":")[-1] for line in asked[0]["page_lines"][-4:])

    return fx, page, ()


PAGES: dict[str, bytes] = {}  # what saved_game writes beside the memory


@pair(0x08075214, 0x080752E0)
def saved_game() -> Any:
    """Byte 6 of the 16 that name the saved game, the result; "pages" are all bytes in front of their sum at 0xAFF4."""
    from rotk_game.data import cartridge_save

    fx = cases.campaign()
    fx.state.gba_word_020106a4 = 0x4000

    def save(state: Any) -> str:
        with tempfile.TemporaryDirectory() as folder:
            chip = cartridge_save.Cartridge(Path(folder) / "chip.sav")
            cartridge_save.insert(chip)
            try:
                failed = cartridge_save.collect_08075214(state)
            finally:
                cartridge_save.insert(None)
        if failed is not None:
            raise failed
        PAGES["pages"] = chip.read(0, 0, 0xAFF4)
        return PAGES["pages"][:0x10].hex()

    return fx, save, ()


# ---- both runs ------------------------------------------------------------------------------------------------------
def at_level(state: Any, level: int) -> None:
    """``0x08070D0C``, flag bit 0 and the message speed 3 (``0x02013504``) of a new game: a wait for a sentence draws numbers."""
    state.write(0x02013504, b"\x03")
    state.runtime_flags_02013500 = state.runtime_flags_02013500 & ~0x600000 | level << 21 | 1


def run(name: str, level: int, seed: int) -> tuple[End, dict[str, bytes]]:
    """One run of a case, and the memory it leaves."""
    fx, function, args = CASES[name].build()
    at_level(fx.state, level)
    rng.set_seed32(seed)
    fx.state.gba_month_lines_08062ea0 = []
    PAGES.clear()
    before = cases.memory(fx)
    value = function(fx.state, *args)
    after = cases.memory(fx)
    end = End(value, zlib.crc32(cases.words(fx.state).encode()), cases.fixture._memory_changes(before, after))
    return end, after | PAGES


def apart(normal: dict[str, bytes], advanced: dict[str, bytes]) -> str:
    """The bytes that are different after 上級, without the two bits of the level."""
    level = bytearray(normal["global"])
    level[2] = level[2] & ~0x60 | advanced["global"][2] & 0x60
    return cases.fixture._memory_changes({**normal, "global": bytes(level)}, advanced)


def check(name: str) -> int:
    """Both runs of one case against the ROM's; the number of comparisons."""
    where, same = CASES[name].address, CASES[name].same
    row = ROM_PAIRS[name]
    ends = []
    for level, rom in ((NORMAL, row.normal), (ADVANCED, row.advanced)):
        end, memory = run(name, level, row.seed)
        for field in End._fields:
            mine, theirs = getattr(end, field), getattr(rom, field)
            if mine != theirs:
                raise AssertionError(f"{name} 0x{where:08X} level {level}, {field}: Python {mine!r}, the ROM {theirs!r}")
        ends.append(memory)
    difference = apart(*ends)
    if difference != row.apart:
        raise AssertionError(f"{name} 0x{where:08X}: the levels leave {difference!r} apart, the ROM {row.apart!r}")
    if (row.normal == row.advanced and not row.apart) != same:
        raise AssertionError(f"{name} 0x{where:08X}: the level has to change {'nothing' if same else 'something'}")
    return 2 * len(End._fields) + 2


ROM_PAIRS: dict[str, Pair] = {
    "tribe_raids_player": Pair(
        1,
        End(None, 0x24F7497C,
            "city23+10=93 city23+12=60188421 city23+19=39253B2D city23+1E=38 seed+00=7F609C6C"),
        End(None, 0x24F7497C,
            "city23+10=93 city23+12=CE13121B city23+19=2E1E3024 city23+1E=2D seed+00=7F609C6C"),
        "city23+12=CE13121B city23+19=2E1E3024 city23+1E=2D",
    ),
    "tribe_raids_computer": Pair(
        1,
        End(None, 0x7A2E029C,
            "city23+10=93 city23+12=60188421 city23+19=39253B2D city23+1E=38 seed+00=7F609C6C"),
        End(None, 0x7A2E029C,
            "city23+10=93 city23+12=60188421 city23+19=39253B2D city23+1E=38 seed+00=7F609C6C"),
        "",
    ),
    "mole_chance": Pair(
        1,
        End(66, 0x00000000,
            ""),
        End(38, 0x00000000,
            ""),
        "",
    ),
    "mole_chance_by_wits": Pair(
        1,
        End(42, 0x00000000,
            ""),
        End(17, 0x00000000,
            ""),
        "",
    ),
    "mole_chance_by_politics": Pair(
        1,
        End(54, 0x00000000,
            ""),
        End(33, 0x00000000,
            ""),
        "",
    ),
    "mole_chance_beside_another_mole": Pair(
        1,
        End(66, 0x00000000,
            ""),
        End(38, 0x00000000,
            ""),
        "",
    ),
    "tribes_drift": Pair(
        1,
        End(None, 0x00000000,
            "force21+0E=5C5D5D6061626264 force22+0F=2A292B force22+14=292B force23+0E=5B5E5D5F60616364 "
            "force24+0E=2B2A2B292A force24+15=23 seed+00=E19259EF"),
        End(None, 0x00000000,
            "force21+0E=5E5F5F6263646464 force22+0E=2A2C2B2D2A2A2B2D force23+0E=5D605F6162636464 "
            "force24+0E=2D2C2D2B2C2A2A25 seed+00=E19259EF"),
        "force21+0E=5E5F5F62636464 force22+0E=2A2C2B2D2A2A2B2D force23+0E=5D605F61626364 "
        "force24+0E=2D2C2D2B2C2A2A25",
    ),
    "training_goes_on_player": Pair(
        1,
        End(None, 0x00000000,
            "a182+11=00 b182+03=FF00 city23+1F=2620 city23+58=00"),
        End(None, 0x00000000,
            "a182+11=00 b182+03=FF00 city23+1F=2620 city23+58=00"),
        "",
    ),
    "training_goes_on_computer": Pair(
        1,
        End(None, 0x00000000,
            "b182+04=CB city23+1F=2620"),
        End(None, 0x00000000,
            "b182+04=CB city23+1F=2722"),
        "city23+1F=2722",
    ),
    "gold_of_a_year_player": Pair(
        1,
        End(6411, 0x00000000,
            ""),
        End(4274, 0x00000000,
            ""),
        "",
    ),
    "gold_of_a_year_computer": Pair(
        1,
        End(5343, 0x00000000,
            ""),
        End(6411, 0x00000000,
            ""),
        "",
    ),
    "food_of_a_year_player": Pair(
        1,
        End(4924, 0x00000000,
            ""),
        End(3283, 0x00000000,
            ""),
        "",
    ),
    "food_of_a_year_computer": Pair(
        1,
        End(4104, 0x00000000,
            ""),
        End(4924, 0x00000000,
            ""),
        "",
    ),
    "attack_strength_player": Pair(
        1,
        End(8, 0x00000000,
            ""),
        End(17, 0x00000000,
            ""),
        "",
    ),
    "attack_strength_computer": Pair(
        1,
        End(8, 0x00000000,
            ""),
        End(8, 0x00000000,
            ""),
        "",
    ),
    "city_transfer": Pair(
        1,
        End(None, 0x00000000,
            "a18+11=40 a28+11=40 a97+11=40 a140+11=40 city11+12=11120D1B67 city11+22=18 city11+26=4A "
            "city12+12=3714442F56 city12+22=00 city12+24=00 city12+26=00 city16+12=1E14961974 city16+1F=3348 "
            "city16+22=74 city16+24=28 city16+26=74 city17+12=7B11BC city17+16=5F city17+1F=32 "
            "city18+12=3D1309245E city18+22=00 city18+24=00 city18+26=00 city20+12=BA13181577 city20+1F=36 "
            "city20+22=32 city20+24=50 city20+26=5A seed+00=A67EC641"),
        End(None, 0x00000000,
            "city11+12=11120D1B67 city11+22=18 city11+26=4A city12+12=3714442F56 city12+22=00 city12+24=00 "
            "city12+26=00 city16+12=1E14961974 city16+1F=3348 city16+22=74 city16+24=28 city16+26=74 "
            "city17+12=7B11BC city17+16=5F city17+1F=32 city18+12=3D1309245E city18+22=00 city18+24=00 "
            "city18+26=00 city20+12=BA13181577 city20+1F=36 city20+22=32 city20+24=50 city20+26=5A "
            "seed+00=A67EC641"),
        "a18+11=00 a28+11=00 a97+11=00 a140+11=00",
    ),
    "raise_supplies": Pair(
        1,
        End(0, 0x00000000,
            ""),
        End(1, 0x00000000,
            "city8+12=891252032101 city8+1F=33 city8+22=1501A0 city8+26=2101 city9+12=FE10 city9+22=03 "
            "city9+24=00 city10+12=C710 city10+16=5B city10+22=00 city10+24=00 city10+26=5B city12+12=0618A82F63 "
            "city12+22=00 city12+24=00 city12+26=00 city18+12=1216EA2469 city18+22=00 city18+24=00 city18+26=16 "
            "city19+12=FA0A city19+16=30 city19+22=00 city19+26=1C"),
        "city8+12=891252032101 city8+1F=33 city8+22=1501A0 city8+26=2101 city9+12=FE10 city9+22=03 "
        "city9+24=00 city10+12=C710 city10+16=5B city10+22=00 city10+24=00 city10+26=5B city12+12=0618A82F63 "
        "city12+22=00 city12+24=00 city12+26=00 city18+12=1216EA2469 city18+22=00 city18+24=00 city18+26=16 "
        "city19+12=FA0A city19+16=30 city19+22=00 city19+26=1C",
    ),
    "attack_need_player": Pair(
        1,
        End(114, 0x00000000,
            "seed+00=A67EC641"),
        End(364, 0x00000000,
            "seed+00=A67EC641"),
        "",
    ),
    "attack_need_computer": Pair(
        1,
        End(228, 0x00000000,
            "seed+00=A67EC641"),
        End(228, 0x00000000,
            "seed+00=A67EC641"),
        "",
    ),
    "lowest_attack_need_player": Pair(
        1,
        End(44, 0x00000000,
            "seed+00=A67EC641"),
        End(88, 0x00000000,
            "seed+00=A67EC641"),
        "",
    ),
    "lowest_attack_need_computer": Pair(
        1,
        End(88, 0x00000000,
            "seed+00=A67EC641"),
        End(88, 0x00000000,
            "seed+00=A67EC641"),
        "",
    ),
    "attack_score_player": Pair(
        1,
        End(114, 0x00000000,
            ""),
        End(123, 0x00000000,
            ""),
        "",
    ),
    "attack_score_computer": Pair(
        1,
        End(57, 0x00000000,
            ""),
        End(57, 0x00000000,
            ""),
        "",
    ),
    "buys_food": Pair(
        1,
        End(1, 0x00000000,
            "a186+11=41 city23+12=B202A415 city23+4E=B00E"),
        End(1, 0x00000000,
            "a186+11=41 city23+12=43052418 city23+4E=300C"),
        "city23+12=43052418 city23+4E=300C",
    ),
    "sells_food": Pair(
        1,
        End(1, 0x00000000,
            "a186+11=41 city23+12=D502C409 city23+4C=6419"),
        End(1, 0x00000000,
            "a186+11=41 city23+12=7901C409 city23+4C=6419"),
        "city23+12=7901",
    ),
    "training_player": Pair(
        1,
        End(1, 0x00000000,
            "a182+11=50 b182+03=F066 city23+58=02"),
        End(1, 0x00000000,
            "a182+11=50 b182+03=F066 city23+58=02"),
        "",
    ),
    "training_computer": Pair(
        1,
        End(1, 0x00000000,
            "a182+11=50 b182+03=F066 city23+58=02"),
        End(1, 0x00000000,
            "a182+11=50 b182+03=F044 city23+58=02"),
        "b182+04=44",
    ),
    "food_for_the_people_player": Pair(
        1,
        End(1, 0x00000000,
            "a182+11=40 city23+14=384A city23+1E=2A"),
        End(1, 0x00000000,
            "a182+11=40 city23+14=384A city23+1E=2A"),
        "",
    ),
    "food_for_the_people_computer": Pair(
        1,
        End(1, 0x00000000,
            "a182+11=40 city23+14=384A city23+1E=2A"),
        End(1, 0x00000000,
            "a182+11=40 city23+14=384A city23+1E=2D"),
        "city23+1E=2D",
    ),
    "raises_soldiers_player": Pair(
        1,
        End(None, 0x00000000,
            "a35+11=40 a46+11=50 a50+11=50 a73+11=50 a119+11=50 a135+11=50 a200+11=50 b35+03=3F b46+03=1033 "
            "b50+03=3033 b73+03=0033 b103+03=1F b119+03=0033 b135+03=2033 b200+03=2033 city32+10=CC749906A00F96 "
            "city32+1E=5E2022 city32+32=BD city32+34=54010B020301770049002E0067008700C80023003200 city32+57=0C02 "
            "force2+0C=81 seed+00=8A227C23"),
        End(None, 0x00000000,
            "a35+11=40 a46+11=50 a50+11=50 a73+11=50 a119+11=50 a135+11=50 a200+11=50 b35+03=3F b46+03=1033 "
            "b50+03=3033 b73+03=0033 b103+03=1F b119+03=0033 b135+03=2033 b200+03=2033 city32+10=CC749906A00F96 "
            "city32+1E=5E2022 city32+32=BD city32+34=54010B020301770049002E0067008700C80023003200 city32+57=0C02 "
            "force2+0C=81 seed+00=8A227C23"),
        "",
    ),
    "raises_soldiers_computer": Pair(
        1,
        End(None, 0x00000000,
            "a35+11=40 a46+11=50 a50+11=50 a73+11=50 a119+11=50 a135+11=50 a200+11=50 b35+03=3F b46+03=1088 "
            "b50+03=3088 b73+03=0088 b103+03=1F b119+03=0088 b135+03=2088 b200+03=2088 city32+10=CC749906A00F96 "
            "city32+1E=5E2022 city32+32=BD city32+34=54010B020301770049002E0067008700C80023003200 city32+57=0402 "
            "force2+0C=81 seed+00=8A227C23"),
        End(None, 0x00000000,
            "a35+11=40 a46+11=50 a50+11=50 a73+11=50 a119+11=50 a135+11=50 a200+11=50 b35+03=3F b46+03=1066 "
            "b50+03=3066 b73+03=0066 b103+03=1F b119+03=0066 b135+03=2066 b200+03=2066 city32+10=8374BF03C60CDF "
            "city32+1E=591A1B city32+32=BD city32+34=54010B020301770049002E0067008700C80023003200 city32+57=0402 "
            "force2+0C=CA seed+00=8A227C23"),
        "b46+04=66 b50+04=66 b73+04=66 b119+04=66 b135+04=66 b200+04=66 city32+10=83 city32+12=BF03C60CDF "
        "city32+1E=591A1B force2+0C=CA",
    ),
    "confusion_ends_player": Pair(
        8,
        End(1, 0x00000000,
            "seed+00=A1A3320E"),
        End(0, 0x00000000,
            "seed+00=A1A3320E"),
        "",
    ),
    "confusion_ends_computer": Pair(
        8,
        End(1, 0x00000000,
            "seed+00=A1A3320E"),
        End(1, 0x00000000,
            "seed+00=A1A3320E"),
        "",
    ),
    "confuse_player": Pair(
        1,
        End(0, 0x0BDCD794,
            "b30+07=01 b30+16=00 b30+1A=EA seed+00=C75D5601"),
        End(0, 0xB94E58C7,
            "b30+07=03 b30+16=00 b30+1A=EA b187+15=62 b187+1B=0C seed+00=C75D5601"),
        "b30+07=03 b187+15=62 b187+1B=0C",
    ),
    "confuse_computer": Pair(
        1,
        End(0, 0x0BDCD794,
            "b30+07=01 b30+16=00 b30+1A=EA seed+00=C75D5601"),
        End(0, 0x0BDCD794,
            "b30+07=01 b30+16=00 b30+1A=EA seed+00=C75D5601"),
        "",
    ),
    "friendly_fire_player": Pair(
        1,
        End(0, 0x84057802,
            "b16+12=A901 b16+15=5F b30+07=03 b30+16=00 b30+1A=EA b187+12=9401 b187+15=5F seed+00=81998D29"),
        End(0, 0x0BDCD794,
            "b30+07=01 b30+16=00 b30+1A=EA seed+00=C75D5601"),
        "b16+12=BC02 b16+15=64 b30+07=01 b187+12=BC02 b187+15=64 seed+00=C75D5601",
    ),
    "friendly_fire_computer": Pair(
        11,
        End(0, 0x801EE443,
            "b16+12=5E01 b16+15=5F b30+07=03 b30+16=00 b30+1A=EA b187+12=7B01 b187+15=5F seed+00=BD958E25"),
        End(0, 0x0BDCD794,
            "b30+07=01 b30+16=00 b30+1A=EA seed+00=E1221DA8"),
        "b16+12=BC02 b16+15=64 b30+07=01 b187+12=BC02 b187+15=64 seed+00=E1221DA8",
    ),
    "false_report_player": Pair(
        11,
        End(0, 0x6ABC2164,
            "a16+11=40 a182+00=1000 b16+0A=FFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+07=05 b30+16=00 "
            "b30+1A=EA city23+0E=1000 city23+16=07 city23+1F=6464 city23+26=6B force7+0C=07 city_work+08=FFFF "
            "battle_work+EC=FFFF seed+00=12F8A2E7"),
        End(0, 0x97F7AF50,
            "b30+07=01 b30+16=00 b30+1A=EA seed+00=64B3CFBC"),
        "a16+11=48 a182+00=FFFF b16+0A=0705 b16+12=BC02646408 b16+18=03 b16+1A=0905 b30+07=01 city23+0E=FFFF "
        "city23+16=00 city23+1F=0000 city23+26=64 force7+0C=00 city_work+08=1000 battle_work+EC=1000 "
        "seed+00=64B3CFBC",
    ),
    "false_report_computer": Pair(
        11,
        End(0, 0x6ABC2164,
            "a16+11=40 a182+00=1000 b16+0A=FFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+07=05 b30+16=00 "
            "b30+1A=EA city23+0E=1000 city23+16=07 city23+1F=6464 city23+26=6B force7+0C=07 city_work+08=FFFF "
            "battle_work+EC=FFFF seed+00=12F8A2E7"),
        End(0, 0x6ABC2164,
            "a16+11=40 a182+00=1000 b16+0A=FFFF b16+12=0000000000 b16+18=00 b16+1A=8000 b30+07=05 b30+16=00 "
            "b30+1A=EA city23+0E=1000 city23+16=07 city23+1F=6464 city23+26=6B force7+0C=07 city_work+08=FFFF "
            "battle_work+EC=FFFF seed+00=12F8A2E7"),
        "",
    ),
    "settings_page": Pair(
        1,
        End(('見る', '通常', '登場する', '通常'), 0x00000000,
            ""),
        End(('見る', '通常', '登場する', '上級'), 0x00000000,
            ""),
        "",
    ),
    "saved_game": Pair(
        1,
        End('c9000a0000030097ab955c00a3600b08', 0x00000000,
            ""),
        End('c9000a0000030297ab955c00a3600b08', 0x00000000,
            ""),
        "pages+06=02 pages+60A2=40",
    ),
}


def every_call_has_a_pair() -> None:
    if set(CASES) != set(ROM_PAIRS):
        raise AssertionError(f"cases and recorded pairs do not match: {sorted(set(CASES) ^ set(ROM_PAIRS))}")
    told_apart = {site for case in CASES.values() if not case.same for site in case.sites}
    if len(SITES) != 23 or told_apart != set(SITES):
        raise AssertionError(f"calls of 0x08070CE4 without a pair: {[hex(site) for site in sorted(set(SITES) ^ told_apart)]}")


def main() -> int:
    rows = ((name, functools.partial(check, name)) for name in CASES)
    return audit_result.parts("level_pairs_audit", (("every_call_has_a_pair", every_call_has_a_pair), *rows), f"parts, {len(SITES)} calls of 0x08070CE4 in {len(CASES)} pairs")


if __name__ == "__main__":
    raise SystemExit(main())
