# Amp CLI（`amp-cli`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `amp-cli` |
| 版本查看命令 | `amp version`（取纯版本号写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **条件纯净 / 需人工确认**（`AMP_IGNORE_GUIDANCE_FILES='*'` 与 `--settings-file` 可屏蔽本地 `AGENTS.md`、MCP、Claude/全局 `.agents` skills 与指定工具，但 `~/.config/amp/skills/`、`~/.config/amp/plugins/` 以及网页端 Settings 的 Global `AGENTS.md` / Global Plugins 无一键 CLI 禁用开关；确认这些位置均为空后才标 `"clean"`，否则标 `"custom"`） |
| 推荐原始输出 | `amp -x --stream-json`（Claude Code 兼容 JSONL，含精确 `cache_creation.ephemeral_5m_input_tokens` 与 `ephemeral_1h_input_tokens` 拆分） |
| 凭据与登录态 | 本地支持 `amp login` 保存的账号态；非交互/CI 环境支持 `AMP_API_KEY`（需使用 Settings 中以 `sgamp_` 开头的长期 Access Token） |

## 纯净/非交互启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`（其下 `sandbox/` 已仅复制 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），并在同级 `config/` 中写入临时设置文件，拒绝全部 MCP server、关闭跨工具全局 skills 扫描，并禁用 `Task` 子代理与 `painter` 生图工具（守住不调用外挂生图/外部模型红线）：

```json
{
  "amp.dangerouslyAllowAll": true,
  "amp.mcpPermissions": [
    { "matches": { "command": "*" }, "action": "reject" },
    { "matches": { "url": "*" }, "action": "reject" }
  ],
  "amp.skills.disableClaudeCodeSkills": true,
  "amp.skills.disableGlobalAgentsSkills": true,
  "amp.tools.disable": ["Task", "painter"],
  "amp.updates.mode": "disabled"
}
```

关键参数与环境变量说明（均来自 `ampcode.com/docs` 官方文档）：

- `-x` / `--execute`：本地一次性非交互执行模式，完成后打印结果并退出（切勿用 `-ox`，`-ox` 会把任务发往云端 Orb 沙箱）。
- `--stream-json`：仅与 `-x` / `--execute` 配合使用，按行输出 JSON 事件流（含每轮 `assistant.message.usage` 与结束 `result` 事件）。
- `--settings-file <path>`：指向本次专用的用户设置文件，替代默认 `~/.config/amp/settings.json`。
- `AMP_IGNORE_GUIDANCE_FILES='*'`：官方环境变量，彻底忽略所有自动加载的 `AGENTS.md` / `AGENT.md` / `CLAUDE.md` 指导文件。
- `AMP_SKIP_UPDATE_CHECK=1`：跳过 CLI 自动更新检查。
- `--model <provider/name>` 与 `--effort <level>`：显式固定底层模型与思考强度（在 `-x` 模式下传 `--effort` 时必须同时传 `--model`）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
ppm_effort_args=()
if [ -n "${PPM_EFFORT:-}" ]; then ppm_effort_args=(--effort "$PPM_EFFORT"); fi
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
CLEAN_CFG="$RUN_DIR/config/amp-settings.json"
RAW_LOG="$RUN_DIR/logs/amp-raw.jsonl"
mkdir -p "$RUN_DIR/config" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

cat > "$CLEAN_CFG" <<'EOF'
{
  "amp.dangerouslyAllowAll": true,
  "amp.mcpPermissions": [
    { "matches": { "command": "*" }, "action": "reject" },
    { "matches": { "url": "*" }, "action": "reject" }
  ],
  "amp.skills.disableClaudeCodeSkills": true,
  "amp.skills.disableGlobalAgentsSkills": true,
  "amp.tools.disable": ["Task", "painter"],
  "amp.updates.mode": "disabled"
}
EOF

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  AMP_IGNORE_GUIDANCE_FILES='*' \
  AMP_SKIP_UPDATE_CHECK=1 \
  amp -x \
    --settings-file "$CLEAN_CFG" \
    --model "$PPM_MODEL" \
    "${ppm_effort_args[@]}" \
    --stream-json \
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
$RunDir   = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox  = Join-Path $RunDir "sandbox"
$CfgDir   = Join-Path $RunDir "config"
$LogDir   = Join-Path $RunDir "logs"
$CleanCfg = Join-Path $CfgDir "amp-settings.json"
$RawLog   = Join-Path $LogDir "amp-raw.jsonl"
New-Item -ItemType Directory -Force -Path $CfgDir, $LogDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

@'
{
  "amp.dangerouslyAllowAll": true,
  "amp.mcpPermissions": [
    { "matches": { "command": "*" }, "action": "reject" },
    { "matches": { "url": "*" }, "action": "reject" }
  ],
  "amp.skills.disableClaudeCodeSkills": true,
  "amp.skills.disableGlobalAgentsSkills": true,
  "amp.tools.disable": ["Task", "painter"],
  "amp.updates.mode": "disabled"
}
'@ | Out-File -LiteralPath $CleanCfg -Encoding utf8

$Overrides = @{
  AMP_IGNORE_GUIDANCE_FILES = "*"
  AMP_SKIP_UPDATE_CHECK     = "1"
}
$PrevEnv = @{}
foreach ($k in $Overrides.Keys) {
  $PrevEnv[$k] = [Environment]::GetEnvironmentVariable($k, "Process")
}
$PrevOutputEncoding = $OutputEncoding
$PrevConsoleEncoding = [Console]::OutputEncoding
$pushed = $false
try {
  foreach ($k in $Overrides.Keys) {
    [Environment]::SetEnvironmentVariable($k, $Overrides[$k], "Process")
  }
  $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
  $OutputEncoding = $utf8NoBom
  [Console]::OutputEncoding = $utf8NoBom
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  Get-Content -Raw -Encoding utf8 -LiteralPath $PpmPrompt |
    amp -x `
      --settings-file $CleanCfg `
      --model $PpmModel `
      @PpmEffortArgs `
      --stream-json `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  $OutputEncoding = $PrevOutputEncoding
  [Console]::OutputEncoding = $PrevConsoleEncoding
  foreach ($k in $PrevEnv.Keys) {
    [Environment]::SetEnvironmentVariable($k, $PrevEnv[$k], "Process")
  }
}
```

## 模型与思考档参数

- **模型**：`--model <provider/name>`（例如 `openai/gpt-6-astra`、`anthropic/claude-opus-5-5`；`--mode` 也接受同样模型 ID）。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：`--effort <level>`（如 `medium`、`high`、`xhigh` 等，仅接受所选模型支持的档位；在 `-x` 模式下必须与 `--model` 同传）。未指定时按模型默认档位运行，如实写入 `metadata.json` 的 `effort`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

`amp -x --stream-json` 按行输出 JSON 事件：开头为 `type: "system"`（`subtype: "init"`），中间每轮模型回复为 `type: "assistant"`（携带 `message.usage`），末尾为 `type: "result"`（官方 TypeScript Schema 中 `result.usage` 为可选字段；部分版本示例仅在每条 `assistant` 消息中输出 `message.usage`）：

```json
{"type":"assistant","message":{"type":"message","role":"assistant","content":[{"type":"text","text":"..."}],"stop_reason":"end_turn","usage":{"input_tokens":7,"cache_creation_input_tokens":133,"cache_read_input_tokens":13150,"cache_creation":{"ephemeral_5m_input_tokens":133,"ephemeral_1h_input_tokens":0},"output_tokens":99,"max_tokens":968000,"service_tier":"standard"}},"parent_tool_use_id":null,"session_id":"T-..."}
{"type":"result","subtype":"success","duration_ms":7363,"is_error":false,"num_turns":2,"result":"...","session_id":"T-..."}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

| PPM 字段 | 原始字段来源 | 处理规则 |
| --- | --- | --- |
| `input` | `usage.input_tokens` | 官方多轮示例明确显示为 Anthropic 互斥口径（**不含**缓存读与缓存写），**直接取值，不要扣减** |
| `cache_read` | `usage.cache_read_input_tokens` | 直接取值（显式 `0` 记 `0`，缺失时按未知记 `null`） |
| `cache_write` | `usage.cache_creation.ephemeral_5m_input_tokens` / `usage.cache_creation_input_tokens` | **仅允许明确核实的 5 分钟缓存写**：若检测到 `ephemeral_1h_input_tokens > 0`，或正数 `cache_creation_input_tokens` 缺少 `cache_creation` 5 分钟明细（或与 `ephemeral_5m_input_tokens` 冲突），`parse_usage.py` 默认置为 `null` 并在 `notes` 保留原始写总量；显式 `0` 记 `0` |
| `output` | `usage.output_tokens` | 直接取值（已含思考输出） |

多轮累加与去重规则：

1. 若末尾 `type == "result"` 事件携带了 `usage`（汇总口径），**只取该 `result.usage`**，不要再把前面 `assistant` 事件累加进去。
2. 若末尾 `type == "result"` 未携带 `usage`（如官方多轮示例所示），则对每条 `type == "assistant"` 按 `message.id` 先去重再累加 `message.usage`（若任一条 `assistant` 缺失 `message.usage`，缺失项记 `null` 并提示）。

### 使用 `parse_usage.py` 解析示例

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness amp-cli "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness amp-cli $RawLog
```

## 官方文档与注意事项

- CLI 入门与版本：[Amp CLI Getting Started](https://ampcode.com/docs/cli)
- Execute Mode 文档：[Execute Mode](https://ampcode.com/docs/cli/execute-mode)
- Streaming JSON Schema：[Streaming JSON](https://ampcode.com/docs/cli/streaming-json)
- 设置项参考：[CLI Configuration](https://ampcode.com/docs/cli/settings)
- 模型与思考档：[Model Selector](https://ampcode.com/docs/model-selector)
- 忽略 `AGENTS.md`：[AGENTS.md](https://ampcode.com/docs/customize/agents-md)
- **务必禁用 `painter` 与 `Task`**：Amp 默认工具集可能含 `painter`（外部生图模型）与 `Task`（可能调用不同模型或后台子代理），在临时设置文件中禁用 `["Task", "painter"]` 可避免触碰公平红线。
- **诚实标注 `setup`**：运行前请检查 `~/.config/amp/skills/`、`~/.config/amp/plugins/` 以及网页端 Settings 中的个人/团队 Global `AGENTS.md` 与 Global Plugins；如有任何未关闭的全局指令、插件或企业 Managed Settings，请如实填 `"setup": "custom"`。
- **单次会话不要切模型**：Amp 支持线程中途切换模型，但 PPM 要求单次挑战全程固定同一底层模型。
