"""The sources alone: every file compiles, imports and starts without the ROM.

The root scripts, the runtime folder with its CSV data and the boundary ledger
are copied into an empty folder.  Four matrices come from the copy:

- ``py_compile`` of every root script and every runtime file;
- the import of every root script by its flat name;
- the import of every runtime module through the package shell of ``run_game.py``;
- the start of every root script, without the ROM and without an asset pack: each ends with its named result, and with the
  exit code that says whether it left a part out.

The functions that make these results are held against made-up checks: a fault is never lost behind a missing file.
"""

from __future__ import annotations

import gba_local_files as _local_files
from gba_post_boundary_audit import current_remaining_boundary_count

from dataclasses import dataclass, asdict
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
from rom_free_csv_runtime.audit_result import parts
from typing import Any, Mapping, Sequence
import io
import json
import os
import py_compile
import shutil
import subprocess
import sys
import tempfile

SOURCE_ENTRYPOINT_STAGE_NAME = "source_only_import_entrypoint_matrix"
SOURCE_ENTRYPOINT_CHILD_ENV = "GBA_SOURCE_ENTRYPOINT_REGRESSION_CHILD"
CHILD_SECONDS = 600
SOURCE_ENTRYPOINT_ISOLATED_ENV_KEYS: tuple[str, ...] = (
    "GBA_SANGOKUSHI_ASSET_DIR",
    "ROTK4_ASSET_DIR",
)

# Not started here: the game itself, this script, the two that run the other scripts in one process, and the recorder that plays the games of play_log_audit.py for minutes.
NOT_STARTED_SCRIPTS: tuple[str, ...] = (
    "gba_post_boundary_audit.py",
    "gba_record_play_log_games.py",
    "gba_source_entrypoint_regression.py",
    "gba_strict_verify.py",
    "run_game.py",
)

# What these scripts read under docs/.
SOURCE_ONLY_DOCUMENTS: tuple[str, ...] = (
    "REMAINING_BOUNDARIES.md",
    "ROM_FUNCTION_COVERAGE.csv",
    "ROM_DATA_COVERAGE.csv",
    "ROM_BRANCH_COVERAGE.csv",
    "ROM_STOP_COVERAGE.csv",
    "ROM_SCENARIO_REACH.csv",
    "GBA_SANGOKUSHI_INTERNAL_LOGIC_REORGANIZED_REVISED.md",
)

EXPECTED_SOURCE_ENTRYPOINT_HASHES: dict[str, tuple[int, str]] = {
    'source_entrypoint_matrix_json': (4008, 'a9564b661deb1e442692aa7eff031692449b3a62041c0177a39acf2c823fd0b8'),
    'source_flat_import_matrix_json': (3522, 'd22e6955444478efd888ae462944dda2580e918c2a6cdb7136b26905fb2dce54'),
    'source_package_import_matrix_json': (6598, '5c6c7fbcdf94c02fff700ef77687cea0d3e765cc62d6cfd141df224755022a0e'),
    'source_py_compile_matrix_json': (11541, '5a06d26bbd9ad5217c7fa6fcf00894431f80401650d3f90898f7ba3a49b98319'),
}


@dataclass(frozen=True)
class GbaSourceEntrypointReport:
    ok: bool
    stage_name: str
    script_count: int
    runtime_file_count: int
    runtime_module_count: int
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


_FLAT_IMPORT_CHILD = r'''
import importlib, json, pathlib, sys
name = sys.argv[2]
sys.path.insert(0, str(pathlib.Path(sys.argv[1]).resolve()))
try:
    importlib.import_module(name)
    row = {'name': name, 'ok': True, 'error_type': '', 'error': ''}
except Exception as exc:
    row = {'name': name, 'ok': False, 'error_type': type(exc).__name__, 'error': str(exc)[:240]}
print(json.dumps(row, ensure_ascii=False, sort_keys=True))
'''

_PACKAGE_IMPORT_CHILD = r'''
import importlib, json, os, pathlib, sys
runtime = pathlib.Path(sys.argv[1]).resolve() / 'rom_free_csv_runtime'
sys.path.insert(0, str(runtime))
import run_game
os.environ[run_game._assets.GBA_ASSET_DIR_ENV] = str(run_game._resolve_asset_dir(None))
run_game._install_package_shell()
rows = []
for stem in sys.argv[2:]:
    name = run_game.module_name(stem)
    try:
        importlib.import_module(name)
        rows.append({'name': stem, 'package_name': name, 'ok': True, 'error_type': '', 'error': ''})
    except Exception as exc:
        rows.append({'name': stem, 'package_name': name, 'ok': False, 'error_type': type(exc).__name__, 'error': str(exc)[:240]})
print(json.dumps(rows, ensure_ascii=False, sort_keys=True))
'''

_ENTRYPOINT_CHILD = r'''
import contextlib, io, json, os, pathlib, runpy, sys
root = pathlib.Path(sys.argv[1]).resolve()
script = sys.argv[2]
sys.argv = [script]
sys.path.insert(0, str(root))
sys.argv[:] = [str(root / script)]
os.chdir(str(root))
error_type = error = ''
said = io.TextIOWrapper(io.BytesIO(), encoding='utf-8', write_through=True)  # a script may ask its output for another coding
try:
    with contextlib.redirect_stdout(said):
        runpy.run_path(str(root / script), run_name='__main__')
    code = 0
except SystemExit as exc:
    code = exc.code if isinstance(exc.code, int) else 0 if exc.code is None else 1
except Exception as exc:
    code, error_type, error = 1, type(exc).__name__, str(exc)[:240]
lines = said.buffer.getvalue().decode('utf-8').strip().splitlines() or ['']
last = lines[-1]
if not error_type and not last.startswith(script[:-3] + ': '):
    error_type, error = 'NoNamedResult', last[:240]
elif code == 1 and not error_type:
    error_type, error = 'Failed', next((line for line in lines if ': failed: ' in line), last)[:240]
print(json.dumps({'script': script, 'ok': code in (0, 3) and not error_type, 'exit_code': code, 'error_type': error_type, 'error': error}, ensure_ascii=False, sort_keys=True))
'''


def _root_dir(root: str | Path | None = None) -> Path:
    return Path(__file__).resolve().parent if root is None else Path(root).resolve()


def _script_paths(root: Path) -> tuple[Path, ...]:
    return tuple(sorted(path for path in root.glob('[!_]*.py') if path.is_file()))  # _*.py are local and never enter the repository


def started_scripts(root: Path) -> tuple[str, ...]:
    """The root scripts whose start is part of the matrix."""
    return tuple(path.name for path in _script_paths(root) if path.name not in NOT_STARTED_SCRIPTS)


def _runtime_modules(root: Path) -> list[str]:
    """The files of the game: the audits, the runner and the bot are scripts of their own."""
    scripts = {'run_game', 'strategy_comparison'}
    return [path.stem for path in _script_paths(root / 'rom_free_csv_runtime')
            if path.stem not in scripts and not path.stem.endswith('_audit')]


def _copy_source_only_tree(root: Path, dst: Path) -> None:
    for path in _script_paths(root):
        shutil.copy2(path, dst / path.name)
    shutil.copy2(root / '.gitignore', dst / '.gitignore')  # the package check reads which files are local
    (dst / 'docs').mkdir()
    for name in SOURCE_ONLY_DOCUMENTS:
        shutil.copy2(root / 'docs' / name, dst / 'docs' / name)
    runtime = dst / 'rom_free_csv_runtime'
    runtime.mkdir()
    for path in _script_paths(root / 'rom_free_csv_runtime'):
        shutil.copy2(path, runtime / path.name)
    for path in sorted((root / 'rom_free_csv_runtime').iterdir()):
        if path.suffix in ('.csv', '.jsonl'):  # the recorded cases of the audits
            shutil.copy2(path, runtime / path.name)
    shutil.copytree(root / 'rom_free_csv_runtime' / 'game_data', runtime / 'game_data')


def _stable_json_bytes(value: Mapping[str, Any] | Sequence[Any]) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def _run_child(code: str, args: Sequence[str], *, cwd: Path) -> tuple[Any, str]:
    """The last JSON line of a child and, when there is none, the last line of what it said.  No process of the child is left behind."""
    env = {key: value for key, value in os.environ.items() if key not in SOURCE_ENTRYPOINT_ISOLATED_ENV_KEYS}
    env[SOURCE_ENTRYPOINT_CHILD_ENV] = '1'
    env['PYTHONUTF8'] = '1'
    try:
        done = _local_files.run_child([sys.executable, '-S', '-c', code, *args], CHILD_SECONDS, cwd=str(cwd), env=env)
    except subprocess.TimeoutExpired:
        return None, f'ended after {CHILD_SECONDS} s with all that it had started'
    lines = done.stdout.strip().splitlines()
    if done.returncode == 0 and lines and lines[-1][:1] in ('{', '['):
        return json.loads(lines[-1]), ''
    return None, ((done.stderr or done.stdout).strip().splitlines() or ['no words'])[-1][:240]


def _good() -> str:
    return 'a check'


def _lacks_a_file() -> str:
    raise _local_files.rom_missing()


def _fails() -> str:
    raise AssertionError('a wrong number')


def ending_faults() -> list[str]:
    """Made-up checks and how each has to end: exit code and last line."""
    left = _local_files.left_out('a part', _local_files.rom_missing())
    ok, left_out, failed = _local_files.EXIT_OK, _local_files.EXIT_LEFT_OUT, _local_files.EXIT_FAILED
    faults = []
    for what, end, code, last in (
        ('all is good', lambda: _local_files.finish('x', 'a check', (), ()), ok, 'x: OK'),
        ('nothing was checked', lambda: _local_files.finish('x', '', (), ()), failed, 'x: FAILED faults=1 left_out=0'),
        ('a file is missing', lambda: _local_files.finish('x', 'a check', (left,), ()), left_out, 'x: LEFT OUT parts=1'),
        ('a fault beside a missing file', lambda: _local_files.finish('x', 'a check', (left,), ('a fault',)), failed, 'x: FAILED faults=1 left_out=1'),
        ('one good check', lambda: _local_files.whole('x', 'a part', _good), ok, 'x: OK'),
        ('one check without its file', lambda: _local_files.whole('x', 'a part', _lacks_a_file), left_out, 'x: LEFT OUT parts=1'),
        ('one check that fails', lambda: _local_files.whole('x', 'a part', _fails), failed, 'x: FAILED faults=1 left_out=0'),
        ('a script that stops', lambda: _local_files.ended('x', _fails), failed, 'x: FAILED faults=1 left_out=0'),
        ('good parts', lambda: parts('x', (('a', _good), ('b', _good))), ok, 'x: OK'),
        ('no parts', lambda: parts('x', ()), failed, 'x: FAILED faults=1 left_out=0'),
        ('a part without its file', lambda: parts('x', (('a', _good), ('b', _lacks_a_file))), left_out, 'x: LEFT OUT parts=1'),
        ('a part fails behind one without its file', lambda: parts('x', (('a', _lacks_a_file), ('b', _fails), ('c', _good))), failed, 'x: FAILED faults=1 left_out=1'),
    ):
        said = io.StringIO()
        with redirect_stdout(said):
            given = end()
        words = (said.getvalue().strip().splitlines() or [''])[-1]
        if (given, words) != (code, last):
            faults.append(f'ending: {what}: exit code {given} and {words!r}, not {code} and {last!r}')
    return faults


def _py_compile_matrix(root: Path) -> list[dict[str, Any]]:
    rows = []
    for path in _script_paths(root) + _script_paths(root / 'rom_free_csv_runtime'):
        name = path.relative_to(root).as_posix()
        try:
            py_compile.compile(str(path), doraise=True)
            rows.append({'name': name, 'ok': True, 'error_type': '', 'error': ''})
        except py_compile.PyCompileError as exc:
            rows.append({'name': name, 'ok': False, 'error_type': 'PyCompileError', 'error': str(exc)[:240]})
    return rows


def build_gba_source_entrypoint_regression_manifest(root: str | Path | None = None) -> dict[str, Any]:
    src_root = _root_dir(root)
    modules = _runtime_modules(src_root)
    with tempfile.TemporaryDirectory(prefix='rotk4_source_only_') as tmp_s:
        tmp = Path(tmp_s)
        _copy_source_only_tree(src_root, tmp)
        scripts = [path.name for path in _script_paths(tmp)]
        compile_rows = _py_compile_matrix(tmp)
        flat_rows = []
        for path in _script_paths(tmp):
            row, said = _run_child(_FLAT_IMPORT_CHILD, [str(tmp), path.stem], cwd=tmp)
            flat_rows.append(row or {'name': path.stem, 'ok': False, 'error_type': 'ChildProcessError', 'error': said})
        package_rows, said = _run_child(_PACKAGE_IMPORT_CHILD, [str(tmp), *modules], cwd=tmp)
        if package_rows is None:
            package_rows = [{'name': '<child>', 'package_name': '', 'ok': False, 'error_type': 'ChildProcessError', 'error': said}]
        entry_rows = []
        for script in started_scripts(tmp):
            row, said = _run_child(_ENTRYPOINT_CHILD, [str(tmp), script], cwd=tmp)
            entry_rows.append(row or {'script': script, 'ok': False, 'exit_code': 1, 'error_type': 'ChildProcessError', 'error': said})

    mismatches = ending_faults()
    for label, rows in (('py_compile', compile_rows), ('flat import', flat_rows), ('package import', package_rows), ('entrypoint', entry_rows)):
        for row in rows:
            if not row['ok']:
                mismatches.append(f"{label}: {row.get('name') or row.get('script')}: {row['error_type']} {row['error']}")

    matrix_payloads = {
        'source_py_compile_matrix_json': {'rows': compile_rows},
        'source_flat_import_matrix_json': {'rows': flat_rows},
        'source_package_import_matrix_json': {'rows': package_rows},
        'source_entrypoint_matrix_json': {'rows': entry_rows},
    }
    entries = []
    for name, matrix in sorted(matrix_payloads.items()):
        payload = _stable_json_bytes(matrix)
        entries.append({
            'name': name,
            'kind': 'source_only_import_entrypoint_matrix',
            'size': len(payload),
            'sha256_hex': sha256(payload).hexdigest(),
            'metadata': {'stage_name': SOURCE_ENTRYPOINT_STAGE_NAME},
        })

    def group(rows: list[dict[str, Any]]) -> dict[str, Any]:
        return {'ok_count': sum(1 for row in rows if row['ok']), 'rows': rows}

    body: dict[str, Any] = {
        'stage_name': SOURCE_ENTRYPOINT_STAGE_NAME,
        'script_count': len(scripts),
        'scripts': scripts,
        'runtime_file_count': len(compile_rows) - len(scripts),
        'runtime_modules': modules,
        'py_compile': group(compile_rows),
        'flat_import': group(flat_rows),
        'package_import': group(package_rows),
        'entrypoints': group(entry_rows),
        'entries': entries,
        'mismatches': mismatches,
        'ok': not mismatches,
    }
    body['manifest_sha256'] = sha256(_stable_json_bytes(body)).hexdigest()
    return body


def verify_gba_source_entrypoint_regression(manifest: Mapping[str, Any] | None = None) -> GbaSourceEntrypointReport:
    data = build_gba_source_entrypoint_regression_manifest() if manifest is None else dict(manifest)
    mismatches = list(data['mismatches'])
    entries = {entry['name']: entry for entry in data['entries']}
    for name, (size, digest) in EXPECTED_SOURCE_ENTRYPOINT_HASHES.items():
        entry = entries.get(name)
        if entry is None:
            mismatches.append(f'{name}: missing matrix entry')
        elif (entry['size'], entry['sha256_hex']) != (size, digest):
            mismatches.append(f"{name}: expected ({size}, {digest!r}), actual ({entry['size']}, {entry['sha256_hex']!r})")
    return GbaSourceEntrypointReport(
        ok=not mismatches,
        stage_name=data['stage_name'],
        script_count=data['script_count'],
        runtime_file_count=data['runtime_file_count'],
        runtime_module_count=len(data['runtime_modules']),
        py_compile_ok_count=data['py_compile']['ok_count'],
        flat_import_ok_count=data['flat_import']['ok_count'],
        package_import_ok_count=data['package_import']['ok_count'],
        entrypoint_ok_count=data['entrypoints']['ok_count'],
        expected_entrypoint_count=len(data['entrypoints']['rows']),
        mismatch_count=len(mismatches),
        mismatches=tuple(mismatches),
        manifest_sha256=data['manifest_sha256'],
    )


def describe_gba_source_entrypoint_regression(report: GbaSourceEntrypointReport) -> list[str]:
    files = report.script_count + report.runtime_file_count
    lines = [
        f"GBA source-only entrypoint regression: ok={report.ok} py_compile={report.py_compile_ok_count}/{files} "
        f"flat_import={report.flat_import_ok_count}/{report.script_count} "
        f"package_import={report.package_import_ok_count}/{report.runtime_module_count} "
        f"entrypoints={report.entrypoint_ok_count}/{report.expected_entrypoint_count}",
        f"  manifest_sha256={report.manifest_sha256}",
    ]
    return lines + [f"  mismatch: {mismatch}" for mismatch in report.mismatches[:8]]


def source_entrypoint_regression_surface() -> dict[str, Any]:
    return {
        'stage_name': SOURCE_ENTRYPOINT_STAGE_NAME,
        'source_only_import_entrypoint_matrix_modeled': True,
        'started_scripts': started_scripts(_root_dir()),
        'not_started_scripts': NOT_STARTED_SCRIPTS,
        'boundary_count': current_remaining_boundary_count(),
    }


def main() -> int:
    result = verify_gba_source_entrypoint_regression()
    for line in describe_gba_source_entrypoint_regression(result):
        print(line)
    return _local_files.finish(
        'gba_source_entrypoint_regression', f"{result.py_compile_ok_count} files compile, {result.flat_import_ok_count + result.package_import_ok_count} imports, "
        f"{result.entrypoint_ok_count} scripts end with a named result without local files", (), result.mismatches)


if __name__ == '__main__':
    raise SystemExit(_local_files.ended('gba_source_entrypoint_regression', main))
