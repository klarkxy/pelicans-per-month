# Cursor CLI 与 Grok Build CLI

共用启动参数时仍按实际渠道分别记录。先核对登录渠道和命令入口，将可执行命令（如 `agent` 或 `grok`）填入 `PPM_CLI` / `$PpmCli`。不要仅凭命令别名或模型名判断渠道。

## 概览

| 项目 | 说明 |
| --- | --- |
| Cursor 渠道 | `cursor-cli`，匹配 Cursor 套餐 |
| 原生 Grok Build 渠道 | `grok-build`，匹配 SuperGrok 套餐 |
| 版本查看命令 | `agent version` 或 `grok version`（取纯版本号写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **条件纯净 / 需人工确认**（使用 `XAI_API_KEY` + 独立 `GROK_HOME` + 关闭 `.cursor/` 与 `.claude/` 兼容扫描器 + `--no-subagents --no-memory --no-plan --disable-web-search` 可实现 `"clean"`；若使用浏览器 OAuth 登录且复用默认 `~/.grok`，须在启动前用 `grok inspect --json` 核实零规则/零插件/零 MCP/零技能，否则必须标 `"custom"`） |
| 推荐原始输出 | `--output-format json`（结束时输出单个 JSON 对象）或 `--output-format streaming-json`（JSONL 事件流） |
| 凭据与登录态 | 支持浏览器登录（`grok` / `grok login --device-auth`）或环境变量 `XAI_API_KEY`（无头与隔离目录推荐） |

## 纯净/非交互启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`（其下 `sandbox/` 已仅复制 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），将同级 `config/` 作为隔离 `GROK_HOME`，并将原始 stdout 输出保存到 `logs/` 路径。

关键参数与环境变量说明（均来自 `docs.grok.com/build` 官方 CLI Reference、Headless & Scripting 与 Settings Reference）：

- `-p` / `--single <PROMPT>`：非交互无头执行单次提示并退出。
- `--cwd <PATH>`：指定工作目录为独立空沙箱。
- `--output-format <FMT>`：支持 `plain`、`json`、`streaming-json`。
- `--always-approve`（别名 `--yolo`）：在独立空沙箱内自动批准文件写入与本地自测命令。
- `--no-auto-update`（配合 `GROK_DISABLE_AUTOUPDATER=1`）：跳过后台自动更新检查。
- `--no-plan`、`--no-subagents`、`--no-memory`、`--disable-web-search`：单次会话禁用 Plan 模式、子代理委派、跨会话记忆与联网搜索。
- 禁用 `.cursor/` 与 `.claude/` 兼容配置扫描（来自官方 Settings Reference 环境变量表）：将 `GROK_CURSOR_SKILLS_ENABLED`、`GROK_CURSOR_RULES_ENABLED`、`GROK_CURSOR_AGENTS_ENABLED`、`GROK_CURSOR_MCPS_ENABLED`、`GROK_CURSOR_HOOKS_ENABLED` 与对应的 `GROK_CLAUDE_*_ENABLED` 全部置为 `0`。
- `GROK_HOME=<clean_dir>`：隔离配置、会话、skills、plugins 与日志目录（**注意**：同时也会隔离登录态，因此仅在配合 `XAI_API_KEY` 或在该目录完成独立登录时使用；复用默认 `~/.grok` 时请先运行 `grok inspect --json` 确认无个人规则/插件/MCP）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}" "${PPM_CLI:?请按操作手册设置}"
ppm_effort_args=()
if [ -n "${PPM_EFFORT:-}" ]; then ppm_effort_args=(--effort "$PPM_EFFORT"); fi
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
CLEAN_HOME="$RUN_DIR/config"
RAW_LOG="$RUN_DIR/logs/cursor-raw.json"
mkdir -p "$CLEAN_HOME" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

PROMPT_TEXT="$(cat "$PPM_PROMPT")"

# API Key 隔离示例（若复用默认登录态，请去掉 GROK_HOME 并先用 grok inspect --json 确认环境干净）
(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  GROK_HOME="$CLEAN_HOME" \
  GROK_DISABLE_AUTOUPDATER=1 \
  GROK_CURSOR_SKILLS_ENABLED=0 \
  GROK_CURSOR_RULES_ENABLED=0 \
  GROK_CURSOR_AGENTS_ENABLED=0 \
  GROK_CURSOR_MCPS_ENABLED=0 \
  GROK_CURSOR_HOOKS_ENABLED=0 \
  GROK_CLAUDE_SKILLS_ENABLED=0 \
  GROK_CLAUDE_RULES_ENABLED=0 \
  GROK_CLAUDE_AGENTS_ENABLED=0 \
  GROK_CLAUDE_MCPS_ENABLED=0 \
  GROK_CLAUDE_HOOKS_ENABLED=0 \
  "$PPM_CLI" \
    --cwd "$SANDBOX" \
    --no-auto-update \
    --no-plan \
    --no-subagents \
    --no-memory \
    --disable-web-search \
    --always-approve \
    -m "$PPM_MODEL" \
    "${ppm_effort_args[@]}" \
    --output-format json \
    -p "$PROMPT_TEXT" \
    > "$RAW_LOG"
)
```

（若本机安装并习惯通过 `agent` 入口调用，命令与参数一致，可先执行 `agent --help` 核对当前安装版本的参数列表。）

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
if (-not $PpmCli) { throw '请按操作手册设置 $PpmCli' }
$PpmEffortArgs = @()
if ($PpmEffort) { $PpmEffortArgs = @("--effort", $PpmEffort) }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir    = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox   = Join-Path $RunDir "sandbox"
$CleanHome = Join-Path $RunDir "config"
$LogDir    = Join-Path $RunDir "logs"
$RawLog    = Join-Path $LogDir "cursor-raw.json"
New-Item -ItemType Directory -Force -Path $CleanHome, $LogDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

$PromptText = Get-Content -Raw -Encoding utf8 -LiteralPath $PpmPrompt
$Overrides = @{
  GROK_HOME                  = $CleanHome
  GROK_DISABLE_AUTOUPDATER   = "1"
  GROK_CURSOR_SKILLS_ENABLED = "0"
  GROK_CURSOR_RULES_ENABLED  = "0"
  GROK_CURSOR_AGENTS_ENABLED = "0"
  GROK_CURSOR_MCPS_ENABLED   = "0"
  GROK_CURSOR_HOOKS_ENABLED  = "0"
  GROK_CLAUDE_SKILLS_ENABLED = "0"
  GROK_CLAUDE_RULES_ENABLED  = "0"
  GROK_CLAUDE_AGENTS_ENABLED = "0"
  GROK_CLAUDE_MCPS_ENABLED   = "0"
  GROK_CLAUDE_HOOKS_ENABLED  = "0"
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
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  & $PpmCli `
    --cwd $Sandbox `
    --no-auto-update `
    --no-plan `
    --no-subagents `
    --no-memory `
    --disable-web-search `
    --always-approve `
    -m $PpmModel `
    @PpmEffortArgs `
    --output-format json `
    -p $PromptText `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  [Console]::OutputEncoding = $PrevConsoleEncoding
  foreach ($k in $PrevEnv.Keys) {
    [Environment]::SetEnvironmentVariable($k, $PrevEnv[$k], "Process")
  }
}
```

## 模型与思考档参数

- **模型**：`-m` / `--model <MODEL>`（可用 `grok models` 查看当前账号可用模型 ID）。请勿使用 `Auto` 自动路由，确保单次挑战固定同一模型。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：`--effort <LEVEL>`（具体可用档位以所选模型为准）；模型不支持思考档时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

- 官方 [Headless & Scripting](https://docs.grok.com/build/cli/headless-scripting) 文档确认了 `--output-format json` 与 `--output-format streaming-json`，但**未公布 CLI stdout JSON 的精确四栏 Token Usage Schema**（交互式 `/usage` 仅显示额度统计）。
- 因此内置 `parse_usage.py` 暂不为该 CLI 预设猜测性的字段解析规则。
- 运行结束后，请直接检查保存的 `$RAW_LOG` / `$RawLog` 原始 JSON：
  1. 若当前版本的实际 JSON 输出中**明确包含**可核验的精确四栏 Token 计数（且能确认普通输入是否已含缓存读/写、输出是否含推理、无不可拆分的 1 小时缓存写），请按 `docs/SPEC.md` 规则手工核算并在 PR 正文 `Usage` 行写明原始字段路径与换算方式。
  2. 若输出中**缺少 Token 明细**、仅有总计或无法拆分缓存读/写与普通输入，**必须将不可核实的栏位填 `null`**（切勿将未知项填 `0` 或按字符数估算）；动画达标后仍可进图鉴。

## 官方文档与注意事项

- 产品入口：[Cursor CLI](https://cursor.com/cli)
- 官方总览：[Terminal UI Overview](https://docs.grok.com/build/overview)
- CLI 参数与子命令：[CLI Reference](https://docs.grok.com/build/cli/reference)
- 无头与脚本模式：[Headless & Scripting](https://docs.grok.com/build/cli/headless-scripting)
- 环境变量与配置参考：[Settings Reference](https://docs.grok.com/build/settings/reference)
- **先用 `grok inspect --json` 自检**：若未隔离 `GROK_HOME`（例如使用个人登录态），务必在空沙箱目录中先运行 `grok inspect --json`，确认发现的 rules、skills、plugins、hooks 与 MCP servers 全部为空后再标 `"clean"`，否则如实标 `"custom"`。
- **核对本地版本参数**：统一安装通道与历史独立 `agent` 安装版本在个别开关名称上可能存在差异，正式开跑前先执行 `<cli> --help` 复核。
