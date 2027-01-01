# Goose CLI（`goose-cli`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `goose-cli` |
| 版本查看命令 | `goose --version`（取纯版本号写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **原生支持 `setup: "clean"`（通过绝对路径 `GOOSE_PATH_ROOT` 隔离）**（`GOOSE_PATH_ROOT` 将配置、数据、状态、`.agents/plugins` 与 `.agents/agents` 全部隔离到全新空目录，搭配 `--with-builtin developer`、`CONTEXT_FILE_NAMES='[]'` 与 `--no-session` 即可实现纯净运行；若直接复用本机默认 `~/.config/goose/config.yaml`，须标 `"custom"`） |
| 推荐原始输出 | `goose run --output-format json`（单条完整 JSON，顶层 `metadata` 含累计四栏 Token）或 `--output-format stream-json`（末条 `type == "complete"` 事件） |
| 凭据与登录态 | 环境变量提供 API Key（如 `ANTHROPIC_API_KEY`、`OPENAI_API_KEY`、`GOOSE_PROVIDER__API_KEY`）配合 `GOOSE_DISABLE_KEYRING=1`；也支持系统 Keyring |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`（其下 `sandbox/` 已仅复制 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），将同级 `goose-root/` 绝对路径作为 `GOOSE_PATH_ROOT`（**官方源码 `paths.rs` 要求必须为绝对路径，相对路径会被忽略**）。在 `goose-root/config/config.yaml` 中写入仅启用内置 `developer` 扩展的最小配置（不加载第三方 MCP、`memory` 或 `summon`）：

```yaml
GOOSE_MODE: "auto"
GOOSE_TELEMETRY_ENABLED: false
extensions:
  developer:
    type: builtin
    name: developer
    enabled: true
    bundled: true
    timeout: 300
```

关键参数与环境变量说明（均来自 `aaif-goose/goose` 官方文档与源码）：

- `GOOSE_PATH_ROOT=<abs_path>`：重定向 `config/`、`data/`、`state/`、`.agents/plugins/` 与 `.agents/agents/` 到纯净临时目录。
- `GOOSE_DISABLE_KEYRING=1`：避免读取本机 Keyring 里的其他服务配置，直接通过环境变量提供本次待测 Provider 的 API Key。
- `GOOSE_MODE=auto`：无头模式下自动执行沙箱内的读写与命令工具，避免阻塞等待人工审批。
- `GOOSE_DISABLE_SESSION_NAMING=true`：禁止自动发起后台 AI 会话命名请求（避免额外未计入或干扰性的模型调用）。
- `CONTEXT_FILE_NAMES='[]'`：禁止自动加载 `.goosehints`、`AGENTS.md` 等上下文提示文件。
- `GOOSE_TELEMETRY_ENABLED=false`：关闭匿名遥测。
- `goose run --no-session --provider <provider> --model <model> --with-builtin developer --output-format json -i "$SANDBOX/prompt.txt"`：非交互读取题目文件执行、不写会话库，输出结构化 JSON 到 `logs/` 路径。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}" "${PPM_PROVIDER:?请按操作手册设置}"
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
GOOSE_ROOT="$RUN_DIR/goose-root"
RAW_LOG="$RUN_DIR/logs/goose-raw.json"
mkdir -p "$GOOSE_ROOT/config" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

cat > "$GOOSE_ROOT/config/config.yaml" <<'EOF'
GOOSE_MODE: "auto"
GOOSE_TELEMETRY_ENABLED: false
extensions:
  developer:
    type: builtin
    name: developer
    enabled: true
    bundled: true
    timeout: 300
EOF

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  GOOSE_PATH_ROOT="$GOOSE_ROOT" \
  GOOSE_DISABLE_KEYRING=1 \
  GOOSE_MODE=auto \
  GOOSE_DISABLE_SESSION_NAMING=true \
  GOOSE_TELEMETRY_ENABLED=false \
  CONTEXT_FILE_NAMES='[]' \
  goose run \
    --no-session \
    --provider "$PPM_PROVIDER" \
    --model "$PPM_MODEL" \
    --with-builtin developer \
    --output-format json \
    -i "$PPM_PROMPT" \
    > "$RAW_LOG"
)
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
if (-not $PpmProvider) { throw '请按操作手册设置 $PpmProvider' }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir    = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox   = Join-Path $RunDir "sandbox"
$GooseRoot = Join-Path $RunDir "goose-root"
$LogDir    = Join-Path $RunDir "logs"
$RawLog    = Join-Path $LogDir "goose-raw.json"
New-Item -ItemType Directory -Force -Path (Join-Path $GooseRoot "config"), $LogDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

@'
GOOSE_MODE: "auto"
GOOSE_TELEMETRY_ENABLED: false
extensions:
  developer:
    type: builtin
    name: developer
    enabled: true
    bundled: true
    timeout: 300
'@ | Out-File -LiteralPath (Join-Path $GooseRoot "config\config.yaml") -Encoding utf8

$Overrides = @{
  GOOSE_PATH_ROOT              = $GooseRoot
  GOOSE_DISABLE_KEYRING        = "1"
  GOOSE_MODE                   = "auto"
  GOOSE_DISABLE_SESSION_NAMING = "true"
  GOOSE_TELEMETRY_ENABLED      = "false"
  CONTEXT_FILE_NAMES           = "[]"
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
  goose run `
    --no-session `
    --provider $PpmProvider `
    --model $PpmModel `
    --with-builtin developer `
    --output-format json `
    -i $PpmPrompt `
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

- **模型与提供方**：`--provider <PROVIDER>` 与 `--model <MODEL>`（覆盖 `GOOSE_PROVIDER` 与 `GOOSE_MODEL`）。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：Goose CLI 未提供统一顶层 `--effort` 参数，而按 Provider 环境变量控制（均来自官方文档 `environment-variables.md`）：
  - Anthropic / Databricks：`CLAUDE_THINKING_TYPE`（`adaptive`、`enabled` 或 `disabled`）
  - Gemini 3：`GEMINI3_THINKING_LEVEL`（`low` 或 `high`）
  如实将实际生效档位写入 `metadata.json` 的 `effort`，未显式调节时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

Goose 源码（`crates/goose-cli/src/session/mod.rs`）中两种结构化格式均输出一致的累计 Token 字段：

1. **`--output-format json`**（顶层对象含 `messages` 与 `metadata`）：

```json
{
  "messages": [...],
  "metadata": {
    "total_tokens": 64200,
    "input_tokens": 60000,
    "output_tokens": 4200,
    "cache_read_input_tokens": 48000,
    "cache_write_input_tokens": 9500,
    "cost_usd": 0.18,
    "status": "completed"
  }
}
```

2. **`--output-format stream-json`**（末尾 `type == "complete"` 事件）：

```json
{
  "type": "complete",
  "total_tokens": 64200,
  "input_tokens": 60000,
  "output_tokens": 4200,
  "cache_read_input_tokens": 48000,
  "cache_write_input_tokens": 9500,
  "cost_usd": 0.18
}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

**官方源码实锤关键口径**（`crates/oi-kit-provider-types/src/conversation/token_usage.rs` 原文注释）：
> `input_tokens` is the total input including cache read/write tokens; the cache fields are breakdown subsets of it. Parsers for providers that report cache tokens separately from input (e.g. Anthropic, Bedrock) must fold them into `input_tokens`.

且官方 `environment-variables.md` 明确写明 `GOOSE_CACHE_TTL` 行为：**“Headless runs (`goose run`, subagents, scheduled recipes) always use `5m`”**（无头运行始终使用 5 分钟 Anthropic 缓存写，不会触发 1 小时缓存写，因此 `parse_usage.py` 对 `goose-cli` 保留正数 `cache_write_input_tokens` 为数值）。

| PPM 字段 | 原始字段来源 | 处理规则 |
| --- | --- | --- |
| `input` | `input_tokens - cache_read_input_tokens - cache_write_input_tokens` | `input_tokens` **已折叠包含缓存读与缓存写，必须扣减**；若 `input_tokens` 缺失或提供方支持缓存却未上报拆分字段，记 `null` |
| `cache_read` | `cache_read_input_tokens` | 直接取值；若字段缺失（`Option::None` 未序列化）记 `null`（明确确认该模型无缓存机制时才可记 `0`） |
| `cache_write` | `cache_write_input_tokens` | 直接取值（headless `goose run` 官方实锤固定 5 分钟写，正数予以保留）；无独立付费缓存写渠道且该字段缺失时记 `0`，无法确认时记 `null` |
| `output` | `output_tokens` | 直接取值 |

去重规则：

- `--output-format json` 只读取唯一的顶层 `metadata`；`--output-format stream-json` 只读取最后一条 `type == "complete"` 事件，二者均已是全会话累计总和（`accumulated_usage`），无需再次相加。

### 使用 `parse_usage.py` 解析示例

因 Goose 输出的 `metadata` / `complete` 不包含模型名称，建议解析时显式附带 `--model <model>`：

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness goose-cli --model "$PPM_MODEL" "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness goose-cli --model $PpmModel $RawLog
```

## 官方文档与注意事项

- 官方仓库：[aaif-goose/goose](https://github.com/aaif-goose/goose)
- CLI 命令参考：[CLI Commands](https://goose-docs.ai/docs/guides/goose-cli-commands)
- 非交互任务运行：[Running Tasks](https://goose-docs.ai/docs/guides/running-tasks)
- 配置文件与环境变量：[Configuration Files](https://goose-docs.ai/docs/guides/config-files) · [Environment Variables](https://goose-docs.ai/docs/guides/environment-variables)
- **`GOOSE_PATH_ROOT` 必须使用绝对路径**：源码 `Paths::validated_path_root()` 会静默忽略相对路径，误传相对路径将回退读取个人 `~/.config/goose/`，导致环境污染。
- **不要启用 `summon` 或第三方扩展**：源码 `paths.rs` 注释指出 `summon` 平台扩展会直接扫描 OS 主目录下的 `~/.claude/agents`；只启用 `developer` 扩展可避免跨工具代理污染。
- **不要配置多模型策略**：避免在 `config.yaml` 中启用 Lead/Worker 多模型切换或 `GOOSE_TOOLSHIM`，确保单次挑战固定单一模型。
