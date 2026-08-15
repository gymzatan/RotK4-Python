"""Source-only import / entrypoint regression for the GBA Sangokushi IV port.

This quality fixture exercises the uploaded script bundle as *source only*:
no package directory layout is required and no GBA ROM image is copied into the
sandbox used by the checks.  It records four matrices:

- ``py_compile`` for every ``*.py`` script in the bundle;
- flat/top-level imports, where known package-only CLI modules are allowed to
  fail with the normal relative-import error;
- synthetic package imports, using in-memory stubs only for legacy package
  dependencies that are intentionally not shipped in the flat script bundle;
- safe ``if __name__ == '__main__'`` entrypoints under a ROM-hidden temp tree.

The report is deterministic and JSON-safe so it can be folded into the quality
corpus and post-boundary audit without depending on emulator assets.
"""

from __future__ import annotations

from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping, Sequence
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile
import textwrap

SOURCE_ENTRYPOINT_REGRESSION_VERSION = 1
SOURCE_ENTRYPOINT_STAGE_NAME = "post_boundary_source_only_import_entrypoint_matrix_v1"
SOURCE_ENTRYPOINT_CHILD_ENV = "GBA_SOURCE_ENTRYPOINT_REGRESSION_CHILD"
SOURCE_ENTRYPOINT_ISOLATED_ENV_KEYS: tuple[str, ...] = (
    "GBA_SANGOKUSHI_ASSET_DIR",
    "ROTK4_ASSET_DIR",
)

# These four files are intentionally package-facing in the flat bundle.  The
# package-import matrix below verifies them through a synthetic package shim.
EXPECTED_FLAT_IMPORT_FAILURES: tuple[str, ...] = (
    "display",
    "game_loop",
    "turn_manager",
)

SAFE_ENTRYPOINT_SCRIPTS: tuple[str, ...] = (
    "gba_save_schema_regression.py",
    "gba_quality_corpus.py",
    "gba_scenario_regression.py",
    "gba_battle_resource_regression.py",
    "gba_static_data_regression.py",
    "gba_command_surface_regression.py",
    "gba_battle_label_regression.py",
    "gba_playthrough_regression.py",
    "gba_turn_regression.py",
    "gba_rng_fixture_regression.py",
    "gba_wram_snapshot_corpus.py",
    "gba_save_payload_corpus.py",
    "gba_text_message_regression.py",
    "gba_battle_ai_regression.py",
    "gba_visual_oam_regression.py",
    "gba_performance_regression.py",
    "gba_package_manifest_regression.py",
    "gba_manual_parity_regression.py",
    "gba_emulator_diff_ledger.py",
)

AGGREGATE_ENTRYPOINTS_REQUIRING_ASSETS: tuple[str, ...] = (
    "gba_post_boundary_audit.py",
    "gba_strict_verify.py",
)

# Filled after the first deterministic build; kept as constants so corpus/audit
# can detect unexpected import-surface drift.
EXPECTED_SOURCE_ENTRYPOINT_HASHES: dict[str, tuple[int, str]] = {
    'source_entrypoint_matrix_json': (2403, '65d373556b288511dedbb7a19a69ee69159b786a7f743e386f43413afca4458a'),
    'source_flat_import_matrix_json': (5403, '6f38ed12fdeeadf2b3de4023b7ddeaba2c2f72c0a0a90d5f74a9106b306710db'),
    'source_py_compile_matrix_json': (7324, '6ac60abc8a2e3787ea0e8d20c44abe0ca9de2e6f95b4073319841d034c910aad'),
    'source_synthetic_package_import_matrix_json': (9234, '86b7236fc28a775a536a3b9acedea6036e95597611c37fda5c94c8dbf2cdda72'),
}


@dataclass(frozen=True)
class GbaSourceEntrypointReport:
    ok: bool
    version: int
    stage_name: str
    script_count: int
    py_compile_ok_count: int
    flat_import_ok_count: int
    package_import_ok_count: int
    entrypoint_ok_count: int
    expected_entrypoint_count: int
    mismatch_count: int
    mismatches: tuple[str, ...]
    manifest_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Child-process snippets
# ---------------------------------------------------------------------------

_FLAT_IMPORT_CHILD = r'''
import importlib, json, pathlib, sys
root = pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
results = []
for path in sorted(root.glob('*.py')):
    name = path.stem
    try:
        importlib.import_module(name)
        results.append({'name': name, 'ok': True, 'error_type': '', 'error': ''})
    except Exception as exc:
        results.append({'name': name, 'ok': False, 'error_type': type(exc).__name__, 'error': str(exc)[:240]})
print(json.dumps(results, ensure_ascii=False, sort_keys=True))
'''

_PACKAGE_IMPORT_CHILD = r'''
import enum, importlib, importlib.abc, importlib.util, json, pathlib, sys, types
root = pathlib.Path(sys.argv[1]).resolve()

for pkg_name in ('rotk_source', 'rotk_source.data', 'rotk_source.game', 'rotk_source.ui', 'rotk_source.battle'):
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = []
    sys.modules[pkg_name] = pkg

cpu = types.ModuleType('rotk_source.data.cpu_math')
def _clamp(value, lo, hi): return max(int(lo), min(int(hi), int(value)))
cpu.clamp = _clamp
cpu.clamp_0_100 = lambda value: _clamp(value, 0, 100)
cpu.clamp_0_200 = lambda value: _clamp(value, 0, 200)
cpu.mul_u16_lo = lambda a, b: (int(a) * int(b)) & 0xFFFF
cpu.sat_add_0_100 = lambda a, b: _clamp(int(a) + int(b), 0, 100)
cpu.sat_add_0_200 = lambda a, b: _clamp(int(a) + int(b), 0, 200)
cpu.sat_add_0_max = lambda a, b, cap: _clamp(int(a) + int(b), 0, int(cap))
cpu.u8 = lambda value: int(value) & 0xFF
cpu.u16 = lambda value: int(value) & 0xFFFF
sys.modules[cpu.__name__] = cpu

caps = types.ModuleType('rotk_source.data.rom_caps')
for key, value in {
    'CITY_DEV_MAX': 200, 'CITY_COMMERCE_MAX': 200, 'CITY_TECH_MAX': 200,
    'CITY_DEFENSE_MAX': 200, 'CITY_DEFENSE_NO_WALL': 0xFF,
    'CITY_FLOOD_MAX': 100, 'CITY_LOYALTY_MAX': 100,
    'CITY_POP_MAX': 30000, 'CITY_DRAFT_MAX': 9999,
    'CITY_GOLD_MAX': 50000, 'CITY_FOOD_MAX': 50000,
    'CITY_HORSES_MAX': 9999, 'CITY_CROSSBOWS_MAX': 9999,
    'CITY_STRONG_CROSSBOWS_MAX': 9999, 'CITY_AUTO_CROSSBOWS_MAX': 9999,
    'CITY_RAM_MAX': 100, 'CITY_CATAPULT_MAX': 100,
    'OFFICER_LOYALTY_MAX': 255, 'OFFICER_MORALE_MAX': 100,
    'OFFICER_TRAINING_MAX': 100, 'OFFICER_SOLDIERS_MAX': 999900,
    'FORCE_TURN_DAYS_MAX': 30,
}.items():
    setattr(caps, key, value)
sys.modules[caps.__name__] = caps

class _RngStub:
    def __init__(self): self.seed = 0x12345678
    def rand(self, n): return 0
    def randint(self, a, b): return int(a)
    def prob(self, pct): return False
    def get_seed32(self): return self.seed & 0xFFFFFFFF
    def set_seed32(self, value): self.seed = int(value) & 0xFFFFFFFF
rom_rng = types.ModuleType('rotk_source.data.rom_rng')
rom_rng.rng = _RngStub()
sys.modules[rom_rng.__name__] = rom_rng

constants = types.ModuleType('rotk_source.data.constants')
class TurnPhase(enum.Enum):
    STANDBY_RECOVER = 0
    STANDBY_FIRE = 1
    SET_TURN_TABLE = 2
    HCOM_PROCESS = 3
constants.TurnPhase = TurnPhase
constants.get_item_name = lambda item_id: f'item{int(item_id)}'
constants.get_item_stat_bonus = lambda *args, **kwargs: 0
sys.modules[constants.__name__] = constants

scenario_data = types.ModuleType('rotk_source.data.scenario_data')
scenario_data.SCENARIOS = {0: {'name_ch': 'source-only', 'year': 189, 'month': 1, 'description': 'source-only stub'}}
def _build_scenario(_scenario_id):
    return sys.modules['rotk_source.data.structures'].GameState()
scenario_data.build_scenario = _build_scenario
sys.modules[scenario_data.__name__] = scenario_data

combat = types.ModuleType('rotk_source.battle.combat')
class AttackType(enum.Enum): NORMAL = 0
class StratagemType(enum.Enum): FIRE = 0
combat.AttackType = AttackType
combat.StratagemType = StratagemType
combat.execute_attack = lambda *args, **kwargs: {}
combat.execute_stratagem = lambda *args, **kwargs: {}
combat.generate_turn_order = lambda *args, **kwargs: []
combat.hex_distance = lambda *args, **kwargs: 0
sys.modules[combat.__name__] = combat

battle_engine = types.ModuleType('rotk_source.battle.battle_engine')
battle_engine.BattleEngine = type('BattleEngine', (), {})
sys.modules[battle_engine.__name__] = battle_engine

class _FlatSourceFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        mapping = {
            'rotk_source.data.': 'data',
            'rotk_source.game.': 'game',
            'rotk_source.ui.': 'ui',
        }
        for prefix, group in mapping.items():
            if fullname.startswith(prefix):
                mod_name = fullname.rsplit('.', 1)[1]
                if group == 'ui' and mod_name != 'display':
                    return None
                file_path = root / f'{mod_name}.py'
                if file_path.is_file():
                    return importlib.util.spec_from_file_location(fullname, file_path, loader=self)
        return None
    def create_module(self, spec):
        return None
    def exec_module(self, module):
        origin = pathlib.Path(module.__spec__.origin)
        code = origin.read_text(encoding='utf-8')
        exec(compile(code, str(origin), 'exec'), module.__dict__)

sys.meta_path.insert(0, _FlatSourceFinder())

def _package_name(stem):
    if stem == 'display':
        return 'rotk_source.ui.display'
    if stem in {'commands', 'turn_manager', 'game_loop', 'save_load', 'strategic_ai', 'strategic_events'}:
        return f'rotk_source.game.{stem}'
    return f'rotk_source.data.{stem}'

results = []
for path in sorted(root.glob('*.py')):
    stem = path.stem
    name = _package_name(stem)
    try:
        importlib.import_module(name)
        results.append({'name': stem, 'package_name': name, 'ok': True, 'error_type': '', 'error': ''})
    except Exception as exc:
        results.append({'name': stem, 'package_name': name, 'ok': False, 'error_type': type(exc).__name__, 'error': str(exc)[:240]})
print(json.dumps(results, ensure_ascii=False, sort_keys=True))
'''

_ENTRYPOINT_CHILD = r'''
import json, os, pathlib, runpy, sys
root = pathlib.Path(sys.argv[1]).resolve()
script = sys.argv[2]
os.environ['GBA_SOURCE_ENTRYPOINT_REGRESSION_CHILD'] = '1'
sys.path.insert(0, str(root))
os.chdir(str(root))

_orig_is_file = pathlib.Path.is_file
_orig_exists = pathlib.Path.exists
def _hide_rom_path(path):
    name = str(path)
    return name.endswith('Sangokushi (Japan).gba') or name.endswith('Sangokushi IV (Japan) (Rev 1).sfc')
def _is_file_no_rom(path):
    if _hide_rom_path(path):
        return False
    return _orig_is_file(path)
def _exists_no_rom(path):
    if _hide_rom_path(path):
        return False
    return _orig_exists(path)
pathlib.Path.is_file = _is_file_no_rom
pathlib.Path.exists = _exists_no_rom

try:
    runpy.run_path(str(root / script), run_name='__main__')
    code = 0
except SystemExit as exc:
    code = int(exc.code or 0) if isinstance(exc.code, int) else (0 if exc.code is None else 1)
except Exception as exc:
    print(json.dumps({'script': script, 'ok': False, 'exit_code': 1, 'error_type': type(exc).__name__, 'error': str(exc)[:240]}, ensure_ascii=False, sort_keys=True))
    raise SystemExit(0)
print(json.dumps({'script': script, 'ok': code == 0, 'exit_code': code, 'error_type': '', 'error': ''}, ensure_ascii=False, sort_keys=True))
'''


# ---------------------------------------------------------------------------
# Matrix builders
# ---------------------------------------------------------------------------

def _root_dir(root: str | Path | None = None) -> Path:
    return Path(__file__).resolve().parent if root is None else Path(root).resolve()


def _script_paths(root: Path) -> tuple[Path, ...]:
    return tuple(sorted(path for path in root.glob('*.py') if path.is_file()))


def _copy_source_only_tree(root: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for path in _script_paths(root):
        shutil.copy2(path, dst / path.name)
    ledger_src = root / 'docs' / 'REMAINING_BOUNDARIES.md'
    if not ledger_src.is_file():
        raise FileNotFoundError('authoritative whole-ROM boundary ledger is required')
    ledger_dst = dst / 'docs' / 'REMAINING_BOUNDARIES.md'
    ledger_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ledger_src, ledger_dst)
    runtime_src = root / 'rom_free_csv_runtime'
    runtime_dst = dst / 'rom_free_csv_runtime'
    if runtime_src.is_dir():
        runtime_dst.mkdir(parents=True, exist_ok=True)
        for path in sorted(runtime_src.glob('*.py')):
            if path.name == 'run_game.py':
                continue
            shutil.copy2(path, runtime_dst / path.name)
    else:
        runtime_dst.mkdir(parents=True, exist_ok=True)
    (runtime_dst / 'run_game.py').write_text(
        textwrap.dedent(
            '''
            """Source-only runner stub used by gba_source_entrypoint_regression."""

            from __future__ import annotations

            from pathlib import Path
            import enum
            import importlib.abc
            import importlib.util
            import sys
            import types

            ROOT = Path(__file__).resolve().parents[1]
            RUNTIME_DIR = Path(__file__).resolve().parent
            PKG = "rotk_game"


            class _Assets:
                GBA_ASSET_DIR_ENV = "GBA_ASSET_DIR"


            _assets = _Assets()


            def _resolve_asset_dir(_arg=None):
                return Path(__file__).resolve().parent


            def _validate_game_data_pack(_asset_dir):
                return None


            def _install_rom_forbid_hooks():
                return None


            def _module(name):
                mod = sys.modules.get(name)
                if mod is None:
                    mod = types.ModuleType(name)
                    sys.modules[name] = mod
                return mod


            def _source_module_file_names(module_name):
                name = str(module_name)
                special = {
                    "gba_battle_rom": ("gba_battle_rom", "battle_rom", "battle_data"),
                }
                if name in special:
                    return special[name]
                if name.startswith("gba_"):
                    return (name, name[4:])
                return (name,)


            class _FlatSourceFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
                def find_spec(self, fullname, path=None, target=None):
                    mapping = {
                        f"{PKG}.data.": "data",
                        f"{PKG}.game.": "game",
                        f"{PKG}.ui.": "ui",
                    }
                    for prefix, group in mapping.items():
                        if not fullname.startswith(prefix):
                            continue
                        mod_name = fullname.rsplit(".", 1)[1]
                        if group == "ui" and mod_name != "display":
                            return None
                        for candidate_name in _source_module_file_names(mod_name):
                            for base in (RUNTIME_DIR, ROOT):
                                file_path = base / f"{candidate_name}.py"
                                if file_path.is_file():
                                    return importlib.util.spec_from_file_location(fullname, file_path, loader=self)
                    if fullname.startswith("gba_"):
                        for candidate_name in _source_module_file_names(fullname):
                            for base in (RUNTIME_DIR, ROOT):
                                file_path = base / f"{candidate_name}.py"
                                if file_path.is_file():
                                    return importlib.util.spec_from_file_location(fullname, file_path, loader=self)
                    return None

                def create_module(self, spec):
                    return None

                def exec_module(self, module):
                    origin = Path(module.__spec__.origin)
                    code = origin.read_text(encoding="utf-8")
                    exec(compile(code, str(origin), "exec"), module.__dict__)


            def _install_package_shell():
                for pkg_name in ("rotk_game", "rotk_game.data", "rotk_game.game", "rotk_game.ui", "rotk_game.battle"):
                    pkg = _module(pkg_name)
                    pkg.__path__ = []

                cpu = _module("rotk_game.data.cpu_math")
                def _clamp(value, lo, hi):
                    return max(int(lo), min(int(hi), int(value)))
                cpu.clamp = _clamp
                cpu.clamp_0_100 = lambda value: _clamp(value, 0, 100)
                cpu.clamp_0_200 = lambda value: _clamp(value, 0, 200)
                cpu.mul_u16_lo = lambda a, b: (int(a) * int(b)) & 0xFFFF
                cpu.sat_add_0_100 = lambda a, b: _clamp(int(a) + int(b), 0, 100)
                cpu.sat_add_0_200 = lambda a, b: _clamp(int(a) + int(b), 0, 200)
                cpu.sat_add_0_max = lambda a, b, cap: _clamp(int(a) + int(b), 0, int(cap))
                cpu.u8 = lambda value: int(value) & 0xFF
                cpu.u16 = lambda value: int(value) & 0xFFFF

                caps = _module("rotk_game.data.rom_caps")
                for key, value in {
                    "CITY_DEV_MAX": 200,
                    "CITY_COMMERCE_MAX": 200,
                    "CITY_TECH_MAX": 200,
                    "CITY_DEFENSE_MAX": 200,
                    "CITY_DEFENSE_NO_WALL": 0xFF,
                    "CITY_FLOOD_MAX": 100,
                    "CITY_LOYALTY_MAX": 100,
                    "CITY_POP_MAX": 30000,
                    "CITY_DRAFT_MAX": 9999,
                    "CITY_GOLD_MAX": 50000,
                    "CITY_FOOD_MAX": 50000,
                    "CITY_HORSES_MAX": 9999,
                    "CITY_CROSSBOWS_MAX": 9999,
                    "CITY_STRONG_CROSSBOWS_MAX": 9999,
                    "CITY_AUTO_CROSSBOWS_MAX": 9999,
                    "CITY_RAM_MAX": 100,
                    "CITY_CATAPULT_MAX": 100,
                    "OFFICER_LOYALTY_MAX": 255,
                    "OFFICER_MORALE_MAX": 100,
                    "OFFICER_TRAINING_MAX": 100,
                    "OFFICER_SOLDIERS_MAX": 999900,
                    "FORCE_TURN_DAYS_MAX": 30,
                }.items():
                    setattr(caps, key, value)

                constants = _module("rotk_game.data.constants")
                constants.TurnPhase = enum.Enum("TurnPhase", {
                    "STANDBY_RECOVER": 0,
                    "STANDBY_FIRE": 1,
                    "SET_TURN_TABLE": 2,
                    "HCOM_PROCESS": 3,
                })
                constants.OfficerStat = enum.IntEnum("OfficerStat", {
                    "LEADERSHIP": 0,
                    "MARTIAL": 1,
                    "INTELLIGENCE": 2,
                    "POLITICS": 3,
                    "CHARM": 4,
                })
                constants.get_item_name = lambda item_id, english=False: f"item{int(item_id)}"
                constants.get_item_stat_bonus = lambda *_args, **_kwargs: 0

                if not any(isinstance(finder, _FlatSourceFinder) for finder in sys.meta_path):
                    sys.meta_path.insert(0, _FlatSourceFinder())


            def main(_argv=None):
                return 0
            '''
        ).lstrip(),
        encoding='utf-8',
    )
    (dst / 'gba_battle_contact.py').write_text(
        'from rom_free_csv_runtime.battle_contact import *\n',
        encoding='utf-8',
    )


def _stable_json_bytes(value: Mapping[str, Any] | Sequence[Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def _run_child(code: str, args: Sequence[str], *, cwd: Path, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    child_env = dict(os.environ)
    for key in SOURCE_ENTRYPOINT_ISOLATED_ENV_KEYS:
        child_env.pop(key, None)
    child_env[SOURCE_ENTRYPOINT_CHILD_ENV] = os.environ.get(SOURCE_ENTRYPOINT_CHILD_ENV, '')
    return subprocess.run(
        [sys.executable, '-S', '-c', code, *[str(a) for a in args]],
        cwd=str(cwd),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        env=child_env,
    )


def _parse_last_json(stdout: str) -> Any:
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise ValueError('child produced no JSON line')


def _py_compile_matrix(root: Path) -> tuple[dict[str, Any], ...]:
    rows: list[dict[str, Any]] = []
    for path in _script_paths(root):
        try:
            py_compile.compile(str(path), doraise=True)
            rows.append({'name': path.name, 'ok': True, 'error_type': '', 'error': ''})
        except py_compile.PyCompileError as exc:
            rows.append({'name': path.name, 'ok': False, 'error_type': 'PyCompileError', 'error': str(exc)[:240]})
    return tuple(rows)


def build_gba_source_entrypoint_regression_manifest(root: str | Path | None = None) -> dict[str, Any]:
    src_root = _root_dir(root)
    with tempfile.TemporaryDirectory(prefix='rotk4_source_only_') as tmp_s:
        tmp = Path(tmp_s)
        _copy_source_only_tree(src_root, tmp)
        scripts = [path.name for path in _script_paths(tmp)]

        compile_rows = _py_compile_matrix(tmp)

        flat_cp = _run_child(_FLAT_IMPORT_CHILD, [str(tmp)], cwd=tmp)
        flat_rows = _parse_last_json(flat_cp.stdout) if flat_cp.returncode == 0 else []
        if flat_cp.returncode != 0:
            flat_rows = [{'name': '<child>', 'ok': False, 'error_type': 'ChildProcessError', 'error': (flat_cp.stderr or flat_cp.stdout)[-240:]}]

        package_cp = _run_child(_PACKAGE_IMPORT_CHILD, [str(tmp)], cwd=tmp)
        package_rows = _parse_last_json(package_cp.stdout) if package_cp.returncode == 0 else []
        if package_cp.returncode != 0:
            package_rows = [{'name': '<child>', 'package_name': '', 'ok': False, 'error_type': 'ChildProcessError', 'error': (package_cp.stderr or package_cp.stdout)[-240:]}]

        entry_rows: list[dict[str, Any]] = []
        for script in SAFE_ENTRYPOINT_SCRIPTS:
            if script not in scripts:
                entry_rows.append({'script': script, 'ok': False, 'exit_code': -1, 'error_type': 'MissingScript', 'error': 'safe entrypoint script missing'})
                continue
            cp = _run_child(_ENTRYPOINT_CHILD, [str(tmp), script], cwd=tmp, timeout=180)
            try:
                row = _parse_last_json(cp.stdout)
            except Exception:
                row = {'script': script, 'ok': False, 'exit_code': cp.returncode, 'error_type': 'NoJson', 'error': ((cp.stderr or '') + (cp.stdout or ''))[-240:]}
            if cp.returncode != 0 and row.get('ok', False):
                row['ok'] = False
                row['exit_code'] = cp.returncode
                row['error_type'] = row.get('error_type') or 'ChildProcessError'
                row['error'] = row.get('error') or ((cp.stderr or '') + (cp.stdout or ''))[-240:]
            entry_rows.append(dict(row))

    flat_failures = {str(row.get('name', '')) for row in flat_rows if not bool(row.get('ok', False))}
    package_failures = [row for row in package_rows if not bool(row.get('ok', False))]
    compile_failures = [row for row in compile_rows if not bool(row.get('ok', False))]
    entry_failures = [row for row in entry_rows if not bool(row.get('ok', False))]

    mismatches: list[str] = []
    if compile_failures:
        mismatches.append(f'py_compile failures: {[row.get("name") for row in compile_failures]}')
    expected_flat = set(EXPECTED_FLAT_IMPORT_FAILURES)
    if flat_failures != expected_flat:
        mismatches.append(f'flat import failure set expected={sorted(expected_flat)} actual={sorted(flat_failures)}')
    if package_failures:
        mismatches.append(f'package import failures: {[row.get("name") for row in package_failures]}')
    if entry_failures:
        mismatches.append(f'entrypoint failures: {[row.get("script") for row in entry_failures]}')

    matrix_payloads = {
        'source_py_compile_matrix_json': _stable_json_bytes({'scripts': scripts, 'rows': compile_rows}),
        'source_flat_import_matrix_json': _stable_json_bytes({'expected_flat_failures': EXPECTED_FLAT_IMPORT_FAILURES, 'rows': flat_rows}),
        'source_synthetic_package_import_matrix_json': _stable_json_bytes({'rows': package_rows}),
        'source_entrypoint_matrix_json': _stable_json_bytes({'safe_entrypoints': SAFE_ENTRYPOINT_SCRIPTS, 'rows': entry_rows}),
    }
    entries = [
        {
            'name': name,
            'kind': 'source_only_import_entrypoint_matrix',
            'size': len(payload),
            'sha256_hex': sha256(payload).hexdigest(),
            'metadata': {
                'version': SOURCE_ENTRYPOINT_REGRESSION_VERSION,
                'stage_name': SOURCE_ENTRYPOINT_STAGE_NAME,
            },
        }
        for name, payload in sorted(matrix_payloads.items())
    ]

    body: dict[str, Any] = {
        'version': SOURCE_ENTRYPOINT_REGRESSION_VERSION,
        'stage_name': SOURCE_ENTRYPOINT_STAGE_NAME,
        'script_count': len(scripts),
        'scripts': scripts,
        'py_compile': {
            'ok_count': sum(1 for row in compile_rows if bool(row.get('ok'))),
            'rows': compile_rows,
        },
        'flat_import': {
            'ok_count': sum(1 for row in flat_rows if bool(row.get('ok'))),
            'expected_failure_modules': EXPECTED_FLAT_IMPORT_FAILURES,
            'rows': flat_rows,
        },
        'synthetic_package_import': {
            'ok_count': sum(1 for row in package_rows if bool(row.get('ok'))),
            'rows': package_rows,
        },
        'entrypoints': {
            'ok_count': sum(1 for row in entry_rows if bool(row.get('ok'))),
            'expected_count': len(SAFE_ENTRYPOINT_SCRIPTS),
            'safe_entrypoints': SAFE_ENTRYPOINT_SCRIPTS,
            'rows': entry_rows,
        },
        'entries': entries,
        'mismatches': tuple(mismatches),
    }
    body['ok'] = not mismatches
    body['manifest_sha256'] = sha256(_stable_json_bytes({k: v for k, v in body.items() if k != 'manifest_sha256'})).hexdigest()
    return body


def verify_gba_source_entrypoint_regression(manifest: Mapping[str, Any] | None = None) -> GbaSourceEntrypointReport:
    data = build_gba_source_entrypoint_regression_manifest() if manifest is None else dict(manifest)
    mismatches = list(data.get('mismatches', ()) or ())
    entries = {str(entry.get('name')): dict(entry) for entry in data.get('entries', ()) if isinstance(entry, Mapping)}
    for name, (expected_size, expected_hash) in EXPECTED_SOURCE_ENTRYPOINT_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f'{name}: missing matrix entry')
            continue
        if int(entry.get('size', -1)) != int(expected_size):
            mismatches.append(f'{name}: size expected={expected_size} actual={entry.get("size")}')
        if str(entry.get('sha256_hex', '')) != str(expected_hash):
            mismatches.append(f'{name}: sha256 expected={expected_hash} actual={entry.get("sha256_hex")}')

    compile_info = dict(data.get('py_compile', {}) or {})
    flat_info = dict(data.get('flat_import', {}) or {})
    package_info = dict(data.get('synthetic_package_import', {}) or {})
    entry_info = dict(data.get('entrypoints', {}) or {})
    return GbaSourceEntrypointReport(
        ok=not mismatches,
        version=int(data.get('version', SOURCE_ENTRYPOINT_REGRESSION_VERSION)),
        stage_name=str(data.get('stage_name', SOURCE_ENTRYPOINT_STAGE_NAME)),
        script_count=int(data.get('script_count', 0)),
        py_compile_ok_count=int(compile_info.get('ok_count', 0)),
        flat_import_ok_count=int(flat_info.get('ok_count', 0)),
        package_import_ok_count=int(package_info.get('ok_count', 0)),
        entrypoint_ok_count=int(entry_info.get('ok_count', 0)),
        expected_entrypoint_count=int(entry_info.get('expected_count', len(SAFE_ENTRYPOINT_SCRIPTS))),
        mismatch_count=len(mismatches),
        mismatches=tuple(str(v) for v in mismatches),
        manifest_sha256=str(data.get('manifest_sha256', '')),
    )


def describe_gba_source_entrypoint_regression(report_or_manifest: GbaSourceEntrypointReport | Mapping[str, Any] | None = None) -> list[str]:
    if report_or_manifest is None:
        manifest = build_gba_source_entrypoint_regression_manifest()
        report = verify_gba_source_entrypoint_regression(manifest)
    elif isinstance(report_or_manifest, GbaSourceEntrypointReport):
        report = report_or_manifest
    else:
        manifest = dict(report_or_manifest)
        report = verify_gba_source_entrypoint_regression(manifest)
    lines = [
        f"GBA source-only entrypoint regression v{report.version}: ok={bool(report.ok)} "
        f"scripts={report.script_count} py_compile={report.py_compile_ok_count}/{report.script_count} "
        f"package_import={report.package_import_ok_count}/{report.script_count} "
        f"entrypoints={report.entrypoint_ok_count}/{report.expected_entrypoint_count}",
        f"  flat import expected failures={list(EXPECTED_FLAT_IMPORT_FAILURES)} manifest_sha256={report.manifest_sha256}",
    ]
    for mismatch in report.mismatches[:8]:
        lines.append(f"  mismatch: {mismatch}")
    return lines


def write_gba_source_entrypoint_regression(path: str | Path, *, root: str | Path | None = None) -> str:
    manifest = build_gba_source_entrypoint_regression_manifest(root)
    Path(path).write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')
    return str(path)


def read_gba_source_entrypoint_regression(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('source entrypoint regression root must be a JSON object')
    return data


def source_entrypoint_regression_surface() -> dict[str, Any]:
    return {
        'version': SOURCE_ENTRYPOINT_REGRESSION_VERSION,
        'stage_name': SOURCE_ENTRYPOINT_STAGE_NAME,
        'source_only_import_entrypoint_matrix_modeled': True,
        'expected_flat_import_failures': EXPECTED_FLAT_IMPORT_FAILURES,
        'safe_entrypoint_count': len(SAFE_ENTRYPOINT_SCRIPTS),
        'aggregate_entrypoints_requiring_assets': AGGREGATE_ENTRYPOINTS_REQUIRING_ASSETS,
        'boundary_count': current_remaining_boundary_count(),
    }


if __name__ == '__main__':
    manifest = build_gba_source_entrypoint_regression_manifest()
    report = verify_gba_source_entrypoint_regression(manifest)
    for line in describe_gba_source_entrypoint_regression(report):
        print(line)
    raise SystemExit(0 if report.ok else 1)


__all__ = [
    'SOURCE_ENTRYPOINT_REGRESSION_VERSION', 'SOURCE_ENTRYPOINT_STAGE_NAME',
    'SOURCE_ENTRYPOINT_CHILD_ENV', 'SOURCE_ENTRYPOINT_ISOLATED_ENV_KEYS', 'EXPECTED_FLAT_IMPORT_FAILURES',
    'SAFE_ENTRYPOINT_SCRIPTS', 'AGGREGATE_ENTRYPOINTS_REQUIRING_ASSETS', 'EXPECTED_SOURCE_ENTRYPOINT_HASHES',
    'GbaSourceEntrypointReport', 'build_gba_source_entrypoint_regression_manifest',
    'verify_gba_source_entrypoint_regression', 'describe_gba_source_entrypoint_regression',
    'write_gba_source_entrypoint_regression', 'read_gba_source_entrypoint_regression',
    'source_entrypoint_regression_surface',
]
