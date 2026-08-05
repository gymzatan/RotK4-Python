"""Runtime localization for the CSV-only CLI build."""

from __future__ import annotations

import csv
import os
from pathlib import Path
from typing import Any


LANG_ENV = "ROTK4_LANG"
SUPPORTED_LANGUAGES = ("chs", "cht", "ja", "en")
DEFAULT_LANGUAGE = "chs"
UI_TEXT_PATH = "ui_text.csv"


def _row(key: str, chs: str, cht: str, ja: str, en: str) -> dict[str, str]:
    return {"key": key, "chs": chs, "cht": cht, "ja": ja, "en": en}


def default_ui_text_rows() -> list[dict[str, str]]:
    return [
        _row("language.chs", "简体中文", "簡體中文", "簡体中国語", "Simplified Chinese"),
        _row("language.cht", "繁体中文", "繁體中文", "繁体中国語", "Traditional Chinese"),
        _row("language.ja", "日文", "日文", "日本語", "Japanese"),
        _row("language.en", "英文", "英文", "英語", "English"),
        _row("title.name", "三 国 志 IV", "三 國 志 IV", "三國志 IV", "Romance of the Three Kingdoms IV"),
        _row("title.subtitle", "SANGOKUSHI IV  (CLI)", "SANGOKUSHI IV  (CLI)", "SANGOKUSHI IV  (CLI)", "WALL OF FIRE  (CLI)"),
        _row("title.copyright", "KOEI 1994 / Python Port 2026", "KOEI 1994 / Python Port 2026", "KOEI 1994 / Python Port 2026", "KOEI 1994 / Python Port 2026"),
        _row("menu.main", "主菜单", "主選單", "メインメニュー", "Main Menu"),
        _row("menu.new_game", "新游戏", "新遊戲", "新規開始", "New Game"),
        _row("menu.load_game", "继续游戏", "繼續遊戲", "続きから", "Load Game"),
        _row("menu.language", "切换语言", "切換語言", "言語切替", "Language"),
        _row("menu.language_multilingual", "语言 / 言語 / Language", "語言 / 言語 / Language", "言語 / 语言 / Language", "Language / 语言 / 言語"),
        _row("menu.quit", "退出", "離開", "終了", "Quit"),
        _row("menu.select_language", "选择语言", "選擇語言", "言語選択", "Select Language"),
        _row("message.language_changed", "语言已切换。", "語言已切換。", "言語を切り替えました。", "Language changed."),
        _row("menu.back", "返回", "返回", "戻る", "Back"),
        _row("menu.choice_prompt", "请选择", "請選擇", "選択してください", "Select"),
        _row("menu.invalid_choice", "无效选择，请重新输入", "無效選擇，請重新輸入", "無効な選択です。もう一度入力してください", "Invalid choice. Please try again."),
        _row("common.press_enter", "按回车继续...", "按 Enter 繼續...", "Enterキーを押してください...", "Press Enter to continue..."),
        _row("scenario.select_header", "选择剧本", "選擇劇本", "シナリオ選択", "Select Scenario"),
        _row("scenario.menu_title", "剧本", "劇本", "シナリオ", "Scenario"),
        _row("scenario.header", "剧本{scenario_id}: {title}", "劇本{scenario_id}: {title}", "シナリオ{scenario_id}: {title}", "Scenario {scenario_id}: {title}"),
        _row("scenario.appearing_forces", "登场势力", "登場勢力", "登場勢力", "Rulers"),
        _row("scenario.force_line", "{force_id:2d}. {force_name:10s} (君主:{ruler_name:6s}, 城市:{city_count}, 武将:{officer_count})", "{force_id:2d}. {force_name:10s} (君主:{ruler_name:6s}, 城市:{city_count}, 武將:{officer_count})", "{force_id:2d}. {force_name:10s} (君主:{ruler_name:6s}, 都市:{city_count}, 武将:{officer_count})", "{force_id:2d}. {force_name:10s} (Ruler:{ruler_name:6s}, Cities:{city_count}, Officers:{officer_count})"),
        _row("force.select_header", "选择势力", "選擇勢力", "勢力選択", "Select Ruler"),
        _row("force.select_instruction", "选择你要扮演的势力（可多选，按0确认）", "選擇你要扮演的勢力（可多選，按0確認）", "担当する勢力を選んでください（複数可、0で決定）", "Select the ruler(s) to control (0 to confirm)."),
        _row("force.confirm_selection", "确认选择", "確認選擇", "決定", "Confirm"),
        _row("force.selected", "已选: {names}", "已選: {names}", "選択済み: {names}", "Selected: {names}"),
        _row("force.must_select", "请至少选择一个势力！", "請至少選擇一個勢力！", "少なくとも一つの勢力を選んでください！", "Select at least one ruler."),
        _row("save.no_saves", "没有存档！", "沒有存檔！", "セーブデータがありません！", "There is no saved data."),
        _row("save.load_header", "读取存档", "讀取存檔", "ロード", "Load Game"),
        _row("save.load_menu", "选择存档", "選擇存檔", "セーブデータ選択", "Select Saved Data"),
        _row("save.load_success", "读取成功！", "讀取成功！", "ロードしました！", "Loaded."),
        _row("save.load_failed", "读取失败！", "讀取失敗！", "ロードに失敗しました！", "Failed to load."),
        _row("turn.current_force", "当前势力: {force_name}", "當前勢力: {force_name}", "現在の勢力: {force_name}", "Current ruler: {force_name}"),
        _row("turn.city_officer_count", "城市: {city_count}  武将: {officer_count}", "城市: {city_count}  武將: {officer_count}", "都市: {city_count}  武将: {officer_count}", "Cities: {city_count}  Officers: {officer_count}"),
        _row("turn.remaining_time", "剩余时间: {remaining_days:2d}/30", "剩餘時間: {remaining_days:2d}/30", "残り時間: {remaining_days:2d}/30", "Time remaining: {remaining_days:2d}/30"),
        _row("turn.main_menu", "{force_name} - 主命令", "{force_name} - 主命令", "{force_name} - メインコマンド", "{force_name} - Main Commands"),
        _row("turn.map", "天下地图", "天下地圖", "全国地図", "Map"),
        _row("turn.city", "城市管理", "城市管理", "都市管理", "City"),
        _row("turn.info", "情报查看", "情報查看", "情報", "Info"),
        _row("turn.save", "保存游戏", "保存遊戲", "セーブ", "Save Game"),
        _row("turn.end", "结束回合", "結束回合", "ターン終了", "End Turn"),
    ]


_language = DEFAULT_LANGUAGE
_texts: dict[str, dict[str, str]] | None = None


def normalize_language(language: str | None) -> str:
    lang = str(language or "").strip().lower()
    if lang not in SUPPORTED_LANGUAGES:
        return DEFAULT_LANGUAGE
    return lang


def set_language(language: str) -> str:
    global _language
    _language = normalize_language(language)
    os.environ[LANG_ENV] = _language
    return _language


def get_language() -> str:
    global _language
    env_lang = os.environ.get(LANG_ENV)
    if env_lang:
        _language = normalize_language(env_lang)
    return _language


def _asset_dir() -> Path:
    env_path = os.environ.get("ROTK4_ASSET_DIR") or os.environ.get("GBA_SANGOKUSHI_ASSET_DIR")
    if env_path:
        return Path(env_path)
    root = Path(__file__).resolve().parent
    runtime_dir = root / "game_data"
    if runtime_dir.is_dir():
        return runtime_dir
    return root / "gba_csv_game_data"


def _load_texts() -> dict[str, dict[str, str]]:
    rows = default_ui_text_rows()
    path = _asset_dir() / UI_TEXT_PATH
    if path.is_file():
        with path.open("r", encoding="utf-8-sig", newline="") as fp:
            rows = [dict(row) for row in csv.DictReader(fp)]
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        key = str(row.get("key", ""))
        if not key:
            continue
        out[key] = {lang: str(row.get(lang, "")) for lang in SUPPORTED_LANGUAGES}
    return out


def reload_texts() -> None:
    global _texts
    _texts = None


def t(key: str, **kwargs: Any) -> str:
    global _texts
    if _texts is None:
        _texts = _load_texts()
    lang = get_language()
    row = _texts.get(str(key), {})
    template = row.get(lang) or row.get(DEFAULT_LANGUAGE) or str(key)
    if kwargs:
        return template.format(**kwargs)
    return template


def language_options() -> list[tuple[str, str]]:
    return [(lang, t(f"language.{lang}")) for lang in SUPPORTED_LANGUAGES]


def date_label(year: int, month: int) -> str:
    lang = get_language()
    if lang == "en":
        return f"{int(month)}/{int(year)}"
    return f"{int(year)}年{int(month)}月"


def scenario_title(scenario: dict[str, Any]) -> str:
    lang = get_language()
    return str(scenario.get(f"title_{lang}") or scenario.get("name_ch") or scenario.get("description") or "")


def referenced_text(string_id: int) -> str:
    try:
        from . import csv_game_data as _csv_data
    except Exception:
        try:
            from . import gba_csv_game_data as _csv_data
        except Exception:
            try:
                import csv_game_data as _csv_data  # type: ignore
            except Exception:
                import gba_csv_game_data as _csv_data  # type: ignore
    return _csv_data.read_reference_text(int(string_id), get_language())


def localized_name(obj: Any, language: str | None = None) -> str:
    lang = normalize_language(language or get_language())
    value = str(getattr(obj, f"name_{lang}", "") or "")
    if value:
        return value
    if lang in ("chs", "cht"):
        value = str(getattr(obj, "name_ch", "") or "")
        if value:
            return value
    return str(getattr(obj, "name", "") or "")


def apply_language_to_state(state: Any, language: str | None = None) -> None:
    lang = normalize_language(language or get_language())
    for collection_name in ("cities", "officers", "forces"):
        for obj in list(getattr(state, collection_name, []) or []):
            name = localized_name(obj, lang)
            if name:
                setattr(obj, "name", name)


def translate_output(text: str) -> str:
    return str(text).replace("GBA", "")


set_language(os.environ.get(LANG_ENV, DEFAULT_LANGUAGE))


__all__ = [
    "LANG_ENV", "SUPPORTED_LANGUAGES", "DEFAULT_LANGUAGE", "UI_TEXT_PATH",
    "default_ui_text_rows", "normalize_language", "set_language", "get_language",
    "reload_texts", "t", "language_options", "date_label", "scenario_title",
    "referenced_text", "localized_name", "apply_language_to_state", "translate_output",
]
