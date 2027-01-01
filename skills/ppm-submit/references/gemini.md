# Gemini CLI（`gemini-cli`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `gemini-cli` |
| 版本查看命令 | `gemini --version`（输出形如 `0.74.1`，直接写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **支持 `setup: "clean"`**（CLI 参数叠加临时 `GEMINI_CLI_SYSTEM_SETTINGS_PATH` 系统覆盖，完整保留 OAuth 登录态） |
| 推荐原始输出 | **`-o json`**（务必用 `json`，**切勿用 `-o stream-json` 核算用量**，后者会丢弃 `thoughts` 思考 token！） |
| 凭据与登录态 | 不改 `GEMINI_CLI_HOME`，通过 `GEMINI_CLI_SYSTEM_SETTINGS_PATH` 覆盖全局设置，完整保留 `~/.gemini/` 下的 Google OAuth 登录态 |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步创建的独立临时目录 `$RUN_DIR`（Windows 为 `$RunDir`，内含 `sandbox/`、`config/`、`logs/` 子目录，位于 Git 仓库外部；`sandbox/` 仅放入 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`）。先在 `config/` 目录生成临时系统覆盖文件 `gemini-clean.json`（Gemini CLI 设置合并中 `System` 作用域优先级高于 `User` 与 `Workspace`）：

```json
{
  "admin": {
    "extensions": { "enabled": false },
    "mcp": { "enabled": false }
  },
  "skills": { "enabled": false },
  "hooksConfig": { "enabled": false },
  "experimental": { "enableAgents": false },
  "context": { "fileName": "__PPM_NO_CONTEXT__.md" }
}
```

关键隔离参数说明：

- `GEMINI_CLI_SYSTEM_SETTINGS_PATH=<gemini-clean.json>`：一次性关闭用户全局 Extensions、MCP、Skills（含 `~/.gemini/skills` 与 `~/.agents/skills`）、Hooks、Subagents，并把 `GEMINI.md` 上下文文件名改为不存在的占位名，同时完整保留 Google 订阅 OAuth 登录。
- 清除 `GEMINI_SYSTEM_MD`：防止宿主机继承的自定义系统提示环境变量泄漏进本次运行。
- `-e none`：Gemini CLI 内置的专用魔术值，关闭所有已安装扩展且不报错。
- `--allowed-mcp-server-names __none__`：传入不存在的占位服务名以双保险屏蔽所有 MCP 服务器（**注意**：不能传空值，原因见末尾常见坑）。
- `--approval-mode yolo`：在独立空沙箱目录内自动批准文件写入与 `acceptance.py` 本地自测。
- `--skip-trust`：本次会话信任空沙箱目录，防止非交互模式因工作区信任提示阻塞。
- `-o json`：输出完整 `stats.models.<model>.tokens`（包含 `thoughts` 思考 token）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
CLEAN_CFG="$RUN_DIR/config/gemini-clean.json"
RAW_LOG="$RUN_DIR/logs/gemini-raw.json"
mkdir -p "$RUN_DIR/config" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

cat > "$CLEAN_CFG" <<'EOF'
{
  "admin": {
    "extensions": { "enabled": false },
    "mcp": { "enabled": false }
  },
  "skills": { "enabled": false },
  "hooksConfig": { "enabled": false },
  "experimental": { "enableAgents": false },
  "context": { "fileName": "__PPM_NO_CONTEXT__.md" }
}
EOF

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD GEMINI_SYSTEM_MD
  GEMINI_CLI_SYSTEM_SETTINGS_PATH="$CLEAN_CFG" \
    gemini \
      -e none \
      --allowed-mcp-server-names __none__ \
      --approval-mode yolo \
      --skip-trust \
      -m "$PPM_MODEL" \
      -o json \
      -p "" \
      < "$PPM_PROMPT" \
      > "$RAW_LOG"
)
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir   = (Resolve-Path -LiteralPath $RunDir).Path
$Sandbox  = Join-Path $RunDir "sandbox"
$CfgDir   = Join-Path $RunDir "config"
$LogsDir  = Join-Path $RunDir "logs"
$CleanCfg = Join-Path $CfgDir "gemini-clean.json"
$RawLog   = Join-Path $LogsDir "gemini-raw.json"
New-Item -ItemType Directory -Force -Path $CfgDir, $LogsDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

@'
{
  "admin": {
    "extensions": { "enabled": false },
    "mcp": { "enabled": false }
  },
  "skills": { "enabled": false },
  "hooksConfig": { "enabled": false },
  "experimental": { "enableAgents": false },
  "context": { "fileName": "__PPM_NO_CONTEXT__.md" }
}
'@ | Set-Content -LiteralPath $CleanCfg -Encoding utf8

$pushed            = $false
$prevOutEnc        = $OutputEncoding
$prevConsoleOutEnc = [Console]::OutputEncoding
$prevSysCfg        = [Environment]::GetEnvironmentVariable("GEMINI_CLI_SYSTEM_SETTINGS_PATH", "Process")
$prevSysMd         = [Environment]::GetEnvironmentVariable("GEMINI_SYSTEM_MD", "Process")
try {
  $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
  $OutputEncoding = $utf8NoBom
  [Console]::OutputEncoding = $utf8NoBom
  [Environment]::SetEnvironmentVariable("GEMINI_CLI_SYSTEM_SETTINGS_PATH", $CleanCfg, "Process")
  [Environment]::SetEnvironmentVariable("GEMINI_SYSTEM_MD", $null, "Process")
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  Get-Content -LiteralPath $PpmPrompt -Raw -Encoding utf8 |
    gemini `
      -e none `
      --allowed-mcp-server-names __none__ `
      --approval-mode yolo `
      --skip-trust `
      -m $PpmModel `
      -o json `
      -p "" `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  $OutputEncoding = $prevOutEnc
  [Console]::OutputEncoding = $prevConsoleOutEnc
  [Environment]::SetEnvironmentVariable("GEMINI_CLI_SYSTEM_SETTINGS_PATH", $prevSysCfg, "Process")
  [Environment]::SetEnvironmentVariable("GEMINI_SYSTEM_MD", $prevSysMd, "Process")
}
```

## 模型与思考档参数

- **模型**：`-m <model>`（或 `--model <model>`），可先运行 `gemini --list-models` 查看当前账号可用模型 ID。请固定单一模型，避免使用自动路由的 `auto`。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：Gemini CLI 无独立的 `--effort` 命令行参数；未在 `modelConfigs.customOverrides` 中自定义 `thinkingConfig.thinkingLevel` 时，按所选模型的默认思考配置运行，`metadata.json` 的 `effort` 填 `default`（或若在配置覆盖中显式设定了档位，则填对应小写档位名）。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

使用 `-o json` 时，stdout 输出完整会话结果与按模型分桶的累计统计：

```json
{
  "session_id": "a1b2c3d4-...",
  "response": "...",
  "stats": {
    "models": {
      "gemini-3.1-pro-preview": {
        "api": {
          "totalRequests": 5,
          "totalErrors": 0,
          "totalLatencyMs": 41200
        },
        "tokens": {
          "input": 3200,
          "prompt": 12000,
          "candidates": 2100,
          "total": 15600,
          "cached": 8800,
          "thoughts": 1500,
          "tool": 0
        }
      }
    },
    "tools": {
      "totalCalls": 7
    }
  }
}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

| PPM 字段 | 原始字段来源（`stats.models.<model>.tokens`） | 处理规则 |
| --- | --- | --- |
| `input` | `tokens.input`（或当仅存在 `prompt` 与 `cached` 时取 `max(0, tokens.prompt - tokens.cached)`）+ `tokens.tool` | Gemini CLI 的 `tokens.prompt` 包含 `cached`，而 **`tokens.input` 已经计算过 `max(0, prompt - cached)`**，直接取 `tokens.input`，**切勿再次扣减 `cached`**！`tokens.tool`（`toolUsePromptTokenCount`）独立于 `prompt`，非零时并入输入并在 `notes` 说明 |
| `cache_read` | `tokens.cached` | 直接取值 |
| `cache_write` | 无 | Gemini 隐式缓存无独立写费，按 `docs/SPEC.md` 填 **`0`** |
| `output` | `tokens.candidates + tokens.thoughts` | Gemini API 的 `candidates` **不含**思考 token，**必须把 `tokens.thoughts` 加回 `candidates`**！若某日志缺失 `thoughts` 字段且无法确认思考用量为零，应记 `null` |

多模型与累加规则：

- `stats.models.<model>.tokens` 本身已是整场会话该模型的累计总计，无需逐轮叠加。
- 若 `stats.models` 中出现多个模型键（例如内部路由/循环检测辅助调用），需将所有参与模型的四项分别累加并在 PR 的 `Usage` 行说明；同时确保未使用 `auto` 路由导致主作画模型不固定。

### 使用 `parse_usage.py` 解析示例

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness gemini-cli "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness gemini-cli $RawLog
```

## 注意事项与常见坑

- **切勿使用 `-o stream-json` 核算用量**：实测 Gemini CLI 的 `StreamJsonFormatter` 只输出 `input_tokens`、`input`、`output_tokens`（仅等于 `candidates`）、`cached` 与 `total_tokens`，**完全省略了 `thoughts` 思考 token**，会导致 `output` 严重低估！核算用量请一律使用 `-o json`。
- **`--allowed-mcp-server-names` 不可传空数组**：Gemini CLI 只有在白名单列表**非空**时才会拦截未列入的 MCP 服务器；传入不存在的占位名（如 `__none__`）并配合 `admin.mcp.enabled: false` 才能彻底屏蔽全部 MCP。
- **关于 `-s/--sandbox`**：Gemini CLI 的 `-s` 依赖本机容器运行时（Docker / Podman，或 macOS Seatbelt）；Windows 原生未装容器运行时请勿盲目传 `-s`，以免启动直接失败。
- **切勿篡改 `GEMINI_CLI_HOME`**：改写 `GEMINI_CLI_HOME` 会让 CLI 找不到 `~/.gemini/` 中保存的 Google OAuth 凭据，导致要求重新登录。使用 `GEMINI_CLI_SYSTEM_SETTINGS_PATH` 即可在不影响登录态的前提下覆盖全部用户设置。
