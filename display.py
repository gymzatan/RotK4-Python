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
    from ..data.localization import t
except Exception:
    try:
        from localization import t  # type: ignore
    except Exception:
        def t(key: str, **kwargs):  # type: ignore
            defaults = {
                "menu.back": "返回",
                "menu.choice_prompt": "请选择",
                "menu.invalid_choice": "无效选择，请重新输入",
                "common.press_enter": "按回车继续...",
            }
            value = defaults.get(key, key)
            return value.format(**kwargs) if kwargs else value

from ..data.rom_caps import (
    CITY_DEV_MAX,
    CITY_COMMERCE_MAX,
    CITY_FLOOD_MAX,
    CITY_TECH_MAX,
    CITY_DEFENSE_MAX,
    CITY_DEFENSE_NO_WALL,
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


def _display_width(text: object) -> int:
    width = 0
    for ch in str(text):
        width += 2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1
    return width


def _pad_display(text: object, width: int) -> str:
    value = str(text)
    return value + " " * max(0, int(width) - _display_width(value))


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

def render_strategic_map(cities: list, forces: list, current_force_id: int = -1) -> list[str]:
    """Render the strategic map showing all cities and their ownership.

    Returns list of strings representing the map.
    """
    force_symbols = {}
    for force in forces:
        if force.is_alive:
            name = str(getattr(force, 'name', '') or f"势力{int(force.id)}")
            force_symbols[force.id] = name

    city_label_width = min(8, max(4, *(_display_width(getattr(city, 'name', '')) for city in cities or [])))
    force_label_width = min(8, max(4, *(_display_width(name) for name in force_symbols.values()), 4))

    lines = []
    lines.append("  " + "=" * MAP_WIDTH)
    lines.append("  " + "三国志IV 天下地図".center(MAP_WIDTH))
    lines.append("  " + "=" * MAP_WIDTH)

    # Build grid
    grid = [[' ' for _ in range(MAP_WIDTH)] for _ in range(MAP_HEIGHT)]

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
        city_name = _pad_display(
            _clip_display(str(getattr(city, 'name', '') or f"城{int(getattr(city, 'id', -1))}"), city_label_width),
            city_label_width,
        )
        force_name = _pad_display(
            _clip_display(force_symbols.get(city.force_id, "空" if city.force_id < 0 else "?"), force_label_width),
            force_label_width,
        )
        marker = f"[{city_name}:{force_name}]"
        marker_width = _display_width(marker)
        col = int(round((raw_x - min_x) * (MAP_WIDTH - marker_width) / x_span))
        row = max(0, min(MAP_HEIGHT - 1, row))
        col = max(0, min(MAP_WIDTH - marker_width, col))

        placed = False
        for row_delta, col_delta in (
            (0, 0), (0, 5), (0, -5), (1, 0), (-1, 0), (1, 5), (-1, -5),
            (2, 0), (-2, 0), (0, 10), (0, -10),
        ):
            rr = max(0, min(MAP_HEIGHT - 1, row + row_delta))
            cc = max(0, min(MAP_WIDTH - marker_width, col + col_delta))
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
    print_header(f"{city.name} ({city.name_ch})" if city.name_ch else city.name)

    if force_name:
        print(f"  势力: {force_name}")
    print(f"  太守: {officers[0].name if officers else '(空缺)'}")
    def _local_officer_name(oid):
        try:
            oid_i = int(oid)
        except Exception:
            oid_i = -1
        if oid_i < 0:
            return '(无)'
        for _off in officers:
            if int(getattr(_off, 'id', -2)) == oid_i:
                return getattr(_off, 'name', str(oid_i))
        return f'#{oid_i}'
    gov_id = int(getattr(city, 'governor_id', -1))
    mil_id = int(getattr(city, 'city_military_advisor_cache_id', -1))
    civ_id = int(getattr(city, 'city_civil_officer_cache_id', -1))
    delegate_type = int(getattr(city, 'delegate_type', 0))
    appointments = []
    if gov_id >= 0:
        appointments.append(f"太守: {_local_officer_name(gov_id)}")
    if mil_id >= 0:
        appointments.append(f"军师: {_local_officer_name(mil_id)}")
    if civ_id >= 0:
        appointments.append(f"侍中: {_local_officer_name(civ_id)}")
    if delegate_type:
        appointments.append("治理: 委任")
    if appointments:
        print("  [任命]")
        print("    " + "  ".join(appointments))
    print()

    # Resources
    print("  [资源]")
    print(f"    人口: {format_number(city.population * 100):>10s}    金: {format_number(city.gold):>8s}")
    print(f"    兵粮: {format_number(city.food):>10s}    兵力: {format_number(city.draft_pool):>8s}")
    print()

    # Infrastructure
    print("  [内政]")
    bar_dev = _progress_bar(city.development, CITY_DEV_MAX)
    bar_com = _progress_bar(city.commerce, CITY_COMMERCE_MAX)
    tech_val = int(getattr(city, 'tech', 0))
    bar_tech = _progress_bar(tech_val, CITY_TECH_MAX)
    def_val = 0 if int(city.defense_level) == CITY_DEFENSE_NO_WALL else int(city.defense_level)
    bar_def = _progress_bar(def_val, CITY_DEFENSE_MAX)
    bar_fld = _progress_bar(city.flood_control, CITY_FLOOD_MAX)
    print(f"    开发: {bar_dev} {city.development:3d}/{CITY_DEV_MAX}")
    print(f"    商业: {bar_com} {city.commerce:3d}/{CITY_COMMERCE_MAX}")
    print(f"    技术: {bar_tech} {tech_val:3d}/{CITY_TECH_MAX}")
    if int(city.defense_level) == CITY_DEFENSE_NO_WALL:
        print(f"    城防: {bar_def}  --/{CITY_DEFENSE_MAX} (无城墙)")
    else:
        print(f"    城防: {bar_def} {int(city.defense_level):3d}/{CITY_DEFENSE_MAX}")
    print(f"    治水: {bar_fld} {city.flood_control:3d}/{CITY_FLOOD_MAX}")
    print(f"    民忠: {city.loyalty_people:3d}/100")
    if hasattr(city, 'toboku') or hasattr(city, 'sanzoku'):
        print(
            f"    土木: {int(getattr(city, 'toboku', getattr(city, 'toboku', 0))) & 0xFF:3d}    "
            f"山贼: {int(getattr(city, 'sanzoku', getattr(city, 'sanzoku', 0))) & 0xFF:3d}"
        )

    # Armaments / inventory
    print("  [军备] (弩/马按“百”为单位)")
    print(
        f"    马:{city.horses:4d}/{CITY_HORSES_MAX}  "
        f"弩:{city.crossbows:4d}/{CITY_CROSSBOWS_MAX}  "
        f"强弩:{city.strong_crossbows:4d}/{CITY_STRONG_CROSSBOWS_MAX}  "
        f"连弩:{city.auto_crossbows:4d}/{CITY_AUTO_CROSSBOWS_MAX}"
    )
    print(
        f"    冲车:{city.battering_rams:3d}/{CITY_RAM_MAX}  "
        f"投石车:{city.catapults:3d}/{CITY_CATAPULT_MAX}"
    )

    try:
        from ..game.commands import get_manufacture_runtime_snapshot
        _manu_snapshot = get_manufacture_runtime_snapshot(city, officers)
    except Exception:
        _manu_snapshot = None
    if isinstance(_manu_snapshot, dict) and bool(_manu_snapshot.get('active', False)):
        actor = str(_manu_snapshot.get('actor_name', '') or _manu_snapshot.get('raw_actor_name', '') or '?')
        print(
            f"    制造中: {_manu_snapshot.get('choice_name', '(无)')} x{int(_manu_snapshot.get('qty', 0) or 0)}"
            f"（执行武将:{actor}，剩余{int(_manu_snapshot.get('remaining_months', 0) or 0)}/"
            f"{int(_manu_snapshot.get('initial_months', 0) or 0)}月）"
        )
    elif bool(getattr(city, 'manufacture_active', False)):
        print(f"    制造中: {city.manufacture_choice_name} x{int(getattr(city, 'manufacture_count', 0))}")

    if any(int(getattr(city, attr, 0)) for attr in ('merchant_bits', 'rice_sell_rate', 'rice_buy_rate', 'xbow_price', 'strong_xbow_price', 'horse_price')):
        print("  [商人]")
        tags = []
        if bool(int(getattr(city, 'merchant_bits', 0)) & 0x2000):
            tags.append('米売')
        if bool(int(getattr(city, 'merchant_bits', 0)) & 0x1000):
            tags.append('米買')
        if bool(int(getattr(city, 'merchant_bits', 0)) & 0x8000):
            tags.append('武器')
        if bool(int(getattr(city, 'merchant_bits', 0)) & 0x4000):
            tags.append('軍馬')
        print(f"    可用: {'/'.join(tags) if tags else '(无)'}")
        print(
            f"    米売 1:{int(getattr(city, 'rice_sell_rate', 0)):2d} 额度:{int(getattr(city, 'rice_sell_quota', 0)):5d}   "
            f"米買 {int(getattr(city, 'rice_buy_rate', 0)):2d}:1 额度:{int(getattr(city, 'rice_buy_quota', 0)):5d}"
        )
        print(
            f"    弩 {int(getattr(city, 'xbow_price', 0)):2d} / 強弩 {int(getattr(city, 'strong_xbow_price', 0)):2d} / 軍馬 {int(getattr(city, 'horse_price', 0)):2d}   "
            f"额度: 弩{int(getattr(city, 'xbow_quota', 0)):4d} 強{int(getattr(city, 'strong_xbow_quota', 0)):4d} 馬{int(getattr(city, 'horse_quota', 0)):4d}"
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
    print(f"    本月剩余时间: {remaining_days:2d}/30")

    # City tasks (ROM-style 录入→耗时→结算).
    # Normally empty because the CLI executes tasks to completion immediately,
    # but keeping it visible helps verify alignment and supports future async/parallel task tracing.
    tasks = getattr(city, 'tasks', None) or []
    if tasks:
        print("    进行中的任务:")
        for t in tasks:
            cmd_type = getattr(t, 'cmd_type', -1)
            tr = getattr(t, 'turns_remaining', 0)
            tt = getattr(t, 'turns_total', 0)
            print(f"      - 任务{cmd_type}: 剩余{tr}/{tt}天")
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
        kind_names = {0: "开发", 1: "治水", 2: "商业", 3: "技术"}
        print("    CITY 内政任务:")
        for kind, inv, oids in sorted(active_policy, key=lambda x: x[0]):
            names = []
            for oid in oids:
                off = next((o for o in officers if o.id == oid), None)
                if off is None:
                    off = None
                if off is not None:
                    names.append(off.name)
                else:
                    names.append(str(oid))
            off_str = "/".join(names) if names else "(无)"
            print(f"      - {kind_names.get(kind, str(kind))}: 武将={off_str} 投资={inv}")

    if getattr(city, 'flags55_training_pending', False):
        training_names = [o.name for o in officers if bool(getattr(o, 'training_kind4_pending', False))]
        if training_names:
            print(f"    训练中: {'、'.join(training_names)}")

    print()

    # Stationed officers
    if officers:
        print("  [武将]")
        print(f"    {'姓名':8s} {'统率':4s} {'武力':4s} {'知力':4s} {'政治':4s} {'魅力':4s} {'兵力':>6s}")
        print("    " + "-" * 48)
        for off in officers:
            print(f"    {off.name:8s} {off.leadership:4d} {off.martial:4d} "
                  f"{off.intelligence:4d} {off.politics:4d} {off.charm:4d} "
                  f"{off.unit_soldiers:>6d}")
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
    print_header(f"武将: {officer.name}")

    print(f"  ID: {officer.id}  年齢: {officer.age}  忠诚: {officer.loyalty}  训练: {officer.training}")
    print()

    # Stats with bars (show item bonus if equipped)
    base_stats = [
        ('统率', officer.leadership, officer.effective_leadership),
        ('武力', officer.martial, officer.effective_martial),
        ('知力', officer.intelligence, officer.effective_intelligence),
        ('政治', officer.politics, officer.effective_politics),
        ('魅力', officer.charm, officer.effective_charm),
    ]
    print("  [能力值]")
    for name, base, effective in base_stats:
        bar = _progress_bar(min(effective, 100), 100, 20)
        if effective > base:
            print(f"    {name}: {bar} {base:3d} (+{effective - base})")
        else:
            print(f"    {name}: {bar} {base:3d}")

    # Item (D4:D841)
    if officer.item_id >= 0:
        item_name = get_item_name(officer.item_id, english=False)
        print()
        print(f"  [所持品] {item_name}")

    # Military skills
    mil_stats = [
        ('步兵', officer.infantry),
        ('弓兵', officer.archers),
        ('骑兵', officer.cavalry),
        ('水军', officer.naval),
    ]
    print()
    print("  [兵科适性]")
    for name, val in mil_stats:
        grade = _stat_grade(val)
        print(f"    {name}: {grade} ({val})")

    # Special abilities
    skills = officer.skills
    if skills:
        print()
        print("  [特技]")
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
    print_header(f"势力: {force.name}")

    ruler = game_state.get_officer(force.ruler_id)
    print(f"  君主: {ruler.name if ruler else '(无)'}")
    print(f"  都市数: {len(force.cities)}  武将数: {len(force.officers)}")
    print()

    # Resources summary
    total_gold = sum(c.gold for c in cities)
    total_food = sum(c.food for c in cities)
    total_pop = sum(c.population for c in cities) * 100
    total_troops = sum(c.draft_pool for c in cities)

    print(f"  总金: {format_number(total_gold):>12s}  总粮: {format_number(total_food):>12s}")
    print(f"  总人口: {format_number(total_pop):>10s}  总兵力: {format_number(total_troops):>10s}")
    print()

    # Cities
    print("  [领地]")
    for city in cities:
        print(f"    {city.name:8s}  开发:{city.development:3d} 商业:{city.commerce:3d} "
              f"金:{city.gold:>6d} 粮:{city.food:>6d}")
    print()

    governance_rows = []
    def _force_officer_name(oid):
        oid_i = int(oid)
        if oid_i < 0:
            return '(无)'
        off = game_state.get_officer(oid_i)
        return off.name if off is not None else f'#{oid_i}'
    for city in cities:
        gov_id = int(getattr(city, 'governor_id', -1))
        mil_id = int(getattr(city, 'city_military_advisor_cache_id', -1))
        civ_id = int(getattr(city, 'city_civil_officer_cache_id', -1))
        delegate_type = int(getattr(city, 'delegate_type', 0))
        if gov_id >= 0 or mil_id >= 0 or civ_id >= 0 or delegate_type:
            governance_rows.append((city, gov_id, mil_id, civ_id, delegate_type))
    if governance_rows:
        print("  [任命与委任]")
        for city, gov_id, mil_id, civ_id, delegate_type in governance_rows[:12]:
            parts = []
            if gov_id >= 0:
                parts.append(f"太守={_force_officer_name(gov_id)}")
            if mil_id >= 0:
                parts.append(f"军师={_force_officer_name(mil_id)}")
            if civ_id >= 0:
                parts.append(f"侍中={_force_officer_name(civ_id)}")
            if delegate_type:
                parts.append("治理=委任")
            print(f"    {city.name}: " + "  ".join(parts))
        if len(governance_rows) > 12:
            print(f"    ... 另有 {len(governance_rows) - 12} 城")
        print()

    alliance_terms = getattr(force, 'alliance_terms', {}) or {}
    if isinstance(alliance_terms, dict) and alliance_terms:
        print("  [同盟]")
        for target_id, term in sorted(alliance_terms.items(), key=lambda kv: int(kv[0])):
            months = int(term) & 0x3F
            relation = '正式' if (int(term) & 0x80) else '非正式'
            target_force = game_state.get_force(int(target_id))
            target_name = target_force.name if target_force is not None else str(target_id)
            print(f"    {target_name}: {relation}同盟，剩余{months}个月")
        print()

    captives = [o for o in officers if bool(getattr(o, 'is_captured', False))]
    if captives:
        print("  [俘虏]")
        for off in captives[:12]:
            holder_city = game_state.get_city(int(getattr(off, 'city_id', -1)))
            holder_city_name = holder_city.name if holder_city is not None else str(getattr(off, 'city_id', -1))
            holder_force = game_state.get_force(int(getattr(holder_city, 'force_id', -1))) if holder_city is not None else None
            holder_force_name = holder_force.name if holder_force is not None else '(无)'
            print(f"    {off.name}: 扣押地={holder_city_name} / 所属={holder_force_name}")
        if len(captives) > 12:
            print(f"    ... 另有 {len(captives) - 12} 名被扣押武将")
        print()

    target_force_slot = int(getattr(force, 'target_force_slot', -1))
    target_city_id = int(getattr(force, 'target_city_id', -1))
    diplomacy_descriptor = int(getattr(force, 'diplomacy_descriptor_field', 0)) & 0xFFFF
    if target_force_slot >= 0 or target_city_id >= 0 or diplomacy_descriptor:
        partner_force = game_state.get_force(target_force_slot) if target_force_slot >= 0 else None
        special_names = {21: '南蛮', 22: '羌', 23: '乌丸', 24: '山越'}
        partner_name = partner_force.name if partner_force is not None and getattr(partner_force, 'name', '') else special_names.get(target_force_slot, str(target_force_slot))
        target_city = game_state.get_city(target_city_id) if target_city_id >= 0 else None
        target_city_name = target_city.name if target_city is not None else str(target_city_id)
        owner_force = game_state.get_force(int(getattr(target_city, 'force_id', -1))) if target_city is not None else None
        owner_name = owner_force.name if owner_force is not None else '(无)'
        label = '要请侵攻目标' if target_force_slot >= 21 and diplomacy_descriptor == 0 else '共同作战目标'
        print(f"  [{label}]")
        print(f"    协作方: {partner_name}  目标城: {target_city_name}  当前守方: {owner_name}")
        print()

    # Top officers
    top = sorted(officers, key=lambda o: o.leadership + o.martial + o.intelligence, reverse=True)[:10]
    print("  [主要武将]")
    print(f"    {'姓名':8s} {'统率':4s} {'武力':4s} {'知力':4s} {'忠诚':4s}")
    print("    " + "-" * 36)
    for off in top:
        loyalty_str = '君主' if off.id == force.ruler_id else f'{off.loyalty:4d}'
        print(f"    {off.name:8s} {off.leadership:4d} {off.martial:4d} "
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
    0: '  .  ',   # Plains
    1: ' /\\ ',   # Forest
    2: ' /M\\ ',  # Mountain
    3: ' ~~~ ',   # River
    4: ' === ',   # Bridge
    5: ' [C] ',   # Castle
    6: ' |G| ',   # Gate
    7: ' ### ',   # Wall
    8: ' ,,, ',   # Marsh
    9: ' ~~~ ',   # Sea
}


def display_battle_grid(battle_state, officers: dict, highlight_unit_id: int = -1):
    """Display the battle hex grid with units."""
    print_header("战场", width=70)

    w = min(battle_state.map_width, 15)
    h = min(battle_state.map_height, 12)

    # Column headers
    header = "     "
    for x in range(w):
        header += f" {x:3d}  "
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
                off = officers.get(unit_here.officer_id)
                name_ch = off.name[0] if off and off.name else '?'
                if unit_here.id == highlight_unit_id:
                    cell = f"*{name_ch}* "
                elif unit_here.force_id == battle_state.attacker_force_id:
                    cell = f"[{name_ch}] "
                else:
                    cell = f"({name_ch}) "
            else:
                # Terrain
                if battle_state.terrain and y < len(battle_state.terrain) and x < len(battle_state.terrain[y]):
                    t = battle_state.terrain[y][x]
                else:
                    t = 0

                terrain_chars = {
                    0: '  .  ', 1: '  T  ', 2: '  M  ',
                    3: '  ~  ', 4: '  =  ', 5: '  C  ',
                    6: '  G  ', 7: '  #  ', 8: '  ,  ',
                    9: '  ~  ',
                }
                cell = terrain_chars.get(t, '  .  ')

            row_str += cell

        print(row_str)

    print()


def display_battle_status(battle_state, officers: dict):
    """Display battle unit status summary."""
    print("  [攻方]                          [守方]")
    print_separator('-', 60)

    atk_units = [u for u in battle_state.units if u.force_id == battle_state.attacker_force_id and u.is_alive]
    def_units = [u for u in battle_state.units if u.force_id == battle_state.defender_force_id and u.is_alive]

    max_rows = max(len(atk_units), len(def_units))

    for i in range(max_rows):
        left = ''
        right = ''

        if i < len(atk_units):
            u = atk_units[i]
            off = officers.get(u.officer_id)
            name = off.name if off else '???'
            hp_bar = _progress_bar(u.soldiers, u.max_soldiers, 8)
            left = f"  {name:6s} {hp_bar} {u.soldiers:>5d} M:{u.morale:2d}"

        if i < len(def_units):
            u = def_units[i]
            off = officers.get(u.officer_id)
            name = off.name if off else '???'
            hp_bar = _progress_bar(u.soldiers, u.max_soldiers, 8)
            right = f"  {name:6s} {hp_bar} {u.soldiers:>5d} M:{u.morale:2d}"

        print(f"{left:<30s}{right}")

    print()

    # Weather/wind info
    weather_names = ['晴', '曇', '雨雲', '雨', '豪雨']
    wind_names = ['上', '右上', '右下', '下', '左下', '左上']

    w = battle_state.weather if battle_state.weather < len(weather_names) else 0
    if battle_state.wind_state == 2:
        wind_label = '無風'
    else:
        wd = battle_state.wind_direction if battle_state.wind_direction < len(wind_names) else 0
        wind_label = wind_names[wd]

    print(f"  第{battle_state.turn_number}回合  天气:{weather_names[w]}  "
          f"风向:{wind_label}")
    print()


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


def display_officer_select(officers: list, prompt: str = "选择武将") -> Optional[int]:
    """Display officer selection list and return selected officer ID."""
    if not officers:
        print("  没有可选武将")
        return None

    print(f"\n  [{prompt}]")
    print(f"    {'#':>3s} {'姓名':8s} {'统率':4s} {'武力':4s} {'知力':4s} {'政治':4s}")
    print("    " + "-" * 40)

    for i, off in enumerate(officers, 1):
        print(f"    {i:3d} {off.name:8s} {off.leadership:4d} {off.martial:4d} "
              f"{off.intelligence:4d} {off.politics:4d}")

    print(f"    0   返回")
    print()

    while True:
        try:
            choice = input("  请选择> ").strip()
            if choice == '0':
                return None
            idx = int(choice) - 1
            if 0 <= idx < len(officers):
                return officers[idx].id
        except (ValueError, EOFError):
            pass
        print("  无效选择")


def display_city_select(cities: list, prompt: str = "选择城市") -> Optional[int]:
    """Display city selection list and return selected city ID."""
    if not cities:
        print("  没有可选城市")
        return None

    print(f"\n  [{prompt}]")
    for i, city in enumerate(cities, 1):
        print(f"    {i:3d}. {city.name:8s} (开发:{city.development:3d} 兵力:{city.draft_pool:>5d})")
    print(f"      0. 返回")

    while True:
        try:
            choice = input("  请选择> ").strip()
            if choice == '0':
                return None
            idx = int(choice) - 1
            if 0 <= idx < len(cities):
                return cities[idx].id
        except (ValueError, EOFError):
            pass
        print("  无效选择")


def confirm(prompt: str = "确认？") -> bool:
    """Ask for yes/no confirmation."""
    while True:
        try:
            choice = input(f"  {prompt} (y/n) > ").strip().lower()
        except EOFError:
            return True
        if choice in ('y', 'yes', '是', ''):
            return True
        if choice in ('n', 'no', '否'):
            return False


def wait_for_key(prompt: str | None = None):
    """Wait for user to press Enter."""
    try:
        input(f"  {prompt if prompt is not None else t('common.press_enter')}")
    except EOFError:
        pass


def display_message(msg: str):
    """Display a game message."""
    print(f"\n  >>> {msg}")


def display_season_header(year: int, month: int):
    """Display the season/month header."""
    seasons = {
        1: '春', 2: '春', 3: '春',
        4: '夏', 5: '夏', 6: '夏',
        7: '秋', 8: '秋', 9: '秋',
        10: '冬', 11: '冬', 12: '冬',
    }
    season = seasons.get(month, '')
    month_names = ['', '一月', '二月', '三月', '四月', '五月', '六月',
                   '七月', '八月', '九月', '十月', '十一月', '十二月']

    print()
    print_header(f"{year}年 {month_names[month]} ({season})", width=50)
    print()

# Static diagnostic labels kept close to the display module so snapshot smoke and
# translators can grep the exact mixed-language terms used in the CLI:
# - 重复 manufacture task
# - duplicate tasks
