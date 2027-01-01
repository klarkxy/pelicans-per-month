# OpenCode（`opencode`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `opencode` |
| 版本查看命令 | `opencode --version`（v2.x 输出形如 `opencode v2.6.7`，写入 `metadata.json` 的 `version` 时去掉前缀，仅写 `2.6.7`；v1.x 直接输出如 `1.19.6`） |
| 纯净隔离等级 | **原生支持 `setup: "clean"`**（可通过 `--standalone` 私有服务 + 独立 `HOME`/`USERPROFILE`、`XDG_*`、`APPDATA` 目录及 `"skill": "deny"` 彻底隔离用户全局配置、规则、插件、技能与外部 MCP） |
| 推荐原始输出 | `opencode run --standalone --archived --auto --title ppm-v1 --format json`（stdout 输出 JSONL 事件流） |
| 凭据与登录态 | v2.x 将凭据存放在 `XDG_DATA_HOME/opencode/opencode.db`（`credential` 表），计时前通过 `opencode auth export` 管道导入至本次独立的 `XDG_DATA_HOME`（`opencode auth import --standalone`，不落盘打印密钥）；v1.x 使用 `XDG_DATA_HOME/opencode/auth.json` |

## 纯净沙箱启动命令（OpenCode v2.x / `v2.6.7+`）

复用 `SKILL.md` 第 1 步创建的独立临时目录 `$RUN_DIR`（Windows 为 `$RunDir`，内含 `sandbox/`、`config/`、`logs/` 子目录，位于 Git 仓库外部；`sandbox/` 仅放入 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`）。

OpenCode 会分别读取 `XDG_CONFIG_HOME/opencode`（全局 `opencode.json` / `config.json` / `AGENTS.md` / `agents/`）、`OPENCODE_CONFIG_DIR`、Windows `%APPDATA%\opencode\skills`、父目录项目配置、Claude Code 兼容路径（`~/.claude/CLAUDE.md` 与 skills）以及外部技能目录（`~/.agents/skills`）；此外 v2.x 默认连接宿主机后台服务，并会在未指定 `--title` 时后台调用 `title` Agent 生成标题。通过以下环境变量与 CLI 参数组合，可在**零修改宿主机任何配置、且不干扰后台服务**的前提下实现完全纯净隔离（并支持多任务并行无锁冲突）：

- `--standalone`：强制启动独立私有服务器（**关键**：不连接用户后台 `opencode` 服务，防止继承宿主机配置/MCP/技能或污染历史数据库）。
- `--archived`：将会话标记为归档，避免污染日常会话列表。
- `--auto`：自动放行未被 `permission` 拒绝的本地文件读写与自测命令。
- `--title ppm-v1`：**关键**——显式指定固定标题，阻止 OpenCode v2.x 在后台调用独立的 `title` Agent（避免额外模型调用及 `session_v2` 计数偏差）。
- `--format json`：向 stdout 输出结构化 JSONL 事件流（**切勿**同时传入 `--print-logs`，否则在 Windows/stdio 私有服务模式下可能导致挂起）。
- `-m <provider/model>#<variant>`：v2.x 使用 `#variant` 后缀替代旧版 `--variant`（无思考变体或使用默认档时直接传 `-m <provider/model>`）。
- 进程工作目录（`cwd`）直接设为 `$SANDBOX`（v2.x 移除了旧版 `--dir` 与 `--pure`）。
- 隔离全部运行时目录：`HOME`（Windows 同时设 `USERPROFILE`）、`XDG_CONFIG_HOME`、`OPENCODE_CONFIG_DIR`、`XDG_STATE_HOME`、`XDG_CACHE_HOME`、`XDG_DATA_HOME`，以及 Windows 下的 `APPDATA`，均指向本次新建的空子目录；并清除 `OPENCODE_CONFIG` 与 `OLDPWD`。**关键**：实测 OpenCode `v2.6.7` 会忽略 `OPENCODE_DISABLE_EXTERNAL_SKILLS=1` 并继续扫描宿主机 `~/.agents/skills`，因此必须同时隔离 `HOME`（Windows 为 `HOME` + `USERPROFILE`）并在 `permission` 中显式拒绝 `skill`！Linux/macOS 覆盖 `HOME` 前请保留 `PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"`（macOS 为 `$HOME/Library/Caches/ms-playwright`），确保沙箱内 `acceptance.py` 仍能找到宿主机已安装的 Chromium（Windows 下 Playwright 读取 `LOCALAPPDATA`，保持 `LOCALAPPDATA` 不变即可）。
- 计时前通过 `opencode auth export` 导入本次专属的 `XDG_DATA_HOME`（`opencode auth import --standalone`，全程内存传递、不落盘明文导出文件，但凭据会写入独立 `opencode.db`，务必在运行及用量核验完毕后或异常退出时删除 `$ENV_ROOT/xdg_data`）；如需使用最新/Beta 模型目录，可将宿主机只读的 `~/.cache/opencode/models.json` 复制到本次 `XDG_CACHE_HOME/opencode/models.json`。
- `OPENCODE_DISABLE_CLAUDE_CODE=1`：禁用 `~/.claude/CLAUDE.md`、`CLAUDE.md` 与 `~/.claude/skills` 自动读取。
- `OPENCODE_DISABLE_EXTERNAL_SKILLS=1`：禁用 `~/.agents/skills` 等外部技能扫描（兼容旧版；v2.6.7 起仍须配合独立 `HOME`/`USERPROFILE` 与 `"skill": "deny"`）。
- `OPENCODE_DISABLE_DEFAULT_PLUGINS=1`：关闭默认内置外部插件。
- `OPENCODE_DISABLE_PROJECT_CONFIG=1`：禁止向上递归查找项目配置与规则文件。
- `OPENCODE_CONFIG_CONTENT='{"mcp":{},"instructions":[],"permission":{"task":"deny","skill":"deny"}}'`：显式清空 MCP 与附加指令，并拒绝子 Agent 委派（v2.6.7 中自动映射为 `subagent: deny`）与 `skill` 技能加载。

启动前可在**应用上述同一组隔离环境变量且位于 `$SANDBOX` 工作目录**下运行 `opencode debug paths` 与 `opencode debug config --standalone` 验证隔离：前者全部路径均位于本次临时目录内，后者仅列出本次空配置目录与内联 `OPENCODE_CONFIG_CONTENT` 文档（无任何宿主机规则/MCP/插件/自定义 Agent）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
ENV_ROOT="$RUN_DIR/config/opencode-env"
RAW_LOG="$RUN_DIR/logs/opencode-raw.jsonl"
mkdir -p \
  "$ENV_ROOT/home" \
  "$ENV_ROOT/xdg_config" \
  "$ENV_ROOT/xdg_state" \
  "$ENV_ROOT/xdg_cache/opencode" \
  "$ENV_ROOT/xdg_data/opencode" \
  "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

# 覆盖 HOME 前锁定宿主机 Playwright 浏览器缓存路径与用户级 Python 包目录（推荐使用 venv），保证 acceptance.py 正常导入依赖并启动 Chromium
if [ -n "${PLAYWRIGHT_BROWSERS_PATH:-}" ]; then
  if [ "$PLAYWRIGHT_BROWSERS_PATH" = "0" ] || [ "${PLAYWRIGHT_BROWSERS_PATH#/}" != "$PLAYWRIGHT_BROWSERS_PATH" ]; then
    PW_BROWSERS="$PLAYWRIGHT_BROWSERS_PATH"
  else
    PW_BROWSERS="$(cd "$PLAYWRIGHT_BROWSERS_PATH" && pwd -P)"
  fi
elif [ "$(uname -s)" = "Darwin" ]; then
  PW_BROWSERS="$HOME/Library/Caches/ms-playwright"
else
  PW_BROWSERS="${XDG_CACHE_HOME:-$HOME/.cache}/ms-playwright"
fi
PY_USERBASE="${PYTHONUSERBASE:-$(python3 -m site --user-base)}"

# 计时前：将模型目录缓存（只读）与凭据导入本次独立 XDG_DATA_HOME（不落盘明文导出文件）
[ -f "${XDG_CACHE_HOME:-$HOME/.cache}/opencode/models.json" ] && \
  cp "${XDG_CACHE_HOME:-$HOME/.cache}/opencode/models.json" "$ENV_ROOT/xdg_cache/opencode/models.json"

(
  set -euo pipefail
  EXPORTED_CREDS="$(opencode auth export)"
  [ -n "${EXPORTED_CREDS//[[:space:]]/}" ] || { echo "opencode auth export 返回空内容" >&2; exit 1; }
  cd "$SANDBOX"
  unset OLDPWD OPENCODE_CONFIG
  export \
    HOME="$ENV_ROOT/home" \
    PLAYWRIGHT_BROWSERS_PATH="$PW_BROWSERS" \
    PYTHONUSERBASE="$PY_USERBASE" \
    XDG_CONFIG_HOME="$ENV_ROOT/xdg_config" \
    OPENCODE_CONFIG_DIR="$ENV_ROOT/xdg_config" \
    XDG_STATE_HOME="$ENV_ROOT/xdg_state" \
    XDG_CACHE_HOME="$ENV_ROOT/xdg_cache" \
    XDG_DATA_HOME="$ENV_ROOT/xdg_data" \
    OPENCODE_DISABLE_CLAUDE_CODE=1 \
    OPENCODE_DISABLE_EXTERNAL_SKILLS=1 \
    OPENCODE_DISABLE_DEFAULT_PLUGINS=1 \
    OPENCODE_DISABLE_PROJECT_CONFIG=1 \
    OPENCODE_CONFIG_CONTENT='{"mcp":{},"instructions":[],"permission":{"task":"deny","skill":"deny"}}'
  printf '%s' "$EXPORTED_CREDS" | opencode auth import --standalone >/dev/null
  unset EXPORTED_CREDS
  # 可选：在计时前使用同一组隔离变量核验隔离路径与配置
  # opencode debug paths && opencode debug config --standalone
) || { rm -rf "$ENV_ROOT/xdg_data"; exit 1; }

# 异常退出时清理独立凭据库；若需运行后核验 session_v2，请在核验完毕后执行 rm -rf "$ENV_ROOT/xdg_data"
cleanup_creds_on_err() {
  rm -rf "$ENV_ROOT/xdg_data" || echo "警告：请手动删除临时凭据目录 $ENV_ROOT/xdg_data" >&2
}
trap cleanup_creds_on_err ERR INT TERM

PROMPT_TEXT="$(cat "$PPM_PROMPT")"

# 此处记录 UTC 时间与单调时钟，随后启动单次隔离会话
(
  cd "$SANDBOX" || exit 1
  unset OLDPWD OPENCODE_CONFIG
  HOME="$ENV_ROOT/home" \
  PLAYWRIGHT_BROWSERS_PATH="$PW_BROWSERS" \
  PYTHONUSERBASE="$PY_USERBASE" \
  XDG_CONFIG_HOME="$ENV_ROOT/xdg_config" \
  OPENCODE_CONFIG_DIR="$ENV_ROOT/xdg_config" \
  XDG_STATE_HOME="$ENV_ROOT/xdg_state" \
  XDG_CACHE_HOME="$ENV_ROOT/xdg_cache" \
  XDG_DATA_HOME="$ENV_ROOT/xdg_data" \
  OPENCODE_DISABLE_CLAUDE_CODE=1 \
  OPENCODE_DISABLE_EXTERNAL_SKILLS=1 \
  OPENCODE_DISABLE_DEFAULT_PLUGINS=1 \
  OPENCODE_DISABLE_PROJECT_CONFIG=1 \
  OPENCODE_CONFIG_CONTENT='{"mcp":{},"instructions":[],"permission":{"task":"deny","skill":"deny"}}' \
    opencode run \
      --standalone \
      --archived \
      --auto \
      --title ppm-v1 \
      --format json \
      -m "$PPM_MODEL" \
      "$PROMPT_TEXT" \
      < /dev/null \
      > "$RAW_LOG"
)
trap - ERR INT TERM
# 完成用量解析与可选 opencode.db 核验后，立即删除含导入凭据的独立数据目录：
# rm -rf "$ENV_ROOT/xdg_data"
```

### Windows（PowerShell）

> **Windows 传参与并行提示**：通过 npm 全局安装的 `opencode.CMD` 批处理包装器在接收多行 UTF-8 提示词时可能经由 `cmd.exe` 截断或损坏换行，因此下方脚本禁止回退到 `.cmd`/`.bat`，要求直接调用原生 `opencode.exe`。同时务必将 `APPDATA` 指向空目录以隔离 `%APPDATA%\opencode\skills`。**多任务并行时**，每个任务必须在独立的 PowerShell / Python 子进程中执行（通过 `ProcessStartInfo.Environment` 或 `subprocess.Popen(env=...)` 传入隔离环境），切勿在同一 PowerShell 进程的并行 runspace 中共享修改进程环境变量。

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir   = (Resolve-Path -LiteralPath $RunDir).Path
$Sandbox  = Join-Path $RunDir "sandbox"
$EnvRoot  = Join-Path (Join-Path $RunDir "config") "opencode-env"
$LogsDir  = Join-Path $RunDir "logs"
$RawLog   = Join-Path $LogsDir "opencode-raw.jsonl"
$FakeHome = Join-Path $EnvRoot "home"
$XdgCfg   = Join-Path $EnvRoot "xdg_config"
$XdgState = Join-Path $EnvRoot "xdg_state"
$XdgCache = Join-Path $EnvRoot "xdg_cache"
$XdgData  = Join-Path $EnvRoot "xdg_data"
$AppData  = Join-Path $EnvRoot "appdata"
New-Item -ItemType Directory -Force -Path $FakeHome, $XdgCfg, $XdgState, (Join-Path $XdgCache "opencode"), (Join-Path $XdgData "opencode"), $AppData, $LogsDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

$ModelsCache = Join-Path (Join-Path $env:USERPROFILE ".cache\opencode") "models.json"
if (Test-Path -LiteralPath $ModelsCache -PathType Leaf) {
  Copy-Item -LiteralPath $ModelsCache -Destination (Join-Path (Join-Path $XdgCache "opencode") "models.json") -Force
}

$OpencodeCmd = (Get-Command opencode -ErrorAction Stop).Source
$OpencodeExe = Join-Path (Split-Path $OpencodeCmd -Parent) "node_modules\@opencode\cli\bin\opencode.exe"
if (-not (Test-Path -LiteralPath $OpencodeExe -PathType Leaf)) { $OpencodeExe = $OpencodeCmd }
if ($OpencodeExe -match '\.(cmd|bat)$') {
  throw "解析到批处理包装器 $OpencodeExe，无法安全传递多行 UTF-8 prompt.txt；请将 `$OpencodeExe 指向原生 opencode.exe"
}

$PromptText        = Get-Content -LiteralPath $PpmPrompt -Raw -Encoding utf8
$ExportedCreds     = $null
$runSucceeded      = $false
$pushed            = $false
$prevConsoleOutEnc = [Console]::OutputEncoding
$envBackup         = @{}
$overrides         = @{
  HOME                             = $FakeHome
  USERPROFILE                      = $FakeHome
  XDG_CONFIG_HOME                  = $XdgCfg
  OPENCODE_CONFIG_DIR              = $XdgCfg
  XDG_STATE_HOME                   = $XdgState
  XDG_CACHE_HOME                   = $XdgCache
  XDG_DATA_HOME                    = $XdgData
  APPDATA                          = $AppData
  OPENCODE_CONFIG                  = $null
  OPENCODE_DISABLE_CLAUDE_CODE     = "1"
  OPENCODE_DISABLE_EXTERNAL_SKILLS = "1"
  OPENCODE_DISABLE_DEFAULT_PLUGINS = "1"
  OPENCODE_DISABLE_PROJECT_CONFIG  = "1"
  OPENCODE_CONFIG_CONTENT          = '{"mcp":{},"instructions":[],"permission":{"task":"deny","skill":"deny"}}'
}

try {
  # 计时前先在宿主机环境中导出凭据到内存（绝不打印或落盘）
  $ExportedCreds = (& $OpencodeExe auth export | Out-String)
  if ($LASTEXITCODE -ne 0 -or -not $ExportedCreds.Trim()) { throw "opencode auth export 失败" }

  [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
  foreach ($k in $overrides.Keys) {
    $envBackup[$k] = [Environment]::GetEnvironmentVariable($k, "Process")
    [Environment]::SetEnvironmentVariable($k, $overrides[$k], "Process")
  }
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true

  # 计时前导入凭据到隔离 XDG_DATA_HOME（可选：在此处执行 opencode debug paths / debug config --standalone 核验）
  $ExportedCreds | & $OpencodeExe auth import --standalone | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "opencode auth import --standalone 失败" }
  $ExportedCreds = $null

  # 此处记录 UTC 时间与单调时钟，随后启动单次隔离会话（无超时限制）
  & $OpencodeExe run `
    --standalone `
    --archived `
    --auto `
    --title ppm-v1 `
    --format json `
    -m $PpmModel `
    $PromptText `
    | Out-File -LiteralPath $RawLog -Encoding utf8
  if ($LASTEXITCODE -eq 0) { $runSucceeded = $true }
} finally {
  $ExportedCreds = $null
  Remove-Variable -Name ExportedCreds -ErrorAction SilentlyContinue
  if ($pushed) { Pop-Location }
  [Console]::OutputEncoding = $prevConsoleOutEnc
  foreach ($k in $envBackup.Keys) {
    [Environment]::SetEnvironmentVariable($k, $envBackup[$k], "Process")
  }
  if (-not $runSucceeded -and (Test-Path -LiteralPath $XdgData)) {
    try {
      Remove-Item -LiteralPath $XdgData -Recurse -Force -ErrorAction Stop
    } catch {
      Write-Warning "未能自动删除临时凭据目录 $XdgData，请手动清理：$_"
    }
  }
}
# 完成用量解析与可选 opencode.db 核验后，立即删除含导入凭据的独立数据目录：
# Remove-Item -LiteralPath $XdgData -Recurse -Force
```

> **旧版 OpenCode v1.x 兼容备注**：若仍使用 `1.x` 系列 CLI（支持 `--pure`、`--dir <sandbox>`、`--variant <level>` 且凭据存放在 `XDG_DATA_HOME/opencode/auth.json`），**仍须保留上述全部共用隔离环境变量**（清除 `OPENCODE_CONFIG`、重定向 `XDG_CONFIG_HOME`/`OPENCODE_CONFIG_DIR` 与 Windows `APPDATA`、设置 `OPENCODE_DISABLE_CLAUDE_CODE=1`、`OPENCODE_DISABLE_EXTERNAL_SKILLS=1`、`OPENCODE_DISABLE_DEFAULT_PLUGINS=1`、`OPENCODE_DISABLE_PROJECT_CONFIG=1` 以及 `OPENCODE_CONFIG_CONTENT='{"mcp":{},"instructions":[],"permission":{"task":"deny","skill":"deny"}}'`），并将 CLI 参数替换为 `--pure --dir "$SANDBOX" --variant <level>`；若同时重定向 `HOME`（Linux/macOS），务必在覆盖 `HOME` 前先记录宿主机实际生效的数据目录（如 `HOST_XDG_DATA="${XDG_DATA_HOME:-$HOME/.local/share}"`）并显式传入 `XDG_DATA_HOME="$HOST_XDG_DATA"`，以免默认数据路径随 `HOME` 改变而找不到原有 `auth.json`。

## 模型与思考档参数

- **模型**：`-m <provider/model>` 或 `-m <provider/model>#<variant>`（例如 `opencode-go/deepseek-v4.1-flash#high`、`opencode-go/hy4-flash#none`），可运行 `opencode models --standalone` 查询可用列表。将 CLI 的 `#variant` 单独记入 `effort`，保留模型自身的标签。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：OpenCode v2.x 通过 `#<variant>` 指定（如 `#none`、`#minimal`、`#low`、`#medium`、`#high`、`#xhigh`、`#max`；可用 `models.json` 中的 `reasoning_options` 核对各模型支持的取值）。将实际生效档位写入 `metadata.json` 的 `effort`；模型无思考变体或使用默认档时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

`opencode run --standalone --format json` 在每个 LLM 调用步骤结束时会输出一条 `type: "step_finish"` JSONL 事件（v2.6.7 起不再输出冗余的 `total` 字段，四栏分项字段保持不变）：

```json
{
  "type": "step_finish",
  "timestamp": 1798389653921,
  "sessionID": "ses_...",
  "part": {
    "id": "prt_01...",
    "sessionID": "ses_...",
    "messageID": "msg_01...",
    "type": "step-finish",
    "reason": "stop",
    "cost": 0,
    "tokens": {
      "input": 1200,
      "output": 450,
      "reasoning": 800,
      "cache": {
        "read": 10000,
        "write": 0
      }
    }
  }
}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

OpenCode 内部在生成 `part.tokens` 时已经跨 Provider 做了统一拆分：先算 `input = max(0, inputTokens - cacheRead - cacheWrite)`，再把思考量从输出中拆为 `output = max(0, outputTokens - reasoning)` 与 `reasoning`。因此映射规则如下：

| PPM 字段 | 原始字段来源（各 `step_finish` 的 `part.tokens`） | 处理规则 |
| --- | --- | --- |
| `input` | `part.tokens.input` | **已经扣除了 `cache.read` 与 `cache.write`**，直接按步骤累加，**切勿再次扣减** |
| `cache_read` | `part.tokens.cache.read` | 按步骤累加 |
| `cache_write` | `part.tokens.cache.write` | 若各步累计显式为 `0`（如 OpenAI / Gemini / DeepSeek / Hy4 / Muse / SubQ 等后端）则保持 **`0`**；**一旦累计 `cache.write > 0`**，因 OpenCode 未在 `part.tokens.cache` 中区分 5m 与 1h TTL，缺少 5m 专属证明，`parse_usage.py` 默认置为 **`null`** 并在 `notes` 保留原始写量 |
| `output` | `part.tokens.output + part.tokens.reasoning` | **`part.tokens.output` 不含推理 token**，**必须把 `part.tokens.reasoning` 加回 `output`** 后按步骤累加 |

多步去重与核验注意事项：

1. 每个 `step_finish` 事件对应单个 LLM 步的增量消耗；若同一 `part.id` 在流中重复出现，仅保留最后一条，随后对全部不同 `part.id` 求和。
2. 指定 `--title ppm-v1` 后，可进一步核对隔离目录 `XDG_DATA_HOME/opencode/opencode.db` 中 `session_v2` 表的 `tokens_input`、`tokens_cache_read`、`tokens_cache_write`、`tokens_output + tokens_reasoning`，确认与 JSONL 累加值完全一致，并通过 `session_message` 核验全程仅调用了单一申报模型与变体。
3. 如使用旧版 `opencode export <sessionID>` JSON，**切勿直接读取 `messages[].info.tokens`**（该字段在每步结束时被最新一步覆盖，不是整条消息的累加值！），而应遍历所有 `messages[].parts[]` 中 `type == "step-finish"` 的对象并按 `part.id` 去重累加。

### 使用 `parse_usage.py` 解析示例

因为 `step_finish` JSONL 事件本身不含 `modelID`，建议一并传入 `--model <model>`：

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness opencode --model "${PPM_MODEL%%#*}" "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness opencode --model ($PpmModel.Split("#")[0]) $RawLog
```

## 注意事项与常见坑

- **v2.x 务必使用 `--standalone` + `--title` + `auth export/import`**：不加 `--standalone` 会连上用户日常后台服务导致个人配置/MCP/技能泄漏；不加 `--title` 会触发后台 `title` Agent 产生额外的非目标模型调用；仅复制旧版 `auth.json` 在 v2.x 中可能导致 401 鉴权失败，应使用 `opencode auth export` / `opencode auth import --standalone`。
- **必须同时隔离 `HOME`/`USERPROFILE`、`XDG_CONFIG_HOME`、`OPENCODE_CONFIG_DIR` 与 Windows `APPDATA` 并拒绝 `skill`**：仅设 `OPENCODE_CONFIG_DIR` 仍会合并读取 `~/.config/opencode/opencode.json`；Windows 下不隔离 `APPDATA` 会扫描 `%APPDATA%\opencode\skills`；且 OpenCode `v2.6.7` 会忽略 `OPENCODE_DISABLE_EXTERNAL_SKILLS=1` 并继续从宿主机 `~/.agents/skills` 注入技能摘要到 `instruction_blob`，只有同时重定向 `HOME`（Windows 含 `USERPROFILE`）并设置 `"skill": "deny"` 才能彻底杜绝外部技能目录泄漏。
- **切勿组合 `--standalone` 与 `--print-logs`**：`--standalone` 经由 `serve --stdio` 启动私有服务，附加 `--print-logs` 可能阻塞 stdio 通信导致进程挂起；排查问题可直接读取独立目录内的 `XDG_DATA_HOME/opencode/log/opencode.log`。
- **不要误减 `cache.read` 或漏加 `reasoning`**：与 Codex / AGY 相反，OpenCode 的 `part.tokens.input` 已经排除缓存，而 `part.tokens.output` 已经排除 `reasoning`。
- **正值 `cache_write` 默认记 `null`**：因 OpenCode 的 `part.tokens.cache.write` 合并报告写量且无 5m/1h TTL 细分字段，正值写量在 `parse_usage.py` 中会安全置为 `null`（并在 `notes` 保留原值），避免将 1h 缓存写误按 5m 费率换算。
- **企业远端配置提醒**：若当前账号绑定了自动下发远端配置的组织（org config）或 well-known 远端配置且注入了自定义 MCP / 规则，请核查后如实标注 `setup: "custom"`。
- **禁止切回默认非 JSON 输出**：`--format default` 仅输出人类可读文本，不包含每步 `tokens` 统计；务必保持 `--format json`。
