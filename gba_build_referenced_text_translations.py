"""Build the translated referenced-text CSV with local Claude Code."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

import gba_reference_text as ref_text


ROOT = Path(__file__).resolve().parent
DEFAULT_SOURCE = ROOT / "gba_game_data" / "readable" / "text" / "referenced_strings.csv"
DEFAULT_OUTPUT = ROOT / ref_text.REFERENCE_TEXT_TRANSLATION_SOURCE
DEFAULT_CACHE = ROOT / "referenced_text_claude_translation_cache.json"
DEFAULT_MODEL = "sonnet"

_PLACEHOLDER_RE = re.compile(r"%(?:[-+ 0#]*\d*(?:\.\d+)?)?[A-Za-z%]")
_CONTROL_RE = re.compile(r"(?:\x1b|\\x1B)[A-Za-z0-9]{0,2}|\\n")
_BACKSLASH_RE = re.compile(r"\\")
_TOKEN_RE = re.compile(r"ZXQ[PCB]\d{4}QXZ")
_PLACEHOLDER_TOKEN_RE = re.compile(r"ZXQP\d{4}QXZ")
_CONTROL_TOKEN_RE = re.compile(r"ZXQC\d{4}QXZ")


def _load_cache(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {
        str(key): {str(k): str(v) for k, v in value.items()}
        for key, value in payload.items()
        if isinstance(value, dict)
    }


def _save_cache(path: Path, cache: dict[str, dict[str, str]]) -> None:
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _protect(text: str) -> tuple[str, dict[str, str]]:
    mapping: dict[str, str] = {}

    def repl_for(kind: str):
        def repl(match: re.Match[str]) -> str:
            token = f"ZXQ{kind}{len(mapping):04d}QXZ"
            mapping[token] = match.group(0)
            return token
        return repl

    protected = _CONTROL_RE.sub(repl_for("C"), str(text))
    protected = _PLACEHOLDER_RE.sub(repl_for("P"), protected)
    protected = _BACKSLASH_RE.sub(repl_for("B"), protected)
    return protected, mapping


def _restore(text: str, mapping: Mapping[str, str]) -> str:
    restored = str(text)
    for token, value in mapping.items():
        restored = restored.replace(token, value)
    return restored


def _placeholder_token_order(text: str) -> list[str]:
    return _PLACEHOLDER_TOKEN_RE.findall(str(text))


def _control_token_order(text: str) -> list[str]:
    return _CONTROL_TOKEN_RE.findall(str(text))


def _needs_token_order_check(row: Mapping[str, str]) -> bool:
    return len(str(row.get("format_signature", "")).split()) > 1


def _parse_json_response(text: str) -> dict[str, Any]:
    cleaned = str(text).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"Claude did not return a JSON object: {cleaned[:400]}")
    return json.loads(cleaned[start:end + 1])


def _claude_translate_batch(
    rows: Sequence[Mapping[str, str]],
    protect_maps: Mapping[str, Mapping[str, str]],
    protect_orders: Mapping[str, Sequence[str]],
    control_orders: Mapping[str, Sequence[str]],
    *,
    model: str,
    timeout_seconds: int,
) -> list[dict[str, str]]:
    prompt_payload = [
        {"string_id": str(row["string_id"]), "text_ja": str(row["text_ja"])}
        for row in rows
    ]
    prompt = "\n".join((
        "Translate extracted game UI/message strings for Romance of the Three Kingdoms IV.",
        "Return only compact JSON, no markdown, no comments.",
        "Output shape: {\"rows\":[{\"string_id\":\"...\",\"text_chs\":\"...\",\"text_en\":\"...\"}]}",
        "Rules:",
        "- text_chs must be Simplified Chinese.",
        "- text_en must be natural English.",
        "- Preserve every ZXQP0000QXZ/ZXQB0000QXZ/ZXQC0000QXZ-style token exactly where it belongs.",
        "- ZXQC tokens are game control codes or in-window line breaks; keep them in the same order.",
        "- Every text_chs and text_en value must contain every ZXQC token from that row; never drop a ZXQC token.",
        "- Each row's ZXQP placeholder tokens must appear in the exact same left-to-right order as the input row.",
        "- Placeholder order is mandatory even if the sentence becomes less natural.",
        "- Example: ZXQP0000QXZ様、ZXQP0001QXZにZXQP0002QXZ族が侵攻 -> Lord ZXQP0000QXZ, ZXQP0001QXZ was invaded by the ZXQP0002QXZ tribe.",
        "- Chinese example for the same source: ZXQP0000QXZ大人，ZXQP0001QXZ遭到ZXQP0002QXZ族入侵.",
        "- Example: ZXQP0000QXZをいくらZXQP0001QXZますか -> For ZXQP0000QXZ, how much will you ZXQP0001QXZ?",
        "- Do not write the example as 'the ZXQP0002QXZ tribe invaded ZXQP0001QXZ' because that changes token order.",
        "- Return valid JSON; do not use unescaped backslashes in JSON strings.",
        "- Preserve line breaks when they affect message layout.",
        "- Do not add, remove, renumber, or merge rows.",
        "- Translate terse menu labels as menu labels, not full sentences.",
        "Rows:",
        json.dumps(prompt_payload, ensure_ascii=False, separators=(",", ":")),
    ))
    proc = subprocess.run(
        [
            "claude",
            "-p",
            "--model",
            model,
            "--permission-mode",
            "bypassPermissions",
            "--no-session-persistence",
            "--output-format",
            "text",
        ],
        input=prompt,
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=int(timeout_seconds),
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Claude translation failed with code {proc.returncode}: {proc.stderr.strip()}")
    payload = _parse_json_response(proc.stdout)
    out_rows = payload.get("rows")
    if not isinstance(out_rows, list):
        raise ValueError("Claude JSON response does not contain rows[]")

    expected_ids = [str(row["string_id"]) for row in rows]
    actual_ids = [str(row.get("string_id", "")) for row in out_rows if isinstance(row, dict)]
    if actual_ids != expected_ids:
        raise ValueError(f"Claude returned wrong row ids: {actual_ids!r} != {expected_ids!r}")

    translated: list[dict[str, str]] = []
    for item in out_rows:
        if not isinstance(item, dict):
            raise ValueError("Claude returned a non-object row")
        string_id = str(item.get("string_id", ""))
        token_map = protect_maps[string_id]
        expected_tokens = list(protect_orders[string_id])
        expected_control_tokens = list(control_orders[string_id])
        for column in ("text_chs", "text_en"):
            actual_tokens = _placeholder_token_order(str(item.get(column, "")))
            if actual_tokens != expected_tokens:
                raise ValueError(
                    f"Claude changed token order for string_id={string_id} {column}: "
                    f"{actual_tokens!r} != {expected_tokens!r}"
                )
            actual_control_tokens = _control_token_order(str(item.get(column, "")))
            if actual_control_tokens != expected_control_tokens:
                raise ValueError(
                    f"Claude changed control-code order for string_id={string_id} {column}: "
                    f"{actual_control_tokens!r} != {expected_control_tokens!r}"
                )
        translated.append({
            "string_id": string_id,
            "text_chs": _restore(str(item.get("text_chs", "")), token_map),
            "text_en": _restore(str(item.get("text_en", "")), token_map),
        })
    return translated


def _chunks(values: Sequence[Mapping[str, str]], size: int) -> list[Sequence[Mapping[str, str]]]:
    return [values[index:index + size] for index in range(0, len(values), size)]


def build_translation_rows(
    source: Path,
    cache_path: Path,
    *,
    model: str,
    batch_size: int,
    timeout_seconds: int,
) -> list[dict[str, str]]:
    raw_rows = ref_text.read_csv_rows(source)
    expected_rows = ref_text.expected_reference_text_rows(raw_rows)
    cache = _load_cache(cache_path)

    output_by_id: dict[str, dict[str, str]] = {}
    pending: list[dict[str, str]] = []
    protect_maps: dict[str, dict[str, str]] = {}
    protect_orders: dict[str, list[str]] = {}
    control_orders: dict[str, list[str]] = {}

    for row in expected_rows:
        string_id = str(row["string_id"])
        text_ja = str(row["text_ja"])
        cached = cache.get(string_id, {})
        needs_token_check = _needs_token_order_check(row)
        cache_token_checked = str(cached.get("token_order_checked", "")) == "1"
        cache_format_ok = (
            ref_text.format_signature(str(cached.get("text_chs", ""))) == row["format_signature"]
            and ref_text.format_signature(str(cached.get("text_en", ""))) == row["format_signature"]
        )
        cache_control_ok = (
            ref_text.control_signature(str(cached.get("text_chs", ""))) == ref_text.control_signature(text_ja)
            and ref_text.control_signature(str(cached.get("text_en", ""))) == ref_text.control_signature(text_ja)
        )
        if (
            cached.get("text_ja") == text_ja
            and cached.get("text_chs")
            and cached.get("text_cht")
            and cached.get("text_en")
            and cache_format_ok
            and cache_control_ok
            and (cache_token_checked or not needs_token_check)
        ):
            output_by_id[string_id] = {
                **row,
                "text_chs": str(cached["text_chs"]),
                "text_cht": str(cached["text_cht"]),
                "text_en": str(cached["text_en"]),
            }
            continue
        protected, mapping = _protect(text_ja)
        protect_maps[string_id] = mapping
        protect_orders[string_id] = _placeholder_token_order(protected)
        control_orders[string_id] = _control_token_order(protected)
        pending.append({**row, "text_ja": protected})

    completed = len(output_by_id)
    total = len(expected_rows)
    for batch in _chunks(pending, max(1, int(batch_size))):
        translated = _claude_translate_batch(
            batch,
            protect_maps,
            protect_orders,
            control_orders,
            model=model,
            timeout_seconds=timeout_seconds,
        )
        batch_by_id = {row["string_id"]: row for row in translated}
        for protected_row in batch:
            string_id = str(protected_row["string_id"])
            original = next(row for row in expected_rows if str(row["string_id"]) == string_id)
            item = batch_by_id[string_id]
            text_cht = ref_text.simplified_to_traditional(item["text_chs"])
            output = {
                **original,
                "text_chs": item["text_chs"],
                "text_cht": text_cht,
                "text_en": item["text_en"],
            }
            output_by_id[string_id] = output
            cache[string_id] = {
                "text_ja": str(original["text_ja"]),
                "text_chs": item["text_chs"],
                "text_cht": text_cht,
                "text_en": item["text_en"],
                "token_order_checked": "1" if _needs_token_order_check(original) else "0",
            }
        completed += len(batch)
        _save_cache(cache_path, cache)
        print(f"translated {completed}/{total}", flush=True)

    output_rows = [output_by_id[str(row["string_id"])] for row in expected_rows]
    ref_text.validate_translated_reference_rows(raw_rows, output_rows)
    _save_cache(cache_path, cache)
    return output_rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build translated referenced text CSV with local Claude Code")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args(argv)

    rows = build_translation_rows(
        args.source,
        args.cache,
        model=str(args.model),
        batch_size=int(args.batch_size),
        timeout_seconds=int(args.timeout),
    )
    ref_text.write_csv_rows(args.output, rows, ref_text.REFERENCE_TEXT_FIELDNAMES)
    print(f"wrote {args.output} rows={len(rows)} model={args.model}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
