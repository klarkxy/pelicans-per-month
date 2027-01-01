# Qwen Code（`qwen-code`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `qwen-code` |
| 版本查看命令 | `qwen --version`（或 `qwen -v`，取纯版本号写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **原生支持 `setup: "clean"`**（`--safe-mode` 一键禁用全部本地定制，同时保留已登录凭据与 CLI 权限参数） |
| 推荐原始输出 | `--output-format json`（返回完整 JSON 数组，末尾 `result` 同时含 `stats.models` 与 `usage`，可获取思考 Token `thoughts`） |
| 凭据与登录态 | 支持 Coding Plan / OAuth 登录及 API Key（OpenAI / Anthropic / Gemini / DashScope）；`--safe-mode` 不破坏已保存的登录态 |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`（其下 `sandbox/` 已仅复制 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），切入 `sandbox/` 运行非交互会话，并将原始 JSON 输出保存到互不嵌套的 `logs/` 路径。

关键隔离参数说明（均来自 `QwenLM/qwen-code` 官方源码与 Headless 文档）：

- `--safe-mode`（等价环境变量 `QWEN_CODE_SAFE_MODE=true`）：禁用全部本地自定义——上下文规则文件（`QWEN.md` / `AGENTS.md`）、hooks、extensions、skills、本地配置的 MCP servers、自定义 subagents、权限规则、配置文件里的审批覆盖、memory、跨会话消息、LSP 与 sandbox 设置；CLI 显式传入的 `--approval-mode` / `--yolo` 仍生效。
- `--approval-mode yolo`（或 `--yolo` / `-y`，二者互斥勿混用）：在独立空沙箱内自动放行文件读写与本地 `acceptance.py` 自测命令。
- `--advisor off`：禁用原生 Advisor 辅助模型调用，确保单会话单模型。
- `--exclude-tools agent`：禁用子 Agent 工具委派，防止派生额外子代理。
- `--chat-recording false`：不向本机磁盘持久化会话记录。
- `--output-format json`（简写 `-o json`）：输出包含 `result.stats.models` 的完整 JSON 数组（推荐优先于 `stream-json`，便于完整采集 `thoughts` 推理 Token）。
- 通过标准输入重定向传入 `prompt.txt` 原文（非交互管道输入，避免命令行转义问题，也避开 `-p` 参数的弃用提示）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
RAW_LOG="$RUN_DIR/logs/qwen-raw.json"
mkdir -p "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  qwen \
    --safe-mode \
    --approval-mode yolo \
    --advisor off \
    --exclude-tools agent \
    --chat-recording false \
    --model "$PPM_MODEL" \
    --output-format json \
    < "$PPM_PROMPT" \
    > "$RAW_LOG"
)
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir  = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox = Join-Path $RunDir "sandbox"
$LogDir  = Join-Path $RunDir "logs"
$RawLog  = Join-Path $LogDir "qwen-raw.json"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

$PrevOutputEncoding = $OutputEncoding
$PrevConsoleEncoding = [Console]::OutputEncoding
$pushed = $false
try {
  $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
  $OutputEncoding = $utf8NoBom
  [Console]::OutputEncoding = $utf8NoBom
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  Get-Content -Raw -Encoding utf8 -LiteralPath $PpmPrompt |
    qwen `
      --safe-mode `
      --approval-mode yolo `
      --advisor off `
      --exclude-tools agent `
      --chat-recording false `
      --model $PpmModel `
      --output-format json `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  $OutputEncoding = $PrevOutputEncoding
  [Console]::OutputEncoding = $PrevConsoleEncoding
}
```

## 模型与思考档参数

- **模型**：`-m` / `--model <model>`。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：当前 Qwen Code 主命令未提供独立的顶层 `--effort` CLI 参数；推理强度默认由配置文件 `model.reasoningEffort`（`low` / `medium` / `high` 等）或模型默认行为决定（注意 Qwen OAuth 路线不应用 `model.generationConfig`）。`metadata.json` 的 `effort` 请按实际生效档位如实填写，未显式切换时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

`--output-format json` 输出一个 JSON 消息数组，最后一条 `type == "result"` 对象同时包含 `stats`（来自 `SessionMetrics`）与 `usage`（来自 `computeUsageFromMetrics`）：

```json
[
  {
    "type": "system",
    "subtype": "session_start",
    "session_id": "...",
    "model": "qwen3.8-max"
  },
  {
    "type": "result",
    "subtype": "success",
    "is_error": false,
    "terminal_reason": "completed",
    "duration_ms": 42150,
    "duration_api_ms": 36900,
    "num_turns": 5,
    "result": "...",
    "usage": {
      "input_tokens": 68400,
      "output_tokens": 3120,
      "cache_read_input_tokens": 51200,
      "total_tokens": 74980
    },
    "stats": {
      "models": {
        "qwen3.8-max": {
          "tokens": {
            "prompt": 68400,
            "candidates": 3120,
            "thoughts": 3460,
            "cached": 51200,
            "total": 74980
          }
        }
      }
    }
  }
]
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

**重要源码核实**：在 `QwenLM/qwen-code` 的 `computeUsageFromMetrics()` 中，`result.usage.output_tokens` **仅汇总 `candidates` 而漏掉了 `thoughts` 推理 Token**，且 `result.usage.input_tokens` **已包含 `cache_read_input_tokens`**。因此必须优先读取 `result.stats.models.<model>.tokens`！

| PPM 字段 | 原始字段来源（优先 `result.stats.models`） | 处理规则 |
| --- | --- | --- |
| `input` | `sum(tokens.prompt) - sum(tokens.cached)` | `prompt`（及 `result.usage.input_tokens`）是完整输入总量，**必须扣除 `cached`**；若走 Anthropic 协议且存在未拆分的缓存写，`prompt` 同时折叠了缓存写，无法分离时填 `null` |
| `cache_read` | `sum(tokens.cached)`（回退 `result.usage.cache_read_input_tokens`） | 直接取值；若使用 Qwen OAuth 等不返回缓存读计数的路线导致该字段缺失，未知项填 `null` |
| `cache_write` | 协议相关 | Qwen / OpenAI / Gemini 等无独立付费缓存写渠道填 `0`；若经由 Anthropic 协议且有缓存写或缺少 5 分钟写明细，默认置 `null`（原始写总量记入 `notes`） |
| `output` | `sum(tokens.candidates) + sum(tokens.thoughts)` | **必须把 `thoughts` 计入输出**；若日志仅来自 `--output-format stream-json`（无 `stats.models`，仅剩 `result.usage`），因无法证明 `thoughts == 0`，`parse_usage.py` 会将 `output` 置为 `null`（请务必使用 `--output-format json`） |

去重与多模型说明：

1. 仅读取最后一条 `type == "result"` 的 `stats.models`（或回退读取 `result.usage`），**切勿**再把数组里前面每条 `type == "assistant"` 的 `message.usage` 叠加进去。
2. 若 `stats.models` 中出现多个不同模型，请检查是否意外触发了 `--fallback-model` 或未关闭 `--advisor off`；单次挑战全程应固定同一模型。

### 使用 `parse_usage.py` 解析示例

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness qwen-code "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness qwen-code $RawLog
```

## 官方文档与注意事项

- 官方仓库：[QwenLM/qwen-code](https://github.com/QwenLM/qwen-code)
- Headless 文档：[Headless Mode](https://qwenlm.github.io/qwen-code-docs/en/users/features/headless)
- 配置参考：[Settings](https://qwenlm.github.io/qwen-code-docs/en/users/configuration/settings)
- 排障与 `--safe-mode` 说明：[Troubleshooting](https://qwenlm.github.io/qwen-code-docs/en/users/support/troubleshooting)
- **不要全局导出 `QWEN_CODE_SAFE_MODE=true`**：官方排障文档提醒，导出该环境变量会被子进程与后台 `qwen serve` 守护进程继承；推荐直接对单次命令传 `--safe-mode` 参数。
- **区分 `--safe-mode` 与 `--bare`**：`--bare` 会跳过启动自动发现，更适合纯显式参数场景；日常保留登录态并隔离定制优先使用 `--safe-mode`。
- **缓存可见性**：官方文档注明部分认证路线（如纯 OAuth 通道）可能不返回缓存命中统计；若原始日志未上报缓存字段，对应栏位必须填 `null`，不可猜填 `0`。
- **计时边界**：不要用 `result.duration_api_ms` 替代 `metadata.json` 的 `duration_ms`；应以本地单调时钟记录整次会话的端到端毫秒数。
