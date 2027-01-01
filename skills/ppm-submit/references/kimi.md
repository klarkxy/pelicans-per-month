# Kimi Code CLI（`kimi-code`）纯净运行配方

> **仓库说明**：Moonshot AI 已归档早期 Python 版 `MoonshotAI/kimi-cli`，当前官方主力版本为 **Kimi Code CLI**（[MoonshotAI/kimi-code](https://github.com/MoonshotAI/kimi-code)，命令行入口仍为 `kimi`）。本配方已基于 `kimi-code 2.4.1` 实测与官方文档核实。

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `kimi-code` |
| 版本查看命令 | `kimi --version`（或 `kimi -V`，取纯版本号写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **条件纯净 `setup: "clean"`**（`KIMI_CODE_HOME` 可隔离 `config.toml`、`AGENTS.md`、`mcp.json`、`skills/`、`plugins/`、`sessions/`，搭配 `--skills-dir <空目录>` 替换全部自动发现的用户/项目/`~/.agents/skills/` 技能目录，并配合 `KIMI_CODE_BUILTIN_PRODUCT_SKILLS=0` 关闭内置产品技能；**但**切走 `KIMI_CODE_HOME` 会同时切走 OAuth `credentials/`，且 OS 主目录下的 `~/.agents/AGENTS.md` 仍需确认不存在；未完整隔离时如实标 `"custom"`） |
| 推荐原始输出 | **`kimi -p "<prompt>" --output-format stream-json` 的 stdout 不含 Token 用量**（仅在末行输出 `session.resume_hint` 给出 `session_id`）；真实精确四栏 Token 保存在 `$KIMI_CODE_HOME/sessions/<workspaceId>/<sessionId>/agents/main/wire.jsonl` |
| 凭据与登录态 | 支持 OAuth（`kimi login`，保存在 `$KIMI_CODE_HOME/credentials/`）或 `KIMI_MODEL_*` 环境变量（纯 API Key 临时模型，不写配置文件） |

## 纯净/非交互启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`，在其下使用互不嵌套的目录：
1. `sandbox/`：已仅复制 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`；
2. `empty-skills/`：空目录（传给 `--skills-dir`，用于彻底替换自动发现的用户、项目与 `~/.agents/skills/` 技能目录，并覆盖 `merge_all_available_skills`）；
3. `kimi-home/`：独立 `KIMI_CODE_HOME` 目录（或经核查满足纯净条件的默认 `~/.kimi-code`）：
   - **订阅 / OAuth 登录（独立目录）**：先在 `$RUN_DIR/kimi-home` 执行一次 `KIMI_CODE_HOME="$RUN_DIR/kimi-home" kimi login`（不安装任何插件、MCP、hooks、`[secondary_model]` 或 `AGENTS.md`）；
   - **订阅 / OAuth 登录（复用已登录默认目录）**：若默认 `~/.kimi-code` 已完成登录且经核查 `mcp.json` 为空（`{"mcpServers": {}}`）、无 `AGENTS.md`、`plugins/`、`hooks` 与 `[secondary_model]`，可直接在运行示例前显式指定 `KIMI_HOME="$HOME/.kimi-code"`（PowerShell：`$KimiHome = Join-Path $HOME ".kimi-code"`），让启动与会话日志检索统一指向该目录（避免复制 OAuth 刷新凭据到临时目录），同时继续用 `--skills-dir <空目录>` 屏蔽全部用户与项目技能；
   - **API Key 模式**：无需提前登录，直接使用 `$RUN_DIR/kimi-home` 并通过 `KIMI_MODEL_NAME`、`KIMI_MODEL_API_KEY`（及可选 `KIMI_MODEL_BASE_URL`、`KIMI_MODEL_PROVIDER_TYPE`、`KIMI_MODEL_THINKING_EFFORT`）在内存中注入临时 Provider；
4. `logs/`：保存 stdout JSONL。

关键参数与环境变量说明（已基于 `kimi-code 2.4.1` 实测核实）：

- `-p, --prompt <prompt>`：非交互单次执行，**直接接收提示词文本参数（`kimi-code 2.4.1` 无 `--file` 参数）**，请先将 `sandbox/prompt.txt` 原样读入变量后再传给 `-p`。**注意参数冲突规则**：`-p` **严禁**与 `--yolo`、`--auto` 或 `--plan` 同时传入（会直接报错退出；`-p` 模式本身已默认按 `auto` 权限放行常规文件与 Shell 操作）。
- `--output-format stream-json`：仅与 `-p` 同用，按行输出 JSONL，并在结束行输出 `{"role":"meta","type":"session.resume_hint","session_id":"..."}`，便于脚本精确定位会话的 `wire.jsonl`。
- `--skills-dir <empty_skills_dir>`：本次启动**替换**所有自动发现的技能目录（包括 `~/.kimi-code/skills/`、`~/.agents/skills/` 及项目技能目录）。
- `KIMI_CODE_BUILTIN_PRODUCT_SKILLS=0`、`KIMI_DISABLE_TELEMETRY=1`、`KIMI_CODE_NO_AUTO_UPDATE=1`、`KIMI_CODE_TRUST_WORKSPACE=1`：关闭内置产品说明技能、遥测、自动更新检查，并为当前进程临时信任空沙箱目录。
- **MCP 与单模型/单代理隔离核查**：`kimi-code 2.4.1` 无单独禁用内置 `Agent`/`AgentSwarm` 工具名的环境变量，但在配置层确保 `$KIMI_CODE_HOME/mcp.json` 为空、无自定义插件/hooks，且 `config.toml` 未配置 `[secondary_model]`（无外挂子代理模型池），即可在启动前杜绝外部 MCP 与外部模型调用；跑完后须核查 `wire.jsonl` 的 `profile.bind`（`agentsMdPaths: []`、无 User/Project/Extra 技能）、`tool.call`（0 次 `mcp__*` / `Agent` / `AgentSwarm` / 越界读取），以及 `sessions/<workspaceId>/<sessionId>/agents/` 下仅存在 `main/` 目录（若出现 `agent-*` 子代理目录，单看 `agents/main/wire.jsonl` 会遗漏子代理用量，不得作为完整计量提交）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
# 默认使用独立隔离目录；若复用经核查纯净的默认目录，请预先 export KIMI_HOME="$HOME/.kimi-code"
KIMI_HOME="${KIMI_HOME:-$RUN_DIR/kimi-home}"
EMPTY_SKILLS="$RUN_DIR/empty-skills"
STDOUT_LOG="$RUN_DIR/logs/kimi-stdout.jsonl"
mkdir -p "$KIMI_HOME" "$EMPTY_SKILLS" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done
PROMPT_TEXT="$(cat "$PPM_PROMPT"; printf x)" || exit 1
PROMPT_TEXT="${PROMPT_TEXT%x}"

# 若使用 OAuth 订阅，先一次性登录该纯净目录：
# KIMI_CODE_HOME="$KIMI_HOME" kimi login

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  unset KIMI_MODEL_THINKING_EFFORT
  if [ -n "${PPM_EFFORT:-}" ]; then export KIMI_MODEL_THINKING_EFFORT="$PPM_EFFORT"; fi
  KIMI_CODE_HOME="$KIMI_HOME" \
  KIMI_CODE_BUILTIN_PRODUCT_SKILLS=0 \
  KIMI_DISABLE_TELEMETRY=1 \
  KIMI_CODE_NO_AUTO_UPDATE=1 \
  KIMI_CODE_TRUST_WORKSPACE=1 \
  kimi -p "$PROMPT_TEXT" \
    --model "$PPM_MODEL" \
    --skills-dir "$EMPTY_SKILLS" \
    --output-format stream-json \
    > "$STDOUT_LOG"
)
KIMI_EXIT=$?
if [ "$KIMI_EXIT" -ne 0 ]; then
  echo "kimi -p 退出失败 (exit=$KIMI_EXIT)" >&2
  exit "$KIMI_EXIT"
fi

# 严格校验 session_id 非空且仅匹配唯一 sessions/<workspaceId>/<sessionId>/agents/main/wire.jsonl
SID="$(python3 -c 'import json,sys
sid = ""
for line in open(sys.argv[1], encoding="utf-8"):
    obj = json.loads(line)
    if obj.get("type") == "session.resume_hint" and obj.get("session_id"):
        sid = str(obj["session_id"]).strip()
if not sid:
    raise SystemExit("Missing session_id in session.resume_hint")
print(sid)
' "$STDOUT_LOG")" || exit 1

WIRE_LOG="$(python3 -c 'import pathlib,sys
root, sid = pathlib.Path(sys.argv[1]) / "sessions", sys.argv[2]
matches = [p for p in root.glob(f"*/{sid}/agents/main/wire.jsonl") if p.is_file()]
if len(matches) != 1:
    raise SystemExit(f"Expected exactly 1 wire.jsonl for {sid}, found {len(matches)}")
agents = sorted(p.name for p in matches[0].parent.parent.iterdir() if p.is_dir())
if agents != ["main"]:
    raise SystemExit(f"Unexpected subagent dirs for {sid}: {agents}")
print(matches[0])
' "$KIMI_HOME" "$SID")" || exit 1
echo "Wire log: $WIRE_LOG"
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir      = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox     = Join-Path $RunDir "sandbox"
# 默认使用独立隔离目录；若复用经核查纯净的默认目录，请预先设置 $KimiHome = Join-Path $HOME ".kimi-code"
if (-not $KimiHome) { $KimiHome = Join-Path $RunDir "kimi-home" }
$EmptySkills = Join-Path $RunDir "empty-skills"
$LogDir      = Join-Path $RunDir "logs"
$StdoutLog   = Join-Path $LogDir "kimi-stdout.jsonl"
New-Item -ItemType Directory -Force -Path $KimiHome, $EmptySkills, $LogDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}
$PromptText = Get-Content -LiteralPath $PpmPrompt -Raw -Encoding utf8

$Overrides = @{
  KIMI_CODE_HOME                   = $KimiHome
  KIMI_CODE_BUILTIN_PRODUCT_SKILLS = "0"
  KIMI_DISABLE_TELEMETRY           = "1"
  KIMI_CODE_NO_AUTO_UPDATE         = "1"
  KIMI_CODE_TRUST_WORKSPACE        = "1"
  KIMI_MODEL_THINKING_EFFORT       = $PpmEffort
}
$PrevEnv = @{}
foreach ($k in $Overrides.Keys) {
  $PrevEnv[$k] = [Environment]::GetEnvironmentVariable($k, "Process")
}
$PrevConsoleEncoding = [Console]::OutputEncoding
$pushed = $false
try {
  foreach ($k in $Overrides.Keys) {
    [Environment]::SetEnvironmentVariable($k, $Overrides[$k], "Process")
  }
  [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
  # 若使用 OAuth 订阅，先在已隔离的 $env:KIMI_CODE_HOME 下取消下一行注释完成一次登录（finally 会自动恢复原环境变量）：
  # kimi login
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  kimi -p $PromptText `
    --model $PpmModel `
    --skills-dir $EmptySkills `
    --output-format stream-json `
    | Out-File -LiteralPath $StdoutLog -Encoding utf8
  $KimiExit = $LASTEXITCODE
  if ($KimiExit -ne 0) { throw "kimi -p 退出失败 (exit=$KimiExit)" }
} finally {
  if ($pushed) { Pop-Location }
  [Console]::OutputEncoding = $PrevConsoleEncoding
  foreach ($k in $PrevEnv.Keys) {
    [Environment]::SetEnvironmentVariable($k, $PrevEnv[$k], "Process")
  }
}

# 严格校验 $Sid 非空、精确匹配唯一 wire.jsonl 且无子 Agent 目录
$Sid = (Get-Content -LiteralPath $StdoutLog -Encoding utf8 | ForEach-Object { $_ | ConvertFrom-Json } | Where-Object { $_.type -eq "session.resume_hint" -and $_.session_id } | Select-Object -Last 1).session_id
if ([string]::IsNullOrWhiteSpace($Sid)) { throw "Missing session_id in session.resume_hint" }
$WireMatches = @(Get-ChildItem -LiteralPath (Join-Path $KimiHome "sessions") -Directory | ForEach-Object {
  $candidate = Join-Path $_.FullName (Join-Path $Sid "agents\main\wire.jsonl")
  if (Test-Path -LiteralPath $candidate -PathType Leaf) { $candidate }
})
if ($WireMatches.Count -ne 1) { throw "Expected exactly 1 wire.jsonl for $Sid, found $($WireMatches.Count)" }
$WireLog = $WireMatches[0]
$AgentDirs = @(Get-ChildItem -LiteralPath (Split-Path -Parent (Split-Path -Parent $WireLog)) -Directory | Select-Object -ExpandProperty Name)
if ($AgentDirs.Count -ne 1 -or $AgentDirs[0] -ne "main") {
  throw "Unexpected subagent dirs for ${Sid}: $($AgentDirs -join ', ')"
}
Write-Output "Wire log: $WireLog"
```

## 模型与思考档参数

- **模型**：`-m` / `--model <alias>`（引用 `$KIMI_CODE_HOME/config.toml` 中 `[models.<alias>]` 的别名，如 `kimi-code/k3.1-pro`、`kimi-code/k3.2-flash`、`kimi-code/k3`），或通过 `KIMI_MODEL_NAME` + `KIMI_MODEL_API_KEY` 临时定义。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：通过环境变量 `KIMI_MODEL_THINKING_EFFORT`（可选值依模型 `support_efforts` 而定，如 `k3.1-pro` / `k3.2-flash` 支持 `low`、`high`、`max`）强制覆盖 `config.toml` 的 `[thinking] effort`（作用于 `kimi` 提供方）；未显式设置时沿用 `config.toml` 或模型默认档，如实写入 `metadata.json` 的 `effort`。注意：`wire.jsonl` 中首条 `profile.bind.thinkingEffort` 显示的是配置文件基准值，而每条 `type == "llm.request"` 的 `thinkingEffort` 字段记录实际生效并发送给服务端的思考档，审计时应以 `llm.request.thinkingEffort` 为准。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

**重要核实**：
1. `--output-format stream-json` 的 stdout 仅输出 `system.version`、`assistant`、`tool`、`turn.step.retrying` 与 `session.resume_hint`，**不包含任何 Token 计数**。
2. 真实 Token 用量持久化在会话目录的 **`agents/main/wire.jsonl`**（若调用了子 Agent，还会出现 `agents/agent-*/wire.jsonl`）的 `type == "usage.record"` 记录中：

```json
{
  "type": "usage.record",
  "agentId": "main",
  "model": "kimi-code/k3.2-flash",
  "usage": {
    "inputOther": 5579,
    "output": 151,
    "inputCacheRead": 7680,
    "inputCacheCreation": 0
  },
  "usageScope": "turn"
}
```

（部分版本还可能附带 `usage.source` 与 `usage.cacheReported` 字段，`parse_usage.py` 均兼容处理。）

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

Kimi Code 内部以 `inputTotal(usage) = inputOther + inputCacheRead + inputCacheCreation` 记账（OpenAI 协议解析时已从 `prompt_tokens` 减去 `cached_tokens` 写入 `inputOther`），四栏**天然互斥**：

| PPM 字段 | 原始字段来源（`wire.jsonl` 中 `type == "usage.record"`） | 处理规则 |
| --- | --- | --- |
| `input` | `sum(usage.inputOther)` | 已排除缓存读与缓存写，**直接累加，不要扣减** |
| `cache_read` | `sum(usage.inputCacheRead)` | 仅当每条记录均上报了 `inputCacheRead`（且未标 `cacheReported: false`）时累加；若任一轮缺失 `inputCacheRead`，记 `null` |
| `cache_write` | `sum(usage.inputCacheCreation)` | 显式 `0` 记 `0`（Kimi / OpenAI 等无单独付费写渠道通常为 `0`）；因 `wire.jsonl` 未区分 5 分钟与 1 小时缓存写，**当 `sum(inputCacheCreation) > 0` 且缺乏明确 5 分钟写证明时，`parse_usage.py` 默认将 `cache_write` 置为 `null` 并在 `notes` 保留原始写总量** |
| `output` | `sum(usage.output)` | 直接累加（已包含思考/推理输出，不重复相加） |

去重与过滤规则：

1. **逐条累加 `type == "usage.record"`**：跳过 `usageScope == "prediction"`（下一句预测提示，不属于正式作画推理）；`usageScope == "turn"` 与 `"session"` 均正常计入。
2. **切勿同时累加 `step.end`（含 `context.append_loop_event` 内嵌套的 `event.type == "step.end"`）里的 `usage`**：其与 `usage.record` 对应同一批请求，避免重复计数。
3. **核查 `source`**：若任一记录出现 `source == "estimated"` 或 `"partial"`（服务端未返回实测值、由本地估算），对应估算项不得冒充实测计数，应记 `null`。

### 使用 `parse_usage.py` 解析示例

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness kimi-code "$WIRE_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness kimi-code $WireLog
```

## 官方文档与注意事项

- 官方仓库：[MoonshotAI/kimi-code](https://github.com/MoonshotAI/kimi-code)
- 命令参数参考：[`kimi` Command](https://www.kimi.com/code/docs/en/reference/kimi-command)
- 配置文件与环境变量：[Configuration files](https://www.kimi.com/code/docs/en/configuration/config-files) · [Environment variables](https://www.kimi.com/code/docs/en/configuration/env-vars)
- 数据与会话目录：[Data locations](https://www.kimi.com/code/docs/en/configuration/data-locations)
- **不要把 `-p` 和 `--yolo` / `--auto` / `--plan` 混写**：`kimi-code` 明确将其视为冲突参数并直接报错；非交互打印模式 `-p` 已内置自动放行权限。
- **不要传入不存在的 `--file` 参数**：`kimi-code 2.4.1` 仅支持 `-p, --prompt <prompt>` 直接传文本参数，需先读取 `prompt.txt` 内容再传给 `-p`。
- **核查 `~/.agents/AGENTS.md`**：跨工具通用的 `~/.agents/AGENTS.md` 不会随 `KIMI_CODE_HOME` 迁移；标记 `"clean"` 前请确认本机主目录下无 `~/.agents/AGENTS.md` 注入全局提示词，并在 `wire.jsonl` 的 `profile.bind` 中核实 `agentsMdPaths` 为空，否则请标 `"custom"`。
- **单模型约束**：不要在纯净 `config.toml` 中配置 `[secondary_model]` 子代理模型池，并确认会话 `agents/` 目录下只有 `main/`，确保全程单模型。
