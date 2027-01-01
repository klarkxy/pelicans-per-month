# Antigravity CLI（`agy-cli`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `agy-cli` |
| 版本查看命令 | `agy --version`（输出形如 `1.6.4`，直接写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **有条件支持 `setup: "clean"`**（CLI 参数 + `--settings` 可隔离共享 server、斜杠技能展开与 MCP 调用，运行前仍须确认全局 `~/.gemini/GEMINI.md`、`~/.gemini/config/` 与 `~/.agents/skills/` 无生效的自定义规则/技能/插件/Hooks） |
| 推荐原始输出 | `--output-format stream-json`（首条 `event == "init"` 自带 `init.model` 且保留逐步骤工具轨迹可供审计，末条 `event == "result"` 含整场累计 `usage`；`--output-format json` 仅输出单条最终 JSON，不含模型名与工具轨迹） |
| 凭据与登录态 | `-p` 无头模式直接复用已登录的 Antigravity 账号凭据（需先完成一次交互式 `agy login`） |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步创建的独立临时目录 `$RUN_DIR`（Windows 为 `$RunDir`，内含 `sandbox/`、`config/`、`logs/` 子目录，位于 Git 仓库外部；`sandbox/` 仅放入 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`）。先在 `config/` 目录准备临时设置覆盖文件 `agy-clean.json`（`--settings` 仅对本次会话生效，不会写回 `~/.gemini/antigravity-cli/settings.json`）：

```json
{
  "disableSlashCommands": true,
  "enableTerminalSandbox": true,
  "toolPermission": "proceed-in-sandbox",
  "allowNonWorkspaceAccess": false,
  "permissions": {
    "allow": ["command(*)"],
    "deny": ["mcp(*)"]
  }
}
```

关键隔离参数说明：

- `--disable-slash-commands`：在 `-p` 无头模式下禁止斜杠命令与技能自动展开。
- `--no-server`：启动独立的内置 language server，不附着本机共享常驻 CLI server，避免串会话状态。
- `--sandbox`：启用 OS 原生终端沙箱（Linux namespaces / macOS seatbelt / Windows 11 24H2+ AppContainer；如宿主机不支持则自动回退无效果）。
- `--settings <agy-clean.json>`：通过 `permissions.deny: ["mcp(*)"]` 利用 `Deny > Ask > Allow` 最高优先级封锁全部本地与远程 MCP 工具调用（即使使用 `--dangerously-skip-permissions`，`deny` 规则依然生效）。
- `--dangerously-skip-permissions`：当宿主机未具备终端沙箱或需要全自动完成沙箱内读写与 `acceptance.py` 自测时可附加此参数；在空沙箱目录下同时保留 `permissions.deny: ["mcp(*)"]`。
- `--output-format stream-json`：推荐输出格式，按行输出 NDJSON 事件流，首条 `event == "init"` 自动携带 `init.model`，过程 `event == "step_update"` 保留完整工具调用轨迹便于公平红线审计，末条 `event == "result"` 输出整场累计 `usage`；如仅需最终单条 JSON，也可使用 `--output-format json`（但解析时须手传 `--model` 且无工具轨迹）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
CLEAN_CFG="$RUN_DIR/config/agy-clean.json"
RAW_LOG="$RUN_DIR/logs/agy-raw.jsonl"
mkdir -p "$RUN_DIR/config" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

cat > "$CLEAN_CFG" <<'EOF'
{
  "disableSlashCommands": true,
  "enableTerminalSandbox": true,
  "toolPermission": "proceed-in-sandbox",
  "allowNonWorkspaceAccess": false,
  "permissions": {
    "allow": ["command(*)"],
    "deny": ["mcp(*)"]
  }
}
EOF

PROMPT_TEXT="$(cat "$PPM_PROMPT")"
(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  agy -p "$PROMPT_TEXT" \
    --disable-slash-commands \
    --no-server \
    --sandbox \
    --settings "$CLEAN_CFG" \
    --dangerously-skip-permissions \
    --model "$PPM_MODEL" \
    --output-format stream-json \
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
$CleanCfg = Join-Path $CfgDir "agy-clean.json"
$RawLog   = Join-Path $LogsDir "agy-raw.jsonl"
New-Item -ItemType Directory -Force -Path $CfgDir, $LogsDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

@'
{
  "disableSlashCommands": true,
  "enableTerminalSandbox": true,
  "toolPermission": "proceed-in-sandbox",
  "allowNonWorkspaceAccess": false,
  "permissions": {
    "allow": ["command(*)"],
    "deny": ["mcp(*)"]
  }
}
'@ | Set-Content -LiteralPath $CleanCfg -Encoding utf8

$PromptText        = Get-Content -LiteralPath $PpmPrompt -Raw -Encoding utf8
$pushed            = $false
$prevConsoleOutEnc = [Console]::OutputEncoding
try {
  [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  agy -p $PromptText `
    --disable-slash-commands `
    --no-server `
    --sandbox `
    --settings $CleanCfg `
    --dangerously-skip-permissions `
    --model $PpmModel `
    --output-format stream-json `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  [Console]::OutputEncoding = $prevConsoleOutEnc
}
```

## 模型与思考档参数

- **模型 slug 与 `metadata.json` 映射**：先用 `agy models` 查看可用模型。下列 Gemini slug 的思考档单独填入 `effort`，模型名按[模型标识](../../../docs/SPEC.md#模型标识)填写。
  - `gemini-4-neon-{low,medium,high,xhigh}` → `metadata.json` 填 `"model": "gemini-4-neon"` 与对应 `"effort"`
  - `gemini-4-carbon-{low,medium,high}` → `metadata.json` 填 `"model": "gemini-4-carbon"` 与对应 `"effort"`
  - `gemini-helium-{low,medium,high,xhigh}` → `metadata.json` 填 `"model": "gemini-helium"` 与对应 `"effort"`
  - `gemini-4-hydrogen-{low,medium,high,xhigh}` → `metadata.json` 填 `"model": "gemini-4-hydrogen"` 与对应 `"effort"`
  - **切勿选择多模型协作的 `Orchestrator`**（如 `gemini-pro-orchestrator-neon`、`gemini-pro-orchestrator`），因为 `docs/SPEC.md` 要求单次挑战固定单一实际模型。
- **思考档**：示例使用含思考档的 slug。若客户端要求独立传参，按所选档位补上 `--effort`，不要重复指定。选用上述带档位后缀的 `--model` slug 时即固定对应思考档；CLI 亦提供 `--effort <level>`（`none`、`low`、`medium`、`high`、`xhigh`、`max`，不同模型支持子集不同），请将实际生效档位写入 `metadata.json` 的 `effort`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

使用 `--output-format stream-json` 时，首行 `event == "init"` 披露实际加载模型 `init.model`，过程包含多条 `event == "step_update"`（含每步工具调用与分步 `usage`），末行输出一条 `event == "result"`，其 `result.usage` 为整场会话全部步骤的累计总和（`--output-format json` 仅输出与 `result` 同构的单条最终 JSON，不含 `init.model` 与工具轨迹）。

以下为一次多轮实测 `stream-json` 会话（4 个模型响应步骤）的典型首尾事件结构：

```json
{"event":"init","conversation_id":"055a398f-db14-4c5f-abbb-1bf03f8120a7","init":{"model":"gemini-4-hydrogen-low","permission_mode":"always-proceed"}}
{"event":"step_update","step_update":{"step_index":2,"state":"DONE","step_type":"agent_response","usage":{"input_tokens":20695,"output_tokens":179,"thinking_tokens":102,"cache_read_tokens":0,"total_tokens":20874}}}
{"event":"step_update","step_update":{"step_index":5,"state":"DONE","step_type":"agent_response","usage":{"input_tokens":5069,"output_tokens":7302,"thinking_tokens":2673,"cache_read_tokens":20696,"total_tokens":12371}}}
{"event":"step_update","step_update":{"step_index":7,"state":"DONE","step_type":"agent_response","usage":{"input_tokens":7327,"output_tokens":92,"thinking_tokens":33,"cache_read_tokens":25763,"total_tokens":7419}}}
{"event":"step_update","step_update":{"step_index":9,"state":"DONE","step_type":"agent_response","usage":{"input_tokens":2328,"output_tokens":387,"thinking_tokens":28,"cache_read_tokens":31041,"total_tokens":2715}}}
{"event":"result","result":{"conversation_id":"055a398f-db14-4c5f-abbb-1bf03f8120a7","status":"SUCCESS","duration_seconds":53.11,"num_turns":1,"usage":{"input_tokens":35419,"output_tokens":7960,"thinking_tokens":2836,"cache_read_tokens":77500,"total_tokens":43379}}}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

由上述多轮实测可见，`agy` 的每步与汇总 `usage` 均满足严格恒等式：

- `input_tokens + output_tokens == total_tokens`（例如 `35419 + 7960 == 43379`，**不含** `cache_read_tokens`）
- **`input_tokens` 本身已是未命中缓存的纯新增输入**（多轮会话中累计 `cache_read_tokens` 常见大于 `input_tokens`，例如上例 `35419 < 77500`）
- `thinking_tokens <= output_tokens`（`output_tokens` **已包含** `thinking_tokens`）

据此映射如下：

| PPM 字段 | 原始字段来源 | 处理规则 |
| --- | --- | --- |
| `input` | `usage.input_tokens` | `input_tokens` **已是非缓存输入（不含 `cache_read_tokens`），直接取值，切勿减去 `cache_read_tokens`**；若日志缺少缓存写字段且模型为 Anthropic 或未知模型（例如 `--output-format json` 未传 `--model`），因尚未证实是否折叠 Anthropic 缓存写，按保守原则 **`input` 与 `cache_write` 均置为 `null`** |
| `cache_read` | `usage.cache_read_tokens` | 直接取值 |
| `cache_write` | 无该字段 | Gemini 等无独立缓存写费模型（由 `stream-json` 的 `init.model` 自动识别或通过 `--model` 指定）填 **`0`**；Anthropic 或未知模型因输出未披露写量必须填 **`null`** |
| `output` | `usage.output_tokens` | `output_tokens` **已包含** `thinking_tokens`，**直接取 `output_tokens`，切勿再加 `thinking_tokens`** |

去重规则：

- 解析 `stream-json` 时，**只取末条 `event == "result"` 的 `result.usage`**；切勿把前面 `step_update` 里的分步 `usage` 与 `result.usage` 叠加（若流中缺少 `event == "result"`，解析器会直接报错而不会回退到不完整的 `step_update`）。
- 若运行未正常完成（`status != "SUCCESS"`），需结合 `error` 字段排查原因。

### 使用 `parse_usage.py` 解析示例

- 使用推荐的 `--output-format stream-json` 时，`parse_usage.py` 会自动从首条 `event == "init"` 提取 `init.model` 并识别 Gemini 零缓存写口径（无需手传 `--model`）。
- 若改用 `--output-format json`（顶层 JSON 不包含模型名），调用 `parse_usage.py` 时请**务必追加 `--model <id>`**（例如 `--model gemini-4-neon-high`），否则因无法确认后端模型，解析器会按保守原则将 `cache_write` 与 `input` 均置为 `null`。

Linux / macOS（bash）：

```bash
# stream-json（自动识别 init.model）
python3 skills/ppm-submit/scripts/parse_usage.py --harness agy-cli "$RAW_LOG"

# json 模式（顶层无模型名时务必追加 --model）
python3 skills/ppm-submit/scripts/parse_usage.py --harness agy-cli --model "$PPM_MODEL" "$RUN_DIR/logs/agy-raw.json"
```

Windows（PowerShell）：

```powershell
# stream-json（自动识别 init.model）
python skills/ppm-submit/scripts/parse_usage.py --harness agy-cli $RawLog

# json 模式（顶层无模型名时务必追加 --model）
python skills/ppm-submit/scripts/parse_usage.py --harness agy-cli --model $PpmModel (Join-Path $LogsDir "agy-raw.json")
```

## 注意事项与常见坑

- **全局规则与技能目录隔离边界（重要）**：`agy` 目前没有单个命令行开关能临时屏蔽全局用户指令、自定义技能、插件或 Hooks。运行前务必检查 `agy plugin list`、`agy mcp list` 以及以下全部本机全局目录：
  - `~/.gemini/GEMINI.md`（全局用户指令）
  - `~/.gemini/config/`（含全局 `AGENTS.md` / `always_on` rules、已启用的 plugins 与 hooks）
  - `~/.agents/skills/`（全局自定义技能目录）
  - 若上述目录均无生效的自定义规则/技能/插件/Hooks（或已事先禁用/清空），配合上述纯净命令与空沙箱目录可填 `"setup": "clean"`；
  - 若宿主机仍存在生效中的全局自定义规则/技能/插件/Hooks 且未清理，必须如实填 `"setup": "custom"`（作品仍可进入展览馆，但不参与正式榜单统计）。
- **Windows 行内 JSON 传参坑**：在 Windows PowerShell 中不要把大段 JSON 直接内联传给 `--settings '{...}'`，务必先写入临时 `.json` 文件再传文件路径，避免引号被 shell 剥离。
- **不要误用 `duration_seconds` 替代自计时**：`duration_seconds` 可作核对参考，但请仍以编排侧单调时钟起止差记录 `duration_ms`。
- **检查 `status` 字段**：无头模式下如果工具被权限拦截可能会软拒绝但退出码仍为 `0`，请检查返回 JSON 的 `status` 与产物 `pelican.html` 验收结果。
