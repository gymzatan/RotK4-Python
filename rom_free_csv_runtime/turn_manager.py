"""
Turn management and main game loop - Ported from Bank CE.

Key functions:
  0x080635F0 monthly strategic COM scheduling root
  0x08062F74 strategic force list build and 100-round shuffle
  0x0801A11C per-force strategic COM sweep
  CE:C00F  HUCOM_MAIN - Human+COM main loop
  CE:C854  HCOM_SYORI - Human command processing
  CE:853E  Annual economy processing (9 sub-functions)
  CE:C555  TAIKI_KAIFUKU - Per-turn officer morale +5
  0x0804CB40 TAIKI_FIRE - battle fire-state decay, not a monthly city event
  D0:605C  EVERYTURN2 - Random events (D0:52B4) + desertion (D0:55CB)
  D0:50BC  Rebellion check (loyalty/dev/soldiers>=1000, 50%)

Economy is ANNUAL (CE:853E), NOT per-turn:
  CE:732F  Per-city annual loop (4 sub-functions per city):
    CE:6C1D  Development rate: $2A = 13 +/- random(3), $2B = 6 +/- random(3)  (random(3)->0..2)
    CE:6E71  Land/pop rates: $2C = 25 +/- random(6), $2D = 35 +/- random(6)  (random(6)->0..5)
    CE:70C5  Food production: food_rating($2E) = 15 +/- random(6) clamp[10,30]
             CE:71D0: food = (food_rating - 2) * 10 + random(100)
    CE:720D  Harvest flags: harvest_base = commerce/5 + 15, 4 probabilistic rounds
  CE:7620  Recruit / infiltration report flow. ROM strings include
           "この者を登用" and "埋伏先から戻ってきました"; the gold amount input UI
           (C8:7F60, max=4000) belongs to the report/offer state machine.
  CE:7E36  Officer annual processing (loyalty/skill changes)
  CE:8505  Special event processing

C6 city struct accessor offsets (via D1:CE0C pointer resolver):
  $1A: commerce rate (8-bit)      - C6:649A read, C6:64B0 write
  $2A: dev annual rate (8-bit)    - C6:6D6C set, C6:6D8A add
  $2B: secondary rate (8-bit)     - C6:6E44 set, C6:6E62 add
  $2C: land rating (8-bit)        - C6:6EFB read, C6:6F11 set
  $2D: pop rating (8-bit)         - C6:6FDE set, C6:6FFC add
  $2E: food_rating (8-bit)        - C6:7095 read, C6:70AB set
  $4D: food_produced (16-bit)     - C6:75DE set, C6:75F1 add
  $53: harvest flags (16-bit)     - C6:771E ORA, C6:7733 AND-clear

Random event probabilities (EVERYTURN2, D0:52B4) —— 注意：这里是"城市衰减"事件：
  30%: population -= isqrt(population)//5  (only if population >= 500)
  20%: public order (loyalty_people) -= 1
  30%: development -= 1
  20%: flood_control -= 1
  100%: commerce -= 1
  25%: tech -= 1

Rebellion formula (D0:50BC):
  Conditions: low loyalty AND low dev AND soldiers >= 1000
  Probability: 50%
  Rebel strength: 100 + random(0..399)
"""

import math
from typing import Optional
from ..data.structures import (
    GameState,
    Force,
    City,
    Officer,
    CityPolicyTask,
    CITY_POLICY_FARM,
    CITY_POLICY_DAM,
    CITY_POLICY_ECON,
    CITY_POLICY_TECH,
    CITY_TASK_KIND_GBA_MANUFACTURE,
    MANUFACTURE_CHOICE_XBOW,
    MANUFACTURE_CHOICE_STRONG_XBOW,
    MANUFACTURE_CHOICE_AUTO_XBOW,
    MANUFACTURE_CHOICE_RAM,
    MANUFACTURE_CHOICE_CATAPULT,
    MERCHANT_FLAG_SELL_RICE,
    MERCHANT_FLAG_BUY_RICE,
    MERCHANT_FLAG_WEAPON,
    MERCHANT_FLAG_HORSE,
    MERCHANT_STATIC_UNLIMITED_SELL_RICE,
    MERCHANT_STATIC_UNLIMITED_BUY_RICE,
    MERCHANT_STATIC_UNLIMITED_WEAPON,
    MERCHANT_STATIC_UNLIMITED_HORSE,
    GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH,
    OFFICER_BASEFLAG_CMD_4000,
    hydrate_city_merchant_static_flags_exact,
)
from ..data.constants import TurnPhase
from ..data.rom_rng import rng
from ..data.cpu_math import u8, u16, clamp, sat_add_0_200, sat_add_0_max
from ..data.rom_caps import (
    CITY_GOLD_MAX, CITY_FOOD_MAX,
    CITY_CROSSBOWS_MAX, CITY_STRONG_CROSSBOWS_MAX, CITY_AUTO_CROSSBOWS_MAX,
    CITY_RAM_MAX, CITY_CATAPULT_MAX,
)
from ..data.normalize import normalize_state
from ..data.localization import t
from .commands import (
    _c58bab_decrement_low_counter_for_kind,
    GBA_REWARD_TARGET_FLAG,
    GBA_ASSIGNMENT_FLAG,
    GBA_SEARCH_TIMED_TASK_KIND,
    GBA_SECRET_AGENT_TIMED_TASK_KIND,
    GBA_ALLIANCE_MONTH_MASK,
    GBA_ALLIANCE_FORMAL_FLAG,
    GBA_TIMED_TASK_SHARED_COMPLETION_CALLER_ADDR,
    GBA_MANUFACTURE_SHARED_COMPLETION_FAMILY_ID,
    GBA_MANUFACTURE_TIMED_TASK_KIND,
)
try:  # package layout
    from ..data.strategic_events import process_strategic_desertions
except Exception:  # standalone uploaded-file layout
    try:
        from strategic_events import process_strategic_desertions  # type: ignore
    except Exception:  # pragma: no cover - keeps static smoke import-safe
        process_strategic_desertions = None  # type: ignore

GBA_CITY_RUNTIME_RECORD_SIZE = 0x5C
GBA_CITY_SOLDIERS_OFFSET = 0x16


def _set_city_soldiers_100_mirror(city: City, soldiers_100: int) -> int:
    value = max(0, min(0xFFFF, int(soldiers_100)))
    city.draft_pool = int(value)
    raw_value = getattr(city, 'gba_runtime_raw_record', b'')
    if isinstance(raw_value, str):
        try:
            raw_value = bytes.fromhex(raw_value)
        except ValueError:
            raw_value = b''
    raw = bytearray(raw_value if isinstance(raw_value, (bytes, bytearray)) else b'')
    if len(raw) < GBA_CITY_RUNTIME_RECORD_SIZE:
        raw.extend(bytes(GBA_CITY_RUNTIME_RECORD_SIZE - len(raw)))
    raw[GBA_CITY_SOLDIERS_OFFSET] = value & 0xFF
    raw[GBA_CITY_SOLDIERS_OFFSET + 1] = (value >> 8) & 0xFF
    city.gba_runtime_raw_record = bytes(raw[:GBA_CITY_RUNTIME_RECORD_SIZE])
    return int(value)

# ---------------------------------------------------------------------------
# D0:50BC rebellion check surface
# ---------------------------------------------------------------------------
# The D0:50BC trace is grounded to:
#   - city status gate helper D1:70A1
#   - low-development/empty byte gate through D1:674B + C1:F62A
#   - city soldiers gate D1:6606 >= 1000
#   - 50% probability and rebel strength 100 + random(400)
# Current Python state does not carry the exact SFC D1 object +0x19 status byte,
# so the public low民忠/低开发 values feed the gate unless a caller supplies
# a dynamic `rebellion_status_gate` or `rebellion_status_bits_19` mirror.
D0_REBELLION_STATUS_MASK = 0x0008
D0_REBELLION_LOW_LOYALTY_THRESHOLD = 30
D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD = 30
D0_REBELLION_MIN_SOLDIERS_100 = 1000
D0_REBELLION_PROBABILITY_PERCENT = 50
D0_REBELLION_STRENGTH_BASE = 100
D0_REBELLION_STRENGTH_RANDOM_MODULUS = 400

# ---------------------------------------------------------------------------
# D0:55CB officer desertion / defection check surface
# ---------------------------------------------------------------------------
# The traced notes name the D0:55CB monthly officer pass and the gate helpers
# D1:73FE / D1:746A plus D4:8919-style status filtering.  The exact backing
# byte names are not all represented in the current Python dataclasses, so this
# surface consumes explicit raw mirrors when present and otherwise uses the
# gameplay-equivalent low-loyalty non-ruler gate.
D0_DESERTION_GATE_A_FLAG = 0x0800
D0_DESERTION_GATE_B_FLAG = 0x1000
D0_DESERTION_LOW_LOYALTY_THRESHOLD = 30
D0_DEFECTION_LOW_LOYALTY_THRESHOLD = 20
D0_DESERTION_BASE_PROBABILITY_PERCENT = 10
D0_DESERTION_MAX_PROBABILITY_PERCENT = 80


class TurnManager:
    """Manages the strategic-level turn flow.

    The original game loop (CE:HUCOM_MAIN) processes one force at a time,
    alternating between human player input and COM AI decisions.

    Turn structure per season (3 months):
      1. TAIKI_KAIFUKU - Standby recovery (troops/morale heal)
      2. SET_TURNTBL - Generate force action order
      3. HCOM_SYORI - Process each force's commands
    """

    def __init__(self, game_state: GameState, player_force_ids: list[int] = None,
                 notify_fn=None):
        self.state = game_state
        self.player_force_ids = [0] if player_force_ids is None else list(player_force_ids)
        self.turn_order: list[int] = []  # Force IDs in action order
        # Optional display callback: notify_fn(message: str) for player-visible events
        self._notify_sink = notify_fn or (lambda msg: None)
        self._notify = lambda msg: self._emit_visible_event(str(msg), notify=True)
        # CE:7620/CE:73A4 annual report handling is wired through
        # _annual_reports_officers_and_events(); _annual_economy() only
        # applies the CE:732F city economy pass.

    def _emit_visible_event(self, message: str, event: dict | None = None, *, notify: bool = True) -> dict:
        clean = dict(event or {})
        clean.update({
            'message': str(message),
            'year': int(getattr(self.state, 'current_year', 0)),
            'month': int(getattr(self.state, 'current_month', 0)),
        })
        if 'event_kind' not in clean:
            clean['event_kind'] = 'visible_message'
        last = list(getattr(self.state, 'gba_last_visible_events', []) or [])
        last.append(clean)
        self.state.gba_last_visible_events = last
        history = list(getattr(self.state, 'gba_visible_event_history', []) or [])
        history.append(clean)
        self.state.gba_visible_event_history = history[-512:]
        if notify:
            self._notify_sink(str(message))
        return clean

    def _record_monthly_disaster_event(self, event: dict) -> dict:
        clean = dict(event)
        clean.update({
            'year': int(getattr(self.state, 'current_year', 0)),
            'month': int(getattr(self.state, 'current_month', 0)),
        })
        last = list(getattr(self.state, 'gba_last_monthly_disaster_events', []) or [])
        last.append(clean)
        self.state.gba_last_monthly_disaster_events = last
        history = list(getattr(self.state, 'gba_monthly_disaster_history', []) or [])
        history.append(clean)
        self.state.gba_monthly_disaster_history = history[-256:]
        return clean

    def _record_monthly_decay_event(self, event: dict) -> dict:
        clean = dict(event)
        clean.update({
            'year': int(getattr(self.state, 'current_year', 0)),
            'month': int(getattr(self.state, 'current_month', 0)),
        })
        last = list(getattr(self.state, 'gba_last_monthly_decay_events', []) or [])
        last.append(clean)
        self.state.gba_last_monthly_decay_events = last
        history = list(getattr(self.state, 'gba_monthly_decay_history', []) or [])
        history.append(clean)
        self.state.gba_monthly_decay_history = history[-512:]
        return clean

    # ================================================================
    # GBA monthly merchant / market seeding
    # ================================================================

    @staticmethod
    def _gba_market_plus_minus(center: int, spread_modulus: int) -> int:
        """ROM-shaped `center +/- random(spread_modulus)` helper.

        The three market kernels (`0x08063630`, `0x08063878`, `0x08063AB4`)
        all use `random(N)` to draw a magnitude and `random(2)` to choose add
        versus subtract on their reset/fresh-seed branch.
        """
        mag = int(rng.rand(int(spread_modulus))) if hasattr(rng, 'rand') else 0
        sign = int(rng.rand(2)) if hasattr(rng, 'rand') else 0
        return int(center) + mag if sign else int(center) - mag

    @staticmethod
    def _gba_market_drift(value: int, delta_modulus: int, lo: int, hi: int) -> int:
        """ROM-shaped monthly drift branch: current value +/- random(N), clamped."""
        delta = int(rng.rand(int(delta_modulus))) if hasattr(rng, 'rand') else 0
        sign = int(rng.rand(2)) if hasattr(rng, 'rand') else 0
        raw = int(value) + delta if sign else int(value) - delta
        return clamp(raw, int(lo), int(hi))

    def _gba_market_reset_branch_active(self) -> bool:
        """Branch predicate shared by the rice/weapon/horse market kernels.

        Directly mirrors the code shape in `0x08063630`, `0x08063878` and
        `0x08063AB4`: global `0x02013500 bit 0x40` forces the reset branch.
        Otherwise, only scenario headers with byte `+0x02 == 1` get a separate
        `0x08071468(0x1E)` probabilistic reset.
        """
        if bool(int(getattr(self.state, 'runtime_flags_02013500', 0)) & GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH):
            return True
        raw_header = getattr(self.state, 'gba_scenario_header_raw', b'')
        if isinstance(raw_header, str):
            try:
                raw_header = bytes.fromhex(raw_header)
            except ValueError:
                raw_header = b''
        header_byte2 = int(raw_header[2]) if isinstance(raw_header, (bytes, bytearray, memoryview)) and len(raw_header) > 2 else 0
        if header_byte2 != 1:
            return False
        return bool(rng.prob(0x1E)) if hasattr(rng, 'prob') else False

    def _seed_monthly_merchants_availability(self, city: City, static_flags: int, chance: int) -> None:
        """Apply exact `0x08063BE4` merchant availability bits."""
        category_bits = (
            MERCHANT_FLAG_SELL_RICE,
            MERCHANT_FLAG_BUY_RICE,
            MERCHANT_FLAG_WEAPON,
            MERCHANT_FLAG_HORSE,
        )

        bits = 0
        if (static_flags & MERCHANT_STATIC_UNLIMITED_SELL_RICE) or rng.prob(chance):
            bits |= MERCHANT_FLAG_SELL_RICE
        if (static_flags & MERCHANT_STATIC_UNLIMITED_BUY_RICE) or rng.prob(chance):
            bits |= MERCHANT_FLAG_BUY_RICE
        if (static_flags & MERCHANT_STATIC_UNLIMITED_WEAPON) or rng.prob(chance):
            bits |= MERCHANT_FLAG_WEAPON
        if (static_flags & MERCHANT_STATIC_UNLIMITED_HORSE) or rng.prob(chance):
            bits |= MERCHANT_FLAG_HORSE
        if bits == 0:
            bits |= category_bits[int(rng.rand(4))]
        city.merchant_bits = u16(bits)

    def _seed_monthly_rice_market_08063630(self, city: City) -> dict:
        """Exact GBA rice market seed/drift kernel (`0x08063630`)."""
        reset = self._gba_market_reset_branch_active()
        before = {
            'rice_sell_rate': int(getattr(city, 'rice_sell_rate', 0)) & 0xFF,
            'rice_buy_rate': int(getattr(city, 'rice_buy_rate', 0)) & 0xFF,
        }
        if reset:
            city.rice_sell_rate = u8(self._gba_market_plus_minus(13, 3))
            city.rice_buy_rate = u8(self._gba_market_plus_minus(6, 3))
            branch = 'reset_13_6_08063630'
        else:
            city.rice_sell_rate = u8(self._gba_market_drift(before['rice_sell_rate'], 4, 9, 17))
            city.rice_buy_rate = u8(self._gba_market_drift(before['rice_buy_rate'], 4, 1, 9))
            branch = 'drift_clamp_9_17_1_9_08063630'
        city.rice_sell_quota = u16(int(rng.rand(1000)) + 1000 * (int(city.rice_sell_rate) + 4))
        city.rice_buy_quota = u16(int(rng.rand(1000)) + 1000 * (22 - int(city.rice_buy_rate)))
        return {
            'kernel_addr': 0x08063630,
            'branch': branch,
            'reset_branch': bool(reset),
            'before': before,
            'after': {
                'rice_sell_rate': int(city.rice_sell_rate),
                'rice_buy_rate': int(city.rice_buy_rate),
                'rice_sell_quota': int(city.rice_sell_quota),
                'rice_buy_quota': int(city.rice_buy_quota),
            },
        }

    def _seed_monthly_weapon_market_08063878(self, city: City) -> dict:
        """Exact GBA bow/strong-bow market seed/drift kernel (`0x08063878`)."""
        reset = self._gba_market_reset_branch_active()
        before = {
            'xbow_price': int(getattr(city, 'xbow_price', 0)) & 0xFF,
            'strong_xbow_price': int(getattr(city, 'strong_xbow_price', 0)) & 0xFF,
        }
        if reset:
            city.xbow_price = u8(self._gba_market_plus_minus(25, 6))
            city.strong_xbow_price = u8(self._gba_market_plus_minus(35, 6))
            branch = 'reset_25_35_08063878'
        else:
            city.xbow_price = u8(self._gba_market_drift(before['xbow_price'], 5, 20, 30))
            city.strong_xbow_price = u8(self._gba_market_drift(before['strong_xbow_price'], 5, 30, 40))
            branch = 'drift_clamp_20_30_30_40_08063878'
        city.xbow_quota = u16(int(rng.rand(100)) + 10 * (int(city.xbow_price) - 10))
        city.strong_xbow_quota = u16(int(rng.rand(100)) + 10 * (int(city.strong_xbow_price) - 20))
        return {
            'kernel_addr': 0x08063878,
            'branch': branch,
            'reset_branch': bool(reset),
            'before': before,
            'after': {
                'xbow_price': int(city.xbow_price),
                'strong_xbow_price': int(city.strong_xbow_price),
                'xbow_quota': int(city.xbow_quota),
                'strong_xbow_quota': int(city.strong_xbow_quota),
            },
        }

    def _seed_monthly_horse_market_08063ab4(self, city: City) -> dict:
        """Exact GBA horse market seed/drift kernel (`0x08063AB4`)."""
        reset = self._gba_market_reset_branch_active()
        before = {'horse_price': int(getattr(city, 'horse_price', 0)) & 0xFF}
        if reset:
            city.horse_price = u8(self._gba_market_plus_minus(15, 6))
            branch = 'reset_15_08063AB4'
        else:
            city.horse_price = u8(self._gba_market_drift(before['horse_price'], 5, 10, 30))
            branch = 'drift_clamp_10_30_08063AB4'
        city.horse_quota = u16(int(rng.rand(100)) + 10 * (int(city.horse_price) - 2))
        return {
            'kernel_addr': 0x08063AB4,
            'branch': branch,
            'reset_branch': bool(reset),
            'before': before,
            'after': {
                'horse_price': int(city.horse_price),
                'horse_quota': int(city.horse_quota),
            },
        }

    def _seed_monthly_merchants_normal_branch(self, city: City, static_flags: int, chance: int) -> None:
        """Backward-compatible wrapper for the now-exact monthly market kernels."""
        self._seed_monthly_merchants_availability(city, static_flags, chance)
        self._seed_monthly_rice_market_08063630(city)
        self._seed_monthly_weapon_market_08063878(city)
        self._seed_monthly_horse_market_08063ab4(city)

    def seed_monthly_merchants(self) -> None:
        """Seed the GBA merchant/market runtime fields once per month.

        Modeled kernels:
          - city +0x56 availability bits (`0x08063BE4`)
          - rice market reset/drift and quotas (`0x08063630`)
          - bow / strong-bow reset/drift and quotas (`0x08063878`)
          - horse reset/drift and quota (`0x08063AB4`)
          - `0x02013500 bit 0x40` first-month reset-branch latch lifecycle

        This closes the former poor/scarce boundary: the non-latched path no
        longer re-randomizes from broad ranges every month. It now performs the
        native price drift with the same clamps used by the ROM kernels.
        """
        if (
            int(getattr(self.state, 'merchant_seed_year', 0)) == int(getattr(self.state, 'current_year', 0))
            and int(getattr(self.state, 'merchant_seed_month', 0)) == int(getattr(self.state, 'current_month', 0))
        ):
            return

        latch_active = bool(int(getattr(self.state, 'runtime_flags_02013500', 0)) & GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH)

        for city in getattr(self.state, 'cities', []):
            commerce = max(0, int(getattr(city, 'commerce', 0)))
            chance = clamp((commerce // 5) + 15, 0, 100)
            static_flags = hydrate_city_merchant_static_flags_exact(city)

            self._seed_monthly_merchants_availability(city, static_flags, chance)
            rice_packet = self._seed_monthly_rice_market_08063630(city)
            weapon_packet = self._seed_monthly_weapon_market_08063878(city)
            horse_packet = self._seed_monthly_horse_market_08063ab4(city)
            try:
                city.gba_last_market_seed_packet = {
                    'city_id': int(getattr(city, 'id', -1)),
                    'availability_addr': 0x08063BE4,
                    'rice': rice_packet,
                    'weapon': weapon_packet,
                    'horse': horse_packet,
                    'first_month_latch_active': bool(latch_active),
                    'native_poor_scarce_branch_pending': False,
                }
            except Exception:
                pass

        self.state.merchant_seed_year = int(getattr(self.state, 'current_year', 0))
        self.state.merchant_seed_month = int(getattr(self.state, 'current_month', 0))
        if latch_active:
            self.state.runtime_flags_02013500 = int(getattr(self.state, 'runtime_flags_02013500', 0)) & ~GBA_RUNTIME_FLAG_MARKET_FIRST_MONTH_NORMAL_LATCH
            if hasattr(self.state, 'sync_runtime_flags_02013500_raw'):
                self.state.sync_runtime_flags_02013500_raw()

    def process_turn(self, *, auto_diplomacy_input_provider=None):
        """Process one complete game turn.

        Implements the flow from CE:HUCOM_MAIN.
        """
        continuation_raw = getattr(self.state, 'gba_turn_process_continuation', None)
        continuation = dict(continuation_raw) if isinstance(continuation_raw, dict) else None
        if continuation is None:
            self.state.gba_last_visible_events = []
            self.state.gba_last_monthly_disaster_events = []
            self.state.gba_last_monthly_decay_events = []
            self.state.gba_last_strategic_com_history = []
            for force in list(getattr(self.state, 'forces', []) or []):
                try:
                    force.gba_last_strategic_com_history = []
                except Exception:
                    pass

            # Monthly merchant / market seeding (GBA merchant command family)
            self.seed_monthly_merchants()

            # Phase 0: TAIKI_KAIFUKU - Standby recovery
            self.state.current_phase = TurnPhase.STANDBY_RECOVER
            self.standby_recovery()

            # Phase 1: SET_TURNTBL - Generate turn order
            self.state.current_phase = TurnPhase.SET_TURN_TABLE
            self._collapse_officerless_forces(reason='set_turn_table')
            self.turn_order = self._generate_force_order()
            force_index = 0
        else:
            if (
                int(continuation.get('year', -1)) != int(getattr(self.state, 'current_year', -2))
                or int(continuation.get('month', -1)) != int(getattr(self.state, 'current_month', -2))
            ):
                raise ValueError('strategic turn continuation month does not match current state')
            self.turn_order = [int(force_id) for force_id in tuple(continuation.get('turn_order', ()))]
            force_index = int(continuation.get('force_index', -1))
            if not (0 <= force_index < len(self.turn_order)):
                raise ValueError('strategic turn continuation force index is invalid')

        # Phase 2: HCOM_SYORI - Process each force
        self.state.current_phase = TurnPhase.HCOM_PROCESS
        while force_index < len(self.turn_order):
            force_id = int(self.turn_order[force_index])
            raw_before = bytes(getattr(self.state, 'gba_global_02013500_raw', b''))
            index_before = int(raw_before[6]) if len(raw_before) > 6 else -1
            force = self.state.get_force(force_id)
            if force is not None and force.is_alive:
                strategic_wait = getattr(self.state, 'gba_strategic_com_auto_diplomacy_continuation', None)
                resuming_same_force = (
                    isinstance(strategic_wait, dict)
                    and int(strategic_wait.get('force_id', -1)) == int(force_id)
                )
                if not resuming_same_force:
                    try:
                        from ..data.strategic_ai import _stage_strategic_com_current_force_globals_0801a11c
                    except Exception:
                        from strategic_ai import _stage_strategic_com_current_force_globals_0801a11c  # type: ignore
                    _stage_strategic_com_current_force_globals_0801a11c(self.state, force)
                self.state.active_force_id = force_id
                history = self._process_force_turn(
                    force,
                    auto_diplomacy_input_provider=auto_diplomacy_input_provider,
                )
                if any(bool(dict(row).get('paused_for_input', False)) for row in list(history or [])):
                    turn_continuation = {
                        'phase': 'hcom_process_wait_auto_diplomacy',
                        'year': int(getattr(self.state, 'current_year', 0)),
                        'month': int(getattr(self.state, 'current_month', 0)),
                        'turn_order': tuple(int(fid) for fid in self.turn_order),
                        'force_index': int(force_index),
                        'force_id': int(force_id),
                    }
                    self.state.gba_turn_process_continuation = turn_continuation
                    return {
                        'completed': False,
                        'paused_for_input': True,
                        'continuation': dict(turn_continuation),
                        'history': list(history),
                    }
            raw_after = bytes(getattr(self.state, 'gba_global_02013500_raw', b''))
            index_after = int(raw_after[6]) if len(raw_after) > 6 else -1
            flags_after = int.from_bytes(raw_after[:4], 'little') if len(raw_after) >= 4 else 0
            if index_after == index_before and not (flags_after & 0x00040000):
                try:
                    from ..data.strategic_ai import gba_strategic_com_force_sweep_index_advance_surface_0801a4b8
                except Exception:
                    from strategic_ai import gba_strategic_com_force_sweep_index_advance_surface_0801a4b8  # type: ignore
                gba_strategic_com_force_sweep_index_advance_surface_0801a4b8(self.state)
            force_index += 1

        self.state.gba_turn_process_continuation = None

        try:
            from ..data.strategic_ai import gba_strategic_com_force_sweep_epilogue_surface_0801a4e0
        except Exception:
            from strategic_ai import gba_strategic_com_force_sweep_epilogue_surface_0801a4e0  # type: ignore
        gba_strategic_com_force_sweep_epilogue_surface_0801a4e0(self.state)

        # Advance time
        self.state.advance_month()

        # CLI monthly command state mirrors GameLoop._end_of_turn(): officers
        # and force day budgets reset after every force has acted.
        self._reset_monthly_command_state()

        # D0:44D8 / D0:45B2 - Update diplomacy tiers (Markov chain)
        self._update_diplomacy_tiers()

        # D0:EVERYTURN - Per-turn global events
        self.everyturn()

        # D0:EVERYTURN2 - Second phase
        self.everyturn2()
        self._collapse_officerless_forces(reason='everyturn2')

        # ROM-style write-back normalization: enforce caps + fixed-width
        # truncation semantics after a full turn of mutations.
        normalize_state(self.state)
        return {
            'completed': True,
            'paused_for_input': False,
            'year': int(getattr(self.state, 'current_year', 0)),
            'month': int(getattr(self.state, 'current_month', 0)),
        }

    def _reset_monthly_command_state(self) -> None:
        from ..data.strategic_ai import (
            GBA_OFFICER_RUNTIME_A_COUNT,
            GBA_OFFICER_RUNTIME_A_STATUS_OFFSET,
            gba_officer_runtime_a_status_clear_surface_08007a70,
        )

        cleared_runtime_a_4000 = 0
        for officer in list(getattr(self.state, 'officers', []) or []):
            if int(getattr(officer, 'force_id', -1)) >= 0:
                officer.has_acted = False
                oid = int(getattr(officer, 'id', -1))
                flags = int(getattr(officer, 'item_flags', 0)) & 0xFFFF
                if 1 <= oid <= GBA_OFFICER_RUNTIME_A_COUNT:
                    raw = bytes(getattr(officer, 'gba_runtime_a_raw_record', b''))
                    if len(raw) > GBA_OFFICER_RUNTIME_A_STATUS_OFFSET + 1:
                        flags = (
                            int(raw[GBA_OFFICER_RUNTIME_A_STATUS_OFFSET])
                            | (int(raw[GBA_OFFICER_RUNTIME_A_STATUS_OFFSET + 1]) << 8)
                        ) & 0xFFFF
                keep_busy = bool(flags & (GBA_ASSIGNMENT_FLAG | 0x1000 | 0x0100))
                keep_busy = keep_busy or bool(int(getattr(officer, 'status_b04', 0)) & 0xFF)
                if (flags & OFFICER_BASEFLAG_CMD_4000) and not keep_busy:
                    gba_officer_runtime_a_status_clear_surface_08007a70(
                        self.state,
                        oid,
                        OFFICER_BASEFLAG_CMD_4000,
                    )
                    cleared_runtime_a_4000 += 1
        for force in list(getattr(self.state, 'forces', []) or []):
            force.turn_days_used = 0
        self.state.gba_last_monthly_runtime_a_4000_cleared = cleared_runtime_a_4000

    # ================================================================
    # Phase 0: TAIKI_KAIFUKU (CE:C555, debug string at CE:D90C)
    # ================================================================

    def standby_recovery(self):
        """Standby recovery - officer morale only.

        From CE:TAIKI_KAIFUKU (CE:C555):
        Per-turn: officers get +5 morale (PEA $0005 → D1:6944).
        Income/growth is ANNUAL via CE:853E, NOT here.

        NOTE: CE:C5F9 is the FIRE damage function, NOT food consumption.
        Per-turn food drain does NOT exist in TAIKI_KAIFUKU path.
        """
        for city in self.state.cities:
            if city.force_id < 0:
                continue

            # Officer recovery (CE:C555)
            for officer_id in city.stationed_officers:
                officer = self.state.get_officer(officer_id)
                if officer is None:
                    continue
                # Morale +5 per turn (CE:C5AC: PEA $0005 → D1:6944)
                if officer.morale < 100:
                    officer.morale = min(100, officer.morale + 5)

    # ================================================================
    # Phase 1: TAIKI_FIRE (0x0804CB40, battle unit phase)
    # ================================================================

    def fire_check(self):
        """No strategic monthly city-fire pass exists in the traced GBA flow.

        GBA ``0x0804CB40`` / ``TAIKI_FIRE`` is a battle subrunner over active
        battle units. It consumes per-unit fire-family state in runtime-B
        fields and returns whether any battle unit was processed. It does not
        iterate strategic cities by flood-control and does not subtract
        stationed troops during the monthly strategic turn.
        """
        return 0

    def _generate_force_order(self) -> list[int]:
        """Build the GBA ``0x08062F74`` force list and preserve its RNG order."""
        try:
            from ..data.strategic_ai import gba_strategic_com_force_sweep_schedule_surface_080635f0
        except Exception:
            from strategic_ai import gba_strategic_com_force_sweep_schedule_surface_080635f0  # type: ignore
        schedule = gba_strategic_com_force_sweep_schedule_surface_080635f0(self.state, rng)
        return [int(force_id) for force_id in tuple(schedule.get("dispatch_order", ()))]

    # ================================================================
    # Diplomacy Tier Update (D0:44D8 → D0:44FD, D0:45B2 → D0:45D9)
    # ROM: Markov chain transition per turn for all force pairs
    # ================================================================

    # ROM transition matrices extracted from D0:BD4A (25 bytes) and D0:BD87 (9 bytes)
    # These are cumulative breakpoints over random(0..9).
    # See docs/trace_diplomacy_tier.md for full disassembly.
    _TIER1_MATRIX = [
        # From tier 0: 70% stay, 20% to 1, 10% to 2
        [7, 9, 10, 0, 0],
        # From tier 1: 40% to 0, 40% stay, 10% to 2, 10% to 3
        [4, 8, 9, 10, 0],
        # From tier 2: 0% to 0, 30% to 1, 30% stay, 30% to 3, 10% to 4
        [0, 3, 6, 9, 10],
        # From tier 3: 0% to 0, 10% to 1, 20% to 2, 40% stay, 30% to 4
        [0, 1, 3, 7, 10],
        # From tier 4: 0% to 0, 0% to 1, 20% to 2, 50% to 3, 30% stay
        [0, 0, 2, 7, 10],
    ]

    _TIER2_MATRIX = [
        # From tier 0: 50% stay, 30% to 1, 20% to 2
        [5, 8, 10],
        # From tier 1: 50% to 0, 50% stay
        [5, 10, 0],
        # From tier 2: 60% to 0, 20% to 1, 20% stay
        [6, 8, 10],
    ]

    def _markov_transition(self, current_tier: int, matrix: list[list[int]],
                           num_tiers: int) -> int:
        """Apply one Markov chain transition step.

        ROM algorithm (D0:4543 loop):
          rand_val = random(0..9)
          for counter = 0 to num_tiers-1:
              if rand_val < matrix[current_tier][counter]:
                  return counter
          return current_tier  (no match = unchanged)
        """
        rand_val = rng.randint(0, 9)  # ROM: C1:0D81($000A)
        row = matrix[current_tier]
        for new_tier in range(num_tiers):
            threshold = row[new_tier]
            if threshold > 0 and rand_val < threshold:
                return new_tier
        return current_tier

    def _update_diplomacy_tiers(self):
        """Update all force-pair diplomacy tiers via Markov chain.

        ROM: D0:44D8 (tier1, $7E3DAB) + D0:45B2 (tier2, $7E3E04)
        Called from D0:601B in TAIKI_HAIC processing each turn.
        Iterates over all active force pairs and applies transitions.
        """
        active_forces = [f for f in self.state.forces if f.is_alive]
        for force in active_forces:
            for other in active_forces:
                if force.id == other.id:
                    continue
                # Initialize tiers if missing
                if other.id not in force.diplomacy_tier1:
                    # Default: tier1=2 (neutral center), tier2=0 (base stance)
                    if other.id in force.at_war_with:
                        force.diplomacy_tier1[other.id] = 0
                    elif other.id in force.allied_with:
                        force.diplomacy_tier1[other.id] = 4
                    else:
                        force.diplomacy_tier1[other.id] = 2
                if other.id not in force.diplomacy_tier2:
                    force.diplomacy_tier2[other.id] = 0

                # D0:44FD: Tier1 Markov transition (BD4A matrix)
                old_tier1 = force.diplomacy_tier1[other.id]
                force.diplomacy_tier1[other.id] = self._markov_transition(
                    old_tier1, self._TIER1_MATRIX, 5)

                # D0:45D9: Tier2 Markov transition (BD87 matrix)
                old_tier2 = force.diplomacy_tier2[other.id]
                force.diplomacy_tier2[other.id] = self._markov_transition(
                    old_tier2, self._TIER2_MATRIX, 3)

    # ================================================================
    # Phase 3: HCOM_SYORI (CE:D93F → CE:C854)
    # ================================================================

    def _process_force_turn(self, force: Force, *, auto_diplomacy_input_provider=None):
        """Process one force's turn.

        From CE:HCOM_SYORI:
        - For human players: display command menu, wait for input
        - For COM players: invoke strategic AI (D1 layer)

        Available commands per city:
        - 内政 (Domestic): Development, Commerce, Flood Control
        - 人事 (Personnel): Recruit, Train, Reward
        - 军事 (Military): Conscript, Move Troops, Attack
        - 外交 (Diplomacy): Alliance, Trade, Threaten
        - 情报 (Intelligence): Spy, Scout
        - 策略 (Strategy): Sabotage, Incite Revolt
        """
        self.state.is_human = self._is_human_force(force.id)

        if self.state.is_human:
            # Human player turn - in full game, this would show UI
            # For analysis purposes, we just record that it's the player's turn
            return []
        else:
            try:
                from ..data.strategic_ai import execute_strategic_com_turn
            except Exception:
                from strategic_ai import execute_strategic_com_turn  # type: ignore
            history = execute_strategic_com_turn(
                self.state,
                force,
                rng,
                allow_war=True,
                auto_diplomacy_input_provider=auto_diplomacy_input_provider,
            )
            try:
                self.state.gba_last_strategic_com_history = history
            except Exception:
                pass
            return history

    def _is_human_force(self, force_id: int) -> bool:
        """Check if this force is controlled by a human player."""
        return force_id in self.player_force_ids

    def everyturn(self):
        """Per-turn processing (D0:BF97 - EVERYTURN).

        Runs the modeled CE:853E annual processor set at the start of each year:
        city economy, annual recruit/infiltration reports, officer status, and
        special annual events.
        """
        # Annual processing (once per year, month 1)
        if self.state.current_month == 1:
            # Annual economy processing (CE:853E) at start of year.
            self._annual_economy()
            # The remaining annual CE:853E side chains live outside the pure
            # economy routine: CE:7620 reports, CE:7E36 officer processing,
            # and CE:8505/D3:8E7C special events.
            self._gba_annual_reports_officers_and_events()

    def _gba_annual_reports_officers_and_events(self) -> dict:
        """Run modeled annual report/officer/event processors.

        This replaces the old no-op comments for the non-economy CE:853E
        branches with state-mutating, address-anchored packet processors.  Exact
        RNG call ordering is still governed by the global A09 boundary; these
        helpers use the shared ROM RNG object and preserve all native anchors in
        their records for emulator diff work.
        """
        try:
            from ..data.annual import (
                process_ce7620_annual_reports,
                process_ce7e36_officer_annual,
                process_ce8505_d38e7c_special_events,
                CE_ANNUAL_ROOT_ADDR,
                CE_ANNUAL_REPORT_CHAIN_ADDR,
                CE_OFFICER_ANNUAL_PROCESS_ADDR,
                CE_SPECIAL_EVENT_PROCESS_ADDR,
                D3_RANDOM_EVENT_PROCESS_ADDR,
            )
        except Exception:
            from annual import (  # type: ignore
                process_ce7620_annual_reports,
                process_ce7e36_officer_annual,
                process_ce8505_d38e7c_special_events,
                CE_ANNUAL_ROOT_ADDR,
                CE_ANNUAL_REPORT_CHAIN_ADDR,
                CE_OFFICER_ANNUAL_PROCESS_ADDR,
                CE_SPECIAL_EVENT_PROCESS_ADDR,
                D3_RANDOM_EVENT_PROCESS_ADDR,
            )

        report_records = process_ce7620_annual_reports(
            self.state,
            rng,
            player_force_ids=self.player_force_ids,
            notify_fn=self._notify,
        )
        officer_records = process_ce7e36_officer_annual(
            self.state,
            rng,
            current_year=int(getattr(self.state, 'current_year', 0)),
            player_force_ids=self.player_force_ids,
            notify_fn=self._notify,
        )
        special_records = process_ce8505_d38e7c_special_events(
            self.state,
            rng,
            player_force_ids=self.player_force_ids,
            notify_fn=self._notify,
        )
        summary = {
            'annual_root_addr': CE_ANNUAL_ROOT_ADDR,
            'report_chain_addr': CE_ANNUAL_REPORT_CHAIN_ADDR,
            'officer_annual_addr': CE_OFFICER_ANNUAL_PROCESS_ADDR,
            'special_event_addr': CE_SPECIAL_EVENT_PROCESS_ADDR,
            'random_event_addr': D3_RANDOM_EVENT_PROCESS_ADDR,
            'year': int(getattr(self.state, 'current_year', 0)),
            'month': int(getattr(self.state, 'current_month', 0)),
            'ce7620_report_count': len(report_records),
            'ce7e36_officer_count': len(officer_records),
            'ce7e36_death_count': sum(1 for r in officer_records if str(r.get('outcome', '')) in ('death_year', 'age_or_sickness_death')),
            'ce8505_event_count': len(special_records),
            'ce7620_modeled': True,
            'ce7e36_modeled': True,
            'ce8505_d38e7c_modeled': True,
        }
        try:
            self.state.gba_last_annual_processing_summary = dict(summary)
            history = list(getattr(self.state, 'gba_annual_processing_history', []) or [])
            history.append(dict(summary))
            self.state.gba_annual_processing_history = history[-96:]
        except Exception:
            pass
        return summary

    # Annual Economy (CE:853E - called once per year)
    # ================================================================

    def _difficulty_settlement_factors(self, force_id: int) -> tuple[int, int]:
        """Annual settlement bias for the recorded 上級 difficulty.

        Returns ``(economy_percent, training_bonus)``. Higher difficulty
        strengthens COM forces' economy/training and handicaps player forces,
        matching the original game's 上級 settlement bias. The difficulty byte
        ``gba_snapshot_summary_difficulty`` is 0 for normal and 2 for advanced.
        Player forces are those listed in ``self.player_force_ids``; every other
        force is treated as COM. On normal (level 0) the factors are an identity
        ``(100, 0)`` so settlement is byte-identical to the ungraded path.
        """
        level = max(0, int(getattr(self.state, 'gba_snapshot_summary_difficulty', 0) or 0))
        if level <= 0:
            return 100, 0
        is_player = int(force_id) in set(self.player_force_ids or [])
        if is_player:
            return max(40, 100 - level * 12), 0
        return min(220, 100 + level * 25), level

    def _annual_economy(self):
        """Annual economy processing from CE:853E (9 sub-functions).

        ROM order:
          1. CE:732F  Per-city: dev rates, land/pop, food, harvest
          2. CE:7620  Recruit / infiltration report flow ("登用", "埋伏"),
                     includes gold offer input UI (C8:7F60, max=4000)
          3. CE:7E36  Officer status flag processing
          4. CE:8505  Item event processing (slots 4,5)
          5. C5:B913  Annual loyalty (30%, personality 7/8 exempt)
          6. CE:8160  Training increase (+4/+5/+6)
          7. CE:8387  Officer status degradation
          8. CE:83DC  Officer talent/potential
          9. D3:8E7C  Random event processor
        """
        for city in self.state.cities:
            if city.force_id < 0:
                continue

            # 上級难度结算偏置：强化 COM 经济、削弱玩家方（normal 时为恒等 100%）。
            econ_pct, _econ_train = self._difficulty_settlement_factors(city.force_id)

            # (1) CE:6C1D - Yearly dev rate variables ($2A/$2B) [ROM-TRACED]
            # ROM RNG primitive: C1:0D81 random(N) returns [0, N-1] (modulo).
            # So the immediates seen in CE:6C1D map to these Python ranges:
            #   delta  = random(3) -> [0..2]
            #   coin   = random(2) -> [0..1] (50/50 by zero/non-zero)
            #
            # $2A = 13 ± delta  -> overall range [11..15]
            # $2B = 6  ± delta2 -> overall range [4..8]
            dev_delta = rng.rand(3)  # 0..2
            yearly_dev = 13 + dev_delta if rng.rand(2) else 13 - dev_delta
            aux_delta = rng.rand(3)  # 0..2
            yearly_aux = 6 + aux_delta if rng.rand(2) else 6 - aux_delta
            city.yearly_dev_rate = u8(yearly_dev)
            city.yearly_aux_rate = u8(yearly_aux)

            # (2) CE:6E71 - Land/Pop rating variables ($2C/$2D) [ROM-TRACED]
            # delta = random(6) -> [0..5], coin = random(2) -> 50/50
            # $2C = 25 ± delta  -> overall range [20..30]
            # $2D = 35 ± delta2 -> overall range [30..40]
            land_delta = rng.rand(6)  # 0..5
            land_rating = 25 + land_delta if rng.rand(2) else 25 - land_delta
            pop_delta = rng.rand(6)   # 0..5
            pop_rating = 35 + pop_delta if rng.rand(2) else 35 - pop_delta
            city.land_rating = u8(land_rating)
            city.pop_rating = u8(pop_rating)

            # (3) CE:70C5 + CE:71D0 - Food production scratch ($2E/$4D) [ROM-TRACED]
            # Step 1: Roll food_rating = 15 ± delta, where delta = random(6)->[0..5]
            # Then clamp [10, 30] (CE:71A1-71CC).
            food_delta = rng.rand(6)  # 0..5
            food_rating = 15 + food_delta if rng.rand(2) else 15 - food_delta
            food_rating = int(clamp(food_rating, 10, 30))  # CE:71A1-71CC clamp
            city.food_rating = u8(food_rating)
            # Step 2: production formula
            food_produced = (food_rating - 2) * 10 + rng.randint(0, 99)
            city.food_produced = u16(food_produced)
            # Strict ROM note:
            #   CE:732F generates/stores the annual parameters ($2E/$4D/$53 ...).
            #   It does not immediately add city[$4D] into the food stock field.

            # (4) CE:720D - Harvest flags ($53) [ROM-TRACED]
            # harvest_base = commerce/5 + 15, 4 probabilistic rounds.
            #
            # The ROM stores a 16-bit bitfield in city[$53]. The high bits (A table)
            # represent the 0..4 product outcomes for the current year. The low bits
            # are used as prerequisites / state flags by other routines. We currently
            # keep the low bits and recompute only the outcome bits.
            # 商业上限=200 → harvest_base 范围约 [15..55]
            harvest_base = city.commerce // 5 + 15
            HARVEST_A = (0x2000, 0x1000, 0x4000, 0x8000)
            HARVEST_B = (0x0002, 0x0001, 0x0004, 0x0008)
            HARVEST_C = (0x0020, 0x0010, 0x0040, 0x0080)

            flags = u16(getattr(city, 'harvest_flags', 0))
            # CE:732F loop tail explicitly clears city[$53] bit 0x0400 and city[$55] bit 0x0080
            # before the year proceeds to later systems.
            flags &= u16(~0x0400)
            city.flags_55 = u16(getattr(city, 'flags_55', 0)) & u16(~0x0080)
            # ROM: the B-table prerequisite bits (low nibble) are expected to be
            # enabled when CE:720D runs. We initialize cities with 0x000F at
            # scenario start; for nonmatching saves we defensively restore it.
            if (flags & 0x000F) == 0:
                flags |= 0x000F
            # Clear previous-year outcome bits (A-table).
            flags &= u16(~0xF000)

            products_harvested = 0
            for i in range(4):
                if flags & HARVEST_C[i]:
                    continue
                if not (flags & HARVEST_B[i]):
                    continue
                # Probability = harvest_base% (ROM: C1:0D2F)
                if rng.prob(harvest_base):
                    flags |= HARVEST_A[i]
                    products_harvested += 1

            # Fallback: if no products succeeded, force one (CE:72F6-7323)
            if products_harvested == 0:
                idx = rng.randint(0, 3)
                flags |= HARVEST_A[idx]
                products_harvested = 1

            city.harvest_flags = u16(flags)

            # (5) CE:7620 / CE:73A4 annual report handling is not a city-income
            # component. ROM strings referenced by this flow include:
            #   - "%s様、\nこの者を登用..." ("My lord... employ this person...")
            #   - "埋伏先から戻ってきました" ("returned from infiltration")
            # and it uses the gold offer numeric input UI (C8:7F60, max=$0FA0=4000).
            # The playable report effects are processed once per annual trigger
            # by _annual_reports_officers_and_events(), outside this per-city
            # CE:732F economy loop.
            annual_gold_gain = (products_harvested * harvest_base) * econ_pct // 100

            # Gold = harvest products * harvest_base
            # Gold is a capped ROM word field (max 50000).
            city.gold = sat_add_0_max(
                city.gold,
                annual_gold_gain,
                CITY_GOLD_MAX,
            )

            # (6) Population growth (CE:857F) - ROM-traced
            # See docs/trace_domestic_diplomacy.md §11
            # ROM formula:
            #   if pop >= 30000 ($7530): no growth
            #   months_remaining = 12 - current_month
            #   growth_factor = months_remaining * 100
            #   room = 30000 - current_pop
            #   growth_base = growth_factor * room // SCALE
            #   flood_mod = 1000 - flood_control
            #   growth_base = growth_base * flood_mod // SCALE
            #   divisor = 2 if fortified else 1
            #   growth = growth_base // divisor
            #   growth = growth * room // SCALE
            #   random_mod = random(0, min(growth, 300) - 1) (capped at 300)
            #   final_growth = random_mod * 10
            pop_cap = 30000  # ROM: $7530 confirmed at CE:85A6
            if city.population < pop_cap:
                month = self.state.current_month
                months_remaining = max(1, 12 - month)   # CE:85BA: $000C - month
                growth_factor = months_remaining * 100    # CE:85D4: mul16 * $0064
                room = pop_cap - city.population          # CE:85E6: $7530 - pop
                # D3:031D scales: growth_base = growth_factor * room / pop_cap
                growth_base = growth_factor * room // max(1, pop_cap)
                # Flood control modifier (CE:85FC-8615)
                # C6:85CF gets flood_control, then 1000 - flood_control
                flood_mod = max(1, 1000 - city.flood_control)
                growth_base = growth_base * flood_mod // 1000
                # Fortification check (CE:8637-8645)
                # If fortified (offset $08 != 0): divisor = 2, else 1
                is_fortified = bool(int(getattr(city, 'fortified_flag', 0)))
                divisor = 2 if is_fortified else 1
                growth = growth_base // divisor
                # Additional scaling (CE:864D-8680)
                growth = growth * room // max(1, pop_cap)
                # Random mod capped at 300 (CE:8689: PEA $012C)
                rand_cap = max(1, min(growth, 300))
                random_mod = rng.randint(0, rand_cap - 1) if rand_cap > 1 else 0
                # Final: * 10 (CE:8689: mul16 * $000A)
                final_growth = (random_mod * 10) * econ_pct // 100
                city.population = min(pop_cap, city.population + final_growth)

        # (4) CE:8505 - Item event processing [ROM-TRACED]
        # ROM only processes event slots 4 and 5 annually:
        #   Slot 4 = 太平清領道 (Taiping Qinglingdao, type 3 Special)
        #   Slot 5 = 青嚢書 (Qingnang Shu, type 3 Special)
        # CE:8465 checks officer validity, item held status, then applies
        # effects to all officers in the same city/force.
        # Type 3 items have no stat bonuses (narrative items only).
        # Other items (weapons, books, horses) are distributed via
        # scenario init, battle capture (D3:6782), and random events.
        # In Python: item distribution handled at scenario setup.

        # (7) C5:B913 - Annual loyalty check [ROM-TRACED]
        # Loops officers 1-400; skips personality 7,8 (stable).
        # 30% annual chance → loyalty processing.
        # Exact trigger: loyalty==250 ($FA, "pending/undefined" marker).
        # ROM effect: selected officer → loyalty=0 (defection processing)
        for officer in self.state.officers:
            if not officer.is_alive or officer.force_id < 0:
                continue
            # ROM: C5:B913 skips personality 7 and 8 (stable officers)
            if officer.loyalty_base in (7, 8):
                continue
            force = self.state.get_force(officer.force_id)
            if force and officer.id == force.ruler_id:
                continue
            # ROM: 30% annual probability (C1:0D2F($001E))
            if officer.loyalty == 250 and rng.prob(30):
                # ROM: B69D ultimately writes loyalty=0 for the selected officer.
                officer.loyalty = 0
                if officer.force_id in self.player_force_ids:
                    self._notify(
                        f"【忠诚】{getattr(officer, 'name_ch', officer.name)}的忠诚降为0！"
                    )

        # (8) CE:8160 - Annual training increase [ROM-TRACED]
        # Loops officers, for each: D2:81C1 status check, D2:9195 get training,
        # apply increase = random(0,2) + 4 = [4,5,6], write 8-bit result.
        for officer in self.state.officers:
            if not officer.is_alive or officer.force_id < 0:
                continue
            # ROM: random(0,2) + 4 = [4,5,6] (CE:8160 via C1:0D81(3)+4)
            _econ_pct, train_bonus = self._difficulty_settlement_factors(officer.force_id)
            increase = rng.randint(0, 2) + 4 + train_bonus
            officer.training = min(100, officer.training + increase)

        # ================================================================
    # D0:EVERYTURN2 - Second phase processing
    # ================================================================


    # ============================================================
    # CITY command (内政四项) monthly processing
    # ============================================================

    @staticmethod
    def _compat_diff(a: int, b: int) -> int:
        """Compatibility distance on a 150-point ring (0..75)."""
        d = abs(int(a) - int(b)) % 150
        if d > 75:
            d = 150 - d
        return d

    @staticmethod
    def _ensure_city_policy_tasks(city: City) -> list[CityPolicyTask]:
        """Back-compat: make sure city.policy_tasks exists and contains all four kinds."""
        if not hasattr(city, 'policy_tasks') or getattr(city, 'policy_tasks', None) is None:
            city.policy_tasks = [
                CityPolicyTask(kind=CITY_POLICY_FARM),
                CityPolicyTask(kind=CITY_POLICY_DAM),
                CityPolicyTask(kind=CITY_POLICY_ECON),
                CityPolicyTask(kind=CITY_POLICY_TECH),
            ]
        tasks: list[CityPolicyTask] = list(getattr(city, 'policy_tasks', []) or [])
        existing = {int(pt.kind) for pt in tasks}
        for kind in (CITY_POLICY_FARM, CITY_POLICY_DAM, CITY_POLICY_ECON, CITY_POLICY_TECH):
            if int(kind) not in existing:
                tasks.append(CityPolicyTask(kind=int(kind)))
        tasks.sort(key=lambda pt: int(pt.kind))
        city.policy_tasks = tasks
        return tasks

    def _get_city_stat_and_cap(self, city: City, kind: int) -> tuple[int, int]:
        kind = int(kind)
        if kind == CITY_POLICY_FARM:
            return int(city.development), 200
        if kind == CITY_POLICY_DAM:
            return int(city.flood_control), 100
        if kind == CITY_POLICY_ECON:
            return int(city.commerce), 200
        if kind == CITY_POLICY_TECH:
            return int(city.tech), 200
        # Unknown kind: treat as no-op
        return 0, 0

    def _set_city_stat(self, city: City, kind: int, value: int) -> None:
        kind = int(kind)
        if kind == CITY_POLICY_FARM:
            city.development = int(value)
        elif kind == CITY_POLICY_DAM:
            city.flood_control = int(value)
        elif kind == CITY_POLICY_ECON:
            city.commerce = int(value)
        elif kind == CITY_POLICY_TECH:
            city.tech = int(value)

    def _city_policy_monthly_cost(self, cur_stat: int, officers: list[Officer]) -> int:
        num = len(officers)
        if num <= 0:
            return 0

        sum_pol = sum(int(getattr(o, 'effective_politics', o.politics)) for o in officers)

        if num == 1:
            diff = 75
        else:
            diff = self._compat_diff(
                int(getattr(officers[0], 'compatibility', 75)),
                int(getattr(officers[1], 'compatibility', 75)),
            )

        compat_bonus = (75 - diff) // 3
        cost = (num * 90) + 70 - sum_pol - compat_bonus + (int(cur_stat) // 4)
        return max(0, int(cost))

    def _city_policy_monthly_growth(self, kind: int, cur_stat: int, officers: list[Officer]) -> int:
        if not officers:
            return 0

        sum_pol = sum(int(getattr(o, 'effective_politics', o.politics)) for o in officers)
        sum_civ_exp = 0
        for o in officers:
            # ROM treats civil_experience as a 16-bit counter; summing also wraps.
            sum_civ_exp = u16(sum_civ_exp + u16(int(getattr(o, 'civil_experience', 0))))

        kind = int(kind)
        cur_stat = int(cur_stat)

        if kind in (CITY_POLICY_FARM, CITY_POLICY_ECON):
            numerator = (sum_civ_exp // 5) + sum_pol
            denom = (cur_stat // 2) + 1
        elif kind == CITY_POLICY_DAM:
            numerator = (sum_civ_exp // 4) + sum_pol
            denom = cur_stat + 1
        elif kind == CITY_POLICY_TECH:
            numerator = (sum_civ_exp // 4) + sum_pol
            denom = (cur_stat // 2) + 1
        else:
            return 0

        growth = numerator // max(1, denom)

        # Efficiency reduction (ROM-TRACED):
        #   - 若担当武将“本月出过任务”，则当月增长 -25% (growth -= growth//4)，按武将逐个叠加。
        #   - 且**主将(第 1 人)**若本月出过任务，还会额外 **/2** (growth //= 2)。
        #
        # 备注：原版 ROM 有“标记未按月清零”的缺陷，会造成永久折损；
        # 本项目在 everyturn2 的 CITY 结算后清零 citydev_action_flag 来修复。
        for o in officers:
            if bool(getattr(o, 'citydev_action_flag', False)):
                growth -= (growth // 4)

        # Primary officer extra penalty: half the (already reduced) growth.
        if officers and bool(getattr(officers[0], 'citydev_action_flag', False)):
            growth //= 2

        # Cap per month
        if growth > 12:
            growth = 12
        if growth < 0:
            growth = 0
        return int(growth)

    def process_city_policy_tasks(self) -> None:
        """Execute monthly CITY tasks for all cities."""
        for city in self.state.cities:
            # Ensure field exists even for old saves
            tasks = self._ensure_city_policy_tasks(city)

            for pt in tasks:
                inv = int(getattr(pt, 'investment', 0))
                if inv <= 0:
                    continue

                # Collect valid officers (alive, same city & force)
                officers: list[Officer] = []
                for oid in pt.officer_ids():
                    off = self.state.get_officer(int(oid))
                    if off is None:
                        continue
                    if not bool(getattr(off, 'is_alive', True)):
                        continue
                    if int(getattr(off, 'city_id', -1)) != int(city.id):
                        continue
                    if int(getattr(off, 'force_id', -1)) != int(city.force_id):
                        continue
                    officers.append(off)

                if not officers:
                    continue

                cur_stat, cap = self._get_city_stat_and_cap(city, int(pt.kind))
                if cap <= 0:
                    continue

                # ROM: if the target stat is already at cap, the CITY monthly routine
                # returns early (cost/growth=0) and DOES NOT consume investment.
                if cur_stat >= cap:
                    continue

                cost = self._city_policy_monthly_cost(cur_stat, officers)
                if cost <= 0:
                    continue

                # Not enough investment to cover this month:
                # ROM behavior (C5:A2F2~A32A + C6:723B -> C1:0BEF):
                #   - Growth is forced to 0 (skips base_improvement_rate)
                #   - Investment is still decreased by the monthly cost with saturating underflow,
                #     i.e. investment = max(investment - cost, 0). When inv < cost, it drains to 0.
                if inv < cost:
                    pt.investment = 0
                    continue

                growth = self._city_policy_monthly_growth(int(pt.kind), cur_stat, officers)

                # Spend investment
                pt.investment = max(0, inv - cost)

                # Apply city stat increase (saturating).
                # Even if the computed growth would overshoot the cap, the ROM clamps the
                # *actual* applied increase to the remaining room (cap - cur_stat).
                room = max(0, cap - cur_stat)
                eff_growth = min(int(growth), room)
                new_stat = cur_stat + eff_growth
                self._set_city_stat(city, int(pt.kind), new_stat)

                # Officers gain civil experience equal to the *actual applied* growth.
                for o in officers:
                    o.civil_experience = int(getattr(o, 'civil_experience', 0)) + int(eff_growth)
                    # Keep within 16-bit for save stability
                    o.civil_experience &= 0xFFFF

    def process_gba_training_tasks(self) -> None:
        """Monthly settlement for the traced GBA 訓練 command family.

        The current strict shell models the pieces that are already traced hard:
          - kind-4 pending officers are decremented via the same raw helper used
            by the training command family
          - monthly gain depends on (leadership + martial), selected officer
            count, initial_month - remaining, and current city garrison
          - city morale/training metrics (GBA UI: 山賊/土木) are updated in the
            confirmed caller order
          - when the last remaining month reaches zero, city[$55] bit $0002 is
            cleared and the cached initial-month helper state is reset
        """
        for city in self.state.cities:
            if int(getattr(city, 'force_id', -1)) < 0:
                continue

            pending: list[Officer] = []
            for off in getattr(self.state, 'officers', []) or []:
                if off is None or not bool(getattr(off, 'is_alive', True)):
                    continue
                if int(getattr(off, 'city_id', -1)) != int(city.id):
                    continue
                if int(getattr(off, 'force_id', -1)) != int(city.force_id):
                    continue
                if bool(getattr(off, 'training_kind4_pending', False)):
                    pending.append(off)

            if not pending:
                if hasattr(city, 'set_runtime58_training_pending'):
                    city.set_runtime58_training_pending(False)
                city.flags_55 = int(getattr(city, 'flags_55', 0)) & ~0x0002
                continue

            if hasattr(city, 'set_runtime58_training_pending'):
                city.set_runtime58_training_pending(True)
            remaining_after: list[int] = []
            for off in pending:
                _c58bab_decrement_low_counter_for_kind(off, 0x0004)
                rem = getattr(off, 'training_kind4_remaining_counter', None)
                remaining_after.append(0 if rem is None else int(rem))

            last_remaining = max(remaining_after) if remaining_after else 0
            sample = pending[0]
            initial_month = int(getattr(sample, 'training_initial_months_cache', 0))
            if initial_month <= 0:
                decoded = getattr(sample, 'status_b04_training_months', None)
                if decoded is not None:
                    initial_month = int(decoded)
            if initial_month <= 0:
                initial_month = max(remaining_after) if remaining_after else 0

            soldiers_100 = 0
            for off in getattr(self.state, 'officers', []) or []:
                if off is None or not bool(getattr(off, 'is_alive', True)):
                    continue
                if int(getattr(off, 'city_id', -1)) != int(city.id):
                    continue
                if int(getattr(off, 'force_id', -1)) != int(city.force_id):
                    continue
                soldiers_100 += max(0, int(getattr(off, 'unit_soldiers', 0))) // 100

            gain = 0
            if soldiers_100 > 0 and pending:
                sum_attr0 = sum(max(0, int(getattr(o, 'effective_leadership', getattr(o, 'leadership', 0)))) for o in pending)
                sum_attr1 = sum(max(0, int(getattr(o, 'effective_martial', getattr(o, 'martial', 0)))) for o in pending)
                gain = 1 + ((((sum_attr0 + sum_attr1) // 10) + len(pending) * (initial_month - last_remaining)) // max(1, math.isqrt(soldiers_100)))
                if gain > 0x10:
                    gain = 0x0E + int(rng.rand(5))
                gain = max(0, int(gain))

            if int(getattr(city, 'sanzoku', getattr(city, 'sanzoku', 0))) <= 0x63:
                city.sanzoku = min(0xFF, int(getattr(city, 'sanzoku', getattr(city, 'sanzoku', 0))) + gain)
                if gain != 0:
                    city.toboku = min(0xFF, int(getattr(city, 'toboku', getattr(city, 'toboku', 0))) + ((gain >> 1) + 1))

            if last_remaining <= 0:
                if hasattr(city, 'set_runtime58_training_pending'):
                    city.set_runtime58_training_pending(False)
                city.flags_55 = int(getattr(city, 'flags_55', 0)) & ~0x0002
                for off in pending:
                    off.training_initial_months_cache = 0
                if int(getattr(city, 'force_id', -1)) in set(self.player_force_ids or []):
                    names = '、'.join(o.name for o in pending)
                    self._notify(f"【训练】{city.name}的训练完成（{names}）。")

    def process_gba_manufacture_tasks(self) -> None:
        """Monthly completion for GBA `製造` kind=5 timed tasks.

        Submit-side pieces already live elsewhere:
          - city.manufacture_choice = choice (`city+0x58 bits 8..10`)
          - city.manufacture_count  = qty    (`city+0x4A`)
          - city.gold              -= total_gold_cost

        On completion this helper now emits the shared native presenter packet
        (`0x0801C954(officer, 5)`, family `0x0BCC`) and then applies the
        inventory writeback before clearing the city-side manufacture state.
        """
        cap_map = {
            MANUFACTURE_CHOICE_XBOW: ('crossbows', CITY_CROSSBOWS_MAX, '弩'),
            MANUFACTURE_CHOICE_STRONG_XBOW: ('strong_crossbows', CITY_STRONG_CROSSBOWS_MAX, '強弩'),
            MANUFACTURE_CHOICE_AUTO_XBOW: ('auto_crossbows', CITY_AUTO_CROSSBOWS_MAX, '連弩'),
            MANUFACTURE_CHOICE_RAM: ('battering_rams', CITY_RAM_MAX, '衝車'),
            MANUFACTURE_CHOICE_CATAPULT: ('catapults', CITY_CATAPULT_MAX, '発石車'),
        }
        player_ids = set(self.player_force_ids or [])
        completion_packets = []
        for city in self.state.cities:
            if int(getattr(city, 'force_id', -1)) < 0:
                continue
            tasks = list(getattr(city, 'tasks', None) or [])
            manu_tasks = [t for t in tasks if int(getattr(t, 'kind', -1)) == int(CITY_TASK_KIND_GBA_MANUFACTURE)]
            if not manu_tasks:
                if bool(getattr(city, 'manufacture_active', False)):
                    city.clear_manufacture_state()
                continue
            for task in list(manu_tasks):
                task.turns_remaining = max(0, int(getattr(task, 'turns_remaining', 0)) - 1)
                if int(getattr(task, 'turns_remaining', 0)) > 0:
                    continue
                choice = int(getattr(task, 'cmd_type', getattr(city, 'manufacture_choice', -1)))
                qty = max(0, int(getattr(task, 'effect_total', getattr(city, 'manufacture_count', 0))))
                field_info = cap_map.get(choice)
                if field_info is not None:
                    field_name, field_cap, label = field_info
                    before = max(0, int(getattr(city, field_name, 0)))
                    after = min(int(field_cap), before + qty)
                    setattr(city, field_name, after)
                    applied = after - before
                    actor_id = int(getattr(task, 'officer_id', -1))
                    actor = self.state.get_officer(actor_id) if actor_id >= 0 else None
                    packet = {
                        'surface_kind': 'gba_manufacture_completion_packet',
                        'timed_task_kind': GBA_MANUFACTURE_TIMED_TASK_KIND,
                        'shared_completion_caller_addr': GBA_TIMED_TASK_SHARED_COMPLETION_CALLER_ADDR,
                        'completion_message_family_id': GBA_MANUFACTURE_SHARED_COMPLETION_FAMILY_ID,
                        'city_id': int(getattr(city, 'id', -1)),
                        'city_name': str(getattr(city, 'name', '')),
                        'actor_officer_id': actor_id,
                        'actor_name': str(getattr(actor, 'name', '')) if actor is not None else '',
                        'choice': choice,
                        'label': label,
                        'requested_qty': qty,
                        'applied_qty': applied,
                        'inventory_field': field_name,
                        'inventory_before': before,
                        'inventory_after': after,
                        'native_completion_presenter_modeled': True,
                    }
                    completion_packets.append(packet)
                    if int(getattr(city, 'force_id', -1)) in player_ids:
                        self._notify(
                            f"【制造】{city.name}的{label}完成 {applied}。"
                            f" completion=0x{GBA_TIMED_TASK_SHARED_COMPLETION_CALLER_ADDR:08X}/0x{GBA_MANUFACTURE_SHARED_COMPLETION_FAMILY_ID:04X}"
                        )
                city.clear_manufacture_state()
                try:
                    city.tasks.remove(task)
                except ValueError:
                    pass
        try:
            self.state.gba_last_manufacture_completion_packets = list(completion_packets)
            history = list(getattr(self.state, 'gba_manufacture_completion_history', []) or [])
            history.extend(dict(p) for p in completion_packets)
            self.state.gba_manufacture_completion_history = history[-128:]
        except Exception:
            pass


    def process_gba_search_tasks(self) -> None:
        """Monthly settlement for GBA area assignments: 搜索 kind=7 and 密偵 kind=6.

        Search now emits the native-shaped ``0x0801D70C`` result packet before
        the kind-7 counter is decremented.  Military 密偵 now emits the
        ``0x0801D1FC`` inner report packet and writes the modeled force×city
        report byte table.  The helper still surfaces RNG rolls so A09 can later
        tighten call-sequence parity.
        """
        try:
            from ..data.assignment_reports import (
                build_gba_search_monthly_result_packet,
                build_gba_secret_agent_monthly_report_packet,
                attach_gba_assignment_packet_history,
            )
        except Exception:  # standalone uploaded-file layout
            from assignment_reports import (  # type: ignore
                build_gba_search_monthly_result_packet,
                build_gba_secret_agent_monthly_report_packet,
                attach_gba_assignment_packet_history,
            )

        player_ids = set(self.player_force_ids or [])
        search_packets = []
        secret_packets = []
        specs = (
            (GBA_SEARCH_TIMED_TASK_KIND, "assignment.task.search"),
            (GBA_SECRET_AGENT_TIMED_TASK_KIND, "assignment.task.secret"),
        )
        for off in list(getattr(self.state, 'officers', []) or []):
            if off is None or not bool(getattr(off, 'is_alive', True)):
                continue
            checker = getattr(off, 'status_b03_has_kind', None)
            if not callable(checker):
                continue
            for kind, task_key in specs:
                if not bool(checker(kind)):
                    continue

                force_clear_assignment = False
                if int(kind) == GBA_SEARCH_TIMED_TASK_KIND:
                    packet = build_gba_search_monthly_result_packet(self.state, off, rng)
                    search_packets.append(packet)
                    if (
                        int(getattr(off, 'force_id', -1)) in player_ids
                        and packet.get('result_kind') == 'officer_discovered'
                    ):
                        city_name = str(packet.get('target_city_name') or t("label.unknown_city"))
                        discovered_name = str(packet.get('discovered_officer_name') or t("label.unknown_officer"))
                        self._notify(
                            t(
                                "assignment.search_discovered",
                                officer_name=off.name,
                                city_name=city_name,
                                discovered_name=discovered_name,
                            )
                        )
                else:
                    packet = build_gba_secret_agent_monthly_report_packet(self.state, off, rng)
                    secret_packets.append(packet)
                    force_clear_assignment = bool(packet.get('clear_assignment_immediately', False))
                    if int(getattr(off, 'force_id', -1)) in player_ids and packet.get('report_kind') == 'force_city_report_byte_update':
                        city_name = str(packet.get('target_city_name') or t("label.unknown_city"))
                        self._notify(
                            t(
                                "assignment.secret_report_updated",
                                officer_name=off.name,
                                city_name=city_name,
                            )
                        )

                after = 0 if force_clear_assignment else _c58bab_decrement_low_counter_for_kind(off, kind)
                if after <= 0:
                    off.assigned_area_id = -1
                    off.item_flags = int(getattr(off, 'item_flags', 0)) & ~GBA_ASSIGNMENT_FLAG
                    if int(getattr(off, 'force_id', -1)) in player_ids:
                        self._notify(
                            t(
                                "assignment.task_completed",
                                officer_name=off.name,
                                task_name=t(task_key),
                            )
                        )
                else:
                    off.item_flags = int(getattr(off, 'item_flags', 0)) | GBA_ASSIGNMENT_FLAG
                break
        attach_gba_assignment_packet_history(self.state, search_packets=search_packets, secret_packets=secret_packets)


    def _clear_gba_reward_target_flags(self) -> None:
        """Clear GBA 褒美 target flag 0x2000 at monthly cleanup."""
        for off in list(getattr(self.state, 'officers', []) or []):
            off.item_flags = int(getattr(off, 'item_flags', 0)) & ~GBA_REWARD_TARGET_FLAG


    def process_gba_alliance_terms(self) -> None:
        """Monthly tick for GBA `0x02013536` alliance-term matrix.

        Each entry is a raw byte: low 6 bits are remaining months, bit 0x80 is
        the formal-alliance flag.  The GBA helper decrements the byte and clears
        the entry when low6 reaches zero.
        """
        forces_by_id = {int(getattr(f, 'id', -1)): f for f in list(getattr(self.state, 'forces', []) or [])}
        handled: set[tuple[int, int]] = set()
        player_ids = set(self.player_force_ids or [])
        for fid, force in list(forces_by_id.items()):
            if fid < 0 or fid >= 21:
                continue
            terms = getattr(force, 'alliance_terms', {}) or {}
            if not isinstance(terms, dict):
                force.alliance_terms = {}
                continue
            for target_key, raw_value in list(terms.items()):
                tid = int(target_key)
                if tid < 0 or tid >= 21 or tid not in forces_by_id:
                    force.alliance_terms.pop(target_key, None)
                    continue
                pair = (min(fid, tid), max(fid, tid))
                if pair in handled:
                    continue
                handled.add(pair)
                other = forces_by_id[tid]
                raw_a = int(getattr(force, 'alliance_terms', {}).get(tid, getattr(force, 'alliance_terms', {}).get(str(tid), raw_value))) & 0xFF
                raw_b = int(getattr(other, 'alliance_terms', {}).get(fid, getattr(other, 'alliance_terms', {}).get(str(fid), raw_a))) & 0xFF
                raw = raw_a if raw_a else raw_b
                months = raw & GBA_ALLIANCE_MONTH_MASK
                formal = raw & GBA_ALLIANCE_FORMAL_FLAG
                if months <= 1:
                    for a, b in ((force, other), (other, force)):
                        if not hasattr(a, 'alliance_terms') or getattr(a, 'alliance_terms', None) is None:
                            a.alliance_terms = {}
                        a.alliance_terms.pop(int(getattr(b, 'id', -1)), None)
                        a.alliance_terms.pop(str(int(getattr(b, 'id', -1))), None)
                        while int(getattr(b, 'id', -1)) in list(getattr(a, 'allied_with', []) or []):
                            a.allied_with.remove(int(getattr(b, 'id', -1)))
                    self._emit_visible_event(
                        f"【外交】{force.name} 与 {other.name} 的同盟到期。",
                        {
                            'event_kind': 'alliance_expired',
                            'force_id': int(fid),
                            'force_name': str(getattr(force, 'name', '')),
                            'target_force_id': int(tid),
                            'target_force_name': str(getattr(other, 'name', '')),
                        },
                        notify=(fid in player_ids or tid in player_ids),
                    )
                else:
                    new_raw = ((months - 1) & GBA_ALLIANCE_MONTH_MASK) | formal
                    if not hasattr(force, 'alliance_terms') or getattr(force, 'alliance_terms', None) is None:
                        force.alliance_terms = {}
                    if not hasattr(other, 'alliance_terms') or getattr(other, 'alliance_terms', None) is None:
                        other.alliance_terms = {}
                    force.alliance_terms[tid] = new_raw
                    other.alliance_terms[fid] = new_raw
                    if tid not in list(getattr(force, 'allied_with', []) or []):
                        force.allied_with.append(tid)
                    if fid not in list(getattr(other, 'allied_with', []) or []):
                        other.allied_with.append(fid)


    # ================================================================
    # D0:50BC rebellion check
    # ================================================================

    def _rng_rand_mod(self, modulus: int) -> int:
        n = max(1, int(modulus))
        if hasattr(rng, 'rand'):
            return int(rng.rand(n)) % n
        return int(rng.randint(0, n - 1)) % n

    def _rng_probability_percent(self, percent: int) -> bool:
        pct = max(0, min(100, int(percent)))
        if pct <= 0:
            return False
        if pct >= 100:
            return True
        return self._rng_rand_mod(100) < pct

    def d0_rebellion_city_status_gate(self, city: City) -> bool:
        """Model the D0:50BC `D1:70A1` city-status gate.

        Native D1:70A1 tests a status bit in the resolved city object.  Python
        normally does not keep that exact SFC object byte, so callers may provide
        one of two dynamic mirrors when running emulator-diff tests:
        `rebellion_status_gate` as a boolean or `rebellion_status_bits_19` as a
        raw bitfield.  In normal gameplay the gate is reconstructed from the
        visible low民忠 condition recorded in the trace notes.
        """
        explicit = getattr(city, 'rebellion_status_gate', None)
        if explicit is not None:
            return bool(explicit)
        raw_bits = getattr(city, 'rebellion_status_bits_19', None)
        if raw_bits is not None:
            return (int(raw_bits) & D0_REBELLION_STATUS_MASK) != 0
        return int(getattr(city, 'loyalty_people', 0)) <= D0_REBELLION_LOW_LOYALTY_THRESHOLD

    def d0_rebellion_city_soldiers_100(self, city: City) -> int:
        """Return the D1:6606-style city soldiers value used by D0:50BC.

        City.draft_pool mirrors the city `兵士` field in 100-man units.  When a
        scenario only carries officer troop counts, the resident officer total is
        folded into the same unit and the larger of the two mirrors is used.
        """
        city_value = max(0, int(getattr(city, 'draft_pool', 0)))
        resident_value = 0
        for oid in list(getattr(city, 'stationed_officers', []) or []):
            off = self.state.get_officer(int(oid)) if self.state is not None else None
            if off is None or bool(getattr(off, 'is_captured', False)):
                continue
            if int(getattr(off, 'city_id', -1)) != int(getattr(city, 'id', -2)):
                continue
            resident_value += max(0, int(getattr(off, 'unit_soldiers', 0))) // 100
        return max(city_value, resident_value)

    def d0_rebellion_candidate_packet(self, city: City) -> dict:
        """Candidate packet for one D0:50BC city pass."""
        status_gate = self.d0_rebellion_city_status_gate(city)
        low_development = int(getattr(city, 'development', 0)) <= D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD
        soldiers_100 = self.d0_rebellion_city_soldiers_100(city)
        eligible = (
            int(getattr(city, 'force_id', -1)) >= 0
            and bool(status_gate)
            and bool(low_development)
            and int(soldiers_100) >= D0_REBELLION_MIN_SOLDIERS_100
        )
        return {
            'city_id': int(getattr(city, 'id', -1)),
            'city_name': getattr(city, 'name', ''),
            'owner_force_id': int(getattr(city, 'force_id', -1)),
            'loyalty_people': int(getattr(city, 'loyalty_people', 0)),
            'development': int(getattr(city, 'development', 0)),
            'soldiers_100': int(soldiers_100),
            'status_gate': bool(status_gate),
            'low_development': bool(low_development),
            'eligible': bool(eligible),
            'status_mask': D0_REBELLION_STATUS_MASK,
            'low_loyalty_threshold': D0_REBELLION_LOW_LOYALTY_THRESHOLD,
            'low_development_threshold': D0_REBELLION_LOW_DEVELOPMENT_THRESHOLD,
            'min_soldiers_100': D0_REBELLION_MIN_SOLDIERS_100,
            'probability_percent': D0_REBELLION_PROBABILITY_PERCENT,
            'strength_base': D0_REBELLION_STRENGTH_BASE,
            'strength_random_modulus': D0_REBELLION_STRENGTH_RANDOM_MODULUS,
        }

    def _rebellion_retreat_city(self, old_force: Optional[Force], lost_city_id: int) -> Optional[City]:
        if old_force is None:
            return None
        candidates = [int(cid) for cid in list(getattr(old_force, 'cities', []) or []) if int(cid) != int(lost_city_id)]
        preferred = int(getattr(old_force, 'capital_city_id', -1))
        if preferred in candidates:
            city = self.state.get_city(preferred)
            if city is not None and int(getattr(city, 'force_id', -1)) == int(getattr(old_force, 'id', -2)):
                return city
        for cid in candidates:
            city = self.state.get_city(cid)
            if city is not None and int(getattr(city, 'force_id', -1)) == int(getattr(old_force, 'id', -2)):
                return city
        return None

    def _apply_d0_rebellion_city_loss(self, city: City, rebel_strength_100: int, packet: dict) -> dict:
        old_force_id = int(getattr(city, 'force_id', -1))
        old_force = self.state.get_force(old_force_id) if old_force_id >= 0 else None
        old_stationed = [int(oid) for oid in list(getattr(city, 'stationed_officers', []) or [])]
        old_draft = int(getattr(city, 'draft_pool', 0))

        if old_force is not None:
            old_force.cities = [int(cid) for cid in list(getattr(old_force, 'cities', []) or []) if int(cid) != int(getattr(city, 'id', -1))]
            if int(getattr(old_force, 'capital_city_id', -1)) == int(getattr(city, 'id', -1)):
                old_force.capital_city_id = int(old_force.cities[0]) if old_force.cities else -1
            if int(getattr(old_force, 'head_city_id', -1)) == int(getattr(city, 'id', -1)):
                old_force.head_city_id = int(old_force.cities[0]) if old_force.cities else -1

        retreat_city = self._rebellion_retreat_city(old_force, int(getattr(city, 'id', -1)))
        city.stationed_officers = []
        moved_officers: list[int] = []
        released_officers: list[int] = []
        for oid in old_stationed:
            off = self.state.get_officer(oid)
            if off is None:
                continue
            if bool(getattr(off, 'is_captured', False)):
                off.city_id = int(getattr(city, 'id', -1))
                continue
            if retreat_city is not None:
                off.city_id = int(getattr(retreat_city, 'id', -1))
                off.force_id = old_force_id
                if oid not in list(getattr(retreat_city, 'stationed_officers', []) or []):
                    retreat_city.stationed_officers.append(oid)
                moved_officers.append(oid)
            else:
                off.city_id = -1
                off.force_id = -1
                released_officers.append(oid)
                if old_force is not None:
                    old_force.officers = [int(x) for x in list(getattr(old_force, 'officers', []) or []) if int(x) != oid]

        city.force_id = -1
        city.governor_id = -1
        _set_city_soldiers_100_mirror(city, max(0, int(rebel_strength_100)))
        city.next_owned_city_id = -1
        city.head_owned_officer_id = -1
        city.city_military_advisor_cache_id = -1
        city.city_civil_officer_cache_id = -1
        city.delegate_type = 0

        event = dict(packet)
        event.update({
            'occurred': True,
            'old_force_id': old_force_id,
            'old_force_name': getattr(old_force, 'name', '') if old_force is not None else '',
            'old_draft_pool': old_draft,
            'rebel_strength_100': int(rebel_strength_100),
            'new_owner_force_id': -1,
            'retreat_city_id': int(getattr(retreat_city, 'id', -1)) if retreat_city is not None else -1,
            'moved_officer_ids': tuple(moved_officers),
            'released_officer_ids': tuple(released_officers),
            'native_addr': 'D0:50BC',
            'status_gate_helper': 'D1:70A1',
            'soldier_gate_helper': 'D1:6606',
        })
        return event

    def process_d0_50bc_rebellion_city(self, city: City) -> dict:
        """Run one city through the D0:50BC rebellion checker."""
        packet = self.d0_rebellion_candidate_packet(city)
        if not bool(packet.get('eligible', False)):
            packet['occurred'] = False
            packet['roll'] = -1
            return packet
        roll = self._rng_rand_mod(100)
        packet['roll'] = int(roll)
        if roll >= D0_REBELLION_PROBABILITY_PERCENT:
            packet['occurred'] = False
            return packet
        rebel_strength = D0_REBELLION_STRENGTH_BASE + self._rng_rand_mod(D0_REBELLION_STRENGTH_RANDOM_MODULUS)
        return self._apply_d0_rebellion_city_loss(city, rebel_strength, packet)

    def process_d0_50bc_rebellion_checks(self) -> list[dict]:
        """Run D0:50BC rebellion checks for every owned city."""
        events: list[dict] = []
        for city in list(getattr(self.state, 'cities', []) or []):
            if int(getattr(city, 'force_id', -1)) < 0:
                continue
            result = self.process_d0_50bc_rebellion_city(city)
            if bool(result.get('occurred', False)):
                events.append(result)
                if int(result.get('old_force_id', -1)) in set(self.player_force_ids or []):
                    self._notify(
                        f"【反乱】{getattr(city, 'name', '')}で反乱が発生。"
                        f"叛军兵力{int(result.get('rebel_strength_100', 0))}、都市は中立化しました。"
                    )
        try:
            self.state.gba_last_d0_rebellion_events = list(events)
            history = list(getattr(self.state, 'gba_d0_rebellion_history', []) or [])
            if events:
                history.extend(dict(e) for e in events)
            self.state.gba_d0_rebellion_history = history[-64:]
        except Exception:
            pass
        return events


    # ================================================================
    # D0:55CB officer desertion / defection check
    # ================================================================

    def d0_desertion_officer_status_gate(self, officer: Officer, city: Optional[City] = None) -> dict:
        """Model the D0:55CB D1:73FE / D1:746A officer-city bit gates.

        The native helpers are status-bit predicates.  The current Python mirror
        exposes some of those bits as ``item_flags`` / ``runtime_flags`` and also
        allows emulator-diff states to provide explicit boolean mirrors.
        """
        oid = int(getattr(officer, 'id', -1))
        force_id = int(getattr(officer, 'force_id', -1))
        city_id = int(getattr(officer, 'city_id', -1))
        if city is None and city_id >= 0:
            city = self.state.get_city(city_id)
        force = self.state.get_force(force_id) if force_id >= 0 else None
        flags = (int(getattr(officer, 'item_flags', 0)) | int(getattr(officer, 'runtime_flags', 0))) & 0xFFFF
        raw_gate_a = bool(flags & D0_DESERTION_GATE_A_FLAG) or bool(getattr(officer, 'desertion_gate_a', False))
        raw_gate_b = bool(flags & D0_DESERTION_GATE_B_FLAG) or bool(getattr(officer, 'desertion_gate_b', False))
        loyalty = max(0, min(100, int(getattr(officer, 'loyalty', 100))))
        blocked: list[str] = []
        if oid < 0:
            blocked.append('invalid_officer')
        if force_id < 0:
            blocked.append('no_force')
        if city is None or int(getattr(city, 'force_id', -1)) != force_id:
            blocked.append('invalid_city')
        if force is not None and int(getattr(force, 'ruler_id', -1)) == oid:
            blocked.append('ruler')
        if not bool(getattr(officer, 'is_alive', True)):
            blocked.append('dead')
        if bool(getattr(officer, 'is_captured', False)):
            blocked.append('captured')
        if bool(getattr(officer, 'no_desertion', False)) or bool(getattr(city, 'no_desertion', False)) if city is not None else bool(getattr(officer, 'no_desertion', False)):
            blocked.append('explicit_block')
        if flags & GBA_ASSIGNMENT_FLAG:
            blocked.append('timed_assignment')
        low_loyalty = loyalty <= D0_DESERTION_LOW_LOYALTY_THRESHOLD
        eligible = not blocked and (raw_gate_a or raw_gate_b or low_loyalty)
        return {
            'officer_id': oid,
            'officer_name': getattr(officer, 'name', ''),
            'force_id': force_id,
            'city_id': city_id,
            'loyalty': loyalty,
            'raw_flags': flags,
            'raw_gate_a': bool(raw_gate_a),
            'raw_gate_b': bool(raw_gate_b),
            'low_loyalty': bool(low_loyalty),
            'eligible': bool(eligible),
            'blocked_reasons': tuple(blocked),
            'gate_a_flag': D0_DESERTION_GATE_A_FLAG,
            'gate_b_flag': D0_DESERTION_GATE_B_FLAG,
            'gate_a_helper': 'D1:73FE',
            'gate_b_helper': 'D1:746A',
            'native_filter_helper': 'D4:8919',
        }

    def d0_desertion_target_cities(self, officer: Officer, source_city: Optional[City] = None) -> list[City]:
        """Deterministic target-city list for D0:55CB defection branch."""
        if source_city is None:
            source_city = self.state.get_city(int(getattr(officer, 'city_id', -1)))
        if source_city is None:
            return []
        old_force = int(getattr(officer, 'force_id', -1))
        out: list[City] = []
        seen: set[int] = set()
        for cid in list(getattr(source_city, 'connected_cities', []) or []):
            city = self.state.get_city(int(cid))
            if city is None:
                continue
            fid = int(getattr(city, 'force_id', -1))
            if fid < 0 or fid == old_force:
                continue
            if int(getattr(city, 'id', -1)) in seen:
                continue
            out.append(city)
            seen.add(int(getattr(city, 'id', -1)))
        out.sort(key=lambda c: (int(getattr(c, 'force_id', 99)), int(getattr(c, 'id', 99))))
        return out

    def d0_desertion_probability_percent(self, officer: Officer, gate_packet: dict) -> int:
        loyalty = max(0, min(100, int(getattr(officer, 'loyalty', 100))))
        base = D0_DESERTION_BASE_PROBABILITY_PERCENT + max(0, D0_DESERTION_LOW_LOYALTY_THRESHOLD - loyalty)
        if bool(gate_packet.get('raw_gate_a', False)) or bool(gate_packet.get('raw_gate_b', False)):
            base += 20
        ambition = max(0, min(15, int(getattr(officer, 'ambition', 0))))
        giri = max(0, min(15, int(getattr(officer, 'loyalty_base', 0))))
        base += max(0, ambition - 8) * 2
        base -= max(0, giri - 8)
        return max(0, min(D0_DESERTION_MAX_PROBABILITY_PERCENT, int(base)))

    def _apply_d0_desertion_move(self, officer: Officer, target_city: Optional[City], packet: dict) -> dict:
        oid = int(getattr(officer, 'id', -1))
        old_force_id = int(getattr(officer, 'force_id', -1))
        old_city_id = int(getattr(officer, 'city_id', -1))
        old_force = self.state.get_force(old_force_id) if old_force_id >= 0 else None
        old_city = self.state.get_city(old_city_id) if old_city_id >= 0 else None
        if old_force is not None:
            old_force.officers = [int(x) for x in list(getattr(old_force, 'officers', []) or []) if int(x) != oid]
        if old_city is not None:
            old_city.stationed_officers = [int(x) for x in list(getattr(old_city, 'stationed_officers', []) or []) if int(x) != oid]

        if target_city is None:
            new_force_id = -1
            new_city_id = -1
            mode = 'desertion'
            officer.force_id = -1
            officer.city_id = -1
            officer.loyalty = 0
        else:
            new_force_id = int(getattr(target_city, 'force_id', -1))
            new_city_id = int(getattr(target_city, 'id', -1))
            mode = 'defection'
            officer.force_id = new_force_id
            officer.city_id = new_city_id
            officer.loyalty = max(10, min(50, int(getattr(officer, 'loyalty', 0)) + 20))
            if oid not in list(getattr(target_city, 'stationed_officers', []) or []):
                target_city.stationed_officers.append(oid)
            new_force = self.state.get_force(new_force_id) if new_force_id >= 0 else None
            if new_force is not None and oid not in list(getattr(new_force, 'officers', []) or []):
                new_force.officers.append(oid)
        officer.has_acted = False
        try:
            officer.item_flags = int(getattr(officer, 'item_flags', 0)) & ~(D0_DESERTION_GATE_A_FLAG | D0_DESERTION_GATE_B_FLAG)
            officer.runtime_flags = int(getattr(officer, 'runtime_flags', 0)) & ~(D0_DESERTION_GATE_A_FLAG | D0_DESERTION_GATE_B_FLAG)
        except Exception:
            pass

        event = dict(packet)
        event.update({
            'occurred': True,
            'move': {
                'mode': mode,
                'old_force_id': old_force_id,
                'old_city_id': old_city_id,
                'new_force_id': new_force_id,
                'new_city_id': new_city_id,
            },
            'old_force_id': old_force_id,
            'old_city_id': old_city_id,
            'new_force_id': new_force_id,
            'new_city_id': new_city_id,
            'native_addr': 'D0:55CB',
            'gate_a_helper': 'D1:73FE',
            'gate_b_helper': 'D1:746A',
            'target_selector_helper': 'D0:54E9',
            'desertion_apply_helper': 'D0:5435',
            'defection_apply_helper': 'D0:5566',
        })
        return event

    def process_d0_55cb_desertion_officer(self, officer: Officer) -> dict:
        source_city = self.state.get_city(int(getattr(officer, 'city_id', -1)))
        gate = self.d0_desertion_officer_status_gate(officer, source_city)
        targets = self.d0_desertion_target_cities(officer, source_city)
        probability = self.d0_desertion_probability_percent(officer, gate) if bool(gate.get('eligible', False)) else 0
        mode = 'none'
        if bool(gate.get('eligible', False)):
            if targets and (bool(gate.get('raw_gate_b', False)) or int(getattr(officer, 'loyalty', 100)) <= D0_DEFECTION_LOW_LOYALTY_THRESHOLD):
                mode = 'defection'
            else:
                mode = 'desertion'
        packet = dict(gate)
        packet.update({
            'candidate_city_ids': tuple(int(getattr(c, 'id', -1)) for c in targets),
            'probability_percent': int(probability),
            'mode': mode,
            'occurred': False,
            'native_addr': 'D0:55CB',
        })
        if not bool(gate.get('eligible', False)):
            packet['blocked_reason'] = ','.join(str(x) for x in gate.get('blocked_reasons', ())) or 'not_low_loyalty'
            packet['roll'] = -1
            return packet
        roll = self._rng_rand_mod(100)
        packet['roll'] = int(roll)
        if roll >= probability:
            packet['blocked_reason'] = 'probability_failed'
            return packet
        target = targets[0] if mode == 'defection' and targets else None
        return self._apply_d0_desertion_move(officer, target, packet)

    def process_d0_55cb_desertion_checks(self) -> list[dict]:
        """Run D0:55CB low-loyalty desertion/defection for active officers."""
        events: list[dict] = []
        checks: list[dict] = []
        for officer in list(getattr(self.state, 'officers', []) or []):
            if int(getattr(officer, 'force_id', -1)) < 0:
                continue
            result = self.process_d0_55cb_desertion_officer(officer)
            checks.append(dict(result))
            if bool(result.get('occurred', False)):
                events.append(result)
                move = result.get('move', {}) if isinstance(result.get('move', {}), dict) else {}
                old_force = int(move.get('old_force_id', result.get('old_force_id', -1)))
                new_force = int(move.get('new_force_id', -1))
                if old_force in set(self.player_force_ids or []) or new_force in set(self.player_force_ids or []):
                    self._notify(
                        f"【出走/寝返り】{result.get('officer_name', '#')} "
                        f"{move.get('mode', 'desertion')} {old_force}->{new_force}。"
                    )
        try:
            self.state.gba_last_d0_desertion_events = list(events)
            history = list(getattr(self.state, 'gba_d0_desertion_history', []) or [])
            if events:
                history.extend(dict(e) for e in events)
            self.state.gba_d0_desertion_history = history[-64:]
            self.state.gba_last_d0_desertion_checks = checks[-64:]
        except Exception:
            pass
        return events

    @staticmethod
    def _remove_force_id_from_list(values, remove_id: int) -> list[int]:
        return [int(v) for v in list(values or []) if int(v) != int(remove_id)]

    @staticmethod
    def _sync_force_target_descriptor_raw(force: Force) -> None:
        raw = getattr(force, 'gba_runtime_raw_record', b'')
        if isinstance(raw, str):
            try:
                raw = bytes.fromhex(raw)
            except ValueError:
                raw = b''
        elif isinstance(raw, bytearray):
            raw = bytes(raw)
        elif not isinstance(raw, bytes):
            raw = b''
        buf = bytearray(raw[:0x38] + bytes(max(0, 0x38 - len(raw))))
        target_force = int(getattr(force, 'target_force_slot', -1))
        target_city = int(getattr(force, 'target_city_id', -1))
        desc = int(getattr(force, 'diplomacy_descriptor_field', 0)) & 0xFFFF
        buf[0x23] = 0xFF if target_force < 0 else (target_force & 0xFF)
        buf[0x24] = 0xFF if target_city < 0 else (target_city & 0xFF)
        buf[0x36] = desc & 0xFF
        buf[0x37] = (desc >> 8) & 0xFF
        force.gba_runtime_raw_record = bytes(buf)

    @staticmethod
    def _sync_force_com_target_slots_raw(force: Force) -> None:
        sync = getattr(force, 'sync_com_target_slots_raw_record', None)
        if callable(sync):
            sync()

    def _owned_city_ids_for_force(self, force: Force) -> list[int]:
        fid = int(getattr(force, 'id', -1))
        out: list[int] = []
        for cid in list(getattr(force, 'cities', []) or []):
            city = self.state.get_city(int(cid))
            if city is not None and int(getattr(city, 'force_id', -1)) == fid and int(cid) not in out:
                out.append(int(cid))
        for city in list(getattr(self.state, 'cities', []) or []):
            cid = int(getattr(city, 'id', -1))
            if int(getattr(city, 'force_id', -1)) == fid and cid not in out:
                out.append(cid)
        return out

    def _cleanup_collapsed_force_refs(self, collapsed_force: Force) -> int:
        target_id = int(getattr(collapsed_force, 'id', -1))
        changed = 0
        for force in list(getattr(self.state, 'forces', []) or []):
            if force is None:
                continue
            for attr in ('allied_with', 'at_war_with', 'trade_partners'):
                before = list(getattr(force, attr, []) or [])
                after = self._remove_force_id_from_list(before, target_id)
                if after != before:
                    setattr(force, attr, after)
                    changed += 1
            terms = getattr(force, 'alliance_terms', None)
            if isinstance(terms, dict) and target_id in terms:
                terms.pop(target_id, None)
                changed += 1
            rels = getattr(force, 'directed_relations', None)
            if isinstance(rels, dict) and target_id in rels:
                rels.pop(target_id, None)
                changed += 1
            if int(getattr(force, 'target_force_slot', -1)) == target_id:
                force.target_force_slot = -1
                force.target_city_id = -1
                force.diplomacy_descriptor_field = 0
                self._sync_force_target_descriptor_raw(force)
                changed += 1
            sync_com_slots = False
            if int(getattr(force, 'com_alliance_target_force_slot', -1)) == target_id:
                force.com_alliance_target_force_slot = -1
                changed += 1
                sync_com_slots = True
            if int(getattr(force, 'com_attack_target_force_slot', -1)) == target_id:
                force.com_attack_target_force_slot = -1
                changed += 1
                sync_com_slots = True
            if sync_com_slots:
                self._sync_force_com_target_slots_raw(force)
        return changed

    def _collapse_cityless_force_runtime(self, force: Force, *, reason: str) -> dict:
        fid = int(getattr(force, 'id', -1))
        old_cities = tuple(int(v) for v in list(getattr(force, 'cities', []) or []))
        old_head_city_id = int(getattr(force, 'head_city_id', -1))
        old_capital_city_id = int(getattr(force, 'capital_city_id', -1))
        old_ruler_id = int(getattr(force, 'ruler_id', -1))
        released_officers: list[int] = []
        for officer in list(self.state.get_force_officers(fid)):
            oid = int(getattr(officer, 'id', -1))
            old_city = self.state.get_city(int(getattr(officer, 'city_id', -1)))
            if old_city is not None:
                old_city.stationed_officers = [
                    int(v) for v in list(getattr(old_city, 'stationed_officers', []) or [])
                    if int(v) != oid
                ]
            officer.force_id = -1
            officer.city_id = -1
            officer.has_acted = False
            officer.citydev_action_flag = False
            if oid >= 0:
                released_officers.append(oid)

        force.cities = []
        force.officers = []
        force.ruler_id = -1
        force.capital_city_id = -1
        force.head_city_id = -1
        force.head_officer_id = -1
        force.force_soldiers_100_total = 0
        force.com_alliance_target_force_slot = -1
        force.com_attack_target_force_slot = -1
        force.force_composite_summary = 0
        force.target_force_slot = -1
        force.target_city_id = -1
        force.diplomacy_descriptor_field = 0
        force.directed_relations = {}
        force.allied_with = []
        force.alliance_terms = {}
        force.city_report_levels = {}
        force.at_war_with = []
        force.trade_partners = []
        self._sync_force_com_target_slots_raw(force)
        self._sync_force_target_descriptor_raw(force)
        cleaned_refs = self._cleanup_collapsed_force_refs(force)
        return {
            'force_id': fid,
            'reason': str(reason),
            'old_cities': old_cities,
            'old_head_city_id': old_head_city_id,
            'old_capital_city_id': old_capital_city_id,
            'old_ruler_id': old_ruler_id,
            'released_officer_ids': tuple(released_officers),
            'cleaned_force_refs': int(cleaned_refs),
            'collapsed': True,
            'native_force_runtime_cleanup_pending': False,
        }

    def cleanup_cityless_force_runtimes(self, *, reason: str = 'everyturn2') -> list[dict]:
        events: list[dict] = []
        for force in list(getattr(self.state, 'forces', []) or []):
            if force is None:
                continue
            owned = self._owned_city_ids_for_force(force)
            force.cities = list(owned)
            if owned:
                if int(getattr(force, 'capital_city_id', -1)) not in owned:
                    force.capital_city_id = int(owned[0])
                if int(getattr(force, 'head_city_id', -1)) not in owned:
                    force.head_city_id = int(owned[0])
                continue
            if int(getattr(force, 'wandering_pending_city_id', -1)) >= 0:
                force.capital_city_id = -1
                force.head_city_id = -1
                continue
            has_runtime = (
                int(getattr(force, 'ruler_id', -1)) >= 0
                or int(getattr(force, 'head_city_id', -1)) >= 0
                or int(getattr(force, 'capital_city_id', -1)) >= 0
                or bool(list(getattr(force, 'officers', []) or []))
                or bool(list(self.state.get_force_officers(int(getattr(force, 'id', -1)))))
                or bool(list(getattr(force, 'allied_with', []) or []))
                or bool(list(getattr(force, 'at_war_with', []) or []))
                or bool(list(getattr(force, 'trade_partners', []) or []))
                or bool(getattr(force, 'alliance_terms', {}) or {})
                or bool(getattr(force, 'directed_relations', {}) or {})
                or int(getattr(force, 'target_force_slot', -1)) >= 0
                or int(getattr(force, 'target_city_id', -1)) >= 0
                or int(getattr(force, 'diplomacy_descriptor_field', 0)) != 0
            )
            if has_runtime:
                events.append(self._collapse_cityless_force_runtime(force, reason=reason))
        self.state.gba_last_force_collapse_events = list(events)
        if events:
            history = list(getattr(self.state, 'gba_force_collapse_history', []) or [])
            history.extend(dict(e) for e in events)
            self.state.gba_force_collapse_history = history[-64:]
        return events

    def _collapse_officerless_forces(self, *, reason: str) -> list[dict]:
        for force in list(getattr(self.state, 'forces', []) or []):
            if force is None:
                continue
            force.cities = list(self._owned_city_ids_for_force(force))
        return []

    def everyturn2(self):
        """Second phase turn processing (D0:605C - EVERYTURN2).

        ROM calls:
          D0:4F01  Per-city officer wandering processing
          D0:52B4  Random events (ALL negative - city stat decay)
          D0:55CB  Officer desertion/defection check

        ROM D0:52B4 event table (6 events, ALL negative):
          1. 30% (PEA $001E): pop -= isqrt(pop)/5 if pop>=500  (C6:5EAC offset $0F)
          2. 20% (PEA $0014): loyalty/order -1               (C6:67C9)
          3. 30% (PEA $001E): development(agriculture) -1    (C6:6373 offset $18)
          4. 20% (PEA $0014): flood_control -1               (C6:6451 offset $19)
          5. 100% (unconditional): commerce -1               (C6:652F offset $1A)
          6. 25% (PEA $0019): tech -1                     (C6:660D offset $1B)

        NO positive events exist in EVERYTURN2. All are natural decay/attrition
        rather than player-visible disaster messages. See docs/TRACED_FORMULAS.md
        for the traced event table.

        Rebellion (D0:50BC):
          Conditions: low loyalty AND low dev AND soldiers >= 1000
          50% probability (PEA $0032)
          Rebel strength = 100 + random(0..399)
        """
        # CITY command (内政四项): monthly investment -> city stat growth
        self.process_city_policy_tasks()
        # GBA military-side 訓練(月结算) follows its own city-side/officer Table-B chain.
        self.process_gba_training_tasks()
        # GBA military-side 製造(月结算) currently uses a conservative city-task shell.
        self.process_gba_manufacture_tasks()
        # GBA personnel-side 搜索(kind=7) uses the shared timed-task counter.
        self.process_gba_search_tasks()
        # GBA diplomacy alliance term matrix ticks monthly.
        self.process_gba_alliance_terms()

        # BUGFIX: The original ROM has a known defect where the CITY "acted" flag
        # array is not cleared properly, causing long-term efficiency degradation.
        # We intentionally FIX that here by clearing the per-month flags right
        # after the CITY monthly settlement.
        self._clear_citydev_action_flags()
        self._clear_gba_reward_target_flags()
        # Collapse cityless force runtime records before random event / AI surfaces
        # observe stale head-city or diplomacy pointers.
        self.cleanup_cityless_force_runtimes(reason='everyturn2')

        # D0:52B4 - Random events (ROM: ALL are negative stat decay)
        for city in self.state.cities:
            if city.force_id < 0:
                continue

            # Event 1 (D0:52C0): 30% population decay
            # ROM: C1:0D2F($001E)=30%, then isqrt(pop)/5 via C1:070C, C1:F3B1
            # Only fires if population >= 500 ($01F4)
            if rng.randint(1, 100) <= 30 and city.population >= 500:
                before_pop = int(city.population)
                pop_loss = math.isqrt(city.population) // 5
                city.population = max(0, city.population - pop_loss)
                actual_loss = max(0, before_pop - int(city.population))
                if actual_loss > 0:
                    self._record_monthly_decay_event({
                        'event_kind': 'population_decay',
                        'event_name': '人口自然衰减',
                        'event_addr': 0xD052C0,
                        'city_id': int(getattr(city, 'id', -1)),
                        'city_name': str(getattr(city, 'name', '')),
                        'force_id': int(getattr(city, 'force_id', -1)),
                        'field': 'population',
                        'population_before': before_pop,
                        'population_after': int(city.population),
                        'population_delta': -int(actual_loss),
                    })

            # Event 2 (D0:5313): 20% order decay [ROM-EXACT]
            # ROM: C1:0D2F($0014)=20%, C6:67C9 offset $1D = order/loyalty field
            if rng.randint(1, 100) <= 20:
                before_value = int(getattr(city, 'loyalty_people', 0))
                city.loyalty_people = max(0, city.loyalty_people - 1)
                if int(city.loyalty_people) != before_value:
                    self._record_monthly_decay_event({
                        'event_kind': 'order_decay',
                        'event_name': '民忠自然衰减',
                        'event_addr': 0xD05313,
                        'city_id': int(getattr(city, 'id', -1)),
                        'city_name': str(getattr(city, 'name', '')),
                        'force_id': int(getattr(city, 'force_id', -1)),
                        'field': 'loyalty_people',
                        'value_before': before_value,
                        'value_after': int(city.loyalty_people),
                        'value_delta': int(city.loyalty_people) - before_value,
                    })

            # Event 3 (D0:5330): 30% agriculture decay [ROM-EXACT]
            # ROM: C1:0D2F($001E)=30%, C6:6373 offset $18 = agriculture field
            if rng.randint(1, 100) <= 30:
                before_value = int(getattr(city, 'development', 0))
                city.development = max(0, city.development - 1)
                if int(city.development) != before_value:
                    self._record_monthly_decay_event({
                        'event_kind': 'development_decay',
                        'event_name': '开发自然衰减',
                        'event_addr': 0xD05330,
                        'city_id': int(getattr(city, 'id', -1)),
                        'city_name': str(getattr(city, 'name', '')),
                        'force_id': int(getattr(city, 'force_id', -1)),
                        'field': 'development',
                        'value_before': before_value,
                        'value_after': int(city.development),
                        'value_delta': int(city.development) - before_value,
                    })

            # Event 4 (D0:534D): 20% flood-control decay [ROM-EXACT]
            # ROM: C1:0D2F($0014)=20%, C6:6451 offset $19 = flood-control field
            if rng.randint(1, 100) <= 20:
                before_value = int(getattr(city, 'flood_control', 0))
                city.flood_control = max(0, city.flood_control - 1)
                if int(city.flood_control) != before_value:
                    self._record_monthly_decay_event({
                        'event_kind': 'flood_control_decay',
                        'event_name': '治水自然衰减',
                        'event_addr': 0xD0534D,
                        'city_id': int(getattr(city, 'id', -1)),
                        'city_name': str(getattr(city, 'name', '')),
                        'force_id': int(getattr(city, 'force_id', -1)),
                        'field': 'flood_control',
                        'value_before': before_value,
                        'value_after': int(city.flood_control),
                        'value_delta': int(city.flood_control) - before_value,
                    })

            # Event 5 (D0:536A): 100% commerce decay (EVERY TURN) [ROM-EXACT]
            # ROM: NO probability check, C6:652F offset $1A = commerce field
            before_value = int(getattr(city, 'commerce', 0))
            city.commerce = max(0, city.commerce - 1)
            if int(city.commerce) != before_value:
                self._record_monthly_decay_event({
                    'event_kind': 'commerce_decay',
                    'event_name': '商业自然衰减',
                    'event_addr': 0xD0536A,
                    'city_id': int(getattr(city, 'id', -1)),
                    'city_name': str(getattr(city, 'name', '')),
                    'force_id': int(getattr(city, 'force_id', -1)),
                    'field': 'commerce',
                    'value_before': before_value,
                    'value_after': int(city.commerce),
                    'value_delta': int(city.commerce) - before_value,
                })

            # Event 6 (D0:537B): 25% tech decay
            # ROM: C1:0D2F($0019)=25%, C6:660D accesses offset $1B (tech/base)
            if rng.randint(1, 100) <= 25:
                before_value = int(getattr(city, 'tech', 0))
                city.tech = max(0, city.tech - 1)
                if int(city.tech) != before_value:
                    self._record_monthly_decay_event({
                        'event_kind': 'tech_decay',
                        'event_name': '技术自然衰减',
                        'event_addr': 0xD0537B,
                        'city_id': int(getattr(city, 'id', -1)),
                        'city_name': str(getattr(city, 'name', '')),
                        'force_id': int(getattr(city, 'force_id', -1)),
                        'field': 'tech',
                        'value_before': before_value,
                        'value_after': int(city.tech),
                        'value_delta': int(city.tech) - before_value,
                    })

        # D0:50BC - Rebellion check.  Run after the natural city decay pass so
        # the low民忠/低开发 gates observe the same month-end values.
        self.process_d0_50bc_rebellion_checks()

        # D0:55CB - Officer desertion/defection check.
        # The strategic_events processor supplies the officer/city bitflag gate,
        # low-loyalty probability, adjacent-force defection target, unaffiliated
        # desertion fallback, and force/city/officer list writeback.
        if process_strategic_desertions is not None:
            desertions = process_strategic_desertions(
                self.state, rng, player_force_ids=self.player_force_ids, notify_fn=self._notify
            )
            if desertions:
                try:
                    self.state.last_strategic_desertion = dict(desertions[-1])
                except Exception:
                    pass
        else:
            self.process_d0_55cb_desertion_checks()


    def _clear_citydev_action_flags(self) -> None:
        """Clear the per-month CITY action flags.

        We keep Officer.citydev_action_flag as an explicit *per-month* marker.
        The ROM bug is that it isn't cleared; we fix it by clearing here.
        """
        for o in self.state.officers:
            if hasattr(o, 'citydev_action_flag'):
                o.citydev_action_flag = False

# ---------------------------------------------------------------------------
# GBA 製造 kind=5 month-end driver patch
# ---------------------------------------------------------------------------
# Keep the historical method body above for context, but route the live class to
# the structured driver in commands.py so completion/progress/interrupt all pass
# through the same presenter packet surface used by display/save-load tooling.
try:  # pragma: no cover - import guard for standalone static analysis
    from .commands import (
        process_gba_manufacture_city_month_end,
        describe_gba_manufacture_month_end_presenter_packet,
        describe_gba_manufacture_interrupt_event,
    )
except Exception:  # pragma: no cover
    process_gba_manufacture_city_month_end = None  # type: ignore[assignment]
    describe_gba_manufacture_month_end_presenter_packet = None  # type: ignore[assignment]
    describe_gba_manufacture_interrupt_event = None  # type: ignore[assignment]


def _patched_process_gba_manufacture_tasks(self) -> None:
    if process_gba_manufacture_city_month_end is None:
        return
    player_ids = set(self.player_force_ids or [])
    for city in list(getattr(self.state, 'cities', []) or []):
        if int(getattr(city, 'force_id', -1)) < 0:
            continue
        result = process_gba_manufacture_city_month_end(self.state, city)
        if int(getattr(city, 'force_id', -1)) not in player_ids:
            continue
        if not (bool(result.get('completed', False)) or bool(result.get('interrupted', False))):
            continue
        packet = result.get('presenter_packet', {})
        text = ''
        if isinstance(packet, dict) and describe_gba_manufacture_month_end_presenter_packet is not None:
            text = describe_gba_manufacture_month_end_presenter_packet(packet)
        if not text and bool(result.get('interrupted', False)) and describe_gba_manufacture_interrupt_event is not None:
            event = result.get('event', {})
            if isinstance(event, dict):
                text = describe_gba_manufacture_interrupt_event(event)
        if text:
            self._notify(text)


TurnManager.process_gba_manufacture_tasks = _patched_process_gba_manufacture_tasks
