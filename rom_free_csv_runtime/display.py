"""
Text-based display system for CLI Sangokushi IV.

Renders all game screens as text: strategic map, city info, battle grid,
officer details, command menus, and status bars.
"""

import os
import sys
import unicodedata
from typing import Optional

try:
    from ..data.localization import get_language, t, translate_output
except Exception:
    try:
        from localization import get_language, t, translate_output  # type: ignore
    except Exception:
        def get_language():  # type: ignore
            return "chs"
        def t(key: str, **kwargs):  # type: ignore
            defaults = {
                "menu.back": "返回",
                "menu.choice_prompt": "请选择",
                "menu.invalid_choice": "无效选择，请重新输入",
                "common.press_enter": "按回车继续...",
            }
            value = defaults.get(key, key)
            return value.format(**kwargs) if kwargs else value
        def translate_output(text: str) -> str:  # type: ignore
            return str(text)

from ..data.rom_caps import (
    CITY_DEV_MAX,
    CITY_COMMERCE_MAX,
    CITY_FLOOD_MAX,
    CITY_TECH_MAX,
    CITY_HORSES_MAX,
    CITY_CROSSBOWS_MAX,
    CITY_STRONG_CROSSBOWS_MAX,
    CITY_AUTO_CROSSBOWS_MAX,
    CITY_RAM_MAX,
    CITY_CATAPULT_MAX,
)

# Ensure UTF-8 output on Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')


def clear_screen():
    """Clear terminal screen."""
    os.system('cls' if os.name == 'nt' else 'clear')


def print_header(title: str, width: int = 60):
    """Print a decorated header."""
    print('=' * width)
    padding = (width - len(title) - 2) // 2
    print(f"{'=' * padding} {title} {'=' * padding}")
    print('=' * width)


def print_separator(char: str = '-', width: int = 60):
    print(char * width)


def print_box(lines: list[str], width: int = 58, title: str = ''):
    """Print text in a box."""
    print('+' + '-' * width + '+')
    if title:
        padding = (width - len(title)) // 2
        print(f"|{' ' * padding}{title}{' ' * (width - padding - len(title))}|")
        print('+' + '-' * width + '+')
    for line in lines:
        # Truncate if too long
        display = line[:width]
        padding = width - _display_width(display)
        print(f"|{display}{' ' * max(0, padding)}|")
    print('+' + '-' * width + '+')


def _display_width(s: str) -> int:
    """Calculate display width accounting for CJK characters."""
    w = 0
    for ch in s:
        if ord(ch) > 0x7F:
            w += 2  # CJK characters are double-width
        else:
            w += 1
    return w


def format_number(n: int) -> str:
    """Format number with commas for readability."""
    return f'{n:,}'


# ============================================================
# Strategic Map Display
# ============================================================

MAP_WIDTH = 96
MAP_HEIGHT = 25
BATTLE_CELL_WIDTH = 6


def _display_width(text: object) -> int:
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
    return width


def _pad_display(text: object, width: int) -> str:
    value = str(text)
    return value + " " * max(0, int(width) - _display_width(value))


def _rpad_display(text: object, width: int) -> str:
    value = str(text)
    return " " * max(0, int(width) - _display_width(value)) + value


def _localized_display_name(value: object, unknown_key: str) -> str:
    if value in ("", None, -1, "?"):
        return t(unknown_key)
    if isinstance(value, int):
        return t(unknown_key)
    value_text = str(value).strip()
    if not value_text or value_text.isdigit():
        return t(unknown_key)
    return value_text


def _display_officer_name(officer: object) -> str:
    return _localized_display_name(getattr(officer, "name", ""), "label.unknown_officer")


def _display_city_name(city: object) -> str:
    return _localized_display_name(getattr(city, "name", ""), "label.unknown_city")


def _display_force_name(force: object) -> str:
    return _localized_display_name(getattr(force, "name", ""), "label.unknown_force")


def _clip_display(text: object, width: int) -> str:
    out = ""
    used = 0
    for ch in str(text):
        ch_width = 2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
        if used + ch_width > int(width):
            break
        out += ch
        used += ch_width
    return out


def _battle_cell(text: object) -> str:
    return _pad_display(_clip_display(text, BATTLE_CELL_WIDTH), BATTLE_CELL_WIDTH)


def _put_display_text(grid: list[list[str]], row: int, col: int, text: str) -> None:
    pos = int(col)
    for ch in str(text):
        ch_width = 2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
        if pos >= len(grid[row]):
            break
        grid[row][pos] = ch
        if ch_width == 2 and pos + 1 < len(grid[row]):
            grid[row][pos + 1] = ""
        pos += ch_width

def render_strategic_map(cities: list, forces: list, current_force_id: int = -1, highlight_city_ids: set | None = None) -> list[str]:
    """Render the strategic map showing all cities and their ownership.

    ``highlight_city_ids`` marks the currently selectable cities with a ``>``
    prefix so a selection menu can show spatial context for its choices.

    Returns list of strings representing the map.
    """
    force_symbols = {}
    for force in forces:
        if force.is_alive:
            name = _display_force_name(force)
            force_symbols[force.id] = name

    empty_label = t("map.empty")
    max_city_name_width = max(4, *(_display_width(_display_city_name(city)) for city in cities or []))
    max_force_name_width = max(4, *(_display_width(name) for name in force_symbols.values()), _display_width(empty_label))
    map_width = MAP_WIDTH
    city_label_width = min(10, max_city_name_width)
    force_label_width = min(9, max_force_name_width)

    lines = []
    lines.append("  " + "=" * map_width)
    lines.append("  " + t("map.title").center(map_width))
    lines.append("  " + "=" * map_width)

    # Build grid
    grid = [[' ' for _ in range(map_width)] for _ in range(MAP_HEIGHT)]

    city_list = list(cities or [])
    xs = [int(getattr(city, 'x', 0)) for city in city_list]
    ys = [int(getattr(city, 'y', 0)) for city in city_list]
    min_x, max_x = (min(xs), max(xs)) if xs else (0, 1)
    min_y, max_y = (min(ys), max(ys)) if ys else (0, 1)
    x_span = max(1, max_x - min_x)
    y_span = max(1, max_y - min_y)

    occupied: set[tuple[int, int]] = set()
    for city in city_list:
        raw_x = int(getattr(city, 'x', 0))
        raw_y = int(getattr(city, 'y', 0))
        row = int(round((raw_y - min_y) * (MAP_HEIGHT - 1) / y_span))
        city_name = _clip_display(
            _display_city_name(city),
            city_label_width,
        )
        force_name_raw = force_symbols.get(
            city.force_id,
            empty_label if city.force_id < 0 else t("label.unknown_force"),
        )
        force_name = _clip_display(force_name_raw, force_label_width)
        marker = f"[{city_name}: {force_name}]"
        if highlight_city_ids and int(getattr(city, 'id', -1)) in highlight_city_ids:
            marker = f">{marker}"
        elif int(getattr(city, 'force_id', -1)) == int(current_force_id):
            marker = f"*{marker}"
        marker_width = _display_width(marker)
        col = int(round((raw_x - min_x) * (map_width - marker_width) / x_span))
        row = max(0, min(MAP_HEIGHT - 1, row))
        col = max(0, min(map_width - marker_width, col))

        placed = False
        for row_delta, col_delta in (
            (0, 0), (0, 5), (0, -5), (1, 0), (-1, 0), (1, 5), (-1, -5),
            (2, 0), (-2, 0), (0, 10), (0, -10),
        ):
            rr = max(0, min(MAP_HEIGHT - 1, row + row_delta))
            cc = max(0, min(map_width - marker_width, col + col_delta))
            cells = {(rr, cc + offset) for offset in range(marker_width)}
            if occupied.isdisjoint(cells):
                _put_display_text(grid, rr, cc, marker)
                occupied.update(cells)
                placed = True
                break
        if not placed:
            _put_display_text(grid, row, col, marker)

    for row in grid:
        lines.append("  " + "".join(row))
    if int(current_force_id) >= 0:
        lines.append("  " + t("map.current_force_hint"))

    return lines


def display_strategic_map(cities, forces, current_force_id=-1):
    """Display the strategic map."""
    lines = render_strategic_map(cities, forces, current_force_id)
    for line in lines:
        print(line)


# ============================================================
# City Information Display
# ============================================================

def display_city_info(city, officers: list, force_name: str = '', force_remaining_days=None):
    """Display detailed city information."""
    print_header(_display_city_name(city))

    if force_name:
        print(f"  {t('label.force')}: {force_name}")
    print(f"  {t('label.governor')}: {_display_officer_name(officers[0]) if officers else '(' + t('label.vacant') + ')'}")
    def _local_officer_name(oid):
        try:
            oid_i = int(oid)
        except Exception:
            oid_i = -1
        if oid_i < 0:
            return f"({t('label.none')})"
        for _off in officers:
            if int(getattr(_off, 'id', -2)) == oid_i:
                return _display_officer_name(_off)
        return t('label.unknown_officer')
    gov_id = int(getattr(city, 'governor_id', -1))
    mil_id = int(getattr(city, 'city_military_advisor_cache_id', -1))
    civ_id = int(getattr(city, 'city_civil_officer_cache_id', -1))
    delegate_type = int(getattr(city, 'delegate_type', 0))
    appointments = []
    if gov_id >= 0:
        appointments.append(f"{t('label.governor')}: {_local_officer_name(gov_id)}")
    if mil_id >= 0:
        appointments.append(f"{t('label.advisor')}: {_local_officer_name(mil_id)}")
    if civ_id >= 0:
        appointments.append(f"{t('label.chamberlain')}: {_local_officer_name(civ_id)}")
    if delegate_type:
        appointments.append(f"{t('label.governance')}: {t('label.delegated')}")
    if appointments:
        print(f"  [{t('section.appointments')}]")
        print("    " + "  ".join(appointments))
    print()

    # Resources
    print(f"  [{t('section.resources')}]")
    print(f"    {t('label.population')}: {format_number(city.population * 100):>10s}    {t('label.gold')}: {format_number(city.gold):>8s}")
    print(f"    {t('label.food')}: {format_number(city.food):>10s}    {t('label.troops')}: {format_number(city.draft_pool):>8s}")
    print()

    # Infrastructure
    print(f"  [{t('section.domestic')}]")
    bar_dev = _progress_bar(city.development, CITY_DEV_MAX)
    bar_com = _progress_bar(city.commerce, CITY_COMMERCE_MAX)
    tech_val = int(getattr(city, 'tech', 0))
    bar_tech = _progress_bar(tech_val, CITY_TECH_MAX)
    bar_fld = _progress_bar(city.flood_control, CITY_FLOOD_MAX)
    print(f"    {t('label.development')}: {bar_dev} {city.development:3d}/{CITY_DEV_MAX}")
    print(f"    {t('label.commerce')}: {bar_com} {city.commerce:3d}/{CITY_COMMERCE_MAX}")
    print(f"    {t('label.tech')}: {bar_tech} {tech_val:3d}/{CITY_TECH_MAX}")
    print(f"    {t('label.flood')}: {bar_fld} {city.flood_control:3d}/{CITY_FLOOD_MAX}")
    print(f"    {t('label.loyalty')}: {city.loyalty_people:3d}/100")
    if hasattr(city, 'toboku') or hasattr(city, 'sanzoku'):
        print(
            f"    {t('label.public_works')}: {int(getattr(city, 'toboku', getattr(city, 'toboku', 0))) & 0xFF:3d}    "
            f"{t('label.bandits')}: {int(getattr(city, 'sanzoku', getattr(city, 'sanzoku', 0))) & 0xFF:3d}"
        )

    # Armaments / inventory
    print(f"  [{t('section.armaments')}] ({t('note.hundred_units')})")
    print(
        f"    {t('label.horses')}:{city.horses:4d}/{CITY_HORSES_MAX}  "
        f"{t('label.crossbow')}:{city.crossbows:4d}/{CITY_CROSSBOWS_MAX}  "
        f"{t('label.strong_crossbow')}:{city.strong_crossbows:4d}/{CITY_STRONG_CROSSBOWS_MAX}  "
        f"{t('label.auto_crossbow')}:{city.auto_crossbows:4d}/{CITY_AUTO_CROSSBOWS_MAX}"
    )
    print(
        f"    {t('label.ram')}:{city.battering_rams:3d}/{CITY_RAM_MAX}  "
        f"{t('label.catapult')}:{city.catapults:3d}/{CITY_CATAPULT_MAX}"
    )

    try:
        from ..game.commands import get_manufacture_runtime_snapshot
        _manu_snapshot = get_manufacture_runtime_snapshot(city, officers)
    except Exception:
        _manu_snapshot = None
    if isinstance(_manu_snapshot, dict) and bool(_manu_snapshot.get('active', False)):
        actor = str(_manu_snapshot.get('actor_name', '') or _manu_snapshot.get('raw_actor_name', '') or '?')
        print(
            f"    {t('label.manufacturing')}: {_manu_snapshot.get('choice_name', '(' + t('label.none') + ')')} x{int(_manu_snapshot.get('qty', 0) or 0)}"
            f" ({t('label.actor')}:{actor}, {t('label.remaining_months')} {int(_manu_snapshot.get('remaining_months', 0) or 0)}/"
            f"{int(_manu_snapshot.get('initial_months', 0) or 0)})"
        )
    elif bool(getattr(city, 'manufacture_active', False)):
        print(f"    {t('label.manufacturing')}: {city.manufacture_choice_name} x{int(getattr(city, 'manufacture_count', 0))}")

    if any(int(getattr(city, attr, 0)) for attr in ('merchant_bits', 'rice_sell_rate', 'rice_buy_rate', 'xbow_price', 'strong_xbow_price', 'horse_price')):
        print(f"  [{t('section.merchant')}]")
        tags = []
        if bool(int(getattr(city, 'merchant_bits', 0)) & 0x2000):
            tags.append(t('label.sell_rice'))
        if bool(int(getattr(city, 'merchant_bits', 0)) & 0x1000):
            tags.append(t('label.buy_rice'))
        if bool(int(getattr(city, 'merchant_bits', 0)) & 0x8000):
            tags.append(t('label.weapon'))
        if bool(int(getattr(city, 'merchant_bits', 0)) & 0x4000):
            tags.append(t('label.war_horses'))
        print(f"    {t('label.available')}: {'/'.join(tags) if tags else '(' + t('label.none') + ')'}")
        print(
            f"    {t('label.sell_rice')} 1:{int(getattr(city, 'rice_sell_rate', 0)):2d} {t('label.quota')}:{int(getattr(city, 'rice_sell_quota', 0)):5d}   "
            f"{t('label.buy_rice')} {int(getattr(city, 'rice_buy_rate', 0)):2d}:1 {t('label.quota')}:{int(getattr(city, 'rice_buy_quota', 0)):5d}"
        )
        print(
            f"    {t('label.crossbow')} {int(getattr(city, 'xbow_price', 0)):2d} / {t('label.strong_crossbow')} {int(getattr(city, 'strong_xbow_price', 0)):2d} / {t('label.war_horses')} {int(getattr(city, 'horse_price', 0)):2d}   "
            f"{t('label.quota')}: {t('label.crossbow')}{int(getattr(city, 'xbow_quota', 0)):4d} {t('label.strong_crossbow')}{int(getattr(city, 'strong_xbow_quota', 0)):4d} {t('label.horses')}{int(getattr(city, 'horse_quota', 0)):4d}"
        )

    # CLI model of ROM multi-turn system (C5:9203)
    #
    # Newer builds track remaining time per *force* (global for the acting
    # faction), not per-city. We support both so current callers still work.
    if force_remaining_days is None:
        remaining_days = 30
    else:
        remaining_days = int(force_remaining_days)
    remaining_days = max(0, remaining_days)
    print(f"    {t('label.month_remaining_time')}: {remaining_days:2d}/30")

    # City tasks (ROM-style 录入→耗时→结算).
    # Normally empty because the CLI executes tasks to completion immediately,
    # but keeping it visible helps verify alignment and supports future async/parallel task tracing.
    tasks = getattr(city, 'tasks', None) or []
    if tasks:
        print(f"    {t('label.active_tasks')}:")
        for task in tasks:
            cmd_type = getattr(task, 'cmd_type', -1)
            tr = getattr(task, 'turns_remaining', 0)
            tt = getattr(task, 'turns_total', 0)
            print(f"      - {t('label.task')}{cmd_type}: {t('label.remaining_days')} {tr}/{tt}")
    # CITY command persistent tasks (开发/治水/商业/技术)
    policy_tasks = getattr(city, 'policy_tasks', None) or []
    active_policy = []
    for pt in policy_tasks:
        try:
            inv = int(getattr(pt, 'investment', 0))
            oids = pt.officer_ids()
        except Exception:
            inv = int(getattr(pt, 'investment', 0))
            oids = [int(getattr(pt, 'officer1_id', -1)), int(getattr(pt, 'officer2_id', -1))]
            oids = [x for x in oids if x >= 0]
        if inv > 0 or oids:
            active_policy.append((int(getattr(pt, 'kind', 0)), inv, oids))

    if active_policy:
        kind_names = {0: t("label.development"), 1: t("label.flood"), 2: t("label.commerce"), 3: t("label.tech")}
        print(f"    {t('label.domestic_tasks')}:")
        for kind, inv, oids in sorted(active_policy, key=lambda x: x[0]):
            names = []
            for oid in oids:
                off = next((o for o in officers if o.id == oid), None)
                if off is None:
                    off = None
                if off is not None:
                    names.append(_display_officer_name(off))
                else:
                    names.append(t('label.unknown_officer'))
            off_str = "/".join(names) if names else f"({t('label.none')})"
            print(f"      - {kind_names.get(kind, str(kind))}: {t('label.officers')}={off_str} {t('label.investment')}={inv}")

    if getattr(city, 'flags55_training_pending', False):
        training_names = [_display_officer_name(o) for o in officers if bool(getattr(o, 'training_kind4_pending', False))]
        if training_names:
            print(f"    {t('label.training_active')}: {'/'.join(training_names)}")

    print()

    # Stationed officers
    if officers:
        print(f"  [{t('section.officers')}]")
        header = (
            f"{_pad_display(t('label.name'), 10)} {_rpad_display(t('label.leadership'), 4)} {_rpad_display(t('label.martial'), 4)} "
            f"{_rpad_display(t('label.intelligence'), 4)} {_rpad_display(t('label.politics'), 4)} {_rpad_display(t('label.charm'), 4)} "
            f"{_rpad_display(t('label.troops'), 6)}"
        )
        print(f"    {header}")
        print("    " + "-" * _display_width(header))
        for off in officers:
            print(f"    {_pad_display(_display_officer_name(off), 10)} {getattr(off, 'leadership', 0):4d} {getattr(off, 'martial', 0):4d} "
                  f"{getattr(off, 'intelligence', 0):4d} {getattr(off, 'politics', 0):4d} {getattr(off, 'charm', 0):4d} "
                  f"{getattr(off, 'unit_soldiers', 0):>6d}")
    print()


def _progress_bar(value: int, maximum: int, width: int = 15) -> str:
    """Create a text progress bar."""
    filled = int(width * value / max(1, maximum))
    return '[' + '#' * filled + '.' * (width - filled) + ']'


# ============================================================
# Officer Detail Display
# ============================================================

def display_officer_detail(officer):
    """Display detailed officer information."""
    from ..data.constants import get_item_name
    print_header(t("officer.header", officer_name=officer.name))

    print(f"  ID: {officer.id}  {t('label.age')}: {officer.age}  {t('label.officer_loyalty')}: {officer.loyalty}  {t('label.training')}: {officer.training}")
    print()

    # Stats with bars (show item bonus if equipped)
    base_stats = [
        (t('label.leadership'), officer.leadership, officer.effective_leadership),
        (t('label.martial'), officer.martial, officer.effective_martial),
        (t('label.intelligence'), officer.intelligence, officer.effective_intelligence),
        (t('label.politics'), officer.politics, officer.effective_politics),
        (t('label.charm'), officer.charm, officer.effective_charm),
    ]
    print(f"  [{t('section.abilities')}]")
    for name, base, effective in base_stats:
        bar = _progress_bar(min(effective, 100), 100, 20)
        if effective > base:
            print(f"    {name}: {bar} {base:3d} (+{effective - base})")
        else:
            print(f"    {name}: {bar} {base:3d}")

    # Item (D4:D841)
    if officer.item_id >= 0:
        item_name = get_item_name(officer.item_id, english=(get_language() == "en"))
        print()
        print(f"  [{t('section.item')}] {item_name}")

    # Military skills
    mil_stats = [
        (t('unit.infantry'), officer.infantry),
        (t('unit.archers'), officer.archers),
        (t('unit.cavalry'), officer.cavalry),
        (t('unit.naval'), officer.naval),
    ]
    print()
    print(f"  [{t('section.unit_aptitude')}]")
    for name, val in mil_stats:
        grade = _stat_grade(val)
        print(f"    {name}: {grade} ({val})")

    # Special abilities
    skill_map = [
        ('skill_rockfall', 'skill.rockfall'),
        ('skill_infighting', 'skill.infighting'),
        ('skill_weather', 'skill.weather'),
        ('skill_wind', 'skill.wind'),
        ('skill_fire', 'skill.fire'),
        ('skill_confusion', 'skill.confusion'),
        ('skill_chain', 'skill.chain'),
        ('skill_lightning', 'skill.lightning'),
        ('skill_repair', 'skill.repair'),
        ('skill_taunt', 'skill.taunt'),
        ('skill_false_report', 'skill.false_report'),
        ('skill_espionage', 'skill.espionage'),
    ]
    skills = [t(label_key) for attr, label_key in skill_map if bool(getattr(officer, attr, False))]
    if skills:
        print()
        print(f"  [{t('section.skills')}]")
        print(f"    {', '.join(skills)}")
    print()


def _stat_grade(value: int) -> str:
    """Convert numeric stat to letter grade."""
    if value >= 90: return 'S'
    if value >= 80: return 'A'
    if value >= 70: return 'B'
    if value >= 60: return 'C'
    if value >= 40: return 'D'
    return 'E'


# ============================================================
# Force Overview Display
# ============================================================

def display_force_overview(force, cities: list, officers: list, game_state):
    """Display force/faction overview."""
    print_header(f"{t('label.force')}: {_display_force_name(force)}")

    ruler = game_state.get_officer(force.ruler_id)
    print(f"  {t('label.ruler')}: {_display_officer_name(ruler) if ruler else '(' + t('label.none') + ')'}")
    print(f"  {t('label.city_count')}: {len(force.cities)}  {t('label.officer_count')}: {len(force.officers)}")
    print()

    # Resources summary
    total_gold = sum(c.gold for c in cities)
    total_food = sum(c.food for c in cities)
    total_pop = sum(c.population for c in cities) * 100
    total_troops = sum(c.draft_pool for c in cities)

    print(f"  {t('label.total_gold')}: {format_number(total_gold):>12s}  {t('label.total_food')}: {format_number(total_food):>12s}")
    print(f"  {t('label.total_population')}: {format_number(total_pop):>10s}  {t('label.total_troops')}: {format_number(total_troops):>10s}")
    print()

    # Cities
    print(f"  [{t('section.territory')}]")
    for city in cities:
        print(f"    {_pad_display(_display_city_name(city), 8)}  {t('label.development')}:{city.development:3d} {t('label.commerce')}:{city.commerce:3d} "
              f"{t('label.gold')}:{city.gold:>6d} {t('label.food')}:{city.food:>6d}")
    print()

    governance_rows = []
    def _force_officer_name(oid):
        oid_i = int(oid)
        if oid_i < 0:
            return f"({t('label.none')})"
        off = game_state.get_officer(oid_i)
        return _display_officer_name(off) if off is not None else t('label.unknown_officer')
    for city in cities:
        gov_id = int(getattr(city, 'governor_id', -1))
        mil_id = int(getattr(city, 'city_military_advisor_cache_id', -1))
        civ_id = int(getattr(city, 'city_civil_officer_cache_id', -1))
        delegate_type = int(getattr(city, 'delegate_type', 0))
        if gov_id >= 0 or mil_id >= 0 or civ_id >= 0 or delegate_type:
            governance_rows.append((city, gov_id, mil_id, civ_id, delegate_type))
    if governance_rows:
        print(f"  [{t('section.governance')}]")
        for city, gov_id, mil_id, civ_id, delegate_type in governance_rows[:12]:
            parts = []
            if gov_id >= 0:
                parts.append(f"{t('label.governor')}={_force_officer_name(gov_id)}")
            if mil_id >= 0:
                parts.append(f"{t('label.advisor')}={_force_officer_name(mil_id)}")
            if civ_id >= 0:
                parts.append(f"{t('label.chamberlain')}={_force_officer_name(civ_id)}")
            if delegate_type:
                parts.append(f"{t('label.governance')}={t('label.delegated')}")
            print(f"    {_display_city_name(city)}: " + "  ".join(parts))
        if len(governance_rows) > 12:
            print(f"    ... +{len(governance_rows) - 12}")
        print()

    alliance_terms = getattr(force, 'alliance_terms', {}) or {}
    if isinstance(alliance_terms, dict) and alliance_terms:
        print(f"  [{t('section.alliance')}]")
        for target_id, term in sorted(alliance_terms.items(), key=lambda kv: int(kv[0])):
            months = int(term) & 0x3F
            relation = t('alliance.formal') if (int(term) & 0x80) else t('alliance.informal')
            target_force = game_state.get_force(int(target_id))
            target_name = _display_force_name(target_force) if target_force is not None else t('label.unknown_force')
            print(f"    {t('alliance.line', target_name=target_name, relation=relation, months=months)}")
        print()

    captives = [o for o in officers if bool(getattr(o, 'is_captured', False))]
    if captives:
        print(f"  [{t('section.captives')}]")
        for off in captives[:12]:
            holder_city = game_state.get_city(int(getattr(off, 'city_id', -1)))
            holder_city_name = _display_city_name(holder_city) if holder_city is not None else t('label.unknown_city')
            holder_force = game_state.get_force(int(getattr(holder_city, 'force_id', -1))) if holder_city is not None else None
            holder_force_name = _display_force_name(holder_force) if holder_force is not None else f"({t('label.none')})"
            print(f"    {_display_officer_name(off)}: {holder_city_name} / {holder_force_name}")
        if len(captives) > 12:
            print(f"    ... +{len(captives) - 12}")
        print()

    target_force_slot = int(getattr(force, 'target_force_slot', -1))
    target_city_id = int(getattr(force, 'target_city_id', -1))
    diplomacy_descriptor = int(getattr(force, 'diplomacy_descriptor_field', 0)) & 0xFFFF
    if target_force_slot >= 0 or target_city_id >= 0 or diplomacy_descriptor:
        partner_force = game_state.get_force(target_force_slot) if target_force_slot >= 0 else None
        special_names = {
            21: t('diplomacy.special.nanman'),
            22: t('diplomacy.special.qiang'),
            23: t('diplomacy.special.wuhuan'),
            24: t('diplomacy.special.shanyue'),
        }
        partner_name = _display_force_name(partner_force) if partner_force is not None else special_names.get(target_force_slot, t('label.unknown_force'))
        target_city = game_state.get_city(target_city_id) if target_city_id >= 0 else None
        target_city_name = _display_city_name(target_city) if target_city is not None else t('label.unknown_city')
        owner_force = game_state.get_force(int(getattr(target_city, 'force_id', -1))) if target_city is not None else None
        owner_name = _display_force_name(owner_force) if owner_force is not None else f"({t('label.none')})"
        label = t('diplomacy.request_attack_target') if target_force_slot >= 21 and diplomacy_descriptor == 0 else t('diplomacy.joint_attack_target')
        print(f"  [{label}]")
        print(f"    {t('diplomacy.cooperation_line', partner=partner_name, target_city=target_city_name, owner=owner_name)}")
        print()

    # Top officers
    top = sorted(officers, key=lambda o: o.leadership + o.martial + o.intelligence, reverse=True)[:10]
    print(f"  [{t('section.main_officers')}]")
    header = (
        f"{_pad_display(t('label.name'), 10)} {_rpad_display(t('label.leadership'), 4)} {_rpad_display(t('label.martial'), 4)} "
        f"{_rpad_display(t('label.intelligence'), 4)} {_rpad_display(t('label.officer_loyalty'), 4)}"
    )
    print(f"    {header}")
    print("    " + "-" * _display_width(header))
    for off in top:
        loyalty_str = t('label.ruler') if off.id == force.ruler_id else f'{off.loyalty:4d}'
        print(f"    {_pad_display(_display_officer_name(off), 10)} {off.leadership:4d} {off.martial:4d} "
              f"{off.intelligence:4d} {loyalty_str}")
    print()
    return
# ============================================================
# Battle Display
# ============================================================

# Hex grid characters
HEX_EMPTY = '  .  '
HEX_UNIT_ATK = ' [A] '
HEX_UNIT_DEF = ' [D] '
HEX_TERRAIN = {
    0x00: '  #  ',   # Impassable
    0x01: '  .  ',
    0x02: '  T  ',
    0x03: '  M  ',
    0x04: '  ~  ',
    0x05: '  C  ',
    0x06: '  =  ',
    0x07: '  G  ',
    0x08: '  S  ',
    0x09: '  R  ',
    0x0A: '  ^  ',
    0x0B: '  ~  ',
    0x0C: '  #  ',
    0x0D: '  #  ',
    0x0E: '  #  ',
    0x0F: '  *  ',
}


def _battle_terrain_code(battle_state, x: int, y: int) -> int:
    low_layer = getattr(battle_state, 'terrain_low_layer', b'')
    idx = int(y) * 20 + int(x)
    if isinstance(low_layer, (bytes, bytearray, memoryview)):
        raw = bytes(low_layer)
        if 0 <= idx < len(raw):
            return int(raw[idx]) & 0x0F
    elif low_layer:
        try:
            if len(low_layer) == int(getattr(battle_state, 'map_height', 0)) and not isinstance(low_layer[0], int):
                return int(low_layer[int(y)][int(x)]) & 0x0F
            if 0 <= idx < len(low_layer):
                return int(low_layer[idx]) & 0x0F
        except Exception:
            pass

    terrain = getattr(battle_state, 'terrain', None)
    try:
        if terrain and int(y) < len(terrain) and int(x) < len(terrain[int(y)]):
            return int(terrain[int(y)][int(x)]) & 0x0F
    except Exception:
        pass
    return 0x01


def display_battle_grid(
    battle_state,
    officers: dict,
    highlight_unit_id: int = -1,
    cell_marks: dict[tuple[int, int], str] | None = None,
):
    """Display the battle hex grid with units."""
    w = min(battle_state.map_width, 20)
    h = min(battle_state.map_height, 12)
    grid_width = max(70, 6 + w * BATTLE_CELL_WIDTH)
    print_header(t("battle.title"), width=grid_width)

    marks = dict(cell_marks or {})
    side_indexes = _battle_unit_side_indexes(battle_state)

    # Column headers
    header = "     "
    for x in range(w):
        header += _battle_cell(f"{x:02d}")
    print(header)
    print()

    for y in range(h):
        # Offset for hex grid (odd rows shifted right)
        offset = "  " if y % 2 == 1 else ""
        row_str = f" {y:2d} {offset}"

        for x in range(w):
            # Check for units at this position
            unit_here = None
            for u in battle_state.units:
                if u.is_alive and u.x == x and u.y == y:
                    unit_here = u
                    break

            if unit_here:
                marker = _battle_unit_marker(battle_state, unit_here, side_indexes)
                if (x, y) in marks:
                    cell = _battle_cell(f"{str(marks[(x, y)])[:2]}{marker}")
                elif unit_here.id == highlight_unit_id:
                    cell = _battle_cell(f"*{marker}*")
                elif unit_here.force_id == battle_state.attacker_force_id:
                    cell = _battle_cell(f"[{marker}]")
                else:
                    cell = _battle_cell(f"({marker})")
            elif (x, y) in marks:
                cell = _battle_cell(str(marks[(x, y)])[:3])
            else:
                terrain_id = _battle_terrain_code(battle_state, x, y)
                cell = _battle_cell(HEX_TERRAIN.get(terrain_id, '  ?  '))

            row_str += cell

        print(row_str)

    print()
    print(f"  {t('battle.map.axis_hint')}")
    print(f"  {t('battle.map.unit_legend')}")
    print(f"  {t('battle.map.terrain_legend')}")
    if marks:
        print(f"  {t('battle.map.marker_hint')}")
    print()


def _battle_unit_side_indexes(battle_state) -> dict[int, int]:
    atk_no = 0
    def_no = 0
    out: dict[int, int] = {}
    for unit in list(getattr(battle_state, 'units', []) or []):
        if not bool(getattr(unit, 'is_alive', False)):
            continue
        if int(getattr(unit, 'force_id', -1)) == int(getattr(battle_state, 'attacker_force_id', -2)):
            atk_no += 1
            out[int(getattr(unit, 'id', -1))] = atk_no
        elif int(getattr(unit, 'force_id', -1)) == int(getattr(battle_state, 'defender_force_id', -2)):
            def_no += 1
            out[int(getattr(unit, 'id', -1))] = def_no
    return out


def _battle_unit_marker(battle_state, unit, side_indexes: dict[int, int]) -> str:
    idx = int(side_indexes.get(int(getattr(unit, 'id', -1)), 0))
    if str(get_language()).lower() == "en":
        prefix = "A" if int(getattr(unit, 'force_id', -1)) == int(getattr(battle_state, 'attacker_force_id', -2)) else "D"
    else:
        prefix = "攻" if int(getattr(unit, 'force_id', -1)) == int(getattr(battle_state, 'attacker_force_id', -2)) else "守"
    return f"{prefix}{idx}"


def display_battle_status(battle_state, officers: dict):
    """Display battle unit status summary."""
    left_title = f"[{t('battle.attacker')}]"
    right_title = f"[{t('battle.defender')}]"
    header = _battle_status_header()
    side_width = max(58, _display_width(header))
    column_gap = "  "
    print(f"  {_pad_display(left_title, side_width)}{column_gap}{right_title}")
    print_separator('-', side_width * 2 + _display_width(column_gap) + 2)

    atk_units = [u for u in battle_state.units if u.force_id == battle_state.attacker_force_id and u.is_alive]
    def_units = [u for u in battle_state.units if u.force_id == battle_state.defender_force_id and u.is_alive]
    side_indexes = _battle_unit_side_indexes(battle_state)

    max_rows = max(len(atk_units), len(def_units))
    print(f"  {_pad_display(header, side_width)}{column_gap}{header}")

    for i in range(max_rows):
        left = ""
        right = ""

        if i < len(atk_units):
            left = _battle_status_line(battle_state, atk_units[i], officers, side_indexes)

        if i < len(def_units):
            right = _battle_status_line(battle_state, def_units[i], officers, side_indexes)

        print(f"  {_pad_display(left, side_width)}{column_gap}{right}")

    print()

    # Weather/wind info
    weather_names = [t('weather.clear'), t('weather.cloudy'), t('weather.rain_clouds'), t('weather.rain'), t('weather.storm')]
    wind_names = [t('wind.up'), t('wind.up_right'), t('wind.down_right'), t('wind.down'), t('wind.down_left'), t('wind.up_left')]

    w = battle_state.weather if battle_state.weather < len(weather_names) else 0
    if battle_state.wind_state == 2:
        wind_label = t('wind.none')
    else:
        wd = battle_state.wind_direction if battle_state.wind_direction < len(wind_names) else 0
        wind_label = wind_names[wd]

    print(f"  {t('battle.turn_status', turn=battle_state.turn_number, weather=weather_names[w], wind=wind_label)}")
    print()


def _battle_status_header() -> str:
    return (
        f"{_pad_display(t('label.map_marker'), 6)} "
        f"{_pad_display(t('label.name'), 12)} "
        f"{_pad_display(t('label.position_short'), 7)} "
        f"{_pad_display(t('label.unit_type'), 8)} "
        f"{_pad_display(t('label.troops'), 10)} "
        f"{_rpad_display(t('label.morale_short'), 4)} "
        f"{_rpad_display(t('label.training_short'), 4)} "
        f"{_rpad_display(t('label.action_power'), 4)} "
        f"{_rpad_display(t('label.action_available'), 4)} "
        f"{_rpad_display(t('label.move_available'), 4)} "
        f"{_pad_display(t('label.status'), 10)}"
    )


def _battle_status_line(battle_state, unit, officers: dict, side_indexes: dict[int, int]) -> str:
    off = officers.get(int(getattr(unit, 'officer_id', -1)))
    name = _display_officer_name(off)
    marker = _battle_unit_marker(battle_state, unit, side_indexes)
    x = int(getattr(unit, 'x', -1))
    y = int(getattr(unit, 'y', -1))
    xy = f"({x},{y})" if x >= 0 and y >= 0 else "-"
    hp_bar = _progress_bar(int(getattr(unit, 'soldiers', 0)), int(getattr(unit, 'max_soldiers', 0)), 8)
    troops = int(getattr(unit, 'soldiers', 0))
    morale = int(getattr(unit, 'morale', 0))
    training = int(getattr(unit, 'training', getattr(off, 'training', 0)) or 0)
    action = _battle_unit_action_power(unit, off)
    can_act = t('label.yes_short') if bool(getattr(unit, 'can_act', True)) else t('label.no_short')
    can_move = t('label.yes_short') if bool(getattr(unit, 'can_move', True)) else t('label.no_short')
    return (
        f"{_pad_display(marker, 6)} "
        f"{_pad_display(name, 12)} "
        f"{_pad_display(xy, 7)} "
        f"{_pad_display(_battle_status_unit_type_label(unit), 8)} "
        f"{hp_bar} {troops:5d} "
        f"{morale:4d} "
        f"{training:4d} "
        f"{action:4d} "
        f"{_rpad_display(can_act, 4)} "
        f"{_rpad_display(can_move, 4)} "
        f"{_pad_display(_battle_status_text(battle_state, unit), 10)}"
    )


def _battle_unit_action_power(unit, officer) -> int:
    for obj in (unit, officer):
        if obj is None:
            continue
        for attr in ('runtime_readiness_byte', 'battle_runtime_b16', 'readiness', 'movement', 'mobility'):
            try:
                value = int(getattr(obj, attr))
            except Exception:
                continue
            if value >= 0:
                return value
    return 0


def _battle_status_unit_type_label(unit) -> str:
    keys = {
        0: "unit.infantry",
        1: "unit.cavalry",
        2: "unit.crossbow",
        3: "unit.strong_crossbow",
        4: "unit.auto_crossbow",
        5: "unit.ram",
        6: "unit.catapult",
    }
    try:
        code = int(getattr(unit, "unit_type", 0))
    except Exception:
        code = 0
    return t(keys.get(code, "unit.infantry"))


def _battle_status_text(battle_state, unit) -> str:
    labels: list[str] = []
    if bool(getattr(unit, "is_confused", False)):
        labels.append(t("battle.info.status.confused"))
    if bool(getattr(unit, "is_paralyzed", False)):
        labels.append(t("battle.info.status.chained"))
    if bool(getattr(unit, "is_stunned", False)):
        labels.append(t("battle.info.status.stunned"))
    fire_cells = set(tuple(v) for v in tuple(getattr(battle_state, "fire_cells", ()) or ()))
    if (int(getattr(unit, "x", -1)), int(getattr(unit, "y", -1))) in fire_cells:
        labels.append(t("battle.info.status.fire"))
    return " / ".join(labels) if labels else t("battle.info.status.normal")


# ============================================================
# Menu Display
# ============================================================

def display_menu(title: str, options: list[tuple[str, str]], show_back: bool = True) -> str:
    """Display a numbered menu and get user choice.

    options: list of (key, display_text) tuples.
    Returns the selected key.
    """
    print()
    print(f"  [{title}]")
    print_separator('-', 40)

    for i, (key, text) in enumerate(options, 1):
        print(f"  {i}. {text}")

    if show_back:
        print(f"  0. {t('menu.back')}")

    print()

    while True:
        try:
            choice = input(f"  {t('menu.choice_prompt')}> ").strip()
            if not choice:
                continue
            if choice == '0' and show_back:
                return 'back'
            idx = int(choice) - 1
            if 0 <= idx < len(options):
                return options[idx][0]
        except EOFError:
            return options[-1][0] if options else 'back'
        except ValueError:
            pass
        print(f"  {t('menu.invalid_choice')}")


def display_officer_select(officers: list, prompt: str | None = None) -> Optional[int]:
    """Display officer selection list and return selected officer ID."""
    if not officers:
        print(f"  {t('select.no_officers')}")
        return None

    prompt_text = prompt if prompt is not None else t("select.officer")
    print(f"\n  [{prompt_text}]")
    header = (
        f"{_rpad_display('#', 3)} {_pad_display(t('label.name'), 10)} {_rpad_display(t('label.leadership'), 4)} "
        f"{_rpad_display(t('label.martial'), 4)} {_rpad_display(t('label.intelligence'), 4)} {_rpad_display(t('label.politics'), 4)} "
        f"{_rpad_display(t('label.troops_short'), 6)} {_rpad_display(t('label.loyalty_short'), 4)} "
        f"{_rpad_display(t('label.morale_short'), 4)} {_rpad_display(t('label.training_short'), 4)} "
        f"{_rpad_display(t('label.action_available'), 4)}"
    )
    print(f"    {header}")
    print("    " + "-" * _display_width(header))

    for i, off in enumerate(officers, 1):
        can_act = t('label.no_short') if bool(getattr(off, 'has_acted', False)) else t('label.yes_short')
        print(f"    {i:3d} {_pad_display(_display_officer_name(off), 10)} {getattr(off, 'leadership', 0):4d} {getattr(off, 'martial', 0):4d} "
              f"{getattr(off, 'intelligence', 0):4d} {getattr(off, 'politics', 0):4d} "
              f"{getattr(off, 'unit_soldiers', 0):6d} {getattr(off, 'loyalty', 0):4d} "
              f"{getattr(off, 'morale', 0):4d} {getattr(off, 'training', 0):4d} "
              f"{_rpad_display(can_act, 4)}")

    print(f"    0   {t('menu.back')}")
    print()

    while True:
        try:
            choice = input(f"  {t('menu.choice_prompt')}> ").strip()
            if choice == '0':
                return None
            idx = int(choice) - 1
            if 0 <= idx < len(officers):
                return officers[idx].id
        except (ValueError, EOFError):
            pass
        print(f"  {t('menu.invalid_choice')}")


def display_city_select(cities: list, prompt: str | None = None, state: object | None = None) -> Optional[int]:
    """Display city selection list and return selected city ID."""
    if not cities:
        print(f"  {t('select.no_cities')}")
        return None

    if state is not None and getattr(state, 'cities', None):
        highlight = {int(getattr(c, 'id', -1)) for c in cities}
        current_force_id = int(getattr(state, 'active_force_id', -1))
        for line in render_strategic_map(
            list(getattr(state, 'cities', []) or []),
            list(getattr(state, 'forces', []) or []),
            current_force_id,
            highlight_city_ids=highlight,
        ):
            print(line)
        print(f"  {t('map.select_hint')}")

    prompt_text = prompt if prompt is not None else t("select.city")
    print(f"\n  [{prompt_text}]")
    show_owner = state is not None
    header = (
        f"{_rpad_display('#', 3)} {_pad_display(t('label.name'), 10)} "
        + (f"{_pad_display(t('label.owner'), 10)} " if show_owner else "")
        +
        f"{_rpad_display(t('label.gold_short'), 6)} "
        f"{_rpad_display(t('label.food_short'), 6)} "
        f"{_rpad_display(t('label.population_short'), 8)} "
        f"{_rpad_display(t('label.development_short'), 4)} "
        f"{_rpad_display(t('label.commerce_short'), 4)} "
        f"{_rpad_display(t('label.tech_short'), 4)} "
        f"{_rpad_display(t('label.flood_short'), 4)} "
        f"{_rpad_display(t('label.people_loyalty_short'), 4)} "
        f"{_rpad_display(t('label.troops_short'), 6)} "
        f"{_rpad_display(t('label.officers_short'), 4)}"
    )
    print(f"    {header}")
    print("    " + "-" * _display_width(header))
    for i, city in enumerate(cities, 1):
        population = int(getattr(city, 'population', 0)) * 100
        officer_count = len(list(getattr(city, 'stationed_officers', []) or []))
        owner_text = ""
        if show_owner:
            force_id = int(getattr(city, 'force_id', -1))
            if force_id < 0:
                owner_text = t("map.empty")
            else:
                force = state.get_force(force_id) if hasattr(state, "get_force") else None
                owner_text = _display_force_name(force)
        line = (
            f"{_rpad_display(i, 3)} {_pad_display(_display_city_name(city), 10)} "
            + (f"{_pad_display(owner_text, 10)} " if show_owner else "")
            +
            f"{int(getattr(city, 'gold', 0)):6d} "
            f"{int(getattr(city, 'food', 0)):6d} "
            f"{population:8d} "
            f"{int(getattr(city, 'development', 0)):4d} "
            f"{int(getattr(city, 'commerce', 0)):4d} "
            f"{int(getattr(city, 'tech', 0)):4d} "
            f"{int(getattr(city, 'flood_control', 0)):4d} "
            f"{int(getattr(city, 'loyalty_people', 0)):4d} "
            f"{int(getattr(city, 'draft_pool', 0)):6d} "
            f"{officer_count:4d}"
        )
        print(f"    {line}")
    print(f"    0   {t('menu.back')}")

    while True:
        try:
            choice = input(f"  {t('menu.choice_prompt')}> ").strip()
            if choice == '0':
                return None
            idx = int(choice) - 1
            if 0 <= idx < len(cities):
                return cities[idx].id
        except (ValueError, EOFError):
            pass
        print(f"  {t('menu.invalid_choice')}")


def confirm(prompt: str | None = None) -> bool:
    """Ask for yes/no confirmation."""
    prompt_text = prompt if prompt is not None else t("confirm.default_prompt")
    while True:
        try:
            choice = input(f"  {prompt_text} ({t('confirm.suffix')}) > ").strip().lower()
        except EOFError:
            return True
        if choice in ('y', 'yes', '是', '是的', 'はい', ''):
            return True
        if choice in ('n', 'no', '否', '不是', 'いいえ'):
            return False


def wait_for_key(prompt: str | None = None):
    """Wait for user to press Enter."""
    try:
        input(f"  {prompt if prompt is not None else t('common.press_enter')}")
    except EOFError:
        pass


def display_message(msg: str):
    """Display a game message."""
    print(f"\n  >>> {translate_output(msg)}")


def display_season_header(year: int, month: int):
    """Display the season/month header."""
    month_i = max(1, min(12, int(month)))
    if month_i <= 3:
        season_key = "spring"
    elif month_i <= 6:
        season_key = "summer"
    elif month_i <= 9:
        season_key = "autumn"
    else:
        season_key = "winter"
    label = t(
        "date.turn_header",
        year=int(year),
        month_name=t(f"date.month.{month_i}"),
        season_name=t(f"date.season.{season_key}"),
    )
    print()
    print_header(label, width=50)
    print()

# Static diagnostic labels kept close to the display module so snapshot smoke and
# translators can grep the exact mixed-language terms used in the CLI:
# - 重复 manufacture task
# - duplicate tasks
