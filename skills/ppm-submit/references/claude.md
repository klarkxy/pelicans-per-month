# Claude Code（`claude-code`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `claude-code` |
| 版本查看命令 | `claude --version`（取纯版本号写入 `metadata.json` 的 `version`，例如 `2.1.355`） |
| 纯净隔离等级 | **原生支持 `setup: "clean"`**（`--safe-mode` 关闭用户定制并完整保留订阅登录态） |
| 推荐原始输出 | `--output-format json`（单条最终 JSON，或 `--output-format stream-json --verbose`） |
| 凭据与登录态 | `--safe-mode` 完整保留 OAuth / Keychain 订阅登录与 API Key，**切勿**对订阅账号误用 `--bare` |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步创建的独立临时目录 `$RUN_DIR`（Windows 为 `$RunDir`，内含 `sandbox/` 与 `logs/` 子目录，位于 Git 仓库外部；`sandbox/` 仅放入 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），并将原始 JSON 输出保存到 `logs/` 目录下。

关键隔离参数说明：

- `--safe-mode`：关闭 `CLAUDE.md`、个人 skills、已安装第三方 plugins、hooks、MCP servers、自定义 commands / agents、output styles 与 workflows，同时保留正常认证与内置工具。
- `--strict-mcp-config`：不传 `--mcp-config` 时忽略全部外部 MCP 配置。
- `--disable-slash-commands`：关闭斜杠命令与技能展开。
- `--no-session-persistence`：不将会话持久化到本机磁盘（仅 `-p` 模式可用）。
- `--no-chrome`：显式关闭浏览器扩展连接。
- `--disallowedTools Agent`：禁用内置子 Agent 委派，确保单会话单模型直接作画。
- `--permission-mode bypassPermissions`：在独立空沙箱内自动放行文件读写与本地 `acceptance.py` 自测命令（如需更收敛的权限边界，可改为 `--permission-mode dontAsk --allowedTools "Read,Write,Edit,Bash,Glob,Grep"`）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
ppm_effort_args=()
if [ -n "${PPM_EFFORT:-}" ]; then ppm_effort_args=(--effort "$PPM_EFFORT"); fi
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
RAW_LOG="$RUN_DIR/logs/claude-raw.json"
mkdir -p "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  claude -p \
    --safe-mode \
    --strict-mcp-config \
    --disable-slash-commands \
    --no-session-persistence \
    --no-chrome \
    --disallowedTools Agent \
    --permission-mode bypassPermissions \
    --model "$PPM_MODEL" \
    "${ppm_effort_args[@]}" \
    --output-format json \
    < "$PPM_PROMPT" \
    > "$RAW_LOG"
)
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
$PpmEffortArgs = @()
if ($PpmEffort) { $PpmEffortArgs = @("--effort", $PpmEffort) }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir  = (Resolve-Path -LiteralPath $RunDir).Path
$Sandbox = Join-Path $RunDir "sandbox"
$LogsDir = Join-Path $RunDir "logs"
$RawLog  = Join-Path $LogsDir "claude-raw.json"
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

$pushed            = $false
$prevOutEnc        = $OutputEncoding
$prevConsoleOutEnc = [Console]::OutputEncoding
try {
  $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
  $OutputEncoding = $utf8NoBom
  [Console]::OutputEncoding = $utf8NoBom
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  Get-Content -LiteralPath $PpmPrompt -Raw -Encoding utf8 |
    claude -p `
      --safe-mode `
      --strict-mcp-config `
      --disable-slash-commands `
      --no-session-persistence `
      --no-chrome `
      --disallowedTools Agent `
      --permission-mode bypassPermissions `
      --model $PpmModel `
      @PpmEffortArgs `
      --output-format json `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  $OutputEncoding = $prevOutEnc
  [Console]::OutputEncoding = $prevConsoleOutEnc
}
```

## 模型与思考档参数

- **模型**：`--model <model>`，支持完整模型名或别名（如 `opus`、`sonnet`）。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：`--effort <level>`，支持 `low`、`medium`、`high`、`xhigh`、`max`（具体可用档位以所选模型为准）。将其对应值如实写入 `metadata.json` 的 `effort`；模型不支持思考档时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

`--output-format json` 会在会话结束时输出单个 `type: "result"` 的 JSON 对象（`--output-format stream-json --verbose` 的最后一条事件结构相同）：

```json
{
  "type": "result",
  "subtype": "success",
  "duration_ms": 58420,
  "duration_api_ms": 51200,
  "num_turns": 6,
  "total_cost_usd": 0.42,
  "usage": {
    "input_tokens": 1240,
    "cache_creation_input_tokens": 18500,
    "cache_read_input_tokens": 94200,
    "output_tokens": 6850,
    "cache_creation": {
      "ephemeral_5m_input_tokens": 18500,
      "ephemeral_1h_input_tokens": 0
    }
  },
  "modelUsage": {
    "claude-opus-4-6": {
      "inputTokens": 1240,
      "outputTokens": 6850,
      "cacheReadInputTokens": 94200,
      "cacheCreationInputTokens": 18500
    }
  }
}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

| PPM 字段 | 原始字段来源 | 处理规则 |
| --- | --- | --- |
| `input` | `result.usage.input_tokens`（或单模型 `modelUsage.<model>.inputTokens`） | Anthropic 原生口径已排除缓存读与缓存写，**直接取值，不要扣减** |
| `cache_read` | `result.usage.cache_read_input_tokens`（或 `modelUsage.<model>.cacheReadInputTokens`） | 直接取值 |
| `cache_write` | `result.usage.cache_creation.ephemeral_5m_input_tokens` / `cache_creation_input_tokens` | **仅当显式细分证实为纯 5 分钟写**（`ephemeral_1h_input_tokens == 0` 且 `ephemeral_5m_input_tokens` 与总写量一致）或显式为 `0` 时输出数值；若 `ephemeral_1h_input_tokens > 0`、`cacheCreation1hInputTokens > 0`、缺少 5m/1h 细分而 `cache_creation_input_tokens > 0` 或两者数值冲突，`parse_usage.py` 一律输出 `null` 并在 `notes` 保留原始写量 |
| `output` | `result.usage.output_tokens`（或 `modelUsage.<model>.outputTokens`） | Anthropic `output_tokens` **已包含** extended thinking 推理 token，**不要重复相加** |

多轮与流式去重规则：

1. 使用 `--output-format stream-json --verbose` 时，**只取最后一条 `type == "result"` 事件**；切勿将流中所有 `type == "assistant"` 块直接相加（同一 `message.id` 会因流式更新反复出现，直接相加会严重重复计数）。
2. 当 `modelUsage` 包含多个不同模型（例如内部辅助模型参与了压缩或标题生成）时，应核对各模型分桶与 `result.usage` 是否一致，并在 PR 的 `Usage` 行说明；单次挑战全程应固定同一主模型。
3. 若会话触发了 Anthropic 1 小时缓存写（`ephemeral_1h_input_tokens > 0`）或日志缺失 5m 细分证明，按 `docs/SPEC.md` `cache_write` 记 `null`（仅进入展览馆，避免按 5 分钟费率误算）。

### 使用 `parse_usage.py` 解析示例

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness claude-code "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness claude-code $RawLog
```

## 注意事项与常见坑

- **不要对订阅账号使用 `--bare`**：`--bare` 会跳过 OAuth 与 Keychain 读取，仅接受 `ANTHROPIC_API_KEY` 或 `apiKeyHelper`，导致 Pro / Max 订阅直接报未登录；订阅和 API Key 场景均应优先使用 `--safe-mode`。
- **企业管理策略例外**：`claude --help` 说明管理员下发的策略（admin-managed policy settings）与托管插件 hooks 在 `--safe-mode` 下仍会生效；若宿主机存在会注入额外提示或外部工具的企业策略，请将 `metadata.json` 中的 `setup` 如实填为 `"custom"`。
- **沙箱边界**：不要在已有 Git 仓库目录或含 `CLAUDE.md` 的父目录下启动；始终切入本次新建的独立临时空沙箱目录。
- **计时边界**：不要把 `--output-format json` 里的 `duration_api_ms` 当作 `duration_ms`；`docs/SPEC.md` 要求 `duration_ms` 为本地单调时钟记录的端到端作画耗时（含本地自测与工具执行）。
