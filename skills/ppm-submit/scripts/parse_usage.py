#!/usr/bin/env python3
"""Parse and normalize raw CLI usage logs into PPM v1 four-column token counts.

Python 3.11+, standard library only. Strictly follows docs/SPEC.md normalization:
- Four mutually exclusive non-negative integer columns: input, cache_read,
  cache_write (5-minute cache write only), output (including reasoning/thinking).
- Deduplicates streaming / repeated / cumulative events.
- Rejects multi-session / multi-thread logs, truncated/corrupt JSON lines, and
  counts outside scripts/ppm.py bounds (output == 0 or any field >= 10**12).
- Subtracts cache tokens from input ONLY for inclusive providers/CLIs.
- Adds reasoning/thinking tokens into output ONLY where output excludes them.
- Defaults positive cache_write to null whenever 5m-only TTL is not explicitly
  proven (preserving raw count in notes); explicit 0 stays 0.
- Never fabricates 0 for missing or unknown fields (outputs null + notes).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

FIELDS = ("input", "cache_read", "cache_write", "output")
MAX_TOKEN_BOUND = 10**12

_ANTHROPIC_RE = re.compile(r"(?:^|[/._-])(?:claude|anthropic)(?:$|[/._-])")
_NO_CACHE_WRITE_RE = re.compile(
    r"^(?:o[134](?:$|[-.])|gpt-|gpt[456](?:$|[-.])|codex|gemini|qwen|"
    r"deepseek|kimi|moonshot|grok|glm|minimax|llama|mistral|doubao|seed)"
)
_NO_CACHE_WRITE_PROVIDERS = ("kimi-code/", "moonshot/", "openai/", "google/", "deepseek/", "qwen/")
_SESSION_KEYS = ("session_id", "sessionID", "conversation_id", "sessionId")


def _as_nonneg_int(val: Any) -> int | None:
    if type(val) is int and val >= 0:
        return val
    return None


def _is_anthropic_model(model: str | None) -> bool:
    if not model:
        return False
    low = model.strip().lower()
    return bool(_ANTHROPIC_RE.search(low))


def _is_no_cache_write_model(model: str | None) -> bool:
    if not model or _is_anthropic_model(model):
        return False
    low = model.strip().lower()
    base = low.rsplit("/", 1)[-1]
    if _NO_CACHE_WRITE_RE.match(base):
        return True
    return low.startswith(_NO_CACHE_WRITE_PROVIDERS)


def _decode_bytes(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def _read_text(path_arg: str) -> str:
    if path_arg == "-":
        buf = getattr(sys.stdin, "buffer", None)
        if buf is not None:
            return _decode_bytes(buf.read())
        return sys.stdin.read()
    path = Path(path_arg)
    if not path.is_file():
        raise FileNotFoundError(f"日志文件不存在: {path_arg}")
    return _decode_bytes(path.read_bytes())


def _resolve_model(
    log_model: str | None, model_hint: str | None, notes: list[str]
) -> str | None:
    if log_model:
        if model_hint and model_hint.strip() and model_hint.strip().lower() != log_model.strip().lower():
            notes.append(
                f"日志检测到模型 {log_model}，与 --model 参数 {model_hint} 不同，已优先采用日志模型。"
            )
        return log_model
    return model_hint


def _load_json_records(text: str) -> tuple[Any, list[dict[str, Any]], int]:
    """Parse single JSON document (object or array) or physical-LF JSONL stream.

    - Splits lines ONLY on physical LF (stripping trailing CR) so U+2028/U+2029
      inside JSON string literals never split records.
    - Allows non-JSON banner lines ONLY before the first parsed JSON record;
      once structured records begin, any non-empty unparseable line raises ValueError.
    - Raises ValueError on truncated or corrupt JSON lines starting with '{'/'['.
    """
    stripped = text.strip()
    if not stripped:
        raise ValueError("日志内容为空")

    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        parsed = None

    if isinstance(parsed, dict):
        return parsed, [parsed], 0
    if isinstance(parsed, list):
        if not parsed:
            raise ValueError("JSON 数组为空，不包含任何对象记录")
        if any(not isinstance(item, dict) for item in parsed):
            raise ValueError("JSON 数组包含非对象元素，日志格式异常")
        return parsed, parsed, 0

    raw_lines = text.split("\n")
    line_starts: list[int] = []
    pos = 0
    for ln in raw_lines:
        line_starts.append(pos)
        pos += len(ln) + 1

    decoder = json.JSONDecoder()
    records: list[dict[str, Any]] = []
    skipped = 0
    i = 0
    num_lines = len(raw_lines)

    while i < num_lines:
        line = raw_lines[i].rstrip("\r")
        s = line.strip()
        if not s:
            i += 1
            continue

        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            if s.startswith(("{", "[")):
                leading_ws = len(line) - len(line.lstrip())
                start_offset = line_starts[i] + leading_ws
                try:
                    obj, end_offset = decoder.raw_decode(text, start_offset)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"第 {i + 1} 行 JSON 损坏或截断，无法解析: {exc.msg}"
                    ) from exc
                end_line = i
                while end_line + 1 < num_lines and line_starts[end_line + 1] <= end_offset - 1:
                    end_line += 1
                end_line_text = raw_lines[end_line].rstrip("\r")
                trailing_offset = end_offset - line_starts[end_line]
                trailing = end_line_text[trailing_offset:].strip()
                if trailing:
                    raise ValueError(
                        f"第 {end_line + 1} 行 JSON 对象后存在非法尾部内容，无法安全解析"
                    )
                if isinstance(obj, dict):
                    records.append(obj)
                elif isinstance(obj, list):
                    if not obj or any(not isinstance(item, dict) for item in obj):
                        raise ValueError(f"第 {i + 1} 行 JSON 数组为空或包含非对象元素，日志格式异常")
                    records.extend(obj)
                elif records:
                    raise ValueError(f"第 {i + 1} 行在结构化记录后出现非对象 JSON 值")
                else:
                    skipped += 1
                i = end_line + 1
                continue

            if records:
                raise ValueError(
                    f"第 {i + 1} 行在结构化 JSON 记录之后出现无法解析的内容（可能缺前导 '{{'、含多余 BOM 或日志损坏）"
                )
            skipped += 1
            i += 1
            continue

        if isinstance(obj, dict):
            records.append(obj)
        elif isinstance(obj, list):
            if not obj or any(not isinstance(item, dict) for item in obj):
                raise ValueError(f"第 {i + 1} 行 JSON 数组为空或包含非对象元素，日志格式异常")
            records.extend(obj)
        elif records:
            raise ValueError(f"第 {i + 1} 行在结构化记录后出现非对象 JSON 值")
        else:
            skipped += 1
        i += 1

    if not records:
        raise ValueError("无法从日志中解析出任何有效 JSON 对象")

    top: Any = records[0] if len(records) == 1 else None
    return top, records, skipped


def _check_single_session(top: Any, records: list[dict[str, Any]]) -> None:
    """Raise ValueError if records contain >1 distinct explicit session ID."""
    session_ids: set[str] = set()

    def _collect(obj: Any) -> None:
        if not isinstance(obj, dict):
            return
        for key in _SESSION_KEYS:
            val = obj.get(key)
            if isinstance(val, str) and val.strip():
                session_ids.add(val.strip())

    def _inspect_container(obj: Any) -> None:
        if not isinstance(obj, dict):
            return
        _collect(obj)
        for subkey in ("data", "part", "result", "info", "metadata"):
            sub = obj.get(subkey)
            if isinstance(sub, dict):
                _collect(sub)
        msgs = obj.get("messages")
        if isinstance(msgs, list):
            for msg in msgs:
                if not isinstance(msg, dict):
                    continue
                _collect(msg)
                _collect(msg.get("info"))
                if isinstance(msg.get("parts"), list):
                    for p in msg["parts"]:
                        _collect(p)

    for r in records:
        _inspect_container(r)
    if isinstance(top, dict) and all(top is not r for r in records):
        _inspect_container(top)

    if len(session_ids) > 1:
        ids_str = ", ".join(sorted(session_ids))
        raise ValueError(
            f"日志包含多个不同会话 ID ({ids_str})，请仅传入单次独立会话的日志"
        )


def _validate_ppm_bounds(out: dict[str, Any]) -> None:
    """Validate final non-None usage values against scripts/ppm.py acceptance bounds."""
    usage = out["usage"]
    for k in FIELDS:
        v = usage[k]
        if v is None:
            continue
        if type(v) is not int or v < 0 or v >= MAX_TOKEN_BOUND:
            raise ValueError(
                f"解析得到的 usage.{k}={v!r} 超出 PPM v1 合法整数范围 [0, 10^12)，请核查原始日志"
            )
    if usage["output"] == 0:
        raise ValueError(
            "解析得到的 usage.output=0，PPM v1 (scripts/ppm.py) 拒收 output==0 的样本；"
            "请确认底层 CLI 是否正常产出了回复，或检查原始日志是否不完整"
        )


def _extract_anthropic_cache_write(
    usage: dict[str, Any], notes: list[str]
) -> tuple[int | None, int | None, bool]:
    """Extract verified 5-minute cache write from Anthropic-style usage dict.

    Returns (verified_5m_cw, raw_cw, has_unverified_or_1h_or_conflict).
    - Explicit 0 stays 0.
    - Positive cache_write stays numeric ONLY when explicit 5m breakdown confirms
      ephemeral_1h_input_tokens == 0 and matches cache_creation_input_tokens (if present).
    - raw_cw is numeric ONLY when total_cw is known (and not conflicting) OR
      both e5m and e1h are known; otherwise raw_cw is None so inclusive-input
      callers never subtract an incomplete or conflicting write count.
    """
    total_cw = _as_nonneg_int(usage.get("cache_creation_input_tokens"))
    c1h_flat = _as_nonneg_int(usage.get("cache_creation_1h_input_tokens"))
    cc = usage.get("cache_creation")
    if isinstance(cc, dict) and c1h_flat is not None:
        e1h_chk = _as_nonneg_int(cc.get("ephemeral_1h_input_tokens"))
        e5m_chk = _as_nonneg_int(cc.get("ephemeral_5m_input_tokens"))
        if e1h_chk is not None and e1h_chk != c1h_flat:
            notes.append(
                f"cache_creation_1h_input_tokens ({c1h_flat}) 与 ephemeral_1h_input_tokens ({e1h_chk}) 不一致，"
                "字段冲突，cache_write 已置为 null。"
            )
            return None, None, True
        if e5m_chk is not None and total_cw is not None and total_cw != e5m_chk + c1h_flat:
            notes.append(
                f"cache_creation_input_tokens ({total_cw}) 与 ephemeral_5m_input_tokens ({e5m_chk}) + "
                f"cache_creation_1h_input_tokens ({c1h_flat}) 不一致，字段冲突，cache_write 已置为 null。"
            )
            return None, None, True
    if c1h_flat is not None and c1h_flat > 0:
        if total_cw is not None and c1h_flat > total_cw:
            notes.append(
                f"cache_creation_1h_input_tokens ({c1h_flat}) 大于 cache_creation_input_tokens ({total_cw})，"
                "字段冲突，cache_write 已置为 null。"
            )
            return None, None, True
        notes.append(
            f"检测到 Anthropic 1h 缓存写 (cache_creation_1h_input_tokens={c1h_flat}"
            + (f"，总写量={total_cw}" if total_cw is not None else "")
            + ")，PPM v1 仅建模 5m 缓存写，cache_write 已置为 null。"
        )
        return None, total_cw, True

    if isinstance(cc, dict):
        e1h = _as_nonneg_int(cc.get("ephemeral_1h_input_tokens"))
        e5m = _as_nonneg_int(cc.get("ephemeral_5m_input_tokens"))
        raw_from_cc = (
            total_cw
            if total_cw is not None
            else ((e5m + e1h) if (e5m is not None and e1h is not None) else None)
        )
        if e1h is not None and e1h > 0:
            if total_cw is not None and (
                e1h > total_cw or (e5m is not None and total_cw != e5m + e1h)
            ):
                notes.append(
                    f"cache_creation_input_tokens ({total_cw}) 与 ephemeral 1h/5m 细分字段冲突，"
                    "cache_write 已置为 null。"
                )
                return None, None, True
            notes.append(
                f"检测到 Anthropic 1h 缓存写 (ephemeral_1h_input_tokens={e1h}"
                + (f"，总写量={raw_from_cc}" if raw_from_cc is not None else "")
                + ")，PPM v1 仅建模 5m 缓存写，cache_write 已置为 null。"
            )
            return None, raw_from_cc, True

        if e5m is not None:
            if total_cw is not None and total_cw != e5m:
                notes.append(
                    f"cache_creation_input_tokens ({total_cw}) 与 ephemeral_5m_input_tokens ({e5m}) 不一致，"
                    "存在冲突或非 5m 缓存写，cache_write 已置为 null。"
                )
                return None, None, True
            if e5m == 0:
                if total_cw == 0 or e1h == 0:
                    return 0, 0, False
                notes.append(
                    "cache_creation 仅含 ephemeral_5m_input_tokens=0 但缺少 total 与 ephemeral_1h_input_tokens，"
                    "无法确认无 1h 缓存写，cache_write 已置为 null。"
                )
                return None, None, True
            if e1h == 0:
                return e5m, e5m, False
            notes.append(
                f"检测到正缓存写 (ephemeral_5m_input_tokens={e5m}) 但缺少 ephemeral_1h_input_tokens=0 确认，"
                "按 docs/SPEC.md 保守原则已将 cache_write 置为 null。"
            )
            return None, total_cw, True

    if total_cw is not None:
        if total_cw == 0:
            return 0, 0, False
        notes.append(
            f"检测到未区分 5m/1h TTL 的正缓存写 (cache_creation_input_tokens={total_cw})；"
            "按 docs/SPEC.md 保守原则已将 cache_write 置为 null，避免 1h 缓存写混入 5m 统计。"
        )
        return None, total_cw, True

    return None, None, False


def _result(
    harness: str,
    model: str | None,
    inp: int | None,
    cache_read: int | None,
    cache_write: int | None,
    output: int | None,
    notes: list[str],
) -> dict[str, Any]:
    dedup_notes: list[str] = []
    for n in notes:
        if n not in dedup_notes:
            dedup_notes.append(n)
    # Keep the full route for accounting above, publish only the model tag.
    parts = (model or '').replace('\\', '/').split('/')
    tag = next((part.strip().lower() for part in reversed(parts) if part.strip()), 'unknown')
    return {
        "harness": harness,
        "model": tag if re.fullmatch(r'[a-z0-9][a-z0-9.+_:-]{0,95}', tag) else 'unknown',
        "usage": {
            "input": inp,
            "cache_read": cache_read,
            "cache_write": cache_write,
            "output": output,
        },
        "notes": dedup_notes,
    }


def _parse_claude(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []
    results = [r for r in records if r.get("type") == "result"]
    if not results:
        raise ValueError("未找到 Claude Code type='result' 结束事件（请勿仅提供中途流式片段）")
    res = results[-1]
    if len(results) > 1:
        notes.append(f"日志包含 {len(results)} 条 result 事件，已仅取最后一条累计汇总。")

    usage = res.get("usage") if isinstance(res.get("usage"), dict) else None
    model_usage = res.get("modelUsage") if isinstance(res.get("modelUsage"), dict) else None

    log_model: str | None = None
    if model_usage:
        models = list(model_usage.keys())
        if len(models) == 1:
            log_model = models[0]
        elif len(models) > 1:
            def _m_total(entry: Any) -> int:
                if not isinstance(entry, dict):
                    return 0
                return sum(
                    _as_nonneg_int(entry.get(k)) or 0
                    for k in (
                        "inputTokens",
                        "outputTokens",
                        "cacheReadInputTokens",
                        "cacheCreationInputTokens",
                    )
                )

            log_model = max(models, key=lambda m: _m_total(model_usage[m]))
            notes.append(
                f"modelUsage 包含多个模型 ({', '.join(models)})，已按 modelUsage 汇总；"
                "注意 docs/SPEC.md 要求单次挑战固定单一实际模型。"
            )
    if log_model is None:
        if isinstance(res.get("model"), str) and res["model"]:
            log_model = res["model"]
        else:
            for r in reversed(records):
                msg = r.get("message")
                if isinstance(msg, dict) and isinstance(msg.get("model"), str) and msg["model"]:
                    log_model = msg["model"]
                    break
    model = _resolve_model(log_model, model_hint, notes)

    has_1h_in_model_usage = False
    if model_usage:
        for m_name, entry in model_usage.items():
            if not isinstance(entry, dict):
                continue
            if (
                _as_nonneg_int(entry.get("cacheCreation1hInputTokens")) not in (None, 0)
                or _as_nonneg_int(entry.get("ephemeral_1h_input_tokens")) not in (None, 0)
            ):
                has_1h_in_model_usage = True
                notes.append(f"modelUsage[{m_name}] 检测到 1h 缓存写，cache_write 已置为 null。")

    cw_verified_usage: int | None = None
    raw_cw_usage: int | None = None
    cw_unverified_or_1h = False
    if usage is not None:
        cw_verified_usage, raw_cw_usage, cw_unverified_or_1h = _extract_anthropic_cache_write(usage, notes)

    if model_usage and len(model_usage) > 1:
        inp_sum = cr_sum = cw_sum = out_sum = 0
        inp_ok = cr_ok = cw_ok = out_ok = True
        for _, entry in model_usage.items():
            if not isinstance(entry, dict):
                inp_ok = cr_ok = cw_ok = out_ok = False
                continue
            v_in = _as_nonneg_int(entry.get("inputTokens"))
            v_cr = _as_nonneg_int(entry.get("cacheReadInputTokens"))
            v_cw = _as_nonneg_int(entry.get("cacheCreationInputTokens"))
            v_out = _as_nonneg_int(entry.get("outputTokens"))
            if v_in is None:
                inp_ok = False
            else:
                inp_sum += v_in
            if v_cr is None:
                cr_ok = False
            else:
                cr_sum += v_cr
            if v_cw is None:
                cw_ok = False
            else:
                cw_sum += v_cw
            if v_out is None:
                out_ok = False
            else:
                out_sum += v_out

        inp = inp_sum if inp_ok else None
        cr = cr_sum if cr_ok else None
        if has_1h_in_model_usage or cw_unverified_or_1h or not cw_ok:
            cw: int | None = None
        elif cw_sum == 0:
            cw = 0
        elif cw_verified_usage == cw_sum:
            cw = cw_sum
        else:
            cw = None
            notes.append(
                f"多模型汇总 cache_write 原始值={cw_sum}，缺少各模型 5m/1h 细分证明，"
                "按 docs/SPEC.md 保守原则已将 cache_write 置为 null。"
            )
        out = out_sum if out_ok else None
        return _result("claude-code", model, inp, cr, cw, out, notes)

    if usage is not None:
        inp = _as_nonneg_int(usage.get("input_tokens"))
        cr = _as_nonneg_int(usage.get("cache_read_input_tokens"))
        cw = None if (has_1h_in_model_usage or cw_unverified_or_1h) else cw_verified_usage
        out = _as_nonneg_int(usage.get("output_tokens"))

        # Single-model cross-check: result.usage raw cache_creation vs modelUsage[m].cacheCreationInputTokens
        if model_usage and len(model_usage) == 1:
            m_key, entry = next(iter(model_usage.items()))
            if isinstance(entry, dict):
                mu_cw = _as_nonneg_int(entry.get("cacheCreationInputTokens"))
                cmp_usage_cw = (
                    _as_nonneg_int(usage.get("cache_creation_input_tokens"))
                    if "cache_creation_input_tokens" in usage
                    else raw_cw_usage
                )
                if mu_cw is not None and cmp_usage_cw is not None and cmp_usage_cw != mu_cw:
                    cw = None
                    notes.append(
                        f"result.usage 缓存写 ({cmp_usage_cw}) 与 modelUsage[{m_key}].cacheCreationInputTokens ({mu_cw}) 不一致，"
                        "cache_write 已置为 null。"
                    )

        if inp is None:
            notes.append("result.usage 缺少 input_tokens，input 记 null。")
        if cr is None:
            notes.append("result.usage 缺少 cache_read_input_tokens，cache_read 记 null。")
        if cw is None and not has_1h_in_model_usage and not cw_unverified_or_1h:
            notes.append("result.usage 缺少或存在冲突的 cache_creation_input_tokens，cache_write 记 null。")
        if out is None:
            notes.append("result.usage 缺少 output_tokens，output 记 null。")
        return _result("claude-code", model, inp, cr, cw, out, notes)

    if model_usage and len(model_usage) == 1:
        entry = next(iter(model_usage.values()))
        if isinstance(entry, dict):
            inp = _as_nonneg_int(entry.get("inputTokens"))
            cr = _as_nonneg_int(entry.get("cacheReadInputTokens"))
            raw_cw = _as_nonneg_int(entry.get("cacheCreationInputTokens"))
            out = _as_nonneg_int(entry.get("outputTokens"))
            if has_1h_in_model_usage or raw_cw is None:
                cw = None
            elif raw_cw == 0:
                cw = 0
            else:
                cw = None
                notes.append(
                    f"仅从 modelUsage 提取到正缓存写 (原始值={raw_cw})，缺少 5m/1h 细分证明，"
                    "按 docs/SPEC.md 保守原则已将 cache_write 置为 null。"
                )
            return _result("claude-code", model, inp, cr, cw, out, notes)

    notes.append("result 事件缺少 usage 与 modelUsage 字段。")
    return _result("claude-code", model, None, None, None, None, notes)


def _parse_codex(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []

    # Reject logs containing >1 distinct thread.started.thread_id
    thread_ids: set[str] = set()
    for r in records:
        if r.get("type") == "thread.started":
            tid = r.get("thread_id")
            if isinstance(tid, str) and tid.strip():
                thread_ids.add(tid.strip())
    if len(thread_ids) > 1:
        raise ValueError(
            f"Codex 日志包含多个不同 thread_id ({', '.join(sorted(thread_ids))})，请仅传入单次独立会话的日志"
        )

    log_model: str | None = None
    for r in records:
        if isinstance(r.get("model"), str) and r["model"]:
            log_model = r["model"]
    model = _resolve_model(log_model, model_hint, notes)

    started_count = sum(1 for r in records if r.get("type") == "turn.started")
    failed_turns = [r for r in records if r.get("type") == "turn.failed"]
    raw_turns = [r for r in records if r.get("type") == "turn.completed"]

    if not raw_turns and not failed_turns and started_count == 0:
        raise ValueError("未找到 Codex CLI type='turn.completed' 事件")

    turns: list[dict[str, Any]] = []
    seen_ids: dict[str, int] = {}
    for ev in raw_turns:
        tid = ev.get("turn_id") or ev.get("id")
        if isinstance(tid, str) and tid:
            if tid in seen_ids:
                turns[seen_ids[tid]] = ev
            else:
                seen_ids[tid] = len(turns)
                turns.append(ev)
        else:
            turns.append(ev)

    if failed_turns or started_count > len(turns):
        if failed_turns:
            notes.append(f"检测到 {len(failed_turns)} 条 turn.failed 事件，部分失败轮次可能未上报完整用量，用量记 null。")
        if started_count > len(turns):
            notes.append(
                f"turn.started ({started_count}) 多于 turn.completed ({len(turns)})，存在未完成或丢失用量的轮次，用量记 null。"
            )
        return _result("codex-cli", model, None, None, None, None, notes)

    inp_sum = cr_sum = cw_sum = out_sum = 0
    inp_ok = cr_ok = out_ok = True
    cw_present_count = 0
    cw_missing = False
    reasoning_sum = 0

    for ev in turns:
        u = ev.get("usage")
        if not isinstance(u, dict):
            inp_ok = cr_ok = out_ok = False
            notes.append("存在缺少 usage 对象的 turn.completed 事件。")
            continue
        v_in = _as_nonneg_int(u.get("input_tokens"))
        v_cr = _as_nonneg_int(u.get("cached_input_tokens"))
        v_out = _as_nonneg_int(u.get("output_tokens"))
        v_reas = _as_nonneg_int(u.get("reasoning_output_tokens"))
        if v_reas is not None:
            reasoning_sum += v_reas

        has_cw = "cache_write_input_tokens" in u
        v_cw = _as_nonneg_int(u.get("cache_write_input_tokens")) if has_cw else None
        if has_cw:
            cw_present_count += 1
            if v_cw is None:
                cw_missing = True
            else:
                cw_sum += v_cw

        if v_cr is None:
            cr_ok = False
        else:
            cr_sum += v_cr

        if v_out is None:
            out_ok = False
        else:
            out_sum += v_out

        if v_in is None or v_cr is None or (has_cw and v_cw is None):
            inp_ok = False
        else:
            net = v_in - v_cr - (v_cw or 0)
            if net < 0:
                inp_ok = False
                notes.append(
                    f"单轮 input_tokens ({v_in}) 小于 cached_input_tokens ({v_cr}) + cache_write ({v_cw or 0})，input 置为 null。"
                )
            else:
                inp_sum += net

    if not cr_ok:
        notes.append("部分或全部 turn.completed 缺少 cached_input_tokens，无法安全拆分 input 与 cache_read。")
    if not out_ok:
        notes.append("部分或全部 turn.completed 缺少 output_tokens，output 记 null。")

    if cw_missing or (0 < cw_present_count < len(turns)):
        cw: int | None = None
        if 0 < cw_present_count < len(turns):
            inp_ok = False
        notes.append("部分或全部 turn.completed 的 cache_write_input_tokens 缺失或非法，cache_write 记 null。")
    elif cw_present_count == len(turns):
        if cw_sum == 0:
            cw = 0
        else:
            cw = None
            notes.append(
                f"检测到未区分 5m/1h TTL 的正缓存写 (cache_write_input_tokens={cw_sum})；"
                "已从 input 中扣减该数值，按 docs/SPEC.md 保守原则 cache_write 置为 null。"
            )
    else:
        if _is_no_cache_write_model(model):
            cw = 0
        elif model is None:
            cw = None
            inp_ok = False
            notes.append(
                "Codex 日志未包含模型名且缺少 cache_write_input_tokens，无法确认无缓存写费；"
                "若所测为 OpenAI 等无独立缓存写费模型，请追加 --model <模型ID>（如 --model gpt-5.4）以置 cache_write=0 并计算 input。"
            )
        elif _is_anthropic_model(model):
            cw = None
            inp_ok = False
            notes.append(
                "Anthropic 模型日志缺少 cache_write_input_tokens，无法从折叠输入中分离缓存写，"
                "cache_write 与 input 均记 null。"
            )
        else:
            cw = None
            notes.append(
                f"未知模型 {model} 缺少 cache_write_input_tokens，无法确认无缓存写费，cache_write 记 null。"
            )

    if reasoning_sum > 0:
        notes.append(
            f"output_tokens 已包含 reasoning_output_tokens ({reasoning_sum})，未重复相加。"
        )
    if len(turns) > 1:
        notes.append(f"已累加 {len(turns)} 条 turn.completed 事件。")

    return _result(
        "codex-cli",
        model,
        inp_sum if inp_ok else None,
        cr_sum if cr_ok else None,
        cw,
        out_sum if out_ok else None,
        notes,
    )


def _safe_bucket_total(models_dict: dict[str, Any], name: str) -> int:
    bucket = models_dict.get(name)
    if not isinstance(bucket, dict):
        return 0
    tokens = bucket.get("tokens")
    if not isinstance(tokens, dict):
        return 0
    return _as_nonneg_int(tokens.get("total")) or 0


def _parse_gemini(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []

    # Select ONLY the LAST authoritative stats/result record (never skip a degraded final result!)
    last_stats_rec: dict[str, Any] | None = None
    if isinstance(top, dict) and isinstance(top.get("stats"), dict):
        last_stats_rec = top
    else:
        for r in reversed(records):
            if isinstance(r.get("stats"), dict) and (
                isinstance(r["stats"].get("models"), dict) or r.get("type") == "result"
            ):
                last_stats_rec = r
                break

    if last_stats_rec is None:
        raise ValueError("未找到 Gemini CLI stats.models（-o json）或 result.stats（-o stream-json）结构")

    stats = last_stats_rec["stats"]
    if isinstance(stats.get("models"), dict):
        models_dict = stats["models"]
        if not models_dict:
            notes.append("stats.models 为空，无法提取 Token 用量。")
            return _result("gemini-cli", model_hint, None, None, 0, None, notes)

        model_names = list(models_dict.keys())
        if len(model_names) == 1:
            log_model = model_names[0]
        else:
            log_model = max(model_names, key=lambda m: _safe_bucket_total(models_dict, m))
            notes.append(
                f"stats.models 包含多个模型 ({', '.join(model_names)})，已合并统计；"
                "注意 docs/SPEC.md 要求单次挑战固定单一模型，切勿使用 auto 路由。"
            )
        model = _resolve_model(log_model, model_hint, notes)

        inp_sum = cr_sum = out_sum = tool_sum = 0
        inp_ok = cr_ok = out_ok = True
        for m_name, m_obj in models_dict.items():
            tokens = m_obj.get("tokens") if isinstance(m_obj, dict) else None
            if not isinstance(tokens, dict):
                inp_ok = cr_ok = out_ok = False
                notes.append(f"模型 {m_name} 缺少 tokens 对象。")
                continue
            v_cr = _as_nonneg_int(tokens.get("cached"))
            v_inp = _as_nonneg_int(tokens.get("input"))
            v_prompt = _as_nonneg_int(tokens.get("prompt"))

            if v_inp is not None and v_prompt is not None and v_cr is not None:
                if v_prompt < v_cr or v_inp != v_prompt - v_cr:
                    notes.append(
                        f"模型 {m_name} 的 tokens.input ({v_inp}) 与 prompt ({v_prompt}) - cached ({v_cr}) 不一致，input 置为 null。"
                    )
                    v_inp = None
            elif v_inp is None:
                if v_prompt is not None and v_cr is not None:
                    diff = v_prompt - v_cr
                    if diff >= 0:
                        v_inp = diff
                    else:
                        notes.append(f"模型 {m_name} prompt ({v_prompt}) 小于 cached ({v_cr})，input 置为 null。")

            if "tool" in tokens:
                v_tool = _as_nonneg_int(tokens.get("tool"))
                if v_tool is None:
                    notes.append(f"模型 {m_name} 的 tokens.tool 字段值非法 ({tokens.get('tool')!r})，input 置为 null。")
                    v_inp = None
                elif v_tool > 0:
                    tool_sum += v_tool
                    if v_inp is not None:
                        v_inp += v_tool

            v_cand = _as_nonneg_int(tokens.get("candidates"))
            v_thoughts = _as_nonneg_int(tokens.get("thoughts"))

            if v_inp is None:
                inp_ok = False
            else:
                inp_sum += v_inp
            if v_cr is None:
                cr_ok = False
            else:
                cr_sum += v_cr
            if v_cand is None or v_thoughts is None:
                out_ok = False
                notes.append(f"模型 {m_name} 缺少 candidates 或 thoughts 字段，output 置为 null。")
            else:
                out_sum += v_cand + v_thoughts

        if tool_sum > 0:
            notes.append(f"已将 tokens.tool ({tool_sum}) 计入 input。")
        notes.append("output 已合并 candidates + thoughts；Gemini 隐式缓存无独立写费，cache_write 记 0。")
        return _result(
            "gemini-cli",
            model,
            inp_sum if inp_ok else None,
            cr_sum if cr_ok else None,
            0,
            out_sum if out_ok else None,
            notes,
        )

    # Degraded final result (e.g. -o stream-json without stats.models)
    cr = _as_nonneg_int(stats.get("cached"))
    inp = _as_nonneg_int(stats.get("input"))
    if inp is None:
        in_all = _as_nonneg_int(stats.get("input_tokens"))
        if in_all is not None and cr is not None and in_all >= cr:
            inp = in_all - cr
    notes.append(
        "检测到 gemini -o stream-json 输出：result.stats 丢弃了 thoughts 思考 token，"
        "无法还原含推理的 output，已将 output 置为 null；请改用 gemini -o json 重新导出。"
    )
    return _result("gemini-cli", model_hint, inp, cr, 0, None, notes)


def _parse_agy(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []
    target: dict[str, Any] | None = None
    outer_result: dict[str, Any] | None = None
    usage: dict[str, Any] | None = None

    has_event_stream = any("event" in r for r in records)
    last_result_idx: int | None = None
    if has_event_stream:
        stream_result_indices = [idx for idx, r in enumerate(records) if r.get("event") == "result"]
        if not stream_result_indices:
            raise ValueError(
                "检测到 AGY stream-json 事件流但缺少末条 event='result' 汇总事件，禁止回退使用 step_update"
            )
        if len(stream_result_indices) > 1:
            notes.append(f"日志包含 {len(stream_result_indices)} 条 result 事件，已仅取最后一条累计汇总。")
        last_result_idx = stream_result_indices[-1]
        if any(r.get("event") in ("init", "step_update") for r in records[last_result_idx + 1 :]):
            raise ValueError(
                "检测到 AGY stream-json 末条 event='result' 之后仍存在 init 或 step_update 事件，"
                "日志可能包含未完成的后续会话，已拒绝解析"
            )
        outer_result = records[last_result_idx]
        target = outer_result
        inner = target.get("result")
        if isinstance(inner, dict) and isinstance(inner.get("usage"), dict):
            usage = inner["usage"]
            target = inner
        elif isinstance(target.get("usage"), dict):
            usage = target["usage"]
    elif isinstance(top, dict) and isinstance(top.get("usage"), dict):
        target = top
        usage = top["usage"]
    else:
        for r in reversed(records):
            if isinstance(r.get("usage"), dict) and (
                "input_tokens" in r["usage"] or "cache_read_tokens" in r["usage"]
            ):
                target = r
                usage = r["usage"]
                break

    if target is None or usage is None:
        raise ValueError("未找到 AGY CLI usage 对象（--output-format json 或 stream-json 末条 result）")

    init_scope = records[:last_result_idx] if last_result_idx is not None else []
    init_models: list[str] = []
    last_init_model: str | None = None
    for r in init_scope:
        if r.get("event") == "init":
            init_obj = r.get("init")
            m = init_obj.get("model") if isinstance(init_obj, dict) else None
            if not (isinstance(m, str) and m.strip()):
                m = r.get("model")
            if isinstance(m, str) and m.strip():
                m_clean = m.strip()
                last_init_model = m_clean
                if m_clean not in init_models:
                    init_models.append(m_clean)
    if len(init_models) > 1:
        notes.append(
            f"AGY stream-json init 事件包含多个模型 ({', '.join(init_models)})，注意 docs/SPEC.md 要求单次挑战固定单一模型。"
        )

    result_model: str | None = None
    if isinstance(target.get("model"), str) and target["model"].strip():
        result_model = target["model"].strip()
    elif outer_result is not None and isinstance(outer_result.get("model"), str) and outer_result["model"].strip():
        result_model = outer_result["model"].strip()

    if result_model and init_models and all(m.lower() != result_model.lower() for m in init_models):
        notes.append(
            f"AGY stream-json init.model ({', '.join(init_models)}) 与 result.model ({result_model}) 不同，已采用 result.model。"
        )

    log_model = result_model or last_init_model
    model = _resolve_model(log_model, model_hint, notes)

    status = target.get("status")
    if isinstance(status, str) and status.upper() != "SUCCESS":
        notes.append(f"AGY 会话状态为 {status}，请核对成品完整性。")

    v_in = _as_nonneg_int(usage.get("input_tokens"))
    v_cr = _as_nonneg_int(usage.get("cache_read_tokens"))
    v_out = _as_nonneg_int(usage.get("output_tokens"))
    v_think = _as_nonneg_int(usage.get("thinking_tokens"))

    has_cw = any(
        k in usage
        for k in (
            "cache_write_tokens",
            "cache_creation_input_tokens",
            "cache_creation",
            "cache_creation_1h_input_tokens",
        )
    )
    cw_raw: int | None = None
    cw: int | None = None
    unverified_cw_input = False
    if has_cw:
        if "cache_creation_input_tokens" in usage and "cache_write_tokens" in usage:
            v_cc = _as_nonneg_int(usage.get("cache_creation_input_tokens"))
            v_cwt = _as_nonneg_int(usage.get("cache_write_tokens"))
            if v_cc is None or v_cwt is None or v_cc != v_cwt:
                cw = None
                cw_raw = None
                notes.append(
                    f"cache_creation_input_tokens ({usage.get('cache_creation_input_tokens')!r}) 与 "
                    f"cache_write_tokens ({usage.get('cache_write_tokens')!r}) 不一致或非法，cache_write 与 input 已置为 null。"
                )
            else:
                cw, cw_raw, _ = _extract_anthropic_cache_write(usage, notes)
        elif (
            "cache_creation" in usage
            or "cache_creation_1h_input_tokens" in usage
            or "cache_creation_input_tokens" in usage
        ):
            norm_u = dict(usage)
            if "cache_creation_input_tokens" not in norm_u and "cache_write_tokens" in norm_u:
                norm_u["cache_creation_input_tokens"] = norm_u["cache_write_tokens"]
            cw, cw_raw, _ = _extract_anthropic_cache_write(norm_u, notes)
        else:
            cw_raw = _as_nonneg_int(usage.get("cache_write_tokens"))
            if cw_raw == 0:
                cw = 0
            elif cw_raw is not None and cw_raw > 0:
                cw = None
                notes.append(
                    f"检测到未区分 5m/1h TTL 的正缓存写 (cache_write_tokens={cw_raw})；"
                    "按 docs/SPEC.md 保守原则已将 cache_write 置为 null。"
                )
            else:
                cw = None
    else:
        seen_models = list(
            dict.fromkeys(
                ([result_model] if result_model else [])
                + init_models
                + ([model] if (not result_model and not init_models and model and model.strip()) else [])
            )
        )
        if seen_models and all(_is_no_cache_write_model(m) for m in seen_models):
            cw = 0
        elif any(_is_anthropic_model(m) for m in seen_models):
            cw = None
            unverified_cw_input = True
            notes.append(
                "AGY 输出未披露 Anthropic 缓存写，且尚未实测确认 AGY 是否将 Anthropic 缓存写折叠计入 input_tokens，"
                "按保守原则 cache_write 与 input 均置为 null。"
            )
        elif not seen_models:
            cw = None
            unverified_cw_input = True
            notes.append(
                "AGY 输出未包含模型名（--output-format json 不含 model，--output-format stream-json 可从 init.model 自动读取）"
                "且缺少缓存写字段；若所测为 Gemini 等无独立写费模型，请追加 --model <模型ID>（如 --model gemini-4-neon）"
                "以置 cache_write=0 并保留 input；否则按保守原则 cache_write 与 input 均置为 null。"
            )
        else:
            cw = None
            unverified_cw_input = True
            notes.append(
                f"AGY 输出缺少缓存写字段，且模型 {', '.join(seen_models)} 不全在已知无缓存写费模型列表中，"
                "无法确认缓存写计费及是否折叠计入 input_tokens，按保守原则 cache_write 与 input 均置为 null。"
            )

    inp: int | None
    if unverified_cw_input:
        inp = None
    elif has_cw and cw_raw is None:
        inp = None
        notes.append("usage 中的缓存写字段缺失、非法或存在冲突，无法安全确认 input，已置为 null。")
    elif v_in is None:
        inp = None
        notes.append("usage 缺少 input_tokens，input 记 null。")
    else:
        inp = v_in

    if v_cr is None:
        notes.append("usage 缺少 cache_read_tokens，cache_read 记 null。")
    if v_out is None:
        notes.append("usage 缺少 output_tokens，output 记 null。")
    if inp is not None and v_cr is not None and v_cr > 0:
        notes.append("AGY 的 input_tokens 已为非缓存输入（不含 cache_read_tokens），未重复扣减。")
    if v_think is not None and v_think > 0:
        notes.append(f"output_tokens 已包含 thinking_tokens ({v_think})，未重复相加。")

    return _result("agy-cli", model, inp, v_cr, cw, v_out, notes)


def _parse_opencode(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []
    parts: list[dict[str, Any]] = []
    seen_part_ids: dict[str, int] = {}
    detected_models: list[str] = []
    saw_step_event = False
    invalid_part = False

    def _add_model(m: Any) -> None:
        if isinstance(m, str) and m and m not in detected_models:
            detected_models.append(m)

    def _collect_part(part: dict[str, Any]) -> None:
        pid = part.get("id")
        if isinstance(pid, str) and pid:
            if pid in seen_part_ids:
                parts[seen_part_ids[pid]] = part
            else:
                seen_part_ids[pid] = len(parts)
                parts.append(part)
        else:
            parts.append(part)

    if isinstance(top, dict) and isinstance(top.get("messages"), list):
        for msg in top["messages"]:
            if not isinstance(msg, dict):
                continue
            info = msg.get("info")
            if isinstance(info, dict):
                _add_model(info.get("modelID"))
                if isinstance(info.get("model"), dict):
                    _add_model(info["model"].get("modelID"))
            msg_parts = msg.get("parts")
            if isinstance(msg_parts, list):
                for p in msg_parts:
                    if isinstance(p, dict) and p.get("type") in ("step-finish", "step_finish"):
                        saw_step_event = True
                        _collect_part(p)
    else:
        for r in records:
            if isinstance(r.get("model"), str):
                _add_model(r["model"])
            if r.get("type") in ("step_finish", "step-finish"):
                saw_step_event = True
                p = r.get("part")
                if isinstance(p, dict):
                    _add_model(p.get("modelID"))
                    _collect_part(p)
                else:
                    invalid_part = True
                    notes.append("存在缺失或非对象 part 的 step_finish 事件，用量置为 null。")
            elif isinstance(r.get("messages"), list):
                for msg in r["messages"]:
                    if isinstance(msg, dict) and isinstance(msg.get("parts"), list):
                        for p in msg["parts"]:
                            if isinstance(p, dict) and p.get("type") in ("step-finish", "step_finish"):
                                saw_step_event = True
                                _collect_part(p)

    if not saw_step_event:
        raise ValueError(
            "未找到 OpenCode step_finish / step-finish 事件（请使用 opencode run --format json 或 opencode export）"
        )

    log_model = detected_models[-1] if detected_models else None
    model = _resolve_model(log_model, model_hint, notes)
    if len(detected_models) > 1:
        notes.append(f"会话中检测到多个模型 ({', '.join(detected_models)})，注意单次挑战须固定单一模型。")

    if invalid_part:
        return _result("opencode", model, None, None, None, None, notes)

    inp_sum = cr_sum = cw_sum = out_sum = reasoning_sum = 0
    inp_ok = cr_ok = cw_ok = out_ok = True

    for p in parts:
        t = p.get("tokens")
        if not isinstance(t, dict):
            inp_ok = cr_ok = cw_ok = out_ok = False
            notes.append("存在缺少 tokens 的 step_finish 记录。")
            continue
        v_in = _as_nonneg_int(t.get("input"))
        v_out = _as_nonneg_int(t.get("output"))
        v_reas = _as_nonneg_int(t.get("reasoning"))
        cache = t.get("cache") if isinstance(t.get("cache"), dict) else {}
        v_cr = _as_nonneg_int(cache.get("read"))
        v_cw = _as_nonneg_int(cache.get("write"))

        if v_in is None:
            inp_ok = False
        else:
            inp_sum += v_in
        if v_cr is None:
            cr_ok = False
        else:
            cr_sum += v_cr
        if v_cw is None:
            cw_ok = False
        else:
            cw_sum += v_cw
        if v_out is None or v_reas is None:
            out_ok = False
            notes.append("存在缺少 output 或 reasoning 的 step_finish 记录，output 置为 null。")
        else:
            out_sum += v_out + v_reas
            reasoning_sum += v_reas

    if not cw_ok:
        cw: int | None = None
    elif cw_sum == 0:
        cw = 0
    else:
        cw = None
        notes.append(
            f"检测到 OpenCode 正缓存写 (part.tokens.cache.write={cw_sum})，"
            "但 OpenCode 不区分 Anthropic 5m 与 1h TTL；按 docs/SPEC.md 保守原则 cache_write 已置为 null。"
        )

    if reasoning_sum > 0:
        notes.append(f"已将 reasoning ({reasoning_sum}) 并入 output。")
    notes.append(f"已按 part.id 去重并累加 {len(parts)} 步 step_finish 用量（input 已排除缓存，未重复扣减）。")

    return _result(
        "opencode",
        model,
        inp_sum if inp_ok else None,
        cr_sum if cr_ok else None,
        cw,
        out_sum if out_ok else None,
        notes,
    )


def _parse_devin(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []
    if not isinstance(top, dict) or (
        "final_metrics" not in top and "steps" not in top
    ):
        raise ValueError("未找到 Devin CLI ATIF 导出结构（缺少 final_metrics 与 steps）")

    agent = top.get("agent") if isinstance(top.get("agent"), dict) else {}
    steps = top.get("steps") if isinstance(top.get("steps"), list) else []
    fm = top.get("final_metrics") if isinstance(top.get("final_metrics"), dict) else {}

    log_model: str | None = (
        agent.get("model_name")
        if isinstance(agent.get("model_name"), str) and agent["model_name"]
        else None
    )
    step_models: list[str] = []
    for st in steps:
        if isinstance(st, dict) and isinstance(st.get("model_name"), str) and st["model_name"]:
            if st["model_name"] not in step_models:
                step_models.append(st["model_name"])
    if log_model is None and step_models:
        log_model = step_models[-1]
    model = _resolve_model(log_model, model_hint, notes)
    if len(step_models) > 1:
        notes.append(f"steps 中出现多个模型 ({', '.join(step_models)})，注意单次挑战须固定单一模型。")

    agent_steps = [
        st for st in steps
        if isinstance(st, dict) and (st.get("source") == "agent" or "metrics" in st)
    ]

    def _sum_step_field(key: str) -> int | None:
        if not agent_steps:
            return None
        total = 0
        for st in agent_steps:
            m = st.get("metrics")
            if not isinstance(m, dict):
                return None
            v = _as_nonneg_int(m.get(key))
            if v is None:
                return None
            total += v
        return total

    total_prompt = _as_nonneg_int(fm.get("total_prompt_tokens"))
    if total_prompt is None:
        total_prompt = _sum_step_field("prompt_tokens")

    total_completion = _as_nonneg_int(fm.get("total_completion_tokens"))
    if total_completion is None:
        total_completion = _sum_step_field("completion_tokens")

    total_cached = _as_nonneg_int(fm.get("total_cached_tokens"))
    if total_cached is None:
        total_cached = _sum_step_field("cached_tokens")

    step_underflow = False
    for st in agent_steps:
        m = st.get("metrics")
        if not isinstance(m, dict):
            continue
        sp = _as_nonneg_int(m.get("prompt_tokens"))
        sc = _as_nonneg_int(m.get("cached_tokens"))
        ex = m.get("extra") if isinstance(m.get("extra"), dict) else {}
        scw = _as_nonneg_int(ex.get("cache_creation_input_tokens")) or 0
        if sp is not None and sc is not None and sp < sc + scw:
            step_underflow = True
            notes.append(
                f"step {st.get('step_id', '?')} prompt_tokens ({sp}) 小于 cached_tokens ({sc}) + cache_write ({scw})，input 置为 null。"
            )

    def _check_extra_1h(extra: Any) -> bool:
        if not isinstance(extra, dict):
            return False
        if _as_nonneg_int(extra.get("cache_creation_1h_tokens")) not in (None, 0):
            return True
        if _as_nonneg_int(extra.get("ephemeral_1h_input_tokens")) not in (None, 0):
            return True
        cc = extra.get("cache_creation")
        if isinstance(cc, dict) and _as_nonneg_int(cc.get("ephemeral_1h_input_tokens")) not in (None, 0):
            return True
        return False

    has_1h = False
    fm_extra = fm.get("extra") if isinstance(fm.get("extra"), dict) else {}
    if _check_extra_1h(fm_extra):
        has_1h = True
    for st in agent_steps:
        m = st.get("metrics")
        if isinstance(m, dict) and _check_extra_1h(m.get("extra")):
            has_1h = True

    raw_cw: int | None = None
    verified_5m_cw: int | None = None
    partial_step_cw = False
    fm_cw_conflict = False

    if (
        "cache_creation_input_tokens" in fm_extra
        or "cache_creation" in fm_extra
        or "cache_creation_1h_input_tokens" in fm_extra
    ):
        verified_5m_cw, raw_cw, fm_cw_unverified = _extract_anthropic_cache_write(fm_extra, notes)
        if fm_cw_unverified and raw_cw is None:
            # Conflict or incomplete breakdown in final_metrics.extra — never reset to 0!
            fm_cw_conflict = True
    elif agent_steps:
        step_raw_cws: list[int | None] = []
        step_verified_5m_all = True
        step_verified_sum = 0
        steps_with_key = 0
        step_cw_conflict = False
        for st in agent_steps:
            m = st.get("metrics")
            if not isinstance(m, dict):
                continue
            ex = m.get("extra") if isinstance(m.get("extra"), dict) else {}
            if any(
                k in ex
                for k in (
                    "cache_creation_input_tokens",
                    "cache_creation",
                    "cache_creation_1h_input_tokens",
                )
            ):
                steps_with_key += 1
                st_ver, st_raw, st_unver = _extract_anthropic_cache_write(ex, notes)
                step_raw_cws.append(st_raw)
                if st_unver and st_raw is None:
                    step_cw_conflict = True
                    step_verified_5m_all = False
                elif st_ver is not None and not st_unver:
                    step_verified_sum += st_ver
                else:
                    step_verified_5m_all = False

        if step_cw_conflict:
            fm_cw_conflict = True
            raw_cw = None
        elif steps_with_key > 0:
            if steps_with_key < len(agent_steps) or any(v is None for v in step_raw_cws):
                partial_step_cw = True
                raw_cw = None
                notes.append(
                    f"仅 {steps_with_key}/{len(agent_steps)} 个 agent step 记录了有效 cache_creation_input_tokens，"
                    "无法确认其余步骤写量，cache_write 置为 null。"
                )
            else:
                raw_cw = sum(v for v in step_raw_cws if v is not None)
                if raw_cw == 0:
                    verified_5m_cw = 0
                elif step_verified_5m_all:
                    verified_5m_cw = step_verified_sum

    if has_1h:
        cache_write: int | None = None
        notes.append("ATIF 导出检测到 Anthropic 1h 缓存写，cache_write 已置为 null。")
    elif fm_cw_conflict or partial_step_cw:
        cache_write = None
    elif verified_5m_cw is not None:
        cache_write = verified_5m_cw
    elif raw_cw is not None:
        if raw_cw == 0:
            cache_write = 0
        else:
            cache_write = None
            notes.append(
                f"ATIF 检测到未区分 5m/1h TTL 的正缓存写 (cache_creation_input_tokens={raw_cw})；"
                "已从 input 中扣减该数值，按 docs/SPEC.md 保守原则 cache_write 置为 null。"
            )
    elif _is_no_cache_write_model(model):
        cache_write = 0
    else:
        cache_write = None
        notes.append("ATIF 导出未包含 cache_creation_input_tokens，对 Anthropic 或未知模型 cache_write 记 null。")

    inp: int | None
    if step_underflow or fm_cw_conflict:
        inp = None
        if fm_cw_conflict:
            notes.append("final_metrics.extra 缓存写字段存在冲突或不完整，无法安全拆分 input，已置为 null。")
    elif total_prompt is None or total_cached is None:
        inp = None
        notes.append("ATIF 缺少 total_prompt_tokens 或 total_cached_tokens，无法扣减缓存读，input 记 null。")
    elif partial_step_cw or (_is_anthropic_model(model) and raw_cw is None):
        inp = None
        notes.append("Anthropic 模型或部分步骤缺少 cache_creation_input_tokens，无法从折叠输入中安全拆分 input，记 null。")
    else:
        sub_cw = raw_cw if raw_cw is not None else 0
        net = total_prompt - total_cached - sub_cw
        if net < 0:
            inp = None
            notes.append(
                f"total_prompt_tokens ({total_prompt}) 小于 total_cached_tokens ({total_cached}) + cache_write ({sub_cw})，input 置为 null。"
            )
        else:
            inp = net

    return _result("devin-cli", model, inp, total_cached, cache_write, total_completion, notes)


def _parse_qwen(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []
    results = [r for r in records if r.get("type") == "result"]
    if not results:
        raise ValueError("未找到 Qwen Code type='result' 事件")
    res = results[-1]

    sys_model: str | None = None
    for r in records:
        if r.get("type") == "system" and isinstance(r.get("model"), str) and r["model"]:
            sys_model = r["model"]

    res_usage = res.get("usage") if isinstance(res.get("usage"), dict) else None
    has_1h_usage = False
    cw_verified_usage: int | None = None
    raw_cw_usage: int | None = None
    if res_usage is not None:
        cw_verified_usage, raw_cw_usage, has_1h_usage = _extract_anthropic_cache_write(res_usage, notes)

    stats = res.get("stats") if isinstance(res.get("stats"), dict) else None
    models_dict = (
        stats.get("models")
        if isinstance(stats, dict) and isinstance(stats.get("models"), dict)
        else None
    )

    if models_dict:
        model_names = list(models_dict.keys())
        if len(model_names) == 1:
            log_model = model_names[0]
        else:
            log_model = max(model_names, key=lambda m: _safe_bucket_total(models_dict, m))
            notes.append(
                f"stats.models 包含多个模型 ({', '.join(model_names)})，已合并统计；"
                "注意 docs/SPEC.md 要求单次挑战固定单一模型（建议加 --advisor off）。"
            )
        model = _resolve_model(log_model, model_hint, notes)

        prompt_sum = cached_sum = cand_sum = thoughts_sum = 0
        prompt_ok = cached_ok = out_ok = True
        per_model_underflow = False

        for m_name, m_obj in models_dict.items():
            t = m_obj.get("tokens") if isinstance(m_obj, dict) else None
            if not isinstance(t, dict):
                prompt_ok = cached_ok = out_ok = False
                notes.append(f"模型 {m_name} 缺少 tokens 对象。")
                continue
            v_p = _as_nonneg_int(t.get("prompt"))
            v_c = _as_nonneg_int(t.get("cached"))
            v_cand = _as_nonneg_int(t.get("candidates"))
            v_th = _as_nonneg_int(t.get("thoughts"))
            if v_p is None:
                prompt_ok = False
            else:
                prompt_sum += v_p
            if v_c is None:
                cached_ok = False
            else:
                cached_sum += v_c
            if v_p is not None and v_c is not None and v_p < v_c:
                per_model_underflow = True
                notes.append(f"模型 {m_name} prompt ({v_p}) 小于 cached ({v_c})，input 置为 null。")
            if v_cand is None or v_th is None:
                out_ok = False
                notes.append(f"模型 {m_name} 缺少 candidates 或 thoughts 字段，output 置为 null。")
            else:
                cand_sum += v_cand
                thoughts_sum += v_th

        if not cached_ok and res_usage is not None:
            fb_cr = _as_nonneg_int(res_usage.get("cache_read_input_tokens"))
            if fb_cr is not None:
                cached_sum = fb_cr
                cached_ok = True
                notes.append("stats.models 缺少 cached，已回退读取 result.usage.cache_read_input_tokens。")

        any_anthropic = any(_is_anthropic_model(m) for m in model_names)
        if any_anthropic:
            # If result.usage matches prompt_sum and explicitly gives cache_creation info, use it!
            res_in = _as_nonneg_int(res_usage.get("input_tokens")) if res_usage is not None else None
            if (
                prompt_ok
                and cached_ok
                and not per_model_underflow
                and res_usage is not None
                and res_in == prompt_sum
                and raw_cw_usage is not None
            ):
                net = prompt_sum - cached_sum - raw_cw_usage
                anth_inp = net if net >= 0 else None
                if anth_inp is None:
                    notes.append(
                        f"prompt ({prompt_sum}) 小于 cached ({cached_sum}) + cache_write ({raw_cw_usage})，input 置为 null。"
                    )
                anth_cw = None if has_1h_usage else cw_verified_usage
                notes.append("已结合与 stats.models 一致的 result.usage 拆分 Anthropic 缓存写并合并 thoughts。")
                return _result(
                    "qwen-code",
                    model,
                    anth_inp,
                    cached_sum,
                    anth_cw,
                    (cand_sum + thoughts_sum) if out_ok else None,
                    notes,
                )

            notes.append(
                "检测到 Anthropic 模型：Qwen Code stats.models 未拆分 cache_creation_input_tokens（折叠在 prompt 中），"
                "且 result.usage 未提供一致的缓存写明细，input 与 cache_write 已置为 null。"
            )
            return _result(
                "qwen-code",
                model,
                None,
                cached_sum if cached_ok else None,
                None,
                (cand_sum + thoughts_sum) if out_ok else None,
                notes,
            )

        inp: int | None
        if per_model_underflow or not prompt_ok or not cached_ok:
            inp = None
            if not per_model_underflow:
                notes.append("stats.models 缺少 prompt 或 cached 字段，无法安全扣除缓存读，input 记 null。")
        elif prompt_sum < cached_sum:
            inp = None
            notes.append(f"prompt ({prompt_sum}) 小于 cached ({cached_sum})，input 置为 null。")
        else:
            inp = prompt_sum - cached_sum

        if has_1h_usage:
            cw: int | None = None
        elif all(_is_no_cache_write_model(m) for m in model_names):
            cw = 0
        else:
            cw = None
            notes.append("存在非已知零缓存写模型，无法确认无缓存写费，cache_write 记 null。")

        notes.append("已优先读取 result.stats.models 并将 thoughts 并入 output。")
        return _result(
            "qwen-code",
            model,
            inp,
            cached_sum if cached_ok else None,
            cw,
            (cand_sum + thoughts_sum) if out_ok else None,
            notes,
        )

    if res_usage is not None:
        model = _resolve_model(sys_model, model_hint, notes)
        v_in = _as_nonneg_int(res_usage.get("input_tokens"))
        v_cr = _as_nonneg_int(res_usage.get("cache_read_input_tokens"))

        has_cw_key = "cache_creation_input_tokens" in res_usage or "cache_creation" in res_usage
        if has_cw_key:
            cw = None if has_1h_usage else cw_verified_usage
        elif _is_no_cache_write_model(model):
            cw = 0
        else:
            cw = None

        inp = None
        if _is_anthropic_model(model) and raw_cw_usage is None:
            notes.append("Anthropic 模型回退日志缺少 cache_creation_input_tokens，无法拆分折叠输入，input 与 cache_write 记 null。")
        elif v_in is None or v_cr is None:
            notes.append("result.usage 缺少 input_tokens 或 cache_read_input_tokens，无法安全扣减缓存读，input 记 null。")
        elif has_cw_key and raw_cw_usage is None:
            notes.append("result.usage 含无效缓存写字段，无法安全拆分 input，记 null。")
        else:
            sub_cw = raw_cw_usage if (has_cw_key and raw_cw_usage is not None) else 0
            net = v_in - v_cr - sub_cw
            if net < 0:
                notes.append(f"input_tokens ({v_in}) 小于 cache_read ({v_cr}) + cache_write ({sub_cw})，input 置为 null。")
            else:
                inp = net

        notes.append(
            "日志不含 result.stats.models（疑似 stream-json 输出）：Qwen Code 的 result.usage.output_tokens "
            "在思考模型上会漏算 thoughts，无法证明 thoughts=0，已将 output 置为 null；请改用 --output-format json。"
        )
        return _result("qwen-code", model, inp, v_cr, cw, None, notes)

    raise ValueError("Qwen Code result 事件缺少 stats.models 与 usage 字段")


def _parse_droid(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []
    log_model: str | None = None
    for r in records:
        if isinstance(r.get("model"), str) and r["model"]:
            log_model = r["model"]
    model = _resolve_model(log_model, model_hint, notes)

    candidates = [r for r in records if r.get("type") in ("completion", "result")]
    target: dict[str, Any] | None = None
    if candidates:
        target = candidates[-1]
    elif isinstance(top, dict) and isinstance(top.get("usage"), dict):
        target = top

    if target is None or not isinstance(target.get("usage"), dict):
        raise ValueError("未找到 Factory Droid usage 对象（droid exec -o json 或 -o stream-json 末条 completion/result）")

    u = target["usage"]
    inp = _as_nonneg_int(u.get("input_tokens"))
    cr = _as_nonneg_int(u.get("cache_read_input_tokens"))
    cw, _, has_unverified_or_1h = _extract_anthropic_cache_write(u, notes)
    out = _as_nonneg_int(u.get("output_tokens"))

    if cw is None and not has_unverified_or_1h:
        notes.append("usage 缺少 cache_creation_input_tokens，cache_write 记 null。")
    if inp is None:
        notes.append("usage 缺少 input_tokens，input 记 null。")
    if cr is None:
        notes.append("usage 缺少 cache_read_input_tokens，cache_read 记 null。")
    if out is None:
        notes.append("usage 缺少 output_tokens，output 记 null。")

    return _result("factory-droid", model, inp, cr, cw, out, notes)


def _parse_amp(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []

    # Require at least one terminal type == "result" event (reject truncated streams!)
    results = [r for r in records if r.get("type") == "result"]
    if not results:
        raise ValueError("未找到 Amp CLI 末条 type='result' 结束事件（流可能已截断），禁止仅用不完整的 assistant 消息汇总")

    detected_models: list[str] = []

    def _add_model(m: Any) -> None:
        if isinstance(m, str) and m and m not in detected_models:
            detected_models.append(m)

    for r in records:
        if r.get("type") == "system":
            _add_model(r.get("model"))
        elif r.get("type") == "assistant" and isinstance(r.get("message"), dict):
            _add_model(r["message"].get("model"))
        elif r.get("type") == "result":
            _add_model(r.get("model"))

    log_model = detected_models[-1] if detected_models else None
    model = _resolve_model(log_model, model_hint, notes)
    if len(detected_models) > 1:
        notes.append(f"会话中检测到多个模型 ({', '.join(detected_models)})，注意单次挑战须固定单一模型。")

    # Rule 1: if final type == "result" carries usage dict, use ONLY result.usage
    if isinstance(results[-1].get("usage"), dict) and results[-1]["usage"]:
        u = results[-1]["usage"]
        inp = _as_nonneg_int(u.get("input_tokens"))
        cr = _as_nonneg_int(u.get("cache_read_input_tokens"))
        cw, _, has_unverified_or_1h = _extract_anthropic_cache_write(u, notes)
        out = _as_nonneg_int(u.get("output_tokens"))
        if cw is None and not has_unverified_or_1h:
            notes.append("result.usage 缺少 cache_creation_input_tokens，cache_write 记 null。")
        return _result("amp-cli", model, inp, cr, cw, out, notes)

    # Rule 2: dedupe ALL assistant messages FIRST; missing message.usage invalidates total
    deduped_msgs: list[dict[str, Any] | None] = []
    seen_ids: dict[str, int] = {}
    for r in records:
        if r.get("type") != "assistant":
            continue
        msg = r.get("message")
        usage_dict = msg.get("usage") if isinstance(msg, dict) and isinstance(msg.get("usage"), dict) else None
        mid = msg.get("id") if isinstance(msg, dict) else None
        if isinstance(mid, str) and mid:
            if mid in seen_ids:
                deduped_msgs[seen_ids[mid]] = usage_dict
            else:
                seen_ids[mid] = len(deduped_msgs)
                deduped_msgs.append(usage_dict)
        else:
            deduped_msgs.append(usage_dict)

    if not deduped_msgs:
        raise ValueError("Amp CLI result 未携带 usage 且日志中缺少 assistant 事件")

    if any(u is None for u in deduped_msgs):
        notes.append("存在缺少 message.usage 的 assistant 消息，无法保证多轮累加完整，用量记 null。")
        return _result("amp-cli", model, None, None, None, None, notes)

    inp_sum = cr_sum = cw_sum = raw_cw_sum = out_sum = 0
    inp_ok = cr_ok = cw_ok = out_ok = True
    has_unverified_or_1h = False
    for u in deduped_msgs:
        assert u is not None
        v_in = _as_nonneg_int(u.get("input_tokens"))
        v_cr = _as_nonneg_int(u.get("cache_read_input_tokens"))
        v_cw, v_raw_cw, turn_unverified = _extract_anthropic_cache_write(u, notes)
        v_out = _as_nonneg_int(u.get("output_tokens"))
        if turn_unverified:
            has_unverified_or_1h = True
        if v_raw_cw is not None:
            raw_cw_sum += v_raw_cw
        if v_in is None:
            inp_ok = False
        else:
            inp_sum += v_in
        if v_cr is None:
            cr_ok = False
        else:
            cr_sum += v_cr
        if v_cw is None:
            cw_ok = False
        else:
            cw_sum += v_cw
        if v_out is None:
            out_ok = False
        else:
            out_sum += v_out

    if has_unverified_or_1h and len(deduped_msgs) > 1 and raw_cw_sum > 0:
        notes.append(f"多轮累计未证实 5m TTL 或含 1h 的原始缓存写总计={raw_cw_sum}，cache_write 已置为 null。")
    if len(deduped_msgs) > 1:
        notes.append(f"result 未携带 usage，已按 assistant 消息去重累加 {len(deduped_msgs)} 轮用量。")

    return _result(
        "amp-cli",
        model,
        inp_sum if inp_ok else None,
        cr_sum if cr_ok else None,
        None if (has_unverified_or_1h or not cw_ok) else cw_sum,
        out_sum if out_ok else None,
        notes,
    )


def _parse_copilot(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []

    all_shutdowns = [r for r in records if r.get("type") == "session.shutdown"]
    entries: list[tuple[str | None, dict[str, Any] | None]] = []
    preferred_model: str | None = None

    if all_shutdowns:
        last_sd = all_shutdowns[-1]
        data = last_sd.get("data") if isinstance(last_sd.get("data"), dict) else None
        metrics = data.get("modelMetrics") if isinstance(data, dict) else None
        if isinstance(data, dict) and isinstance(data.get("currentModel"), str) and data["currentModel"]:
            preferred_model = data["currentModel"]

        if not isinstance(metrics, dict) or not metrics:
            notes.append("末条 session.shutdown 缺少有效的 data.modelMetrics，未回退历史事件，用量记 null。")
            return _result(
                "copilot-cli",
                _resolve_model(preferred_model, model_hint, notes),
                None,
                None,
                None,
                None,
                notes,
            )

        for m_name, m_obj in metrics.items():
            u = m_obj.get("usage") if isinstance(m_obj, dict) and isinstance(m_obj.get("usage"), dict) else None
            entries.append((m_name, u))
        if len(metrics) > 1:
            notes.append(
                f"session.shutdown.data.modelMetrics 包含多个模型 ({', '.join(metrics.keys())})，"
                "注意 docs/SPEC.md 要求单次挑战固定单一模型。"
            )
    else:
        seen_calls: dict[str, int] = {}
        for r in records:
            if r.get("type") != "assistant.usage":
                continue
            d = r.get("data")
            if not isinstance(d, dict):
                entries.append((None, None))
                continue
            m_name = d.get("model") if isinstance(d.get("model"), str) and d["model"] else None
            call_id = d.get("apiCallId")
            if isinstance(call_id, str) and call_id:
                if call_id in seen_calls:
                    entries[seen_calls[call_id]] = (m_name, d)
                else:
                    seen_calls[call_id] = len(entries)
                    entries.append((m_name, d))
            else:
                entries.append((m_name, d))
        if entries:
            notes.append(f"未见 session.shutdown，已回退累加 {len(entries)} 条 assistant.usage 事件。")

    if not entries:
        raise ValueError("未找到 Copilot CLI session.shutdown 或 assistant.usage 事件")

    models_seen: list[str] = []
    for m_name, _ in entries:
        if m_name and m_name not in models_seen:
            models_seen.append(m_name)
    log_model = preferred_model or (models_seen[-1] if models_seen else None)
    model = _resolve_model(log_model, model_hint, notes)
    if not all_shutdowns and len(models_seen) > 1:
        notes.append(f"assistant.usage 包含多个模型 ({', '.join(models_seen)})，注意单次挑战须固定单一模型。")

    inp_sum = cr_sum = cw_sum = out_sum = reasoning_sum = 0
    inp_ok = cr_ok = cw_ok = out_ok = True
    has_1h = False

    for entry_model, u in entries:
        if u is None:
            inp_ok = cr_ok = cw_ok = out_ok = False
            notes.append(f"模型 {entry_model or 'unknown'} 的 usage 桶缺失或为空，用量记 null。")
            continue

        eff_model = entry_model or model
        v_in = _as_nonneg_int(u.get("inputTokens"))
        v_cr = _as_nonneg_int(u.get("cacheReadTokens"))
        v_cw = _as_nonneg_int(u.get("cacheWriteTokens"))
        v_out = _as_nonneg_int(u.get("outputTokens"))
        v_reas = _as_nonneg_int(u.get("reasoningTokens"))
        if v_reas is not None:
            reasoning_sum += v_reas
        if _as_nonneg_int(u.get("cacheWrite1hTokens")) not in (None, 0):
            has_1h = True
            notes.append("检测到 1h 缓存写，cache_write 已置为 null。")

        if v_cr is None:
            cr_ok = False
        else:
            cr_sum += v_cr
        if v_cw is None:
            cw_ok = False
        else:
            cw_sum += v_cw
        if v_out is None:
            out_ok = False
        else:
            out_sum += v_out

        if v_in is None or v_cr is None:
            inp_ok = False
        elif v_cw is None:
            if _is_no_cache_write_model(eff_model):
                net = v_in - v_cr
                if net < 0:
                    inp_ok = False
                    notes.append(f"模型 {eff_model} inputTokens ({v_in}) 小于 cacheReadTokens ({v_cr})，input 置为 null。")
                else:
                    inp_sum += net
            else:
                inp_ok = False
                notes.append(f"模型 {eff_model or 'unknown'} inputTokens 包含 cacheWriteTokens 但后者缺失，无法拆分 input，记 null。")
        else:
            net = v_in - v_cr - v_cw
            if net < 0:
                inp_ok = False
                notes.append(
                    f"模型 {eff_model or 'unknown'} inputTokens ({v_in}) 小于 cacheReadTokens ({v_cr}) + cacheWriteTokens ({v_cw})，input 置为 null。"
                )
            else:
                inp_sum += net

    if not cr_ok:
        notes.append("存在缺失 cacheReadTokens 的记录（未上报缓存读），cache_read 与 input 均记 null。")
    if not cw_ok:
        notes.append("存在缺失 cacheWriteTokens 的记录，cache_write 记 null。")

    if has_1h or not cw_ok:
        cw: int | None = None
    elif cw_sum == 0:
        cw = 0
    else:
        cw = None
        notes.append(
            f"检测到 Copilot 未区分 5m/1h TTL 的正缓存写 (cacheWriteTokens={cw_sum})；"
            "已从 input 中扣减该数值，按 docs/SPEC.md 保守原则 cache_write 置为 null。"
        )

    if reasoning_sum > 0:
        notes.append(f"outputTokens 已包含 reasoningTokens ({reasoning_sum})，未重复相加。")

    return _result(
        "copilot-cli",
        model,
        inp_sum if inp_ok else None,
        cr_sum if cr_ok else None,
        cw,
        out_sum if out_ok else None,
        notes,
    )


def _parse_goose(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []
    export_docs = [
        r for r in records
        if isinstance(r.get("messages"), list) and isinstance(r.get("metadata"), dict)
    ]
    if len(export_docs) > 1:
        raise ValueError(
            f"Goose 日志包含 {len(export_docs)} 份完整导出文档，请仅传入单次独立会话的日志"
        )

    src: dict[str, Any] | None = None
    log_model: str | None = None

    if isinstance(top, dict) and isinstance(top.get("metadata"), dict):
        src = top["metadata"]
        if isinstance(src.get("model"), str) and src["model"]:
            log_model = src["model"]
    else:
        completes = [r for r in records if r.get("type") == "complete"]
        if completes:
            src = completes[-1]
            if isinstance(src.get("model"), str) and src["model"]:
                log_model = src["model"]
        else:
            for r in reversed(records):
                if isinstance(r.get("metadata"), dict):
                    src = r["metadata"]
                    if isinstance(src.get("model"), str) and src["model"]:
                        log_model = src["model"]
                    break

    model = _resolve_model(log_model, model_hint, notes)

    if src is None or ("input_tokens" not in src and "output_tokens" not in src):
        raise ValueError("未找到 Goose CLI metadata（--output-format json）或 complete 事件（--output-format stream-json）")

    v_in = _as_nonneg_int(src.get("input_tokens"))
    v_out = _as_nonneg_int(src.get("output_tokens"))
    v_cr = _as_nonneg_int(src.get("cache_read_input_tokens"))
    has_cw = "cache_write_input_tokens" in src
    v_cw = _as_nonneg_int(src.get("cache_write_input_tokens")) if has_cw else None

    if has_cw:
        cw = v_cw
        if cw is not None and cw > 0:
            notes.append("无头 goose run 固定使用 Anthropic 5 分钟缓存写 TTL，cache_write 已保留为精确 5m 写量。")
    elif _is_no_cache_write_model(model):
        cw = 0
    else:
        cw = None
        notes.append("日志缺少 cache_write_input_tokens，cache_write 记 null。")

    if v_cr is None:
        notes.append("日志缺少 cache_read_input_tokens，无法从折叠的 input_tokens 中拆分普通输入，cache_read 与 input 记 null。")

    inp: int | None
    if v_in is None or v_cr is None or cw is None:
        inp = None
        if v_in is not None and v_cr is not None and cw is None:
            notes.append("input_tokens 折叠了 cache_write_input_tokens 但后者缺失，input 记 null。")
    else:
        net = v_in - v_cr - cw
        if net < 0:
            inp = None
            notes.append(
                f"input_tokens ({v_in}) 小于 cache_read ({v_cr}) + cache_write ({cw})，input 置为 null。"
            )
        else:
            inp = net

    return _result("goose-cli", model, inp, v_cr, cw, v_out, notes)


def _parse_kimi(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []
    usage_recs = [
        r
        for r in records
        if r.get("type") == "usage.record" and r.get("usageScope") != "prediction"
    ]
    if not usage_recs:
        if any(r.get("type") == "session.resume_hint" for r in records):
            raise ValueError(
                "检测到 kimi -p --output-format stream-json stdout：其中不含 Token 用量，"
                "请改为传入会话目录下的 agents/main/wire.jsonl。"
            )
        raise ValueError("未找到 Kimi Code wire.jsonl 中的 type='usage.record' 记录")

    models_seen: list[str] = []
    inp_sum = cr_sum = cw_sum = out_sum = 0
    inp_ok = cr_ok = cw_ok = out_ok = True
    non_remote_sources: set[str] = set()

    for rec in usage_recs:
        if isinstance(rec.get("model"), str) and rec["model"] and rec["model"] not in models_seen:
            models_seen.append(rec["model"])
        u = rec.get("usage")
        if not isinstance(u, dict):
            inp_ok = cr_ok = cw_ok = out_ok = False
            notes.append("存在缺少 usage 对象的 usage.record。")
            continue

        src = u.get("source")
        if isinstance(src, str) and src in ("estimated", "partial"):
            non_remote_sources.add(src)

        v_in = _as_nonneg_int(u.get("inputOther"))
        v_out = _as_nonneg_int(u.get("output"))
        v_cr = _as_nonneg_int(u.get("inputCacheRead"))
        v_cw = _as_nonneg_int(u.get("inputCacheCreation"))

        if v_in is None:
            inp_ok = False
        else:
            inp_sum += v_in
        if v_out is None:
            out_ok = False
        else:
            out_sum += v_out
        if u.get("cacheReported") is False or v_cr is None:
            cr_ok = False
        else:
            cr_sum += v_cr
        if v_cw is None:
            cw_ok = False
        else:
            cw_sum += v_cw

    log_model = models_seen[-1] if models_seen else None
    model = _resolve_model(log_model, model_hint, notes)
    if len(models_seen) > 1:
        notes.append(f"wire.jsonl 包含多个模型 ({', '.join(models_seen)})，注意单次挑战须固定单一模型。")

    if non_remote_sources:
        notes.append(
            f"检测到非实测用量来源 source={sorted(non_remote_sources)}（本地估算/不完整），"
            "按 docs/SPEC.md 要求不采信估算值，四栏已置为 null。"
        )
        return _result("kimi-code", model, None, None, None, None, notes)

    if not cr_ok:
        notes.append("部分或全部 usage.record 缺少 inputCacheRead 或 cacheReported=false，cache_read 记 null。")

    if not cw_ok:
        cw: int | None = None
        notes.append("部分或全部 usage.record 缺少 inputCacheCreation，cache_write 记 null。")
    elif cw_sum == 0:
        cw = 0
    else:
        cw = None
        notes.append(
            f"检测到 Kimi wire.jsonl 正缓存写 (inputCacheCreation={cw_sum})，"
            "但未提供 5m/1h TTL 细分证明；按 docs/SPEC.md 保守原则 cache_write 已置为 null。"
        )

    notes.append(f"已累加 {len(usage_recs)} 条非 prediction 的 usage.record（Kimi 四栏天然互斥）。")
    return _result(
        "kimi-code",
        model,
        inp_sum if inp_ok else None,
        cr_sum if cr_ok else None,
        cw,
        out_sum if out_ok else None,
        notes,
    )


def _mcode_model_name(model_obj: Any) -> str | None:
    if isinstance(model_obj, str) and model_obj.strip():
        return model_obj.strip()
    if isinstance(model_obj, dict):
        pid = model_obj.get("providerId")
        mid = model_obj.get("modelId")
        pid_s = pid.strip() if isinstance(pid, str) and pid.strip() else ""
        mid_s = mid.strip() if isinstance(mid, str) and mid.strip() else ""
        if pid_s and mid_s:
            return f"{pid_s}/{mid_s}"
        if mid_s:
            return mid_s
    return None


def _parse_mcode(
    top: Any, records: list[dict[str, Any]], model_hint: str | None
) -> dict[str, Any]:
    notes: list[str] = []

    # Validate event type field types before set membership checks
    for idx, r in enumerate(records):
        ev_type = r.get("type")
        if ev_type is not None and not isinstance(ev_type, str):
            raise ValueError(
                f"mcode 日志第 {idx + 1} 条记录的 type 字段非字符串 ({type(ev_type).__name__})"
            )

    # Reject logs concatenating multiple distinct mcode exec runs (runId or exec.completed -> exec.started)
    run_ids: set[str] = set()
    seen_completed = False
    for r in records:
        ev_type = r.get("type")
        if ev_type == "exec.completed":
            seen_completed = True
        elif seen_completed and ev_type == "exec.started":
            raise ValueError(
                "检测到 mcode 日志包含多段独立执行（exec.completed 后再次出现 exec.started），"
                "请仅传入单次独立会话的日志"
            )
        rid = r.get("runId")
        if isinstance(rid, str) and rid.strip():
            run_ids.add(rid.strip())
        res_inner = r.get("result")
        if isinstance(res_inner, dict):
            rid2 = res_inner.get("runId")
            if isinstance(rid2, str) and rid2.strip():
                run_ids.add(rid2.strip())
    if len(run_ids) > 1:
        raise ValueError(
            f"mcode 日志包含多个不同 runId ({', '.join(sorted(run_ids))})，请仅传入单次独立会话的日志"
        )

    stream_event_types = {
        "exec.started",
        "session.started",
        "session.resumed",
        "turn.started",
        "item.started",
        "item.updated",
        "item.completed",
        "turn.completed",
        "turn.failed",
        "model.replaced",
        "exec.completed",
    }
    has_stream_events = any(r.get("type") in stream_event_types for r in records)
    direct_result_indices = [idx for idx, r in enumerate(records) if r.get("type") == "exec.result"]

    res: dict[str, Any] | None = None
    all_results: list[dict[str, Any]] = []
    if isinstance(top, dict) and top.get("type") == "exec.result":
        res = top
        all_results = [top]
    elif has_stream_events:
        if direct_result_indices:
            raise ValueError(
                "检测到 mcode 日志混入了独立 exec.result 与 stream-json 流式事件，请仅传入单一格式日志"
            )
        completed_indices = [idx for idx, r in enumerate(records) if r.get("type") == "exec.completed"]
        if not completed_indices:
            raise ValueError("未找到 mcode exec.completed 结束事件（请勿仅提供中途流式片段）")
        last_idx = completed_indices[-1]
        if len(completed_indices) > 1:
            notes.append(f"日志包含 {len(completed_indices)} 条 exec.completed 事件，已仅取最后一条汇总。")
        trailing_types = {
            r.get("type")
            for r in records[last_idx + 1 :]
            if r.get("type") in stream_event_types or r.get("type") == "exec.result"
        }
        if trailing_types:
            raise ValueError(
                "检测到 mcode stream-json 末条 exec.completed 之后仍存在新的执行事件，"
                "日志可能包含未完成的后续运行，已拒绝解析"
            )
        candidate = records[last_idx].get("result")
        if not isinstance(candidate, dict):
            raise ValueError("末条 mcode exec.completed 缺少有效的 result 对象，禁止回退使用较早汇总")
        res = candidate
        all_results = [
            records[i]["result"]
            for i in completed_indices
            if isinstance(records[i].get("result"), dict)
        ]
    elif direct_result_indices:
        last_idx = direct_result_indices[-1]
        if len(direct_result_indices) > 1:
            notes.append(f"日志包含 {len(direct_result_indices)} 条 exec.result 记录，已仅取最后一条汇总。")
        res = records[last_idx]
        all_results = [records[i] for i in direct_result_indices]

    if res is None:
        raise ValueError("未找到 mcode exec.completed 或 exec.result 结束事件（请勿仅提供中途流式片段）")

    log_model = _mcode_model_name(res.get("model"))
    if log_model is None:
        log_model = _mcode_model_name(res.get("requestedModel"))
    model = _resolve_model(log_model, model_hint, notes)

    if any(cand.get("modelReplacement") for cand in all_results) or any(
        r.get("type") == "model.replaced" for r in records
    ):
        notes.append("检测到 mcode 发生 modelReplacement（实际生效模型与请求模型不同），请核查是否符合单模型要求。")

    advisor_details: list[str] = []
    has_any_advisor = False
    for cand in all_results:
        advisor = cand.get("advisor")
        if isinstance(advisor, dict):
            adv_calls = advisor.get("calls")
            adv_reviews = advisor.get("reviews")
            adv_steps = _as_nonneg_int(advisor.get("stepCount"))
            adv_tools = _as_nonneg_int(advisor.get("toolCallCount"))
            has_adv_activity = (
                bool(adv_calls)
                or bool(adv_reviews)
                or (adv_steps is not None and adv_steps > 0)
                or (adv_tools is not None and adv_tools > 0)
                or any(
                    v not in (None, False, 0, "", [], {})
                    and not (isinstance(v, str) and v.strip().lower() in ("off", "disabled", "none"))
                    for k, v in advisor.items()
                    if k not in ("calls", "reviews", "stepCount", "toolCallCount")
                )
            )
            if has_adv_activity:
                has_any_advisor = True
                if adv_steps is not None:
                    advisor_details.append(f"stepCount={adv_steps}")
                if adv_tools is not None:
                    advisor_details.append(f"toolCallCount={adv_tools}")
                if isinstance(adv_calls, list) and adv_calls:
                    advisor_details.append(f"calls={len(adv_calls)}")
                if isinstance(adv_reviews, list) and adv_reviews:
                    advisor_details.append(f"reviews={len(adv_reviews)}")
    if has_any_advisor:
        dedup_details = list(dict.fromkeys(advisor_details))
        detail_str = f" ({', '.join(dedup_details)})" if dedup_details else ""
        notes.append(
            f"检测到 mcode 存在 Advisor 副模型活动记录{detail_str}，"
            "不符合 docs/SPEC.md 单次挑战固定单一模型要求，且副模型消耗未计入主用量；请核查原始日志。"
        )

    status = res.get("status")
    if status != "succeeded":
        notes.append(f"mcode 执行状态为 {status!r}（非 'succeeded'），按 docs/SPEC.md 计量边界四栏已置为 null。")
        return _result("mcode", model, None, None, None, None, notes)

    if "usageIncomplete" in res and res["usageIncomplete"] is not None:
        inc_val = res["usageIncomplete"]
        if not isinstance(inc_val, bool):
            notes.append(
                f"mcode usageIncomplete 字段类型非法 ({inc_val!r})，按 docs/SPEC.md 要求四栏已置为 null。"
            )
            return _result("mcode", model, None, None, None, None, notes)
        if inc_val is True:
            notes.append("mcode 标记 usageIncomplete=true（存在缺项步骤、压缩或中断），按 docs/SPEC.md 要求四栏已置为 null。")
            return _result("mcode", model, None, None, None, None, notes)

    usage_source = res.get("usageSource")
    if usage_source == "unavailable":
        notes.append("mcode 标记 usageSource='unavailable'，无可用实测用量，四栏已置为 null。")
        return _result("mcode", model, None, None, None, None, notes)
    if isinstance(usage_source, str) and usage_source not in ("completed_responses",):
        notes.append(f"mcode usageSource={usage_source!r}（非 completed_responses），请核对原始账本。")

    usage = res.get("usage")
    if not isinstance(usage, dict):
        notes.append("exec.result 缺少 usage 对象，四栏已置为 null。")
        return _result("mcode", model, None, None, None, None, notes)

    v_in = _as_nonneg_int(usage.get("inputTokens"))
    v_out = _as_nonneg_int(usage.get("outputTokens"))
    has_total = "totalTokens" in usage
    v_total = _as_nonneg_int(usage.get("totalTokens")) if has_total else None
    has_cr = "cacheReadTokens" in usage
    v_cr = _as_nonneg_int(usage.get("cacheReadTokens")) if has_cr else None
    has_cw = "cacheWriteTokens" in usage
    v_cw = _as_nonneg_int(usage.get("cacheWriteTokens")) if has_cw else None
    has_reas = "reasoningTokens" in usage
    v_reas = _as_nonneg_int(usage.get("reasoningTokens")) if has_reas else None
    total_incl_cr = res.get("usageTotalIncludesCacheRead")

    cw: int | None
    raw_cw: int | None
    if has_cw:
        if v_cw is None:
            cw = None
            raw_cw = None
            notes.append("usage.cacheWriteTokens 字段值非法，cache_write 记 null。")
        elif v_cw == 0:
            cw = 0
            raw_cw = 0
        else:
            cw = None
            raw_cw = v_cw
            notes.append(
                f"检测到 mcode 未区分 5m/1h TTL 的正缓存写 (cacheWriteTokens={v_cw})；"
                "按 docs/SPEC.md 保守原则 cache_write 已置为 null。"
            )
    elif _is_no_cache_write_model(model):
        cw = 0
        raw_cw = 0
    else:
        cw = None
        raw_cw = None
        notes.append(
            "mcode usage 缺少 cacheWriteTokens，且无法确认该模型无独立缓存写费，cache_write 记 null。"
        )

    # Validate output/reasoning BEFORE inferring cache_read=0 from totalTokens
    out: int | None
    if v_out is None:
        out = None
        notes.append("usage 缺少或存在非法的 outputTokens，output 记 null。")
    elif has_reas and v_reas is None:
        out = None
        notes.append("usage.reasoningTokens 字段值非法，output 记 null。")
    elif v_reas is not None and v_reas > v_out:
        out = None
        notes.append(
            f"usage.reasoningTokens ({v_reas}) 大于 outputTokens ({v_out})，无法确认 output 是否已含推理，output 置为 null。"
        )
    else:
        out = v_out
        if v_reas is not None and v_reas > 0:
            notes.append(f"outputTokens 已包含 reasoningTokens ({v_reas})，未重复相加。")

    cr: int | None
    if has_cr:
        cr = v_cr
        if cr is None:
            notes.append("usage.cacheReadTokens 字段值非法，cache_read 记 null。")
    elif (
        v_total is not None
        and total_incl_cr is True
        and v_in is not None
        and out is not None
        and raw_cw is not None
        and v_in + out + raw_cw == v_total
    ):
        cr = 0
    else:
        cr = None
        notes.append("usage 缺少 cacheReadTokens 且无法由 totalTokens 证实为 0，cache_read 记 null。")

    inp: int | None
    if v_in is None:
        inp = None
        notes.append("usage 缺少或存在非法的 inputTokens，input 记 null。")
    elif has_total and v_total is None:
        inp = None
        notes.append("usage.totalTokens 字段值非法，无法核验分项一致性，input 已置为 null。")
    else:
        total_mismatch = False
        if v_total is not None:
            if out is not None:
                base_lb = v_in + out
                if total_incl_cr is True:
                    lb = base_lb + (cr or 0) + (raw_cw or 0)
                    if lb > v_total:
                        total_mismatch = True
                    elif cr is not None and raw_cw is not None and lb != v_total:
                        total_mismatch = True
                elif total_incl_cr is False:
                    if raw_cw is not None:
                        if v_total not in (base_lb + raw_cw, base_lb):
                            total_mismatch = True
                    elif base_lb > v_total:
                        total_mismatch = True
                else:
                    if cr is not None and raw_cw is not None:
                        allowed_totals = {base_lb + cr + raw_cw, base_lb + raw_cw, base_lb}
                        if v_total not in allowed_totals:
                            total_mismatch = True
                    elif base_lb > v_total:
                        total_mismatch = True
            else:
                out_lb = v_reas if v_reas is not None else 0
                lb = v_in + out_lb
                if total_incl_cr is True:
                    lb += (cr or 0) + (raw_cw or 0)
                if lb > v_total:
                    total_mismatch = True
        if total_mismatch:
            inp = None
            notes.append(
                f"usage.totalTokens ({v_total}) 与分项 (inputTokens={v_in}, outputTokens={v_out}, "
                f"cacheReadTokens={cr}, cacheWriteTokens={raw_cw}, usageTotalIncludesCacheRead={total_incl_cr!r}) 矛盾，"
                "input 已置为 null。"
            )
        else:
            inp = v_in
            if cr is not None and cr > 0:
                notes.append("mcode 的 inputTokens 已排除缓存读/写，未重复扣减。")

    return _result("mcode", model, inp, cr, cw, out, notes)


SUPPORTED_HARNESSES: dict[str, dict[str, Any]] = {
    "claude-code": {
        "aliases": ("claude",),
        "parser": _parse_claude,
        "summary": "Claude Code (--output-format json / stream-json)",
    },
    "codex-cli": {
        "aliases": ("codex",),
        "parser": _parse_codex,
        "summary": "Codex CLI (codex exec --json JSONL)",
    },
    "gemini-cli": {
        "aliases": ("gemini",),
        "parser": _parse_gemini,
        "summary": "Gemini CLI (gemini -o json; flags stream-json missing thoughts)",
    },
    "agy-cli": {
        "aliases": ("agy", "antigravity"),
        "parser": _parse_agy,
        "summary": "Antigravity CLI (agy --output-format json / stream-json)",
    },
    "opencode": {
        "aliases": ("opencode-cli",),
        "parser": _parse_opencode,
        "summary": "OpenCode (opencode run --format json / opencode export)",
    },
    "devin-cli": {
        "aliases": ("devin",),
        "parser": _parse_devin,
        "summary": "Devin CLI (--export ATIF-v1.7 JSON)",
    },
    "qwen-code": {
        "aliases": ("qwen",),
        "parser": _parse_qwen,
        "summary": "Qwen Code (qwen --output-format json stats.models)",
    },
    "factory-droid": {
        "aliases": ("droid",),
        "parser": _parse_droid,
        "summary": "Factory Droid CLI (droid exec -o json / stream-json)",
    },
    "amp-cli": {
        "aliases": ("amp",),
        "parser": _parse_amp,
        "summary": "Amp CLI (amp -x --stream-json JSONL)",
    },
    "copilot-cli": {
        "aliases": ("copilot",),
        "parser": _parse_copilot,
        "summary": "GitHub Copilot CLI (--output-format=json / events.jsonl)",
    },
    "goose-cli": {
        "aliases": ("goose",),
        "parser": _parse_goose,
        "summary": "Goose CLI (goose run --output-format json / stream-json)",
    },
    "kimi-code": {
        "aliases": ("kimi", "kimi-cli"),
        "parser": _parse_kimi,
        "summary": "Kimi Code CLI (session agents/main/wire.jsonl usage.record)",
    },
    "mcode": {
        "aliases": ("minimax-code", "mcode-cli"),
        "parser": _parse_mcode,
        "summary": "MiniMax Code CLI (mcode exec --output-format json / stream-json)",
    },
}

_ALIAS_MAP: dict[str, str] = {}
for _canonical, _meta in SUPPORTED_HARNESSES.items():
    _ALIAS_MAP[_canonical] = _canonical
    for _alias in _meta["aliases"]:
        _ALIAS_MAP[_alias] = _canonical


def resolve_harness(name: str) -> str:
    key = name.strip().lower()
    if key not in _ALIAS_MAP:
        known = ", ".join(sorted(SUPPORTED_HARNESSES))
        raise ValueError(f"不支持的 harness: {name!r}。可选值: {known}（亦可使用 --list 查看别名）")
    return _ALIAS_MAP[key]


def parse_log(harness: str, text: str, model_hint: str | None = None) -> dict[str, Any]:
    canonical = resolve_harness(harness)
    top, records, skipped = _load_json_records(text)
    _check_single_session(top, records)
    parser_fn = SUPPORTED_HARNESSES[canonical]["parser"]
    out = parser_fn(top, records, model_hint)
    if skipped > 0:
        out["notes"].append(f"已忽略 {skipped} 行非 JSON 日志输出。")
    _validate_ppm_bounds(out)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="按 PPM v1 docs/SPEC.md 归一化 CLI 原始用量日志为四栏 Token JSON。"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="列出所有支持的 harness 名称与别名并退出",
    )
    parser.add_argument(
        "--harness",
        help="目标 CLI 的 harness ID 或简称（见 --list）",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="可选：当原始日志不含模型名时用于辅助判断缓存写口径的模型 ID",
    )
    parser.add_argument(
        "log_path",
        nargs="?",
        help="原始日志文件路径，传 '-' 表示从标准输入读取",
    )
    args = parser.parse_args(argv)

    if args.list:
        for canonical, meta in SUPPORTED_HARNESSES.items():
            aliases = ", ".join(meta["aliases"])
            print(f"{canonical:<15} (aliases: {aliases:<18})  {meta['summary']}")
        return 0

    if not args.harness or not args.log_path:
        parser.error("必须同时提供 --harness <name> 与 <log_path>（或使用 --list）")

    try:
        text = _read_text(args.log_path)
        result = parse_log(args.harness, text, model_hint=args.model)
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
