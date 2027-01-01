"""Unit tests for skills/ppm-submit/scripts/parse_usage.py."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "skills" / "ppm-submit" / "scripts" / "parse_usage.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("parse_usage", SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


parse_usage = _load_module()


class ParseUsageTests(unittest.TestCase):
    # 1. Claude Code
    def test_claude_json_5m_cache_exclusive(self):
        payload = {
            "type": "result",
            "subtype": "success",
            "duration_ms": 58420,
            "usage": {
                "input_tokens": 1240,
                "cache_creation_input_tokens": 18500,
                "cache_read_input_tokens": 94200,
                "output_tokens": 6850,
                "cache_creation": {
                    "ephemeral_5m_input_tokens": 18500,
                    "ephemeral_1h_input_tokens": 0,
                },
            },
            "modelUsage": {
                "claude-opus-4-6": {
                    "inputTokens": 1240,
                    "outputTokens": 6850,
                    "cacheReadInputTokens": 94200,
                    "cacheCreationInputTokens": 18500,
                }
            },
        }
        out = parse_usage.parse_log("claude", json.dumps(payload), model_hint="claude-sonnet-4-6")
        self.assertEqual(out["harness"], "claude-code")
        self.assertEqual(out["model"], "claude-opus-4-6")
        self.assertTrue(any("--model" in n for n in out["notes"]))
        self.assertEqual(
            out["usage"],
            {"input": 1240, "cache_read": 94200, "cache_write": 18500, "output": 6850},
        )

    def test_claude_stream_json_ignores_assistant_chunks(self):
        lines = [
            json.dumps({
                "type": "assistant",
                "session_id": "s1",
                "message": {
                    "id": "msg_1",
                    "model": "claude-opus-4-6",
                    "usage": {"input_tokens": 500, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 200, "output_tokens": 50},
                },
            }),
            json.dumps({
                "type": "assistant",
                "session_id": "s1",
                "message": {
                    "id": "msg_1",
                    "model": "claude-opus-4-6",
                    "usage": {"input_tokens": 500, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 200, "output_tokens": 120},
                },
            }),
            json.dumps({
                "type": "result",
                "session_id": "s1",
                "usage": {
                    "input_tokens": 500,
                    "cache_read_input_tokens": 1000,
                    "cache_creation_input_tokens": 200,
                    "output_tokens": 120,
                    "cache_creation": {"ephemeral_5m_input_tokens": 200, "ephemeral_1h_input_tokens": 0},
                },
            }),
        ]
        out = parse_usage.parse_log("claude-code", "\n".join(lines), model_hint="fallback-model")
        self.assertEqual(
            out["usage"],
            {"input": 500, "cache_read": 1000, "cache_write": 200, "output": 120},
        )
        self.assertEqual(out["model"], "claude-opus-4-6")

    def test_claude_1h_unverified_bidirectional_and_model_usage_mismatch(self):
        payload_1h = {
            "type": "result",
            "usage": {
                "input_tokens": 1000,
                "cache_read_input_tokens": 5000,
                "cache_creation_input_tokens": 8000,
                "output_tokens": 900,
                "cache_creation": {
                    "ephemeral_5m_input_tokens": 3000,
                    "ephemeral_1h_input_tokens": 5000,
                },
            },
        }
        out = parse_usage.parse_log("claude-code", json.dumps(payload_1h))
        self.assertIsNone(out["usage"]["cache_write"])
        self.assertEqual(out["usage"]["input"], 1000)
        self.assertTrue(any("1h" in n for n in out["notes"]))

        payload_unverified = {
            "type": "result",
            "usage": {
                "input_tokens": 1000,
                "cache_read_input_tokens": 5000,
                "cache_creation_input_tokens": 4321,
                "output_tokens": 900,
            },
        }
        out2 = parse_usage.parse_log("claude-code", json.dumps(payload_unverified))
        self.assertIsNone(out2["usage"]["cache_write"])
        self.assertTrue(any("4321" in n for n in out2["notes"]))

        payload_conflict = {
            "type": "result",
            "usage": {
                "input_tokens": 1000,
                "cache_read_input_tokens": 5000,
                "cache_creation_input_tokens": 2000,
                "output_tokens": 900,
                "cache_creation": {
                    "ephemeral_5m_input_tokens": 3000,
                    "ephemeral_1h_input_tokens": 0,
                },
            },
        }
        out3 = parse_usage.parse_log("claude-code", json.dumps(payload_conflict))
        self.assertIsNone(out3["usage"]["cache_write"])
        self.assertTrue(any("不一致" in n for n in out3["notes"]))

        payload_single_mu_1h = {
            "type": "result",
            "usage": {
                "input_tokens": 1000,
                "cache_read_input_tokens": 5000,
                "cache_creation_input_tokens": 2000,
                "output_tokens": 900,
                "cache_creation": {"ephemeral_5m_input_tokens": 2000, "ephemeral_1h_input_tokens": 0},
            },
            "modelUsage": {
                "claude-opus-4-6": {
                    "inputTokens": 1000,
                    "outputTokens": 900,
                    "cacheReadInputTokens": 5000,
                    "cacheCreationInputTokens": 2000,
                    "cacheCreation1hInputTokens": 500,
                }
            },
        }
        out4 = parse_usage.parse_log("claude-code", json.dumps(payload_single_mu_1h))
        self.assertIsNone(out4["usage"]["cache_write"])

        # Single-model result.usage vs modelUsage cacheCreationInputTokens mismatch -> cache_write null
        payload_mu_mismatch = {
            "type": "result",
            "usage": {
                "input_tokens": 1000,
                "cache_read_input_tokens": 5000,
                "cache_creation_input_tokens": 2000,
                "output_tokens": 900,
                "cache_creation": {"ephemeral_5m_input_tokens": 2000, "ephemeral_1h_input_tokens": 0},
            },
            "modelUsage": {
                "claude-opus-4-6": {
                    "inputTokens": 1000,
                    "outputTokens": 900,
                    "cacheReadInputTokens": 5000,
                    "cacheCreationInputTokens": 2500,
                }
            },
        }
        out5 = parse_usage.parse_log("claude-code", json.dumps(payload_mu_mismatch))
        self.assertIsNone(out5["usage"]["cache_write"])
        self.assertTrue(any("modelUsage" in n and "不一致" in n for n in out5["notes"]))

    def test_claude_multimodel_and_explicit_zero_cache_write(self):
        payload = {
            "type": "result",
            "usage": {
                "input_tokens": 100,
                "cache_creation": {"ephemeral_5m_input_tokens": 50, "ephemeral_1h_input_tokens": 20},
            },
            "modelUsage": {
                "claude-opus-4-6": {
                    "inputTokens": 100,
                    "outputTokens": 200,
                    "cacheReadInputTokens": 300,
                    "cacheCreationInputTokens": 70,
                },
                "claude-haiku-4-5": {
                    "inputTokens": 10,
                    "outputTokens": 20,
                    "cacheReadInputTokens": 30,
                    "cacheCreationInputTokens": 0,
                },
            },
        }
        out = parse_usage.parse_log("claude-code", json.dumps(payload))
        self.assertEqual(out["model"], "claude-opus-4-6")
        self.assertEqual(out["usage"]["input"], 110)
        self.assertEqual(out["usage"]["cache_read"], 330)
        self.assertIsNone(out["usage"]["cache_write"])
        self.assertEqual(out["usage"]["output"], 220)
        self.assertTrue(any("多个模型" in n for n in out["notes"]))

        payload_zero = {
            "type": "result",
            "usage": {
                "input_tokens": 100,
                "cache_read_input_tokens": 200,
                "cache_creation_input_tokens": 0,
                "output_tokens": 50,
            },
        }
        out_z = parse_usage.parse_log("claude-code", json.dumps(payload_zero))
        self.assertEqual(out_z["usage"]["cache_write"], 0)

    # 2. Codex CLI
    def test_codex_multiturn_inclusive_subtract_and_no_reasoning_double_count(self):
        lines = [
            json.dumps({"type": "thread.started", "thread_id": "thr_1", "model": "gpt-5.4"}),
            json.dumps({"type": "turn.started"}),
            json.dumps({"type": "item.completed", "usage": {"input_tokens": 99999}}),
            json.dumps({
                "type": "turn.completed",
                "turn_id": "t1",
                "usage": {
                    "input_tokens": 24763,
                    "cached_input_tokens": 24448,
                    "output_tokens": 122,
                    "reasoning_output_tokens": 80,
                },
            }),
            json.dumps({
                "type": "turn.completed",
                "turn_id": "t1",
                "usage": {
                    "input_tokens": 24763,
                    "cached_input_tokens": 24448,
                    "output_tokens": 122,
                    "reasoning_output_tokens": 80,
                },
            }),
            json.dumps({"type": "turn.started"}),
            json.dumps({
                "type": "turn.completed",
                "turn_id": "t2",
                "usage": {
                    "input_tokens": 10000,
                    "cached_input_tokens": 8000,
                    "output_tokens": 500,
                    "reasoning_output_tokens": 300,
                },
            }),
        ]
        out = parse_usage.parse_log("codex", "\n".join(lines))
        self.assertEqual(out["harness"], "codex-cli")
        self.assertEqual(out["model"], "gpt-5.4")
        self.assertEqual(
            out["usage"],
            {"input": 315 + 2000, "cache_read": 24448 + 8000, "cache_write": 0, "output": 122 + 500},
        )
        self.assertTrue(any("reasoning_output_tokens" in n for n in out["notes"]))

    def test_codex_multi_thread_failed_turn_and_model_policy(self):
        # >1 distinct thread.started.thread_id -> ValueError
        multi_thr = "\n".join([
            json.dumps({"type": "thread.started", "thread_id": "thr_1", "model": "gpt-5.4"}),
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 500, "output_tokens": 100}}),
            json.dumps({"type": "thread.started", "thread_id": "thr_2", "model": "gpt-5.4"}),
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 500, "output_tokens": 100}}),
        ])
        with self.assertRaises(ValueError) as ctx:
            parse_usage.parse_log("codex-cli", multi_thr)
        self.assertIn("thread_id", str(ctx.exception))

        # turn.failed -> all usage fields null
        failed = "\n".join([
            json.dumps({"type": "thread.started", "thread_id": "thr_1", "model": "gpt-5.4"}),
            json.dumps({"type": "turn.started"}),
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 500, "output_tokens": 100}}),
            json.dumps({"type": "turn.started"}),
            json.dumps({"type": "turn.failed", "error": "rate_limit"}),
        ])
        out_fail = parse_usage.parse_log("codex-cli", failed)
        self.assertEqual(out_fail["usage"], {"input": None, "cache_read": None, "cache_write": None, "output": None})
        self.assertTrue(any("turn.failed" in n for n in out_fail["notes"]))

        # turn.started > turn.completed -> all usage fields null
        incomplete = "\n".join([
            json.dumps({"type": "turn.started"}),
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 500, "output_tokens": 100}}),
            json.dumps({"type": "turn.started"}),
        ])
        out_inc = parse_usage.parse_log("codex-cli", incomplete, model_hint="gpt-5.4")
        self.assertEqual(out_inc["usage"], {"input": None, "cache_read": None, "cache_write": None, "output": None})

        # Absent cache_write_input_tokens AND model is None -> cache_write=None and input=None (prompt --model)
        line_no_model = json.dumps({"type": "turn.completed", "usage": {"input_tokens": 10000, "cached_input_tokens": 6000, "output_tokens": 400}})
        out_nm = parse_usage.parse_log("codex-cli", line_no_model)
        self.assertIsNone(out_nm["usage"]["cache_write"])
        self.assertIsNone(out_nm["usage"]["input"])
        self.assertTrue(any("--model" in n for n in out_nm["notes"]))

        # Positive cache_write_input_tokens lacks 5m proof -> subtracted from input, cache_write null
        line_pos_cw = json.dumps({
            "type": "turn.completed",
            "usage": {"input_tokens": 10000, "cached_input_tokens": 6000, "cache_write_input_tokens": 1500, "output_tokens": 400},
        })
        out_cw = parse_usage.parse_log("codex-cli", line_pos_cw, model_hint="gpt-5.4")
        self.assertEqual(out_cw["usage"]["input"], 2500)
        self.assertIsNone(out_cw["usage"]["cache_write"])
        self.assertTrue(any("1500" in n for n in out_cw["notes"]))

        # Anthropic model without cache_write_input_tokens -> both cache_write and input null
        out_anth = parse_usage.parse_log("codex-cli", line_no_model, model_hint="claude-opus-5.5")
        self.assertIsNone(out_anth["usage"]["cache_write"])
        self.assertIsNone(out_anth["usage"]["input"])

        # Unknown non-None model (studio3-pro must not match o3) -> cache_write null
        out_unk = parse_usage.parse_log("codex-cli", line_no_model, model_hint="studio3-pro")
        self.assertIsNone(out_unk["usage"]["cache_write"])
        self.assertEqual(out_unk["usage"]["input"], 4000)

    def test_codex_underflow_and_partial_cache_write(self):
        lines = [
            json.dumps({
                "type": "turn.completed",
                "usage": {"input_tokens": 500, "cached_input_tokens": 1000, "output_tokens": 50},
            }),
        ]
        out = parse_usage.parse_log("codex-cli", "\n".join(lines), model_hint="gpt-5.4")
        self.assertIsNone(out["usage"]["input"])

        lines_partial_cw = [
            json.dumps({
                "type": "turn.completed",
                "usage": {"input_tokens": 1000, "cached_input_tokens": 400, "cache_write_input_tokens": 100, "output_tokens": 50},
            }),
            json.dumps({
                "type": "turn.completed",
                "usage": {"input_tokens": 1000, "cached_input_tokens": 400, "output_tokens": 50},
            }),
        ]
        out2 = parse_usage.parse_log("codex-cli", "\n".join(lines_partial_cw), model_hint="gpt-5.4")
        self.assertIsNone(out2["usage"]["cache_write"])
        self.assertIsNone(out2["usage"]["input"])

    # 3. Gemini CLI
    def test_gemini_json_adds_thoughts_and_validates_input_prompt_tool(self):
        payload = {
            "session_id": "abc",
            "stats": {
                "models": {
                    "gemini-3.1-pro-preview": {
                        "tokens": {
                            "input": 3200,
                            "prompt": 12000,
                            "candidates": 2100,
                            "total": 15640,
                            "cached": 8800,
                            "thoughts": 1500,
                            "tool": 40,
                        }
                    }
                }
            },
        }
        out = parse_usage.parse_log("gemini", json.dumps(payload))
        self.assertEqual(out["harness"], "gemini-cli")
        self.assertEqual(out["model"], "gemini-3.1-pro-preview")
        self.assertEqual(
            out["usage"],
            {"input": 3240, "cache_read": 8800, "cache_write": 0, "output": 3600},
        )
        self.assertTrue(any("tokens.tool" in n for n in out["notes"]))

        # Conflict between input and prompt - cached -> input null
        payload_conflict = {
            "stats": {
                "models": {
                    "gemini-3.1-pro-preview": {
                        "tokens": {"input": 5000, "prompt": 12000, "cached": 8800, "candidates": 200, "thoughts": 100}
                    }
                }
            }
        }
        out_c = parse_usage.parse_log("gemini-cli", json.dumps(payload_conflict))
        self.assertIsNone(out_c["usage"]["input"])
        self.assertTrue(any("不一致" in n for n in out_c["notes"]))

        # Invalid tool field value -> input null
        payload_bad_tool = {
            "stats": {
                "models": {
                    "gemini-3.1-pro-preview": {
                        "tokens": {"input": 3200, "prompt": 12000, "cached": 8800, "candidates": 200, "thoughts": 100, "tool": -5}
                    }
                }
            }
        }
        out_t = parse_usage.parse_log("gemini-cli", json.dumps(payload_bad_tool))
        self.assertIsNone(out_t["usage"]["input"])
        self.assertTrue(any("tokens.tool" in n for n in out_t["notes"]))

    def test_gemini_degraded_final_result_not_skipped_and_non_dict_bucket_guarded(self):
        # Earlier snapshot had stats.models, final result is degraded stream-json without models -> MUST use LAST!
        lines_degraded_last = [
            json.dumps({
                "stats": {
                    "models": {
                        "gemini-4-neon": {"tokens": {"input": 1000, "prompt": 3000, "cached": 2000, "candidates": 300, "thoughts": 100}}
                    }
                }
            }),
            json.dumps({
                "type": "result",
                "stats": {"input_tokens": 12000, "input": 3200, "output_tokens": 2100, "cached": 8800},
            }),
        ]
        out_d = parse_usage.parse_log("gemini-cli", "\n".join(lines_degraded_last))
        self.assertEqual(out_d["usage"]["input"], 3200)
        self.assertIsNone(out_d["usage"]["output"])
        self.assertTrue(any("stream-json" in n for n in out_d["notes"]))

        payload_bad_bucket = {
            "stats": {
                "models": {
                    "gemini-4-neon": {"tokens": {"input": 1000, "cached": 2000, "candidates": 300, "thoughts": 100, "total": 3400}},
                    "broken-model": "not-a-dict",
                }
            }
        }
        out = parse_usage.parse_log("gemini-cli", json.dumps(payload_bad_bucket))
        self.assertEqual(out["model"], "gemini-4-neon")
        self.assertIsNone(out["usage"]["input"])

    # 4. AGY CLI
    def test_agy_json_exclusive_input_and_model_cache_write_policy(self):
        payload = {
            "conversation_id": "055a398f",
            "status": "SUCCESS",
            "usage": {
                "input_tokens": 10415,
                "output_tokens": 657,
                "thinking_tokens": 616,
                "cache_read_tokens": 8113,
                "total_tokens": 11072,
            },
        }
        out_gemini = parse_usage.parse_log("agy", json.dumps(payload), model_hint="gemini-4-neon")
        self.assertEqual(out_gemini["harness"], "agy-cli")
        self.assertEqual(
            out_gemini["usage"],
            {"input": 10415, "cache_read": 8113, "cache_write": 0, "output": 657},
        )
        self.assertTrue(any("thinking_tokens" in n for n in out_gemini["notes"]))

        # Effort-suffixed and family Gemini slugs (including gemini-helium-high) recognized as no-cache-write
        for slug in (
            "gemini-helium-low",
            "gemini-helium-high",
            "gemini-4-helium",
            "gemini-4-hydrogen-low",
            "gemini-4-neon-xhigh",
            "gemini-4-carbon-high",
        ):
            self.assertTrue(parse_usage._is_no_cache_write_model(slug), slug)
            out_slug = parse_usage.parse_log("agy-cli", json.dumps(payload), model_hint=slug)
            self.assertEqual(
                out_slug["usage"],
                {"input": 10415, "cache_read": 8113, "cache_write": 0, "output": 657},
            )

        # Missing model and missing cache_write -> fail-closed (cache_write=None AND input=None), prompts --model
        out_no_model = parse_usage.parse_log("agy-cli", json.dumps(payload))
        self.assertIsNone(out_no_model["usage"]["cache_write"])
        self.assertIsNone(out_no_model["usage"]["input"])
        self.assertEqual(out_no_model["usage"]["cache_read"], 8113)
        self.assertEqual(out_no_model["usage"]["output"], 657)
        self.assertTrue(any("--model" in n for n in out_no_model["notes"]))

        # Unknown model without cache_write -> fail-closed (cache_write=None AND input=None)
        out_unknown = parse_usage.parse_log("agy-cli", json.dumps(payload), model_hint="studio3-pro")
        self.assertIsNone(out_unknown["usage"]["cache_write"])
        self.assertIsNone(out_unknown["usage"]["input"])

        # Anthropic model without cache_write -> fail-closed (cache_write=None AND input=None)
        out_claude = parse_usage.parse_log("agy-cli", json.dumps(payload), model_hint="claude-opus-5.5")
        self.assertIsNone(out_claude["usage"]["cache_write"])
        self.assertIsNone(out_claude["usage"]["input"])

        # Standalone cache_creation_1h_input_tokens in AGY -> incomplete breakdown, cache_write=None AND input=None
        payload_1h_only = {
            "status": "SUCCESS",
            "usage": {
                "input_tokens": 10000,
                "output_tokens": 500,
                "cache_read_tokens": 6000,
                "cache_creation_1h_input_tokens": 1200,
            },
        }
        out_1h = parse_usage.parse_log("agy-cli", json.dumps(payload_1h_only), model_hint="gemini-4-neon")
        self.assertIsNone(out_1h["usage"]["cache_write"])
        self.assertIsNone(out_1h["usage"]["input"])

        # Explicit Anthropic verified 5m cache write with input_tokens < cache_write & cache_read -> exclusive input preserved
        payload_anth_5m = {
            "status": "SUCCESS",
            "usage": {
                "input_tokens": 500,
                "output_tokens": 400,
                "cache_read_tokens": 9000,
                "cache_creation_input_tokens": 2000,
                "cache_creation": {
                    "ephemeral_5m_input_tokens": 2000,
                    "ephemeral_1h_input_tokens": 0,
                },
            },
        }
        out_anth_5m = parse_usage.parse_log("agy-cli", json.dumps(payload_anth_5m), model_hint="claude-opus-5.5")
        self.assertEqual(
            out_anth_5m["usage"],
            {"input": 500, "cache_read": 9000, "cache_write": 2000, "output": 400},
        )

        # Unverified positive cache_write_tokens -> cache_write=None, exclusive input preserved (not subtracted)
        payload_unver_cw = {
            "status": "SUCCESS",
            "usage": {
                "input_tokens": 500,
                "output_tokens": 400,
                "cache_read_tokens": 9000,
                "cache_write_tokens": 2000,
            },
        }
        out_unver_cw = parse_usage.parse_log("agy-cli", json.dumps(payload_unver_cw), model_hint="claude-opus-5.5")
        self.assertEqual(
            out_unver_cw["usage"],
            {"input": 500, "cache_read": 9000, "cache_write": None, "output": 400},
        )
        self.assertTrue(any("2000" in n for n in out_unver_cw["notes"]))

        # Conflicting cache_creation_input_tokens vs cache_write_tokens -> cache_write=None AND input=None
        payload_cw_conflict = {
            "status": "SUCCESS",
            "usage": {
                "input_tokens": 500,
                "output_tokens": 400,
                "cache_read_tokens": 9000,
                "cache_creation_input_tokens": 2000,
                "cache_write_tokens": 1500,
            },
        }
        out_cw_conf = parse_usage.parse_log("agy-cli", json.dumps(payload_cw_conflict), model_hint="claude-opus-5.5")
        self.assertIsNone(out_cw_conf["usage"]["cache_write"])
        self.assertIsNone(out_cw_conf["usage"]["input"])

        # Conflicting flat cache_creation_1h_input_tokens vs nested cache_creation -> cache_write=None AND input=None
        payload_flat_nested_conflict = {
            "status": "SUCCESS",
            "usage": {
                "input_tokens": 500,
                "output_tokens": 400,
                "cache_read_tokens": 9000,
                "cache_creation_input_tokens": 2000,
                "cache_creation_1h_input_tokens": 100,
                "cache_creation": {"ephemeral_1h_input_tokens": 3000, "ephemeral_5m_input_tokens": 0},
            },
        }
        out_fn_conf = parse_usage.parse_log("agy-cli", json.dumps(payload_flat_nested_conflict), model_hint="claude-opus-5.5")
        self.assertIsNone(out_fn_conf["usage"]["cache_write"])
        self.assertIsNone(out_fn_conf["usage"]["input"])

    def test_agy_stream_json_real_4step_trace_init_model_and_requires_result(self):
        # Modeled directly on real agy 1.6.4 4-step stream-json trace where input_tokens (35419) < cache_read_tokens (77500)
        real_trace = [
            json.dumps({
                "event": "init",
                "conversation_id": "conv-real-4step",
                "init": {"model": "gemini-4-hydrogen-low", "permission_mode": "always-proceed"},
            }),
            json.dumps({
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-real-4step",
                    "step_index": 2,
                    "state": "DONE",
                    "step_type": "agent_response",
                    "usage": {
                        "input_tokens": 20695,
                        "output_tokens": 179,
                        "thinking_tokens": 102,
                        "cache_read_tokens": 0,
                        "total_tokens": 20874,
                    },
                },
            }),
            json.dumps({
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-real-4step",
                    "step_index": 5,
                    "state": "DONE",
                    "step_type": "agent_response",
                    "usage": {
                        "input_tokens": 5069,
                        "output_tokens": 7302,
                        "thinking_tokens": 2673,
                        "cache_read_tokens": 20696,
                        "total_tokens": 12371,
                    },
                },
            }),
            json.dumps({
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-real-4step",
                    "step_index": 7,
                    "state": "DONE",
                    "step_type": "agent_response",
                    "usage": {
                        "input_tokens": 7327,
                        "output_tokens": 92,
                        "thinking_tokens": 33,
                        "cache_read_tokens": 25763,
                        "total_tokens": 7419,
                    },
                },
            }),
            json.dumps({
                "event": "step_update",
                "step_update": {
                    "conversation_id": "conv-real-4step",
                    "step_index": 9,
                    "state": "DONE",
                    "step_type": "agent_response",
                    "usage": {
                        "input_tokens": 2328,
                        "output_tokens": 387,
                        "thinking_tokens": 28,
                        "cache_read_tokens": 31041,
                        "total_tokens": 2715,
                    },
                },
            }),
            json.dumps({
                "event": "result",
                "result": {
                    "conversation_id": "conv-real-4step",
                    "status": "SUCCESS",
                    "usage": {
                        "input_tokens": 35419,
                        "output_tokens": 7960,
                        "thinking_tokens": 2836,
                        "cache_read_tokens": 77500,
                        "total_tokens": 43379,
                    },
                },
            }),
        ]
        # Without --model: automatically extracts init.model="gemini-4-hydrogen-low"
        out_auto = parse_usage.parse_log("agy", "\n".join(real_trace))
        self.assertEqual(out_auto["harness"], "agy-cli")
        self.assertEqual(out_auto["model"], "gemini-4-hydrogen-low")
        self.assertEqual(
            out_auto["usage"],
            {"input": 35419, "cache_read": 77500, "cache_write": 0, "output": 7960},
        )

        # With matching --model: same exact output, no mismatch note
        out_same = parse_usage.parse_log("agy-cli", "\n".join(real_trace), model_hint="gemini-4-hydrogen-low")
        self.assertEqual(out_same["model"], "gemini-4-hydrogen-low")
        self.assertEqual(
            out_same["usage"],
            {"input": 35419, "cache_read": 77500, "cache_write": 0, "output": 7960},
        )
        self.assertFalse(any("--model" in n for n in out_same["notes"]))

        # With different --model: log init.model takes priority and records mismatch note
        out_diff = parse_usage.parse_log("agy-cli", "\n".join(real_trace), model_hint="gemini-4-hydrogen")
        self.assertEqual(out_diff["model"], "gemini-4-hydrogen-low")
        self.assertEqual(
            out_diff["usage"],
            {"input": 35419, "cache_read": 77500, "cache_write": 0, "output": 7960},
        )
        self.assertTrue(any("--model" in n for n in out_diff["notes"]))

        # stream-json with Anthropic init.model and no cache_write -> fail-closed input=None, cache_write=None
        anth_stream = [
            json.dumps({"event": "init", "init": {"model": "claude-opus-4-6"}}),
            json.dumps({
                "event": "result",
                "result": {
                    "status": "SUCCESS",
                    "usage": {"input_tokens": 9000, "output_tokens": 500, "cache_read_tokens": 6000, "total_tokens": 9500},
                },
            }),
        ]
        out_anth = parse_usage.parse_log("agy-cli", "\n".join(anth_stream))
        self.assertEqual(out_anth["model"], "claude-opus-4-6")
        self.assertEqual(
            out_anth["usage"],
            {"input": None, "cache_read": 6000, "cache_write": None, "output": 500},
        )

        # result.model works directly when init is absent
        lines_result_model = [
            json.dumps({"event": "step_update", "usage": {"input_tokens": 4000, "output_tokens": 200, "cache_read_tokens": 1000}}),
            json.dumps({
                "event": "result",
                "result": {
                    "status": "SUCCESS",
                    "model": "gemini-4-carbon",
                    "usage": {
                        "input_tokens": 9000,
                        "output_tokens": 500,
                        "thinking_tokens": 300,
                        "cache_read_tokens": 6000,
                        "total_tokens": 9500,
                    },
                },
            }),
        ]
        out_rm = parse_usage.parse_log("agy", "\n".join(lines_result_model))
        self.assertEqual(out_rm["model"], "gemini-4-carbon")
        self.assertEqual(
            out_rm["usage"],
            {"input": 9000, "cache_read": 6000, "cache_write": 0, "output": 500},
        )

        # Stream with trailing init/step_update after final result MUST raise ValueError
        trailing_init = "\n".join([
            json.dumps({
                "event": "result",
                "result": {"status": "SUCCESS", "usage": {"input_tokens": 500, "cache_read_tokens": 100, "output_tokens": 20}},
            }),
            json.dumps({"event": "init", "init": {"model": "gemini-4-neon-high"}}),
        ])
        with self.assertRaises(ValueError):
            parse_usage.parse_log("agy-cli", trailing_init, model_hint="claude-opus-4-6")

        # Repeated model switch A -> B -> A must report last init model A (not B)
        aba_stream = "\n".join([
            json.dumps({"event": "init", "conversation_id": "c-aba", "init": {"model": "gemini-4-neon-high"}}),
            json.dumps({"event": "init", "conversation_id": "c-aba", "init": {"model": "gemini-4-carbon-high"}}),
            json.dumps({"event": "init", "conversation_id": "c-aba", "init": {"model": "gemini-4-neon-high"}}),
            json.dumps({
                "event": "result",
                "result": {
                    "conversation_id": "c-aba",
                    "status": "SUCCESS",
                    "usage": {"input_tokens": 1000, "cache_read_tokens": 500, "output_tokens": 200},
                },
            }),
        ])
        out_aba = parse_usage.parse_log("agy-cli", aba_stream)
        self.assertEqual(out_aba["model"], "gemini-4-neon-high")
        self.assertEqual(out_aba["usage"], {"input": 1000, "cache_read": 500, "cache_write": 0, "output": 200})
        self.assertTrue(any("多个模型" in n for n in out_aba["notes"]))

        # Stream missing terminal event=='result' MUST raise ValueError
        only_step = json.dumps({"event": "step_update", "usage": {"input_tokens": 4000, "output_tokens": 200, "cache_read_tokens": 1000}})
        with self.assertRaises(ValueError):
            parse_usage.parse_log("agy-cli", only_step)

    # 5. OpenCode
    def test_opencode_jsonl_dedup_unverified_positive_cw_and_invalid_part(self):
        lines = [
            json.dumps({
                "type": "step_finish",
                "part": {
                    "id": "prt_1",
                    "type": "step-finish",
                    "tokens": {"total": 12450, "input": 1200, "output": 450, "reasoning": 800, "cache": {"read": 10000, "write": 0}},
                },
            }),
            json.dumps({
                "type": "step_finish",
                "part": {
                    "id": "prt_1",
                    "type": "step-finish",
                    "tokens": {"total": 12550, "input": 1200, "output": 550, "reasoning": 800, "cache": {"read": 10000, "write": 0}},
                },
            }),
            json.dumps({
                "type": "step_finish",
                "part": {
                    "id": "prt_2",
                    "type": "step-finish",
                    "tokens": {"total": 5000, "input": 300, "output": 200, "reasoning": 100, "cache": {"read": 4000, "write": 400}},
                },
            }),
        ]
        out = parse_usage.parse_log("opencode", "\n".join(lines))
        self.assertEqual(out["harness"], "opencode")
        self.assertEqual(
            out["usage"],
            {"input": 1500, "cache_read": 14000, "cache_write": None, "output": 550 + 800 + 200 + 100},
        )
        self.assertTrue(any("400" in n for n in out["notes"]))

        bad_part = "\n".join([lines[1], json.dumps({"type": "step_finish", "part": None})])
        out_bad = parse_usage.parse_log("opencode", bad_part)
        self.assertEqual(out_bad["usage"], {"input": None, "cache_read": None, "cache_write": None, "output": None})

    def test_opencode_export_and_concatenated_multi_session_rejection(self):
        export_doc = {
            "messages": [
                {
                    "info": {
                        "sessionID": "ses_1",
                        "modelID": "gpt-5.4",
                        "tokens": {"input": 999999, "output": 999999, "reasoning": 0, "cache": {"read": 0, "write": 0}},
                    },
                    "parts": [
                        {"id": "p1", "type": "step-finish", "tokens": {"input": 400, "output": 100, "reasoning": 50, "cache": {"read": 2000, "write": 0}}},
                        {"id": "p2", "type": "step-finish", "tokens": {"input": 250, "output": 80, "reasoning": 20, "cache": {"read": 3000, "write": 0}}},
                    ],
                }
            ]
        }
        out = parse_usage.parse_log("opencode", json.dumps(export_doc))
        self.assertEqual(out["model"], "gpt-5.4")
        self.assertEqual(out["usage"], {"input": 650, "cache_read": 5000, "cache_write": 0, "output": 250})

        # Concatenated two OpenCode exports with distinct sessionIDs inside messages -> ValueError
        export_doc_2 = {
            "messages": [
                {
                    "info": {"sessionID": "ses_2", "modelID": "gpt-5.4"},
                    "parts": [{"id": "p3", "type": "step-finish", "tokens": {"input": 100, "output": 50, "reasoning": 0, "cache": {"read": 500, "write": 0}}}],
                }
            ]
        }
        with self.assertRaises(ValueError) as ctx:
            parse_usage.parse_log("opencode", json.dumps(export_doc) + "\n" + json.dumps(export_doc_2))
        self.assertIn("多个不同会话", str(ctx.exception))

    def test_opencode_v2_6_7_jsonl_without_total_and_model_hint(self):
        lines = [
            json.dumps({
                "type": "step_start",
                "timestamp": 1798389652993,
                "sessionID": "ses_v267",
                "part": {"id": "prt_s1", "sessionID": "ses_v267", "messageID": "msg_1", "type": "step-start"},
            }),
            json.dumps({
                "type": "text",
                "timestamp": 1798389653916,
                "sessionID": "ses_v267",
                "part": {"id": "prt_t1", "sessionID": "ses_v267", "messageID": "msg_1", "type": "text", "text": "OK"},
            }),
            json.dumps({
                "type": "step_finish",
                "timestamp": 1798389653921,
                "sessionID": "ses_v267",
                "part": {
                    "id": "prt_f1",
                    "sessionID": "ses_v267",
                    "messageID": "msg_1",
                    "type": "step-finish",
                    "reason": "stop",
                    "cost": 0,
                    "tokens": {"input": 3936, "output": 23, "reasoning": 165, "cache": {"read": 1792, "write": 0}},
                },
            }),
        ]
        out = parse_usage.parse_log("opencode", "\n".join(lines), model_hint="deepseek-v4.1-flash")
        self.assertEqual(out["harness"], "opencode")
        self.assertEqual(out["model"], "deepseek-v4.1-flash")
        self.assertEqual(
            out["usage"],
            {"input": 3936, "cache_read": 1792, "cache_write": 0, "output": 188},
        )
        self.assertTrue(any("165" in n for n in out["notes"]))

    # 6. Devin CLI
    def test_devin_atif_final_metrics_subtracts_raw_cw_and_nulls_unverified_ttl(self):
        atif = {
            "schema_version": "ATIF-v1.7",
            "agent": {"name": "devin", "version": "3000.16.16", "model_name": "claude-opus-4-6"},
            "steps": [
                {"step_id": 1, "source": "user"},
                {
                    "step_id": 2,
                    "source": "agent",
                    "metrics": {
                        "prompt_tokens": 12000,
                        "completion_tokens": 850,
                        "cached_tokens": 9500,
                        "extra": {"cache_creation_input_tokens": 1500},
                    },
                },
                {
                    "step_id": 3,
                    "source": "agent",
                    "metrics": {
                        "prompt_tokens": 12000,
                        "completion_tokens": 850,
                        "cached_tokens": 9500,
                        "extra": {"cache_creation_input_tokens": 500},
                    },
                },
            ],
            "final_metrics": {
                "total_prompt_tokens": 24000,
                "total_completion_tokens": 1700,
                "total_cached_tokens": 19000,
            },
        }
        out = parse_usage.parse_log("devin", json.dumps(atif))
        self.assertEqual(out["harness"], "devin-cli")
        self.assertEqual(out["model"], "claude-opus-4-6")
        self.assertEqual(
            out["usage"],
            {"input": 3000, "cache_read": 19000, "cache_write": None, "output": 1700},
        )
        self.assertTrue(any("2000" in n for n in out["notes"]))

    def test_devin_atif_conflict_no_crash_and_step_checks(self):
        # Conflicting final_metrics.extra (total=0 vs e5m=100) -> cache_write=None AND input=None (never reset to 0!)
        atif_conflict = {
            "agent": {"model_name": "gpt-5.4"},
            "final_metrics": {
                "total_prompt_tokens": 10000,
                "total_completion_tokens": 400,
                "total_cached_tokens": 6000,
                "extra": {
                    "cache_creation_input_tokens": 0,
                    "cache_creation": {"ephemeral_5m_input_tokens": 100, "ephemeral_1h_input_tokens": 0},
                },
            },
        }
        out_conf = parse_usage.parse_log("devin-cli", json.dumps(atif_conflict))
        self.assertIsNone(out_conf["usage"]["cache_write"])
        self.assertIsNone(out_conf["usage"]["input"])

        # Step-level conflict (cache_creation_input_tokens=0 vs ephemeral_5m=100) -> cache_write=None & input=None
        atif_step_conflict = {
            "agent": {"model_name": "gpt-5.4"},
            "steps": [
                {
                    "step_id": 1,
                    "source": "agent",
                    "metrics": {
                        "prompt_tokens": 5000,
                        "completion_tokens": 200,
                        "cached_tokens": 3000,
                        "extra": {
                            "cache_creation_input_tokens": 0,
                            "cache_creation": {"ephemeral_5m_input_tokens": 100, "ephemeral_1h_input_tokens": 0},
                        },
                    },
                }
            ],
            "final_metrics": {"total_prompt_tokens": 5000, "total_completion_tokens": 200, "total_cached_tokens": 3000},
        }
        out_sc = parse_usage.parse_log("devin-cli", json.dumps(atif_step_conflict))
        self.assertIsNone(out_sc["usage"]["cache_write"])
        self.assertIsNone(out_sc["usage"]["input"])

        # Step with None cache_creation_input_tokens and None ephemeral_5m MUST NOT crash with TypeError!
        atif_none_cw = {
            "agent": {"model_name": "claude-opus-4-6"},
            "steps": [
                {
                    "step_id": 1,
                    "source": "agent",
                    "metrics": {
                        "prompt_tokens": 5000,
                        "completion_tokens": 200,
                        "cached_tokens": 3000,
                        "extra": {
                            "cache_creation_input_tokens": None,
                            "cache_creation": {"ephemeral_5m_input_tokens": None, "ephemeral_1h_input_tokens": 0},
                        },
                    },
                }
            ],
            "final_metrics": {"total_prompt_tokens": 5000, "total_completion_tokens": 200, "total_cached_tokens": 3000},
        }
        out_ncw = parse_usage.parse_log("devin-cli", json.dumps(atif_none_cw))
        self.assertIsNone(out_ncw["usage"]["cache_write"])
        self.assertIsNone(out_ncw["usage"]["input"])

        # Missing metrics on an agent step during step-fallback -> null
        atif_missing_agent = {
            "agent": {"model_name": "gpt-5.4"},
            "steps": [
                {"step_id": 1, "source": "agent", "metrics": {"prompt_tokens": 5000, "completion_tokens": 300, "cached_tokens": 4000}},
                {"step_id": 2, "source": "agent"},
            ],
        }
        out_ma = parse_usage.parse_log("devin-cli", json.dumps(atif_missing_agent))
        self.assertIsNone(out_ma["usage"]["input"])
        self.assertIsNone(out_ma["usage"]["output"])

        # Per-step underflow caught before summing
        atif_step_underflow = {
            "agent": {"model_name": "gpt-5.4"},
            "steps": [
                {"step_id": 1, "source": "agent", "metrics": {"prompt_tokens": 1000, "completion_tokens": 100, "cached_tokens": 1500}},
                {"step_id": 2, "source": "agent", "metrics": {"prompt_tokens": 5000, "completion_tokens": 100, "cached_tokens": 1000}},
            ],
            "final_metrics": {"total_prompt_tokens": 6000, "total_completion_tokens": 200, "total_cached_tokens": 2500},
        }
        out_uf = parse_usage.parse_log("devin-cli", json.dumps(atif_step_underflow))
        self.assertIsNone(out_uf["usage"]["input"])

    # 7. Qwen Code
    def test_qwen_json_array_uses_stats_models_with_thoughts_and_anthropic_verified(self):
        arr = [
            {"type": "system", "subtype": "session_start", "model": "qwen3.8-max"},
            {"type": "assistant", "message": {"usage": {"input_tokens": 9999, "output_tokens": 999}}},
            {
                "type": "result",
                "subtype": "success",
                "usage": {
                    "input_tokens": 68400,
                    "output_tokens": 3120,
                    "cache_read_input_tokens": 51200,
                    "total_tokens": 74980,
                },
                "stats": {
                    "models": {
                        "qwen3.8-max": {
                            "tokens": {
                                "prompt": 68400,
                                "candidates": 3120,
                                "thoughts": 3460,
                                "cached": 51200,
                                "total": 74980,
                            }
                        }
                    }
                },
            },
        ]
        out = parse_usage.parse_log("qwen", json.dumps(arr))
        self.assertEqual(out["harness"], "qwen-code")
        self.assertEqual(out["model"], "qwen3.8-max")
        self.assertEqual(
            out["usage"],
            {"input": 68400 - 51200, "cache_read": 51200, "cache_write": 0, "output": 3120 + 3460},
        )

        # Anthropic model in stats.models WITH consistent result.usage explicit cache_creation_input_tokens=0
        arr_anth_zero = [{
            "type": "result",
            "usage": {"input_tokens": 20000, "cache_read_input_tokens": 12000, "cache_creation_input_tokens": 0, "output_tokens": 500},
            "stats": {
                "models": {
                    "claude-opus-5.5": {"tokens": {"prompt": 20000, "cached": 12000, "candidates": 500, "thoughts": 300}}
                }
            },
        }]
        out_az = parse_usage.parse_log("qwen-code", json.dumps(arr_anth_zero))
        self.assertEqual(out_az["usage"], {"input": 8000, "cache_read": 12000, "cache_write": 0, "output": 800})

        # Anthropic model in stats.models WITH consistent result.usage verified 5m write
        arr_anth_5m = [{
            "type": "result",
            "usage": {
                "input_tokens": 20000,
                "cache_read_input_tokens": 12000,
                "cache_creation_input_tokens": 2000,
                "cache_creation": {"ephemeral_5m_input_tokens": 2000, "ephemeral_1h_input_tokens": 0},
                "output_tokens": 500,
            },
            "stats": {
                "models": {
                    "claude-opus-5.5": {"tokens": {"prompt": 20000, "cached": 12000, "candidates": 500, "thoughts": 300}}
                }
            },
        }]
        out_a5 = parse_usage.parse_log("qwen-code", json.dumps(arr_anth_5m))
        self.assertEqual(out_a5["usage"], {"input": 6000, "cache_read": 12000, "cache_write": 2000, "output": 800})

    def test_qwen_stream_fallback_nulls_output_and_handles_anthropic_writes(self):
        stream = json.dumps({
            "type": "result",
            "usage": {"input_tokens": 10000, "cache_read_input_tokens": 8000, "output_tokens": 600},
        })
        out = parse_usage.parse_log("qwen-code", stream, model_hint="qwen3.8-max")
        self.assertEqual(out["usage"], {"input": 2000, "cache_read": 8000, "cache_write": 0, "output": None})
        self.assertTrue(any("thoughts" in n for n in out["notes"]))

        out_anth_missing = parse_usage.parse_log("qwen-code", stream, model_hint="claude-opus-5.5")
        self.assertIsNone(out_anth_missing["usage"]["input"])
        self.assertIsNone(out_anth_missing["usage"]["cache_write"])
        self.assertIsNone(out_anth_missing["usage"]["output"])

        stream_anth_cw = json.dumps({
            "type": "result",
            "usage": {
                "input_tokens": 10000,
                "cache_read_input_tokens": 6000,
                "cache_creation_input_tokens": 1500,
                "output_tokens": 600,
            },
        })
        out_anth_cw = parse_usage.parse_log("qwen-code", stream_anth_cw, model_hint="claude-opus-5.5")
        self.assertEqual(out_anth_cw["usage"]["input"], 2500)
        self.assertIsNone(out_anth_cw["usage"]["cache_write"])
        self.assertIsNone(out_anth_cw["usage"]["output"])

        # Incomplete cache_creation (e5m only, no total, no e1h) -> raw_cw must be None -> input null
        stream_incomplete_cc = json.dumps({
            "type": "result",
            "usage": {
                "input_tokens": 10000,
                "cache_read_input_tokens": 6000,
                "cache_creation": {"ephemeral_5m_input_tokens": 1500},
                "output_tokens": 600,
            },
        })
        out_inc_cc = parse_usage.parse_log("qwen-code", stream_incomplete_cc, model_hint="claude-opus-5.5")
        self.assertIsNone(out_inc_cc["usage"]["input"])
        self.assertIsNone(out_inc_cc["usage"]["cache_write"])

    # 8. Factory Droid CLI
    def test_droid_json_unverified_cw_and_verified_5m_vs_1h(self):
        payload = {
            "type": "result",
            "usage": {
                "input_tokens": 4,
                "output_tokens": 18,
                "cache_read_input_tokens": 13528,
                "cache_creation_input_tokens": 17913,
                "factory_credits": 36947,
                "ttft_ms": 2609,
            },
        }
        out = parse_usage.parse_log("droid", json.dumps(payload))
        self.assertEqual(out["harness"], "factory-droid")
        self.assertEqual(
            out["usage"],
            {"input": 4, "cache_read": 13528, "cache_write": None, "output": 18},
        )
        self.assertTrue(any("17913" in n for n in out["notes"]))

        stream_5m = "\n".join([
            json.dumps({"type": "init", "model": "claude-opus-5.5"}),
            json.dumps({
                "type": "completion",
                "usage": {
                    "input_tokens": 100,
                    "output_tokens": 250,
                    "cache_read_input_tokens": 5000,
                    "cache_creation_input_tokens": 4000,
                    "cache_creation": {"ephemeral_5m_input_tokens": 4000, "ephemeral_1h_input_tokens": 0},
                },
            }),
        ])
        out2 = parse_usage.parse_log("factory-droid", stream_5m)
        self.assertEqual(out2["model"], "claude-opus-5.5")
        self.assertEqual(out2["usage"]["cache_write"], 4000)

    # 9. Amp CLI
    def test_amp_stream_json_requires_result_dedup_and_result_usage(self):
        lines_no_res_usage = [
            json.dumps({
                "type": "assistant",
                "message": {
                    "id": "m1",
                    "model": "claude-opus-5.5",
                    "usage": {
                        "input_tokens": 7,
                        "cache_creation_input_tokens": 133,
                        "cache_read_input_tokens": 13150,
                        "cache_creation": {"ephemeral_5m_input_tokens": 133, "ephemeral_1h_input_tokens": 0},
                        "output_tokens": 99,
                    },
                },
            }),
            json.dumps({
                "type": "assistant",
                "message": {
                    "id": "m1",
                    "model": "claude-opus-5.5",
                    "usage": {
                        "input_tokens": 7,
                        "cache_creation_input_tokens": 133,
                        "cache_read_input_tokens": 13150,
                        "cache_creation": {"ephemeral_5m_input_tokens": 133, "ephemeral_1h_input_tokens": 0},
                        "output_tokens": 105,
                    },
                },
            }),
            json.dumps({
                "type": "assistant",
                "message": {
                    "id": "m2",
                    "model": "claude-opus-5.5",
                    "usage": {
                        "input_tokens": 20,
                        "cache_creation_input_tokens": 0,
                        "cache_read_input_tokens": 13200,
                        "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 0},
                        "output_tokens": 400,
                    },
                },
            }),
            json.dumps({"type": "result", "subtype": "success", "num_turns": 2}),
        ]
        out = parse_usage.parse_log("amp", "\n".join(lines_no_res_usage))
        self.assertEqual(out["harness"], "amp-cli")
        self.assertEqual(out["model"], "claude-opus-5.5")
        self.assertEqual(
            out["usage"],
            {"input": 27, "cache_read": 26350, "cache_write": 133, "output": 505},
        )

        # Truncated Amp stream missing terminal type=='result' MUST raise ValueError
        with self.assertRaises(ValueError) as ctx:
            parse_usage.parse_log("amp-cli", "\n".join(lines_no_res_usage[:-1]))
        self.assertIn("result", str(ctx.exception))

        # Missing message.usage on a deduped assistant turn -> entire usage null
        lines_missing_turn_usage = [
            lines_no_res_usage[1],
            json.dumps({"type": "assistant", "message": {"id": "m2", "model": "claude-opus-5.5"}}),
            json.dumps({"type": "result", "subtype": "success"}),
        ]
        out_missing = parse_usage.parse_log("amp-cli", "\n".join(lines_missing_turn_usage))
        self.assertEqual(
            out_missing["usage"],
            {"input": None, "cache_read": None, "cache_write": None, "output": None},
        )

        lines_with_res_usage = [
            lines_no_res_usage[0],
            json.dumps({
                "type": "result",
                "usage": {
                    "input_tokens": 50,
                    "cache_read_input_tokens": 30000,
                    "cache_creation_input_tokens": 500,
                    "cache_creation": {"ephemeral_5m_input_tokens": 200, "ephemeral_1h_input_tokens": 300},
                    "output_tokens": 700,
                },
            }),
        ]
        out2 = parse_usage.parse_log("amp-cli", "\n".join(lines_with_res_usage))
        self.assertEqual(out2["usage"], {"input": 50, "cache_read": 30000, "cache_write": None, "output": 700})

    # 10. GitHub Copilot CLI
    def test_copilot_shutdown_preferred_subtracts_cw_and_nulls_unverified_ttl(self):
        lines = [
            json.dumps({
                "type": "assistant.usage",
                "data": {
                    "apiCallId": "c1",
                    "model": "claude-opus-5.5",
                    "inputTokens": 32000,
                    "outputTokens": 1400,
                    "reasoningTokens": 600,
                    "cacheReadTokens": 28000,
                    "cacheWriteTokens": 3200,
                },
            }),
            json.dumps({
                "type": "session.shutdown",
                "data": {
                    "currentModel": "claude-opus-5.5",
                    "modelMetrics": {
                        "claude-opus-5.5": {
                            "usage": {
                                "inputTokens": 98500,
                                "outputTokens": 4200,
                                "cacheReadTokens": 84000,
                                "cacheWriteTokens": 12000,
                                "reasoningTokens": 1800,
                            }
                        }
                    },
                },
            }),
        ]
        out = parse_usage.parse_log("copilot", "\n".join(lines))
        self.assertEqual(out["harness"], "copilot-cli")
        self.assertEqual(out["model"], "claude-opus-5.5")
        self.assertEqual(
            out["usage"],
            {"input": 98500 - 84000 - 12000, "cache_read": 84000, "cache_write": None, "output": 4200},
        )
        self.assertTrue(any("12000" in n for n in out["notes"]))

    def test_copilot_last_shutdown_only_null_bucket_current_model_and_per_entry_math(self):
        lines_empty_last = [
            json.dumps({
                "type": "session.shutdown",
                "data": {
                    "currentModel": "gpt-6-astra",
                    "modelMetrics": {"gpt-6-astra": {"usage": {"inputTokens": 5000, "outputTokens": 300, "cacheReadTokens": 4000, "cacheWriteTokens": 0}}},
                },
            }),
            json.dumps({"type": "session.shutdown", "data": {"currentModel": "gpt-6-astra", "modelMetrics": {}}}),
        ]
        out_el = parse_usage.parse_log("copilot-cli", "\n".join(lines_empty_last))
        self.assertEqual(out_el["usage"], {"input": None, "cache_read": None, "cache_write": None, "output": None})

        lines_null_bucket = [
            json.dumps({
                "type": "session.shutdown",
                "data": {
                    "currentModel": "gpt-6-astra",
                    "modelMetrics": {
                        "gpt-6-astra": {"usage": {"inputTokens": 5000, "outputTokens": 300, "cacheReadTokens": 4000, "cacheWriteTokens": 0}},
                        "other-model": {"usage": None},
                    },
                },
            })
        ]
        out_nb = parse_usage.parse_log("copilot-cli", "\n".join(lines_null_bucket))
        self.assertEqual(out_nb["model"], "gpt-6-astra")
        self.assertIsNone(out_nb["usage"]["input"])

        lines_mixed = [
            json.dumps({
                "type": "assistant.usage",
                "data": {"apiCallId": "c1", "model": "gpt-6-astra", "inputTokens": 5000, "outputTokens": 300, "cacheReadTokens": 4000},
            }),
            json.dumps({
                "type": "assistant.usage",
                "data": {"apiCallId": "c2", "model": "claude-opus-5.5", "inputTokens": 5000, "outputTokens": 200, "cacheReadTokens": 3000},
            }),
        ]
        out_mix = parse_usage.parse_log("copilot-cli", "\n".join(lines_mixed))
        self.assertIsNone(out_mix["usage"]["input"])
        self.assertIsNone(out_mix["usage"]["cache_write"])
        self.assertEqual(out_mix["usage"]["cache_read"], 7000)
        self.assertEqual(out_mix["usage"]["output"], 500)

    # 11. Goose CLI
    def test_goose_json_banner_and_stream_json_verified_5m_write(self):
        doc = {
            "messages": [],
            "metadata": {
                "total_tokens": 64200,
                "input_tokens": 60000,
                "output_tokens": 4200,
                "cache_read_input_tokens": 48000,
                "cache_write_input_tokens": 9500,
            },
        }
        with_banner = "Starting Goose...\n" + json.dumps(doc, indent=2) + "\n"
        out = parse_usage.parse_log("goose", with_banner)
        self.assertEqual(out["harness"], "goose-cli")
        self.assertEqual(
            out["usage"],
            {"input": 60000 - 48000 - 9500, "cache_read": 48000, "cache_write": 9500, "output": 4200},
        )
        self.assertTrue(any("非 JSON" in n for n in out["notes"]))

        stream = "\n".join([
            json.dumps({"type": "message", "content": "working"}),
            json.dumps({
                "type": "complete",
                "input_tokens": 20000,
                "output_tokens": 1500,
                "cache_read_input_tokens": 15000,
            }),
        ])
        out2 = parse_usage.parse_log("goose-cli", stream, model_hint="gpt-5.6-luna")
        self.assertEqual(
            out2["usage"],
            {"input": 5000, "cache_read": 15000, "cache_write": 0, "output": 1500},
        )

        out3 = parse_usage.parse_log("goose-cli", stream, model_hint="claude-opus-5.5")
        self.assertIsNone(out3["usage"]["cache_write"])
        self.assertIsNone(out3["usage"]["input"])

        # >1 complete Goose export document in one log MUST raise ValueError
        with self.assertRaises(ValueError) as ctx_g:
            parse_usage.parse_log("goose-cli", json.dumps(doc) + "\n" + json.dumps(doc))
        self.assertIn("完整导出文档", str(ctx_g.exception))

    # 12. Kimi Code CLI
    def test_kimi_wire_jsonl_filters_prediction_and_nulls_unverified_positive_cw(self):
        lines = [
            json.dumps({"type": "step.end", "usage": {"inputOther": 99999, "output": 99999}}),
            json.dumps({
                "type": "usage.record",
                "usageScope": "prediction",
                "model": "k3",
                "usage": {"inputOther": 500, "output": 50, "inputCacheRead": 0, "inputCacheCreation": 0, "source": "remote"},
            }),
            json.dumps({
                "type": "usage.record",
                "usageScope": "session",
                "model": "k3",
                "usage": {"inputOther": 4200, "output": 1850, "inputCacheRead": 36800, "inputCacheCreation": 0, "source": "remote", "cacheReported": True},
            }),
            json.dumps({
                "type": "usage.record",
                "usageScope": "session",
                "model": "k3",
                "usage": {"inputOther": 1800, "output": 650, "inputCacheRead": 40000, "inputCacheCreation": 0, "source": "remote", "cacheReported": True},
            }),
        ]
        out = parse_usage.parse_log("kimi", "\n".join(lines))
        self.assertEqual(out["harness"], "kimi-code")
        self.assertEqual(out["model"], "k3")
        self.assertEqual(
            out["usage"],
            {"input": 6000, "cache_read": 76800, "cache_write": 0, "output": 2500},
        )

        pos_cw = json.dumps({
            "type": "usage.record",
            "usageScope": "session",
            "model": "claude-opus-5.5",
            "usage": {"inputOther": 1200, "output": 300, "inputCacheRead": 4000, "inputCacheCreation": 750, "source": "remote", "cacheReported": True},
        })
        out_cw = parse_usage.parse_log("kimi-code", pos_cw)
        self.assertEqual(out_cw["usage"], {"input": 1200, "cache_read": 4000, "cache_write": None, "output": 300})
        self.assertTrue(any("750" in n for n in out_cw["notes"]))

    def test_kimi_estimated_and_stdout_stream_rejection(self):
        est = json.dumps({
            "type": "usage.record",
            "usageScope": "session",
            "model": "k3",
            "usage": {"inputOther": 1000, "output": 500, "inputCacheRead": 0, "inputCacheCreation": 0, "source": "estimated"},
        })
        out = parse_usage.parse_log("kimi-code", est)
        self.assertEqual(
            out["usage"],
            {"input": None, "cache_read": None, "cache_write": None, "output": None},
        )
        self.assertTrue(any("estimated" in n for n in out["notes"]))

        stdout_stream = json.dumps({"role": "meta", "type": "session.resume_hint", "session_id": "ses_123"})
        with self.assertRaises(ValueError) as ctx:
            parse_usage.parse_log("kimi-code", stdout_stream)
        self.assertIn("wire.jsonl", str(ctx.exception))

    # 12b. MiniMax Code CLI (mcode)
    def test_mcode_stream_json_and_aliases(self):
        stream = "\n".join([
            json.dumps({"schemaVersion": 1, "sequence": 1, "runId": "exec_turn_1", "sessionId": "mvs_1", "turnId": "turn_1", "type": "exec.started"}),
            json.dumps({"schemaVersion": 1, "sequence": 2, "runId": "exec_turn_1", "sessionId": "mvs_1", "turnId": "turn_1", "type": "turn.completed", "usage": {"inputTokens": 29583, "outputTokens": 25329, "cacheReadTokens": 521728, "totalTokens": 576640}, "usageSource": "completed_responses", "usageIncomplete": False, "usageTotalIncludesCacheRead": True}),
            json.dumps({
                "schemaVersion": 1,
                "sequence": 3,
                "runId": "exec_turn_1",
                "sessionId": "mvs_1",
                "turnId": "turn_1",
                "type": "exec.completed",
                "result": {
                    "schemaVersion": 1,
                    "type": "exec.result",
                    "runId": "exec_turn_1",
                    "sessionId": "mvs_1",
                    "turnId": "turn_1",
                    "status": "succeeded",
                    "model": {"providerId": "minimax", "modelId": "MiniMax-M3.1-Flash", "providerKind": "minimax-managed"},
                    "usage": {
                        "inputTokens": 29583,
                        "outputTokens": 25329,
                        "cacheReadTokens": 521728,
                        "totalTokens": 576640,
                    },
                    "usageSource": "completed_responses",
                    "usageIncomplete": False,
                    "usageTotalIncludesCacheRead": True,
                    "durationMs": 285811,
                },
            }),
        ])
        for alias in ("mcode", "minimax-code", "mcode-cli"):
            out = parse_usage.parse_log(alias, stream)
            self.assertEqual(out["harness"], "mcode")
            self.assertEqual(out["model"], "minimax-m3.1-flash")
            self.assertEqual(
                out["usage"],
                {"input": 29583, "cache_read": 521728, "cache_write": 0, "output": 25329},
            )

    def test_mcode_json_result_edge_cases(self):
        # Single --output-format json exec.result with omitted cacheReadTokens proven 0 via totalTokens
        doc_zero_cr = json.dumps({
            "schemaVersion": 1,
            "type": "exec.result",
            "runId": "exec_turn_2",
            "sessionId": "mvs_2",
            "turnId": "turn_2",
            "status": "succeeded",
            "model": {"providerId": "minimax", "modelId": "DeepSeek-Flash"},
            "usage": {"inputTokens": 4200, "outputTokens": 1800, "reasoningTokens": 1200, "totalTokens": 6000},
            "usageSource": "completed_responses",
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
            "durationMs": 9500,
        })
        out_zero_cr = parse_usage.parse_log("mcode", doc_zero_cr)
        self.assertEqual(out_zero_cr["usage"], {"input": 4200, "cache_read": 0, "cache_write": 0, "output": 1800})
        self.assertTrue(any("reasoningTokens" in n for n in out_zero_cr["notes"]))

        # Anthropic BYOK positive cacheWriteTokens -> conservative null (raw count preserved in notes), input stays exclusive
        doc_anth_cw = json.dumps({
            "schemaVersion": 1,
            "type": "exec.result",
            "runId": "exec_turn_3",
            "sessionId": "mvs_3",
            "turnId": "turn_3",
            "status": "succeeded",
            "model": {"providerId": "anthropic", "modelId": "claude-opus-5.5"},
            "usage": {
                "inputTokens": 1200,
                "outputTokens": 900,
                "cacheReadTokens": 8000,
                "cacheWriteTokens": 3500,
                "totalTokens": 13600,
            },
            "usageSource": "completed_responses",
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
            "durationMs": 12000,
        })
        out_anth = parse_usage.parse_log("mcode", doc_anth_cw)
        self.assertEqual(out_anth["usage"], {"input": 1200, "cache_read": 8000, "cache_write": None, "output": 900})
        self.assertTrue(any("3500" in n for n in out_anth["notes"]))

        # Anthropic BYOK missing cacheWriteTokens -> cache_write=None (cannot assume 0)
        doc_anth_missing_cw = json.dumps({
            "schemaVersion": 1,
            "type": "exec.result",
            "runId": "exec_turn_3b",
            "sessionId": "mvs_3b",
            "turnId": "turn_3b",
            "status": "succeeded",
            "model": {"providerId": "anthropic", "modelId": "claude-opus-5.5"},
            "usage": {"inputTokens": 1200, "outputTokens": 900, "cacheReadTokens": 8000, "totalTokens": 10100},
            "usageSource": "completed_responses",
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
            "durationMs": 12000,
        })
        out_anth_m = parse_usage.parse_log("mcode", doc_anth_missing_cw)
        self.assertEqual(out_anth_m["usage"], {"input": 1200, "cache_read": 8000, "cache_write": None, "output": 900})

        # Timeout / usageIncomplete / unavailable -> all 4 fields null
        doc_timeout = json.dumps({
            "schemaVersion": 1,
            "type": "exec.result",
            "runId": "exec_turn_4",
            "sessionId": "mvs_4",
            "turnId": "turn_4",
            "status": "timeout",
            "model": {"providerId": "minimax", "modelId": "MiniMax-M3.1-Flash"},
            "usage": {"inputTokens": 62570, "outputTokens": 103666, "cacheReadTokens": 3528448, "totalTokens": 3694684},
            "usageSource": "completed_responses",
            "usageIncomplete": True,
            "usageTotalIncludesCacheRead": True,
            "durationMs": 1200029,
        })
        out_to = parse_usage.parse_log("mcode", doc_timeout)
        self.assertEqual(out_to["usage"], {"input": None, "cache_read": None, "cache_write": None, "output": None})

        doc_incomplete = json.dumps({
            "schemaVersion": 1,
            "type": "exec.result",
            "runId": "exec_turn_5",
            "sessionId": "mvs_5",
            "turnId": "turn_5",
            "status": "succeeded",
            "model": {"providerId": "minimax", "modelId": "MiniMax-M4"},
            "usage": {"inputTokens": 1000, "outputTokens": 500, "cacheReadTokens": 2000, "totalTokens": 3500},
            "usageSource": "analytics_fallback",
            "usageIncomplete": True,
            "usageTotalIncludesCacheRead": True,
            "durationMs": 5000,
        })
        out_inc = parse_usage.parse_log("mcode", doc_incomplete)
        self.assertEqual(out_inc["usage"], {"input": None, "cache_read": None, "cache_write": None, "output": None})
        self.assertTrue(any("usageIncomplete" in n for n in out_inc["notes"]))

        # totalTokens mismatch -> input=None; reasoningTokens > outputTokens -> output=None; advisor & replacement notes
        doc_mismatch = json.dumps({
            "schemaVersion": 1,
            "type": "exec.result",
            "runId": "exec_turn_6",
            "sessionId": "mvs_6",
            "turnId": "turn_6",
            "status": "succeeded",
            "model": {"providerId": "minimax", "modelId": "MiniMax-M4"},
            "modelReplacement": {"reason": "runtime_fallback"},
            "advisor": {"stepCount": 3, "toolCallCount": 1, "calls": [{"modelId": "other"}]},
            "usage": {"inputTokens": 5000, "outputTokens": 200, "reasoningTokens": 300, "cacheReadTokens": 4000, "totalTokens": 5200},
            "usageSource": "completed_responses",
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
            "durationMs": 4000,
        })
        out_mm = parse_usage.parse_log("mcode", doc_mismatch)
        self.assertIsNone(out_mm["usage"]["input"])
        self.assertIsNone(out_mm["usage"]["output"])
        self.assertTrue(any("modelReplacement" in n for n in out_mm["notes"]))
        self.assertTrue(any("Advisor" in n for n in out_mm["notes"]))

    def test_mcode_rejects_truncated_trailing_and_multi_run(self):
        # Truncated stream without exec.completed
        truncated = json.dumps({
            "schemaVersion": 1,
            "sequence": 1,
            "runId": "exec_turn_1",
            "sessionId": "mvs_1",
            "type": "turn.completed",
            "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
        })
        with self.assertRaises(ValueError):
            parse_usage.parse_log("mcode", truncated)

        # Trailing events after exec.completed
        trailing = "\n".join([
            json.dumps({
                "schemaVersion": 1,
                "runId": "exec_turn_1",
                "sessionId": "mvs_1",
                "type": "exec.completed",
                "result": {
                    "type": "exec.result",
                    "runId": "exec_turn_1",
                    "sessionId": "mvs_1",
                    "status": "succeeded",
                    "model": {"providerId": "minimax", "modelId": "MiniMax-M4"},
                    "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
                    "usageIncomplete": False,
                    "usageTotalIncludesCacheRead": True,
                },
            }),
            json.dumps({"schemaVersion": 1, "runId": "exec_turn_1", "sessionId": "mvs_1", "type": "turn.started"}),
        ])
        with self.assertRaises(ValueError):
            parse_usage.parse_log("mcode", trailing)

        # Multiple distinct runIds in same session
        multi_run = "\n".join([
            json.dumps({"schemaVersion": 1, "runId": "exec_turn_1", "sessionId": "mvs_1", "type": "exec.started"}),
            json.dumps({"schemaVersion": 1, "runId": "exec_turn_2", "sessionId": "mvs_1", "type": "exec.started"}),
        ])
        with self.assertRaises(ValueError) as ctx:
            parse_usage.parse_log("mcode", multi_run)
        self.assertIn("runId", str(ctx.exception))

        # Corrupted last exec.completed must NOT fall back to earlier exec.completed
        bad_last = "\n".join([
            json.dumps({
                "type": "exec.completed",
                "runId": "exec_turn_1",
                "sessionId": "mvs_1",
                "result": {
                    "type": "exec.result",
                    "status": "succeeded",
                    "model": "minimax/MiniMax-M4",
                    "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
                    "usageIncomplete": False,
                    "usageTotalIncludesCacheRead": True,
                },
            }),
            json.dumps({"type": "exec.completed", "runId": "exec_turn_1", "sessionId": "mvs_1", "result": None}),
        ])
        with self.assertRaises(ValueError):
            parse_usage.parse_log("mcode", bad_last)

        # Mixed format (direct exec.result + stream events) must be rejected
        mixed = "\n".join([
            json.dumps({"type": "exec.started", "runId": "exec_turn_1", "sessionId": "mvs_1"}),
            json.dumps({
                "type": "exec.result",
                "runId": "exec_turn_1",
                "sessionId": "mvs_1",
                "status": "succeeded",
                "model": "minimax/MiniMax-M4",
                "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
                "usageIncomplete": False,
                "usageTotalIncludesCacheRead": True,
            }),
        ])
        with self.assertRaises(ValueError):
            parse_usage.parse_log("mcode", mixed)

    def test_mcode_strict_status_advisor_counts_and_total_consistency(self):
        # Missing or non-string status -> all 4 null
        for bad_status in (None, True, 200):
            rec = {
                "type": "exec.result",
                "model": "minimax/MiniMax-M4",
                "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
                "usageIncomplete": False,
                "usageTotalIncludesCacheRead": True,
            }
            if bad_status is not None:
                rec["status"] = bad_status
            out = parse_usage.parse_log("mcode", json.dumps(rec))
            self.assertEqual(out["usage"], {"input": None, "cache_read": None, "cache_write": None, "output": None})

        # Advisor with only positive stepCount / toolCallCount (no calls/reviews detail) still warns
        adv_counts = json.dumps({
            "type": "exec.result",
            "status": "succeeded",
            "model": "minimax/MiniMax-M4",
            "advisor": {"stepCount": 2, "toolCallCount": 1},
            "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
        })
        out_adv = parse_usage.parse_log("mcode", adv_counts)
        self.assertTrue(any("Advisor" in n and "stepCount=2" in n for n in out_adv["notes"]))

        # Disabled / zero-activity advisor object must NOT emit a false-positive warning
        adv_off = json.dumps({
            "type": "exec.result",
            "status": "succeeded",
            "model": "minimax/MiniMax-M4",
            "advisor": {"enabled": False, "mode": "off", "stepCount": 0, "toolCallCount": 0, "calls": []},
            "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
        })
        out_adv_off = parse_usage.parse_log("mcode", adv_off)
        self.assertFalse(any("Advisor" in n for n in out_adv_off["notes"]))

        # Contradictory totalTokens rejected even when usageTotalIncludesCacheRead is False or omitted
        for flag in (False, None):
            rec = {
                "type": "exec.result",
                "status": "succeeded",
                "model": "minimax/MiniMax-M4",
                "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "cacheWriteTokens": 0, "totalTokens": 120},
                "usageIncomplete": False,
            }
            if flag is not None:
                rec["usageTotalIncludesCacheRead"] = flag
            out_bad = parse_usage.parse_log("mcode", json.dumps(rec))
            self.assertIsNone(out_bad["usage"]["input"])
            self.assertTrue(any("矛盾" in n for n in out_bad["notes"]))

    def test_mcode_p2_hardening_edges(self):
        # 1. Non-string event type raises ValueError (never TypeError)
        with self.assertRaises(ValueError):
            parse_usage.parse_log("mcode", json.dumps({"type": ["exec.result"]}))

        # 2. Concatenated runs without runId (exec.completed followed by exec.started) rejected
        concat_no_rid = "\n".join([
            json.dumps({"type": "exec.started"}),
            json.dumps({
                "type": "exec.completed",
                "result": {
                    "type": "exec.result",
                    "status": "succeeded",
                    "model": "minimax/MiniMax-M4",
                    "usage": {"inputTokens": 10, "outputTokens": 5, "cacheReadTokens": 0, "totalTokens": 15},
                },
            }),
            json.dumps({"type": "exec.started"}),
            json.dumps({
                "type": "exec.completed",
                "result": {
                    "type": "exec.result",
                    "status": "succeeded",
                    "model": "minimax/MiniMax-M4",
                    "usage": {"inputTokens": 20, "outputTokens": 5, "cacheReadTokens": 0, "totalTokens": 25},
                },
            }),
        ])
        with self.assertRaises(ValueError):
            parse_usage.parse_log("mcode", concat_no_rid)

        # 3. Duplicate terminal summaries preserve earlier advisor/modelReplacement audit warnings
        dup_audit = "\n".join([
            json.dumps({
                "type": "exec.completed",
                "runId": "r1",
                "result": {
                    "type": "exec.result",
                    "status": "succeeded",
                    "model": "minimax/MiniMax-M4",
                    "modelReplacement": {"reason": "fallback"},
                    "advisor": {"stepCount": 1},
                    "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
                    "usageIncomplete": False,
                    "usageTotalIncludesCacheRead": True,
                },
            }),
            json.dumps({
                "type": "exec.completed",
                "runId": "r1",
                "result": {
                    "type": "exec.result",
                    "status": "succeeded",
                    "model": "minimax/MiniMax-M4",
                    "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
                    "usageIncomplete": False,
                    "usageTotalIncludesCacheRead": True,
                },
            }),
        ])
        out_dup = parse_usage.parse_log("mcode", dup_audit)
        self.assertTrue(any("modelReplacement" in n for n in out_dup["notes"]))
        self.assertTrue(any("Advisor" in n for n in out_dup["notes"]))

        # 4. Non-boolean usageIncomplete -> all 4 null
        for bad_inc in ("true", 1, "false"):
            rec = json.dumps({
                "type": "exec.result",
                "status": "succeeded",
                "model": "minimax/MiniMax-M4",
                "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": 150},
                "usageIncomplete": bad_inc,
                "usageTotalIncludesCacheRead": True,
            })
            out_inc = parse_usage.parse_log("mcode", rec)
            self.assertEqual(out_inc["usage"], {"input": None, "cache_read": None, "cache_write": None, "output": None})

        # 5. Negative totalTokens -> input null (not silently skipped)
        neg_tot = json.dumps({
            "type": "exec.result",
            "status": "succeeded",
            "model": "minimax/MiniMax-M4",
            "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 0, "totalTokens": -1},
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
        })
        out_neg = parse_usage.parse_log("mcode", neg_tot)
        self.assertIsNone(out_neg["usage"]["input"])

        # 6. Reasoning > output must NOT allow cache_read=0 inference from totalTokens
        reas_gt = json.dumps({
            "type": "exec.result",
            "status": "succeeded",
            "model": "minimax/MiniMax-M4",
            "usage": {"inputTokens": 100, "outputTokens": 50, "reasoningTokens": 80, "totalTokens": 150},
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
        })
        out_r = parse_usage.parse_log("mcode", reas_gt)
        self.assertIsNone(out_r["usage"]["output"])
        self.assertIsNone(out_r["usage"]["cache_read"])
        self.assertIsNone(out_r["usage"]["input"])

        # 7. Partial-field lower bound exceeds totalTokens (missing cache_write on Anthropic) -> input null
        lb_exceed = json.dumps({
            "type": "exec.result",
            "status": "succeeded",
            "model": "anthropic/claude-opus-5.5",
            "usage": {"inputTokens": 100, "outputTokens": 50, "cacheReadTokens": 80, "totalTokens": 200},
            "usageIncomplete": False,
            "usageTotalIncludesCacheRead": True,
        })
        out_lb = parse_usage.parse_log("mcode", lb_exceed)
        self.assertIsNone(out_lb["usage"]["input"])
        self.assertIsNone(out_lb["usage"]["cache_write"])
        self.assertTrue(any("矛盾" in n for n in out_lb["notes"]))

    def test_kimi_24_turn_usage_records_and_nested_step_end(self):
        lines = [
            json.dumps({
                "type": "context.append_loop_event",
                "agentId": "main",
                "event": {
                    "type": "step.end",
                    "step": 1,
                    "usage": {"inputOther": 5579, "output": 151, "inputCacheRead": 7680, "inputCacheCreation": 0},
                },
            }),
            json.dumps({
                "type": "usage.record",
                "agentId": "main",
                "model": "kimi-code/k3.2-flash",
                "usage": {"inputOther": 5579, "output": 151, "inputCacheRead": 7680, "inputCacheCreation": 0},
                "usageScope": "turn",
            }),
            json.dumps({
                "type": "usage.record",
                "agentId": "main",
                "model": "kimi-code/k3.2-flash",
                "usage": {"inputOther": 8775, "output": 5969, "inputCacheRead": 13259, "inputCacheCreation": 0},
                "usageScope": "turn",
            }),
        ]
        out = parse_usage.parse_log("kimi-code", "\n".join(lines))
        self.assertEqual(out["harness"], "kimi-code")
        self.assertEqual(out["model"], "k3.2-flash")
        self.assertEqual(
            out["usage"],
            {"input": 14354, "cache_read": 20939, "cache_write": 0, "output": 6120},
        )

    # 13. Robustness: Unicode LS, post-JSON corruption, multi-session, ppm bounds, model regex
    def test_robustness_unicode_ls_post_json_corrupt_multisession_and_bounds(self):
        # U+2028 inside JSON string must NOT split JSONL line
        line_u2028 = (
            '{"type":"assistant","text":"line1\u2028line2"}\n'
            '{"type":"turn.completed","usage":{"input_tokens":3000,"cached_input_tokens":2000,"output_tokens":400}}\n'
        )
        out = parse_usage.parse_log("codex", line_u2028, model_hint="gpt-5.4")
        self.assertEqual(out["usage"], {"input": 1000, "cache_read": 2000, "cache_write": 0, "output": 400})

        # Truncated JSON line starting with '{' MUST raise ValueError
        truncated = (
            '{"type":"turn.completed","usage":{"input_tokens":3000,"cached_input_tokens":2000,"output_tokens":400}}\n'
            '{"type":"turn.completed","usage":{"input_tokens":1000\n'
        )
        with self.assertRaises(ValueError) as ctx:
            parse_usage.parse_log("codex", truncated, model_hint="gpt-5.4")
        self.assertIn("损坏或截断", str(ctx.exception))

        # Unparseable line AFTER structured records begin (missing leading '{' or stray BOM) MUST raise ValueError
        mid_corrupt = (
            '{"type":"turn.completed","usage":{"input_tokens":3000,"cached_input_tokens":2000,"output_tokens":400}}\n'
            '"type":"turn.completed","usage":{"input_tokens":1000}}\n'
        )
        with self.assertRaises(ValueError):
            parse_usage.parse_log("codex", mid_corrupt, model_hint="gpt-5.4")

        stray_bom = (
            '{"type":"turn.completed","usage":{"input_tokens":3000,"cached_input_tokens":2000,"output_tokens":400}}\n'
            '\ufeff{"type":"turn.completed","usage":{"input_tokens":1000,"cached_input_tokens":500,"output_tokens":100}}\n'
        )
        with self.assertRaises(ValueError):
            parse_usage.parse_log("codex", stray_bom, model_hint="gpt-5.4")

        # Multiple distinct session IDs in one log MUST raise ValueError
        multi_session = "\n".join([
            json.dumps({"type": "turn.completed", "session_id": "ses_a", "usage": {"input_tokens": 1000, "cached_input_tokens": 500, "output_tokens": 100}}),
            json.dumps({"type": "turn.completed", "session_id": "ses_b", "usage": {"input_tokens": 1000, "cached_input_tokens": 500, "output_tokens": 100}}),
        ])
        with self.assertRaises(ValueError) as ctx2:
            parse_usage.parse_log("codex", multi_session, model_hint="gpt-5.4")
        self.assertIn("多个不同会话", str(ctx2.exception))

        # ppm.py bounds: output == 0 MUST raise ValueError
        zero_out = json.dumps({
            "type": "result",
            "usage": {"input_tokens": 100, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0, "output_tokens": 0},
        })
        with self.assertRaises(ValueError) as ctx3:
            parse_usage.parse_log("claude-code", zero_out)
        self.assertIn("output=0", str(ctx3.exception))

        # ppm.py bounds: count >= 10**12 MUST raise ValueError
        huge_in = json.dumps({
            "type": "result",
            "usage": {"input_tokens": 10**12, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0, "output_tokens": 10},
        })
        with self.assertRaises(ValueError) as ctx4:
            parse_usage.parse_log("claude-code", huge_in)
        self.assertIn("10^12", str(ctx4.exception))

        # Non-dict elements inside JSON arrays MUST raise ValueError (not silently filtered)
        with self.assertRaises(ValueError):
            parse_usage.parse_log("qwen-code", json.dumps([123, {"type": "result", "usage": {"input_tokens": 10, "output_tokens": 5}}]))

        # Flat/nested 1h write exceeding total_cw -> both cache_write and raw_cw become None (input null on inclusive)
        exceed_1h = json.dumps({
            "type": "result",
            "usage": {
                "input_tokens": 10000,
                "cache_read_input_tokens": 6000,
                "cache_creation_input_tokens": 500,
                "cache_creation_1h_input_tokens": 900,
                "output_tokens": 300,
            },
        })
        out_ex1 = parse_usage.parse_log("qwen-code", exceed_1h, model_hint="claude-opus-5.5")
        self.assertIsNone(out_ex1["usage"]["cache_write"])
        self.assertIsNone(out_ex1["usage"]["input"])

        exceed_nested_1h = json.dumps({
            "type": "result",
            "usage": {
                "input_tokens": 10000,
                "cache_read_input_tokens": 6000,
                "cache_creation_input_tokens": 500,
                "cache_creation": {"ephemeral_1h_input_tokens": 900},
                "output_tokens": 300,
            },
        })
        out_ex2 = parse_usage.parse_log("qwen-code", exceed_nested_1h, model_hint="claude-opus-5.5")
        self.assertIsNone(out_ex2["usage"]["cache_write"])
        self.assertIsNone(out_ex2["usage"]["input"])

        # Boundary regex: studio3-pro must NOT match o3; openai/o3-mini MUST match
        self.assertFalse(parse_usage._is_no_cache_write_model("studio3-pro"))
        self.assertTrue(parse_usage._is_no_cache_write_model("openai/o3-mini"))
        self.assertTrue(parse_usage._is_no_cache_write_model("o3"))
        self.assertFalse(parse_usage._is_no_cache_write_model("anthropic/claude-opus-5.5"))

    def test_cli_list_stdin_utf16_and_error_handling(self):
        proc_list = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--list"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        for name in (
            "claude-code", "codex-cli", "gemini-cli", "agy-cli", "opencode", "devin-cli",
            "qwen-code", "factory-droid", "amp-cli", "copilot-cli", "goose-cli", "kimi-code", "mcode",
        ):
            self.assertIn(name, proc_list.stdout)

        # UTF-16LE BOM over binary stdin '-' with --model
        sample_utf16_bytes = (
            "non-json banner line\n"
            + json.dumps({
                "type": "turn.completed",
                "usage": {"input_tokens": 3000, "cached_input_tokens": 2000, "output_tokens": 400},
            })
            + "\n"
        ).encode("utf-16")
        proc_stdin = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--harness", "codex", "--model", "gpt-5.4", "-"],
            input=sample_utf16_bytes,
            capture_output=True,
            check=True,
        )
        parsed = json.loads(proc_stdin.stdout.decode("utf-8"))
        self.assertEqual(parsed["usage"], {"input": 1000, "cache_read": 2000, "cache_write": 0, "output": 400})
        self.assertTrue(any("非 JSON" in n for n in parsed["notes"]))

        with tempfile.TemporaryDirectory() as tmp:
            utf16_path = Path(tmp) / "utf16.json"
            utf16_path.write_bytes(
                json.dumps({
                    "type": "result",
                    "usage": {"input_tokens": 100, "cache_read_input_tokens": 200, "cache_creation_input_tokens": 0, "output_tokens": 50},
                }).encode("utf-16")
            )
            proc_file = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--harness", "claude-code", str(utf16_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=True,
            )
            self.assertEqual(json.loads(proc_file.stdout)["usage"]["input"], 100)

        proc_bad_harness = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--harness", "nonexistent-cli", "-"],
            input="{}",
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(proc_bad_harness.returncode, 0)
        self.assertIn("不支持的 harness", proc_bad_harness.stderr)

        proc_missing = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--harness", "codex", "no_such_file_12345.jsonl"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(proc_missing.returncode, 0)


if __name__ == "__main__":
    unittest.main()
