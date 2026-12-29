"""External player strategy used for reproducible playthrough comparisons.

This module is intentionally separate from the computer rulers of ``commands.py``.  The COM AI
models non-player force turns; this file models an automated human player that
issues normal runtime commands for one selected force.

The game itself is the one ``run_game.py`` plays: ``NativeGame`` starts it through the ROM's start menus, gives
the answers a player would type and lets everything else run.  A war therefore leaves with the ROM's 戦争 command,
its battle is fought on the map, and the program's own units are handed over with the ROM's 委任.

The decisions fall in ``auto_player_plan``, which knows the game only through the gate ``auto_player_sight``; the class
``Keys`` presses the keys of its orders here.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from . import battle_scene
from ..game import commands, new_game, roving
from .auto_player_plan import Planner
from .auto_player_sight import Sight, city_name, force_name, human_ruler, owners
from .auto_player_values import NONE, City, Order, World
from .localization import rom_line
from ..game.play_log import shown_lines
from ..game.game_loop import (
    ANSWER_FIELDS_08019658,
    question_of,
    sure_of,
)


NO_FORCE = 0xFF


@dataclass(frozen=True)
class StrategyConfig:
    name: str = "player_fast_unify"
    difficulty: str = "normal"


@dataclass
class StrategyAction:
    kind: str
    ok: bool
    simulated_input: str
    output: str
    source_city_id: int = -1
    target_city_id: int = -1
    battle_result: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class StrategyMonth:
    month_index: int
    year: int
    month: int
    force_snapshot: str
    actions: list[StrategyAction] = field(default_factory=list)
    com_summary: str = ""
    events: list[str] = field(default_factory=list)
    events_before: list[str] = field(default_factory=list)


@dataclass
class WarStart:
    """One new attack at ``0x080930C0``, by a player or by the computer."""

    month_index: int
    force_id: int
    source_city_id: int
    target_city_id: int
    target_force_id: int


@dataclass
class BattleFought:
    """One battle from its first turn to its settlement in ``0x0808DB50``; it may last several months."""

    month_index: int
    city_id: int
    attackers: tuple[int, ...]
    defenders: tuple[int, ...]
    owner_before: int
    kind: str
    lines_from: int
    lines_to: int
    decided: bool = False
    owner_after: int = NO_FORCE

    @property
    def taken(self) -> bool:
        return self.decided and self.owner_after != self.owner_before

    def text(self, state: Any) -> str:
        sides = "、".join(force_name(state, fid) for fid in self.attackers) or "攻方"
        where = city_name(self.city_id)
        if not self.decided:
            return f"【战斗】{sides} 进攻 {where}：未分胜负，下月继续。"
        if self.taken:
            return f"【战斗】{sides} 进攻 {where}：城市归属变为 {force_name(state, self.owner_after)}。"
        return f"【战斗】{sides} 进攻 {where}：守方守住城市。"


@dataclass
class StrategyRunResult:
    strategy: str
    scenario_id: int
    selected_force_id: int
    selected_force_name: str
    difficulty: str
    seed: int
    months_run: int
    winner_force_id: int
    winner_force_name: str
    selected_won: bool
    unified_world: bool
    timeout: bool
    action_count: int
    neutral_city_count: int
    final_force_summary: str
    month_records: list[StrategyMonth]
    wars: tuple[WarStart, ...] = ()
    battles: tuple[BattleFought, ...] = ()
    diagnostics: list[dict[str, Any]] = field(default_factory=list, repr=False)

    @property
    def war_count(self) -> int:
        """Attacks the selected ruler started."""
        return sum(war.force_id == self.selected_force_id for war in self.wars)

    @property
    def battle_count(self) -> int:
        """Battles in which the selected ruler had units on one side."""
        return sum(self.selected_force_id in (*battle.attackers, *battle.defenders) for battle in self.battles)

    @property
    def cities_taken(self) -> int:
        return sum(battle.taken and battle.owner_after == self.selected_force_id for battle in self.battles)

    @property
    def cities_lost(self) -> int:
        return sum(battle.taken and battle.owner_before == self.selected_force_id for battle in self.battles)


# ---- the colours of the map -----------------------------------------------------------------------------------------
def alive_force_ids(colours: tuple[int, ...]) -> list[int]:
    return sorted({owner for owner in colours if owner >= 0})


def force_summary(state: Any, colours: tuple[int, ...]) -> str:
    parts = [f"{fid}:{force_name(state, fid)} {colours.count(fid)}城" for fid in alive_force_ids(colours)]
    if -1 in colours:
        parts.append(f"空城 {colours.count(-1)}城")
    return ", ".join(parts) if parts else "无存活势力"


# ---- the game ------------------------------------------------------------------------------------------------------
MAIN_MENU = "choice_080c6478"
MONTH_BEGINS = "month_begins_08062f38"
GAME_OVER = "redraw_0807f47e"

Reply = int | tuple[int, ...] | Callable[[dict[str, Any]], int | tuple[int, ...]]


class SelectedForceWanders(Exception):
    """The selected ruler has no city left and would go on as a wanderer: the comparison ends here."""


class NativeGame:
    """The game of ``run_game.py`` with a program in the player's place.

    ``console`` answers the questions that come up in the middle of a turn, ``answer`` and ``command`` those of the
    command menus.  While ``running`` is open, wars and battles are counted where the game starts and settles them,
    and the game stops at the beginning of every month before anything has happened in it.
    """

    play_log: Any = None  # the ``PlayLog`` that writes down what is said, asked and answered

    def __init__(self, state: Any, console: Callable[[dict[str, Any]], int | tuple[int, ...]] | None = None) -> None:
        self.state = state
        self.console = console
        self.branch = ""
        self.detail: dict[str, Any] = {}
        self.lines: list[str] = []
        self.taken = 0
        self.month_index = 0
        self.wars: list[WarStart] = []
        self.battles: list[BattleFought] = []
        self.fought: BattleFought | None = None
        self.place, self.defending = -1, False  # the city of the war the sentences speak of
        self.results: list[str] = []
        self.names: dict[int, str] = {}  # the rulers at the start of the month; one who is gone has no name in the game any more
        self.orders_done = 0
        self.prisoner_refused = False
        self.last_asked = 0
        self.repeated = 0

    # ---- start and turns
    def start(self, human_force_ids: tuple[int, ...], *, difficulty: str, history_mode: str) -> None:
        """The menus of a new game: rulers, wars of others (見ない), mode, registered officers (しない), level."""
        state = self.state
        state.set_merchant_first_month_normal_latch(True)
        rulers = list(human_force_ids)
        cells = [1, {"shijitsu": 0, "kasou": 1}[history_mode], 1, {"normal": 0, "advanced": 1}[difficulty]]

        def answer(detail: dict[str, Any]) -> int:
            branch = detail["branch"]
            if branch == "player_rulers_08088698":
                return rulers.pop(0) if rulers else len(detail["rulers_08088698"])
            if branch == "player_menu_080c6478":
                return cells.pop(0)
            if branch == "player_agrees_080b00d8":
                return 1
            raise RuntimeError(f"0x{detail['stop_addr']:08X} asked {branch}")

        with commands.gba_player_console(answer):
            if not new_game.set_up_080898a2(state):
                raise RuntimeError("0x080898A2 went back to the title")
        self._go(commands.gba_new_game_resume_08089c9c)
        if self.branch != "start_pending_080b156c":
            raise RuntimeError(f"0x08089C9C stopped at {self.branch}")
        state.gba_start_confirm_080b156c = 0
        self._go(commands.gba_new_game_resume_08089c9c)

    def resume(self) -> None:
        """Go on with the phases of the month that has begun, ``0x08062F38``, or with the command that waits."""
        if self.branch == MONTH_BEGINS:
            self._go(lambda state: commands._gba_loop_goes_on_0807f4d8(state, commands._gba_month_run_08062f38(state)))
        else:
            self._go(commands.gba_player_command_menu_resume)

    def _go(self, run: Callable[[Any], dict[str, Any]]) -> None:
        with commands.gba_player_console(self._ask, month_begins=None if self.play_log is None else self.play_log.month_begins):
            self.detail = run(self.state)
        self.branch = str(self.detail.get("branch", ""))
        self._hear(self.detail)
        if self.play_log is not None and self.branch == GAME_OVER:
            self.play_log.end(self.state)

    def answer(self, value: int | tuple[int, ...]) -> None:
        """Answer the question the game stands at and go on to the next one."""
        if self.play_log is not None:
            self.play_log.ask(self.state, question_of(self.state, self.detail), value)
        setattr(self.state, ANSWER_FIELDS_08019658[self.branch], value)
        self.resume()

    def command(self, city_id: int, cells: tuple[int, ...], answers: dict[str, Reply]) -> None:
        """Turn to a city, choose a command of its menu and answer the questions of the command."""
        if self.state.gba_strategic_com_current_city_byte_020101b8 != city_id:
            self.answer(9)
            self.answer(city_id)
        for cell in cells:
            self.answer(cell)
        asked = 0
        while self.branch not in (MAIN_MENU, MONTH_BEGINS, GAME_OVER):
            if self.branch not in answers or asked > 100:
                raise RuntimeError(f"the command {cells} stands at {self.branch} (0x{self.detail.get('stop_addr', 0):08X})")
            asked += 1
            reply = answers[self.branch]
            self.answer(reply(self.detail) if callable(reply) else reply)

    def rest(self) -> None:
        """休養: the turn is over; the other rulers and the end of the month follow."""
        self.answer(NONE)
        if self.branch == "rest_confirm_080b0138":
            self.answer(1)

    # ---- sentences
    def _hear(self, detail: dict[str, Any]) -> None:
        """Keep what the game has said since the last question, as ``game_loop`` prints it."""
        said = shown_lines(self.state, detail)
        self.lines += (rom_line(line) for line in said)
        if self.play_log is not None:
            self.play_log.hear(self.state, said)

    def _ask(self, detail: dict[str, Any]) -> int | tuple[int, ...]:
        self._hear(detail)
        if self.console is None:
            raise RuntimeError(f"a world without a player was asked 0x{detail['stop_addr']:08X}")
        asked = detail["stop_addr"]
        self.repeated = self.repeated + 1 if asked == self.last_asked else 0
        self.last_asked = asked
        if self.repeated > 500:
            raise RuntimeError(f"the answers to 0x{asked:08X} lead nowhere")
        answer = self.console(detail)
        if self.play_log is not None:
            self.play_log.ask(self.state, question_of(self.state, detail), answer)
            if (sure := sure_of(detail, answer)) is not None:
                self.play_log.ask(self.state, sure, 1)
        return answer

    def take_lines(self) -> list[str]:
        """The sentences since the last call."""
        lines, self.taken = self.lines[self.taken:], len(self.lines)
        return lines

    def take_results(self) -> list[str]:
        """One line for every battle that was settled since the last call."""
        results, self.results = self.results, []
        return results

    # ---- wars, battles, months
    @contextmanager
    def running(self) -> Iterator[None]:
        """Watch the functions through which every war, battle, order and month of the game goes."""
        watched = (
            (commands, "_gba_war_attack_080930c0", self._war),
            (battle_scene, "battle_0807f1a4", self._battle_on_the_map),
            (commands, "_gba_auto_battle_080726bc", self._computed_battle),
            (commands, "_gba_after_battle_0808db50", self._settled),
            (commands, "_gba_set_officer_bits_08007a0c", self._status_set),
            (commands, "_gba_prisoner_asked_0808c190", self._prisoner_brought),
            (commands, "_gba_ruler_asked_0808cab2", self._prisoner_brought),
            (roving, "judged_by_player_0805158c", self._prisoner_brought),
            (commands, "_gba_month_run_08062f38", self._month),
        )
        real = [getattr(module, name) for module, name, _watch in watched]
        for (module, name, watch), function in zip(watched, real, strict=True):
            setattr(module, name, _watching(watch, function))
        try:
            yield
        finally:
            for (module, name, _watch), function in zip(watched, real, strict=True):
                setattr(module, name, function)

    def _war(self, attack: Callable[..., Any], state: Any, force: int, src: int, dst: int) -> Any:
        owner = commands.gba_city_owner_force_080a8960(state, dst)
        self.wars.append(WarStart(self.month_index, force, src, dst, owner))
        self._speaks_of(dst)
        return attack(state, force, src, dst)

    def _speaks_of(self, city: int) -> None:
        owner = commands.gba_city_owner_force_080a8960(self.state, city)
        self.place, self.defending = city, owner != NO_FORCE and commands.gba_force_human_by_id_080615d0(self.state, owner) != 0

    def _battle_on_the_map(self, fight: Callable[..., Any], state: Any, word: int) -> Any:
        self._battle_begins(state, "map", goes_on=word == 0x7000)
        return fight(state, word)

    def _computed_battle(self, fight: Callable[..., Any], state: Any, raid: bool = False, last_fight: bool = False) -> Any:
        if not last_fight:  # 0x08050464 decides a battle on the map behind the broken gate
            self._battle_begins(state, "raid" if raid else "computed", goes_on=False)
        return fight(state, raid=raid, last_fight=last_fight)

    def _battle_begins(self, state: Any, kind: str, *, goes_on: bool) -> None:
        self._hear({})
        city = commands._gba_battle_byte_0200f450(state, 7)
        self._speaks_of(city)
        if goes_on:
            self.fought = next(battle for battle in reversed(self.battles) if battle.city_id == city and not battle.decided)
            self.fought.lines_from = len(self.lines)
            return
        sides = [
            commands._gba_officer_owner_force_08006f48(state, head) if head != NONE else NO_FORCE
            for head in (commands._gba_battle_head_0803fe9c(state, mode) for mode in range(6))
        ]
        attackers, defenders = (tuple(dict.fromkeys(fid for fid in part if fid != NO_FORCE)) for part in (sides[3:], sides[:3]))
        owner = commands.gba_city_owner_force_080a8960(state, city)
        at = len(self.lines)
        self.fought = BattleFought(self.month_index, city, attackers, defenders, owner, kind, at, at)
        self.battles.append(self.fought)

    def _settled(self, settle: Callable[..., Any], state: Any) -> Any:
        fought = self.fought
        fought.decided = commands._gba_battle_byte_0200f450(state, 6) != 0xFF
        settle(state)
        fought.owner_after = commands.gba_city_owner_force_080a8960(state, fought.city_id)
        self._hear({})
        fought.lines_to = len(self.lines)
        self.results.append(fought.text(state))

    def _status_set(self, store: Callable[..., Any], state: Any, officer: int, mask: int) -> None:
        """``0x08008EB0`` ors 0x4000 into the status of every officer who carries out an order."""
        self.orders_done += mask == 0x4000
        store(state, officer, mask)

    def _prisoner_brought(self, ask: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        self.prisoner_refused = False
        return ask(*args, **kwargs)

    def _month(self, run: Callable[..., Any], state: Any) -> Any:
        """Stop once in front of the phases of ``0x08062EA0``; ``0x08019658`` goes on with them."""
        if self.branch != MONTH_BEGINS:
            return {"branch": MONTH_BEGINS, "stop_addr": 0x08062F38}
        self.branch = ""
        return run(state)


def _watching(watch: Callable[..., Any], function: Callable[..., Any]) -> Callable[..., Any]:
    def watched(*args: Any, **kwargs: Any) -> Any:
        return watch(function, *args, **kwargs)

    return watched


# ---- the automatic player ------------------------------------------------------------------------------------------
# The turn of a ruler without a city, 0x080199F8 and its commands.
_WANDERER_QUESTIONS = frozenset((
    0x080199F8, 0x08050F02, 0x08051BF0, 0x08051C82, 0x08051D66, 0x08051DBA, 0x08051F50, 0x080521D0, 0x0809B4B8,
))
_PRISONER_QUESTIONS = (0x0808C234, 0x0808CBE2, 0x0805169A)
_POLICIES = ("开发", "治水", "商业", "技术")
_WARES = ("卖米", "买米", "弓箭", "强弓", "军马")
_ARMS = ("弓箭", "强弓", "连弓", "攻城车", "投石车")


class Keys:
    """Turns one order into the cells of the command menus and the answers to the questions of the command."""

    def __init__(self, game: NativeGame) -> None:
        self.game = game

    def press(self, order: Order, world: World) -> StrategyAction:
        """Give the order and keep what the game said to it."""
        game, city = self.game, world.city(order.city_id)
        cells, answers, typed = getattr(self, f"_{order.kind}")(order, city, world)
        done = game.orders_done
        game.command(city.id, cells, {
            **answers,
            "preselect_suggest_080b00d8": 0,  # nobody who volunteers takes the place of the chosen officer
            "preselect_suggest_080c6478": NONE,
        })
        return StrategyAction(
            kind=order.kind, ok=game.orders_done > done,
            simulated_input=f"城市菜单: {city.name} / {typed() if callable(typed) else typed}",
            output="\n".join(game.take_lines()), source_city_id=city.id, target_city_id=order.target_id,
        )

    @staticmethod
    def _names(order: Order, world: World) -> str:
        return "、".join(officer.name for officer in map(world.officer, order.officers) if officer is not None)

    def _war(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        goods = dict(order.goods)
        units = "；".join(
            f"第{number}部队: {'、'.join(world.officer(officer).name for officer in unit.officers)} {unit.men}百人 {('步兵', '骑兵', '弓兵', '强弓', '连弓')[unit.kind]}"
            for number, unit in enumerate(order.units, 1)
        )
        return (0, 2), {}, f"军事 / 战争 / 目标 {world.city(order.target_id).name}；{units}；金: {goods['gold']}；军粮: {goods['food']}"

    def _move(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        """``0x0809280C``, 移動, with the goods the officers take along; the prisoners stay."""
        goods = dict(order.goods)
        return (0, 0), {
            "move_city_0801bbbc": lambda detail: _listed_city(detail["picker_rows_0801bbbc"], order.target_id),
            "move_officer_080af800": 0,
            "move_officer_080af768": lambda detail: _rows_of(detail["picker_rows_080af768"], order.officers),
            "move_packet_080b1064": lambda detail: _goods_amount(detail, goods),
            "move_prisoner_080b00d8": 0,
            "move_part_080b00d8": 1, "move_all_080b00d8": 1, "move_final_080b00d8": 1,
        }, f"军事 / 移动 / 目标 {world.city(order.target_id).name}；武将: {self._names(order, world)}；携带: {_goods_text(goods)}"

    def _transport(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        goods = dict(order.goods)
        return (0, 1), {
            "transport_city_0801bbbc": lambda detail: _listed_city(detail["picker_rows_0801bbbc"], order.target_id),
            "transport_officer_080af800": lambda detail: _rows_of(detail["picker_rows_080af800"], order.officers)[0],
            "transport_packet_080b1064": lambda detail: _goods_amount(detail, goods),
            "transport_final_080b00d8": 1,
        }, f"军事 / 运送 / 目标 {world.city(order.target_id).name}；执行武将: {self._names(order, world)}；资源: {_goods_text(goods)}"

    def _conscript(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        return (0, 3), {
            "conscript_officer_080af800": lambda detail: _rows_of(detail["picker_rows_080af800"], order.officers)[0],
            "conscript_amount_080b1064": lambda detail: min(order.amount, detail["max_080b1064"]),
        }, f"军事 / 征兵；执行武将: {self._names(order, world)}；数量: {order.amount}百人"

    def _train(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        return (0, 4), {
            "train_officer_080af768": lambda detail: _rows_of(detail["picker_rows_080af768"], order.officers),
            "train_months_080b1064": lambda detail: min(order.amount, detail["max_080b1064"]),
            "train_confirm_080b00d8": 1,
        }, f"军事 / 训练；武将: {self._names(order, world)}；月数: {order.amount}"

    def _make(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        return (0, 5), {
            "manufacture_officer_080af800": lambda detail: _listed_row(detail["picker_rows_080af800"], order.officers[0]),
            "manufacture_weapon_080c6478": order.choice,
            "manufacture_qty_080b1064": lambda detail: min(order.amount, detail["max_080b1064"]),
            "manufacture_confirm_080b0138": 1,
        }, f"军事 / 制造 / {_ARMS[order.choice]}；执行武将: {self._names(order, world)}；数量: {order.amount}"

    def _spy(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        return (0, 6), {
            "spy_officer_080af800": lambda detail: _listed_row(detail["picker_rows_080af800"], order.officers[0]),
            "area_080c6478": _once(order.target_id),
            "area_confirm_080b00d8": 1,
            "spy_months_080b1064": lambda detail: min(order.amount, detail["max_080b1064"]),
            "spy_confirm_080b0138": 1,
        }, f"军事 / 密探 / 方面 {world.city(order.target_id).name}；执行武将: {self._names(order, world)}；月数: {order.amount}"

    def _search(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        return (1, 0), {
            "picker_080af800": lambda detail: _listed_row(detail["picker_rows_080af800"], order.officers[0]),
            "area_080c6478": _once(order.target_id),
            "area_confirm_080b00d8": 1,
            "search_confirm_080b00d8": 1,
        }, f"人事 / 搜寻 / 方面 {world.city(order.target_id).name}；执行武将: {self._names(order, world)}"

    def _recruit(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        return (1, 1), {
            "recruit_city_0801bbbc": order.target_id,
            "recruit_target_080af800": lambda detail: _rows_of(detail["picker_rows_080af800"], (order.subject,))[0],
            "recruit_confirm_080b0138": 1,
            "recruit_actor_080af800": lambda detail: _listed_row(detail["picker_rows_080af800"], order.officers[0]),
            "recruit_gold_confirm_080b00d8": int(order.amount > 0),
            "recruit_gold_amount_0801ad30": lambda detail: min(order.amount, detail["max_0806ac84"]),
            "recruit_mode_080c6478": order.choice,
            "recruit_attempt_confirm_080b00d8": 1,
        }, f"人事 / 录用 / {world.city(order.target_id).name}；目标: {_name_in(world, order)}；执行武将: {self._names(order, world)}"

    def _reward(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], Callable[[], str]]:
        """The list ``0x0809B6D0`` leaves out an officer whom his former ruler has rewarded this month; no screen tells before."""
        marked: list[int] = []

        def listed(detail: dict[str, Any]) -> int | tuple[int, ...]:
            rows = detail["picker_rows_080af768"]
            marked[:] = [officer for officer in order.officers if officer in {row["id"] for row in rows}]
            return _rows_of(rows, tuple(marked)) or NONE

        return (1, 2), {
            "picker_080af768": listed,
            "gift_080c6478": 0,
            "amount_080b1064": order.amount,
            "confirm_080b00d8": 1,
        }, lambda: f"人事 / 赏赐；武将: {self._names(replace(order, officers=tuple(marked)), world) or '－'}；每人金: {order.amount}"

    def _alms(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        return (1, 3), {
            "picker_080af800": lambda detail: _listed_row(detail["picker_rows_080af800"], order.officers[0]),
            "alms_amount_080b1064": lambda detail: min(order.amount, detail["max_080b1064"]),
            "alms_confirm_080b00d8": 1,
        }, f"人事 / 施舍；执行武将: {self._names(order, world)}；军粮: {order.amount}"

    def _policy(self, order: Order, city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        """``0x0807812C``: cell 0..3 is an investment, 4 + 2 * kind the first officer of a kind, 12 commits the page."""
        kind = order.choice
        cells = iter((kind, *(4 + 2 * kind + place for place in range(len(order.officers))), 12))
        places, cities = iter(order.officers), iter((city.id, 0xFF))
        return (2,), {
            "domestic_city_0801bbbc": lambda _detail: next(cities),
            "policy_080c6478": lambda _detail: next(cells),
            "policy_amount_080b1064": lambda detail: min(order.amount, detail["max_080b1064"]),
            "policy_officer_080af800": lambda detail: _rows_of(detail["picker_rows_080af800"], (next(places),))[0],
        }, f"生产 / {_POLICIES[kind]}；新主管武将: {self._names(order, world) or '－'}；投资: {order.amount}"

    def _trade(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        return (3, order.choice), {
            "merchant_officer_080af800": lambda detail: _listed_row(detail["picker_rows_080af800"], order.officers[0]),
            "merchant_qty_080b1064": lambda detail: min(order.amount, detail["max_080b1064"]),
            "merchant_confirm_080b00d8": 1,
        }, f"商人 / {_WARES[order.choice]}；执行武将: {self._names(order, world)}；数量: {order.amount}"

    def _govern(self, order: Order, _city: City, world: World) -> tuple[tuple[int, ...], dict[str, Reply], str]:
        """太守: the first of the named officers whom the game lists; it lists only those of enough rank."""
        cities, offices = iter((order.target_id, 0xFF)), iter((3, NONE))

        def first_listed(detail: dict[str, Any]) -> int:
            listed = [row["id"] for row in detail["picker_rows_080af800"]]
            return next((listed.index(officer) for officer in order.officers if officer in listed), NONE)

        return (6, 1), {
            "ruler_appoint_city_0801bbbc": lambda _detail: next(cities),
            "ruler_office_080c6478": lambda _detail: next(offices),
            "ruler_appoint_officer_080af800": first_listed,
            "ruler_appoint_080b00d8": 1,
        }, f"君主 / 任命 / 太守 / {world.city(order.target_id).name}；武将: {self._names(order, world)}"


def _name_in(world: World, order: Order) -> str:
    city = world.city(order.target_id)
    return next(officer.name for officer in (*city.officers, *city.free, *city.prisoners) if officer.id == order.subject)


def _once(value: int) -> Callable[[dict[str, Any]], int]:
    """The answer, and the cancel key when the game asks again: an area somebody is already sent to."""
    replies = iter((value,))
    return lambda _detail: next(replies, NONE)


def _rows_of(rows: Any, officers: tuple[int, ...]) -> tuple[int, ...]:
    """The row numbers of the officers in a list of the game."""
    listed = [row["id"] for row in rows]
    return tuple(listed.index(officer) for officer in officers)


def _listed_row(rows: Any, officer: int) -> int:
    """The row of the officer, or the cancel key where the game does not list him."""
    listed = [row["id"] for row in rows]
    return listed.index(officer) if officer in listed else NONE


def _listed_city(rows: Any, city: int) -> int:
    """The city, or the cancel key where the game does not offer it."""
    return city if city in {row["city"] for row in rows} else 0xFF


def _goods_text(goods: dict[str, int]) -> str:
    names = {"soldiers": "兵", "gold": "金", "food": "军粮", "horses": "军马", "bows": "弓箭", "strong_bows": "强弓", "repeaters": "连弓"}
    return "、".join(f"{names[name]}{amount}" for name, amount in goods.items() if amount) or "无"


def _goods_amount(detail: dict[str, Any], goods: dict[str, int]) -> int:
    """``0x08095D48`` asks for nine goods one after another; what is not named stays."""
    return min(goods.get(str(detail["packet_field_08095d48"]), 0), detail["max_080b1064"])


class FastUnifyPlayer:
    """The program in the player's place: the planner decides, ``Keys`` types, and the questions of a turn go back to the planner."""

    def __init__(self, config: StrategyConfig | None = None) -> None:
        self.config = config or StrategyConfig()
        self.game: NativeGame | None = None
        self.sight: Sight | None = None
        self.planner: Planner | None = None
        self.remembered: tuple[dict[str, Any], ...] | None = None

    def _begin(self, force_id: int) -> None:
        self.sight = Sight(self.game.state, force_id)
        self.planner = Planner(self.sight)
        if self.remembered is not None:
            commander = self.planner.commander
            for part, values in zip((self.planner, commander, commander.pages), self.remembered, strict=True):
                vars(part).update(values)
            self.remembered = None

    def __getstate__(self) -> dict[str, Any]:
        """Between two months: the values of the planner.  Its functions and the orders of the month are made anew."""
        state = dict(vars(self))
        if self.planner is not None:
            commander = self.planner.commander
            state["remembered"] = tuple(
                {name: value for name, value in vars(part).items() if name not in made_anew}
                for part, made_anew in (
                    (self.planner, ("_look", "commander", "steps")), (commander, ("look", "help_from", "answers", "pages")), (commander.pages, ()),
                )
            )
        state["sight"] = state["planner"] = None
        return state

    def play_month(self, game: NativeGame, force_id: int, month_index: int, record: StrategyMonth) -> None:
        """The orders of one month; the turn is still open afterwards, unless a war has ended it."""
        if self.planner is None:
            self._begin(force_id)
        planner, keys = self.planner, Keys(game)
        planner.month_begins(month_index)
        while game.branch == MAIN_MENU and (order := planner.next_order()) is not None:
            action = self._fight(order) if order.kind == "war" else keys.press(order, planner.world)
            record.actions.append(action)
            action.ok = planner.told(action.ok, action.output.splitlines())

    def _fight(self, order: Order) -> StrategyAction:
        """戦争: the pages of the army, then the battle; its outcome is known at once or in a later month."""
        game, planner = self.game, self.planner
        first_line, fights = len(game.lines), len(game.battles)
        action = Keys(game).press(order, planner.world)
        fought = next((battle for battle in game.battles[fights:] if battle.city_id == order.target_id), None)
        action.ok = fought is not None
        if fought is not None:
            action.output = "\n".join(game.lines[first_line:fought.lines_from])
            action.battle_result = "\n".join((*game.lines[fought.lines_from:fought.lines_to], fought.text(game.state)))
            game.taken = fought.lines_to
            planner.war_ran(fought.city_id, fought.decided, fought.taken)
        return action

    def console(self, detail: dict[str, Any]) -> int | tuple[int, ...]:
        """The answers to army, battle, prisoner and event questions."""
        if detail["stop_addr"] in _WANDERER_QUESTIONS:
            raise SelectedForceWanders
        game = self.game
        if self.planner is None:
            self._begin(human_ruler(game.state))
        again = game.prisoner_refused
        game.prisoner_refused = again or detail["stop_addr"] in _PRISONER_QUESTIONS
        return self.planner.answer(self.sight.question(detail, game.place, game.defending, again))


# ---- whole games ---------------------------------------------------------------------------------------------------
@dataclass
class GameUnderWay:
    """A game between two months. Pickled and loaded by another process it goes on as if it had never stopped."""

    game: NativeGame
    player: FastUnifyPlayer | None = None
    first_ruler: str = ""
    records: list[StrategyMonth] = field(default_factory=list)


def _play_months(
    under_way: GameUnderWay, selected_force_id: int, max_months: int, orders: Callable[[StrategyMonth], None] | None,
    progress_label: str, progress_interval: int, between_months: Callable[[GameUnderWay], None] | None,
) -> bool:
    """Run calendar months until the game or the selected ruler is finished; True when the months ran out first.

    ``between_months`` is called before the first month and after every month behind which the game goes on.
    """
    game, records = under_way.game, under_way.records
    if between_months is not None and not records:
        between_months(under_way)
    for index in range(len(records) + 1, max_months + 1):
        game.month_index = index
        before = owners(game.state)
        game.names.update({force: force_name(game.state, force) for force in before})
        header = bytes(game.state.gba_scenario_header_raw)
        record = StrategyMonth(
            month_index=index, year=int.from_bytes(header[:2], "little"), month=header[2], force_snapshot=force_summary(game.state, before),
        )
        wanders = False
        try:
            game.resume()
            if game.branch == MAIN_MENU and orders is not None:
                record.events_before = game.take_lines()
                orders(record)
                if game.branch == MAIN_MENU:
                    game.rest()
        except SelectedForceWanders:
            wanders = True
            if selected_force_id in owners(game.state):
                raise RuntimeError(f"month {index}: a question to a ruler without a city, but the selected ruler has one") from None
        if not wanders and game.branch not in (MONTH_BEGINS, GAME_OVER):
            raise RuntimeError(f"month {index} stopped at {game.branch} (0x{game.detail.get('stop_addr', 0):08X})")
        record.events = [*game.take_lines(), *game.take_results()]
        after = owners(game.state)
        for city, (old, new) in enumerate(zip(before, after, strict=True)):
            if old != new:
                title = "失城" if old == selected_force_id and orders is not None else "易主"
                record.events.append(f"【{title}】{city_name(city)}：{game.names[old]} → {force_name(game.state, new)}")
        record.com_summary = force_summary(game.state, after)
        records.append(record)
        if progress_interval > 0 and index % progress_interval == 0:
            print(f"  progress {progress_label} month={index} summary={record.com_summary}", flush=True)
        if orders is not None and selected_force_id not in after:
            record.events.append(f"【灭亡】{game.names[selected_force_id]} 失去全部城池")
            return False
        if game.branch == GAME_OVER:
            return False
        if between_months is not None:
            between_months(under_way)
    return True


def run_external_player_strategy(
    state: Any,
    selected_force_id: int,
    *,
    scenario_id: int,
    difficulty: str,
    history_mode: str,
    seed: int,
    max_months: int = 420,
    config: StrategyConfig | None = None,
    progress_label: str = "",
    progress_interval: int = 0,
    under_way: GameUnderWay | None = None,
    between_months: Callable[[GameUnderWay], None] | None = None,
    play_log: Any = None,
) -> StrategyRunResult:
    """The selected ruler is a player whose keys ``FastUnifyPlayer`` presses; every other ruler is the computer's."""
    cfg = config or StrategyConfig(difficulty=difficulty)
    fresh = under_way is None
    if fresh:
        player = FastUnifyPlayer(cfg)
        player.game = NativeGame(state, player.console)
        player.game.play_log = play_log
        under_way = GameUnderWay(player.game, player)
    game, player = under_way.game, under_way.player

    def orders(record: StrategyMonth) -> None:
        player.play_month(game, selected_force_id, record.month_index, record)

    with game.running():
        if fresh:
            game.start((selected_force_id,), difficulty=difficulty, history_mode=history_mode)
            under_way.first_ruler = force_name(state, selected_force_id)
        timeout = _play_months(under_way, selected_force_id, max_months, orders, progress_label, progress_interval, between_months)
    result = build_result(
        game,
        strategy=cfg.name,
        scenario_id=scenario_id,
        selected_force_id=selected_force_id,
        selected_force_name=under_way.first_ruler,
        difficulty=difficulty,
        seed=seed,
        records=under_way.records,
        timeout=timeout,
        action_count=sum(len(record.actions) for record in under_way.records),
    )
    result.diagnostics = player.planner.record if player.planner is not None else []
    return result


def run_builtin_com_strategy(
    state: Any,
    selected_force_id: int,
    *,
    scenario_id: int,
    difficulty: str,
    history_mode: str,
    seed: int,
    max_months: int = 420,
    progress_label: str = "",
    progress_interval: int = 0,
    under_way: GameUnderWay | None = None,
    between_months: Callable[[GameUnderWay], None] | None = None,
    play_log: Any = None,
) -> StrategyRunResult:
    """A game without a player: the ruler menu ``0x08088698`` accepts nobody, and the computer plays every ruler."""
    fresh = under_way is None
    if fresh:
        under_way = GameUnderWay(NativeGame(state))
        under_way.game.play_log = play_log
    game = under_way.game
    with game.running():
        if fresh:
            game.start((), difficulty=difficulty, history_mode=history_mode)
            under_way.first_ruler = force_name(state, selected_force_id)
        timeout = _play_months(under_way, selected_force_id, max_months, None, progress_label, progress_interval, between_months)
    return build_result(
        game,
        strategy="com_builtin",
        scenario_id=scenario_id,
        selected_force_id=selected_force_id,
        selected_force_name=under_way.first_ruler,
        difficulty=difficulty,
        seed=seed,
        records=under_way.records,
        timeout=timeout,
        action_count=game.orders_done,
    )


def build_result(
    game: NativeGame,
    *,
    strategy: str,
    scenario_id: int,
    selected_force_id: int,
    selected_force_name: str,
    difficulty: str,
    seed: int,
    records: list[StrategyMonth],
    timeout: bool,
    action_count: int,
) -> StrategyRunResult:
    colours = owners(game.state)
    alive = alive_force_ids(colours)
    winner = alive[0] if len(alive) == 1 else -1
    return StrategyRunResult(
        strategy=strategy,
        scenario_id=scenario_id,
        selected_force_id=selected_force_id,
        selected_force_name=selected_force_name,
        difficulty=difficulty,
        seed=seed,
        months_run=len(records),
        winner_force_id=winner,
        winner_force_name=force_name(game.state, winner) if winner >= 0 else "未决",
        selected_won=winner == selected_force_id,
        unified_world=len(set(colours)) == 1 and winner >= 0,
        timeout=bool(timeout),
        action_count=action_count,
        neutral_city_count=colours.count(-1),
        final_force_summary=force_summary(game.state, colours),
        month_records=records,
        wars=tuple(game.wars),
        battles=tuple(game.battles),
    )


def strategy_policy_lines(strategy_name: str) -> list[str]:
    if strategy_name == "player_fast_unify":
        return [
            "策略来源: 外部自动玩家策略，不是 GBA 内置 COM AI。",
            "回合入口: 与 run_game.py 新游戏相同的原生月循环；选定君主由程序按键，其余君主由 COM 行动。",
            "日志边界: 玩家日志只记录游戏显示、询问的内容和程序的回答；命令、取舍的依据和势力汇总另存，不写入玩家日志。",
            "信息边界: 只用玩家看得到的内容：本国城市、武将和行情的全部页面，他国城市与武将按报告等级显示的部分，交战中的城市只看得到归属和战事，君主列表的敌对度和盟约月数，日期，以及游戏提问时给出的名单、范围和画面。看不到的数字按未知处理，先派密探。",
            "路线规则: 每城留一人之外，每 12 名武将编成一支军队，至少一支；每支军队每月选定一座目标城和一座集结城；武将、兵、金粮都朝集结城走，守不住的城把兵交给集结城。",
            "战争规则: 每月可以多次出征，只在兵力、统御和训练足以攻下看得到的守军时出发；没有报告或报告过期时要求更大的优势；编成最多 5 个部队、10 名武将，不用骑兵，因为城墙不许骑兵登上；每百人带军粮 22；太守和君主只在明显更强时亲征，城里至少留一人；邻接的本国城有余兵时派第二军。",
            "战斗规则: 军队全部上阵后在 委任 中交给电脑；不设陷阱、不单挑、不受降、不议和；俘虏先录用，拒绝则关押，君主拒绝则斩首。",
            "防守规则: 守城不出战，最强的至多 10 名武将编成至多 5 个部队，城破后再战；邻接的本国城有余兵时救援，受攻时也向盟友求援；不应盟友的求援。",
            "城市规则: 空城尽早接收；征兵不让民忠低于 60，兵已够用时集结城以外的城停止征兵，施舍补回民忠；金粮留足一月和七月的开支；没有训练满的兵由闲着的武将每月训练；生产先投回收最快的一项；弓箭只为不会步战的部队准备，在 商人 购买和 制造 之间取便宜的一种，制造另计武将占用的月数。",
            "人事规则: 在野武将和俘虏都尝试录用，没有 人才 特技的城由别处派人去谈，闲着的武将外出搜寻，忠诚偏低的武将用赏赐维持，前线太守由军队不需要的人担任。",
            "外交规则: 接受礼物；除下一个目标以外，对方来求同盟就答应；自己不派使者；不参加共同作战，不受劝降。",
            "计数: 战争数 = 选定势力在 0x080930C0 发起的进攻；战斗数 = 选定势力参战的战斗，跨月续战只算一场。",
        ]
    return [
        "策略来源: 没有玩家的新游戏：君主选择画面不选任何君主就决定，全部君主由游戏内置 COM 行动。",
        "回合入口: 与 run_game.py 新游戏相同的原生月循环；他国战争选择 不看，由 0x080726BC 结算。",
        "日志边界: 玩家日志只记录游戏显示的内容；势力汇总另存。",
        "信息边界: 由内置 COM 自身决定；本比较不额外注入外部目标选择。",
        "计数: 战争数 = 选定势力在 0x080930C0 发起的进攻；战斗数 = 选定势力参战的战斗；战略动作数 = 全部 COM 派出武将的次数（0x08008EB0）。",
    ]


_COMMAND_NAMES = {
    "war": "战争", "move": "移动", "transport": "运送", "conscript": "征兵", "train": "训练", "spy": "密探", "search": "搜寻", "recruit": "录用",
    "reward": "赏赐", "alms": "施舍", "policy": "生产", "trade": "商人", "make": "制造", "govern": "任命",
}


def action_summary_lines(result: StrategyRunResult) -> list[str]:
    counts: dict[str, int] = {}
    active_months = 0
    for rec in result.month_records:
        if rec.actions:
            active_months += 1
        for action in rec.actions:
            counts[action.kind] = counts.get(action.kind, 0) + 1
    world = (
        f"- 全部势力: 战争 {len(result.wars)}，战斗 {len(result.battles)}，"
        f"易主 {sum(battle.taken for battle in result.battles)}，未分胜负 {sum(not battle.decided for battle in result.battles)}"
    )
    if result.strategy == "com_builtin":
        return [
            f"- 月度记录数: {len(result.month_records)}",
            f"- COM战略动作数: {result.action_count}",
            world,
        ]
    lines = [
        f"- 有外部玩家动作的月份: {active_months}",
        "- 动作分类: " + ", ".join(f"{name}={counts.get(kind, 0)}" for kind, name in _COMMAND_NAMES.items()),
        world,
    ]
    last_with_action = next((rec for rec in reversed(result.month_records) if rec.actions), None)
    if last_with_action is not None:
        lines.append(f"- 最后一次外部动作: 回合 {last_with_action.month_index} / {last_with_action.year}年{last_with_action.month}月")
    return lines


def diagnostic_records(result: StrategyRunResult) -> Iterator[dict[str, Any]]:
    """What the player of the game does not see: the seed, the rules of the strategy, its orders and why, and the forces of every month."""
    yield {
        "channel": "diagnostic", "kind": "game", "strategy": result.strategy, "scenario": result.scenario_id, "force": result.selected_force_id,
        "level": result.difficulty, "seed": result.seed, "rules": strategy_policy_lines(result.strategy),
    }
    for month in result.month_records:
        head = {"channel": "diagnostic", "month_index": month.month_index, "year": month.year, "month": month.month}
        yield {**head, "kind": "month", "forces_before": month.force_snapshot, "forces_after": month.com_summary,
               "changes": [event for event in month.events if event.startswith("【")]}
        for order in month.actions:
            yield {**head, "kind": "order", **asdict(order)}
    for decision in result.diagnostics:
        yield {"channel": "diagnostic", "kind": "decision", **decision}
    yield {
        "channel": "diagnostic", "kind": "result", "months": result.months_run, "winner": result.winner_force_id, "winner_name": result.winner_force_name,
        "selected_won": result.selected_won, "unified": result.unified_world, "timeout": result.timeout, "wars": result.war_count, "battles": result.battle_count,
        "cities_taken": result.cities_taken, "cities_lost": result.cities_lost, "empty_cities": result.neutral_city_count, "forces": result.final_force_summary,
        "orders": action_summary_lines(result),
    }
