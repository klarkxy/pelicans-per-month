# GitHub Copilot CLI（`copilot-cli`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `copilot-cli` |
| 版本查看命令 | `copilot --version`（或 `copilot -v` / `copilot version`，取纯版本号写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **条件纯净 `setup: "clean"`**（通过隔离 `COPILOT_HOME` + `--no-custom-instructions` + `--disable-builtin-mcps` + `--disable-mcp-server=computer-use` + `--excluded-tools=task,skill` 并在隔离 `settings.json` 中用 `ignoredSkillsLocations` 屏蔽 `~/.agents/skills/` 可实现高纯度隔离；若直接复用日常 `~/.copilot/` 或存在企业远程托管技能，须标 `"custom"`） |
| 推荐原始输出 | `copilot -p ... --output-format=json`（JSONL，逐行输出事件，含 `assistant.usage` 与会话结束的 `session.shutdown` 汇总；会话同时落盘 `events.jsonl`） |
| 凭据与登录态 | 系统凭据库（`copilot login`）或环境变量 `COPILOT_GITHUB_TOKEN` / `GH_TOKEN` / `GITHUB_TOKEN`（需带 `Copilot Requests` 权限的 Fine-grained PAT 或 OAuth token，经典 `ghp_` 不可用） |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`（其下 `sandbox/` 已仅复制 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），将同级 `config/` 作为隔离 `COPILOT_HOME`，并在 `config/settings.json` 中排除跨工具全局技能目录 `~/.agents/skills`：

```json
{
  "ignoredSkillsLocations": ["~/.agents/skills"]
}
```

关键参数与环境变量说明（均来自 `docs.github.com` 官方 Copilot CLI Command Reference 与 Programmatic Reference）：

- `COPILOT_HOME=<clean_copilot_home>`：隔离用户配置目录（默认 `~/.copilot`），跳过个人 `mcp-config.json`、个人插件、个人技能与历史记忆；若本机使用系统凭据库或 `COPILOT_GITHUB_TOKEN`/`GH_TOKEN`，鉴权仍可正常工作（若无凭据库而把明文 token 存在 `~/.copilot/`，需改用环境变量鉴权或在该隔离目录重新 `copilot login`）。
- `-C <sandbox>`：启动前直接切换工作目录至独立沙箱。
- `-p <prompt>` / `--prompt=<prompt>`：非交互单次提示执行，完成后自动退出；配合 `--no-ask-user` 禁止中途向用户提问阻塞。
- `--allow-all-tools`（搭配 `-C <sandbox>` 且不传 `--allow-all-paths`）：自动放行沙箱内读写与本地命令执行，同时保持路径校验约束在沙箱内；附加 `--disallow-temp-dir` 禁止自动访问系统临时目录（若沙箱本身位于系统临时目录下，则省略 `--disallow-temp-dir`）。
- `--no-custom-instructions`：禁用 `AGENTS.md`、`CLAUDE.md`、`GEMINI.md`、`.github/copilot-instructions.md` 与 `.claude/rules/` 等全部自定义指令加载。
- `--disable-builtin-mcps` 与 `--disable-mcp-server=computer-use`：禁用内置 GitHub/浏览器/WorkIQ MCP 与桌面控制 MCP。
- `--excluded-tools=task,skill`：禁用子 Agent 委派（`task`）与自定义技能调用（`skill`）。
- `--no-auto-update`、`--disable-client-telemetry`：禁止后台静默换版与客户端遥测。
- `--output-format=json`：**切勿同时传 `-s` / `--silent`**（`-s` 会抑制统计与事件记录）；将完整 JSONL 重定向到 `logs/` 目录。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
ppm_effort_args=()
if [ -n "${PPM_EFFORT:-}" ]; then ppm_effort_args=("--effort=$PPM_EFFORT"); fi
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
CLEAN_HOME="$RUN_DIR/config"
RAW_LOG="$RUN_DIR/logs/copilot-raw.jsonl"
mkdir -p "$CLEAN_HOME" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

cat > "$CLEAN_HOME/settings.json" <<'EOF'
{
  "ignoredSkillsLocations": ["~/.agents/skills"]
}
EOF

PROMPT_TEXT="$(cat "$PPM_PROMPT")"

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  COPILOT_HOME="$CLEAN_HOME" \
  COPILOT_AUTO_UPDATE=false \
  copilot \
    -C "$SANDBOX" \
    -p "$PROMPT_TEXT" \
    --model="$PPM_MODEL" \
    "${ppm_effort_args[@]}" \
    --allow-all-tools \
    --no-ask-user \
    --no-auto-update \
    --no-custom-instructions \
    --disable-builtin-mcps \
    --disable-mcp-server=computer-use \
    --disable-client-telemetry \
    --excluded-tools=task,skill \
    --output-format=json \
    > "$RAW_LOG"
)
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
$PpmEffortArgs = @()
if ($PpmEffort) { $PpmEffortArgs = @("--effort=$PpmEffort") }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir    = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox   = Join-Path $RunDir "sandbox"
$CleanHome = Join-Path $RunDir "config"
$LogDir    = Join-Path $RunDir "logs"
$RawLog    = Join-Path $LogDir "copilot-raw.jsonl"
New-Item -ItemType Directory -Force -Path $CleanHome, $LogDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

@'
{
  "ignoredSkillsLocations": ["~/.agents/skills"]
}
'@ | Out-File -LiteralPath (Join-Path $CleanHome "settings.json") -Encoding utf8

$PromptText = Get-Content -Raw -Encoding utf8 -LiteralPath $PpmPrompt
$Overrides = @{
  COPILOT_HOME        = $CleanHome
  COPILOT_AUTO_UPDATE = "false"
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
  copilot `
    -C $Sandbox `
    -p $PromptText `
    "--model=$PpmModel" `
    @PpmEffortArgs `
    --allow-all-tools `
    --no-ask-user `
    --no-auto-update `
    --no-custom-instructions `
    --disable-builtin-mcps `
    --disable-mcp-server=computer-use `
    --disable-client-telemetry `
    --excluded-tools=task,skill `
    --output-format=json `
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

- **模型**：`--model=<MODEL>`（或环境变量 `COPILOT_MODEL`），例如 `claude-sonnet-5.5`、`claude-opus-5.5`、`gpt-6-astra`、`gpt-6-luna`、`gemini-4-hydrogen` 等（切勿传 `auto`，PPM 要求固定单一模型）。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：`--effort=<LEVEL>`（别名 `--reasoning-effort=<LEVEL>`），支持 `low`、`medium`、`high`、`xhigh`、`max`（具体可用档位以所选模型为准）。如实写入 `metadata.json` 的 `effort`，模型不支持时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

Copilot CLI 在 `--output-format=json`（以及会话持久化 `events.jsonl`）中发射两类标准 Token 事件（Schema 来自官方 `microsoft/copilot-sdk` `session-events.schema.json` 与 `usage-and-billing.md`）：

1. **会话结束汇总事件 `session.shutdown`**（推荐优先读取）：

```json
{
  "type": "session.shutdown",
  "data": {
    "shutdownType": "routine",
    "totalPremiumRequests": 1,
    "totalApiDurationMs": 31200,
    "currentModel": "claude-opus-5.5",
    "modelMetrics": {
      "claude-opus-5.5": {
        "usage": {
          "inputTokens": 98500,
          "outputTokens": 4200,
          "cacheReadTokens": 84000,
          "cacheWriteTokens": 12000,
          "reasoningTokens": 1800
        }
      }
    }
  }
}
```

2. **逐调用事件 `assistant.usage`**（若日志无 `session.shutdown` 时作为回退，按调用逐条累加）：

```json
{
  "type": "assistant.usage",
  "data": {
    "model": "claude-opus-5.5",
    "inputTokens": 32000,
    "outputTokens": 1400,
    "reasoningTokens": 600,
    "cacheReadTokens": 28000,
    "cacheWriteTokens": 3200,
    "cost": 1
  }
}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

**官方实锤关键口径**（`microsoft/copilot-sdk/docs/features/usage-and-billing.md` 原文）：
- `inputTokens` **已经包含** `cacheReadTokens` 与 `cacheWriteTokens`，**必须扣减**，绝不能相加！
- `reasoningTokens` 是 `outputTokens` 的子集，**不要重复相加**！
- 在 Chat Completions / Responses 接口上，若上游未上报缓存读，`cacheReadTokens` 会**缺省（absent）**，这与显式上报的 `0` 不同，缺省时不能当 `0` 猜填。

| PPM 字段 | 原始字段来源 | 处理规则 |
| --- | --- | --- |
| `input` | `inputTokens - cacheReadTokens - cacheWriteTokens` | **必须扣除缓存读与缓存写**（即使下方 `cache_write` 因 TTL 未证置为 `null`，仍须用已知原始 `cacheWriteTokens` 扣除以保持 `input` 精确）；若任一调用缺失 `cacheReadTokens`（未上报）导致无法拆分普通输入，记 `null` |
| `cache_read` | `cacheReadTokens` | 直接取值；缺省（未上报）时记 `null` |
| `cache_write` | `cacheWriteTokens` | 显式 `0` 记 `0`；因 Copilot 事件 Schema 不区分 5 分钟与 1 小时缓存写，**当 `cacheWriteTokens > 0` 且缺乏明确 5 分钟写证明时，`parse_usage.py` 默认将 `cache_write` 置为 `null` 并在 `notes` 保留原始写总量** |
| `output` | `outputTokens` | **已包含 `reasoningTokens`**，直接取值，勿重复累加 |

去重规则：

1. 优先读取最后一条 `type == "session.shutdown"` 的 `data.modelMetrics`，将其下各模型（应仅一个）的 `usage` 汇总，**切勿**再叠加前面的 `assistant.usage` 事件。
2. 仅当日志中没有 `session.shutdown` 时，才累加全部 `type == "assistant.usage"` 事件的 `data`（若有重复 `apiCallId` 则去重）。
3. `cost` / `totalPremiumRequests` 是 GitHub Copilot 高级请求倍率，不是 Token 数量。

### 使用 `parse_usage.py` 解析示例

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness copilot-cli "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness copilot-cli $RawLog
```

## 官方文档与注意事项

- 命令参考：[GitHub Copilot CLI command reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)
- 编程/无头参考：[GitHub Copilot CLI programmatic reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-programmatic-reference)
- 官方 CLI 仓库：[github/copilot-cli](https://github.com/github/copilot-cli)
- 官方 Usage 事件口径：[Copilot SDK Usage and billing metrics](https://github.com/microsoft/copilot-sdk/blob/main/docs/features/usage-and-billing.md)
- **注意请求制套餐与 PPM 榜单**：GitHub Copilot 订阅本身按请求次数计费，PPM 换算只匹配上游 `real-api-pricing` 的 Token 额度订阅行；无论是否直接对应某款订阅，只要四栏 Token 与纯净环境完整，都可正常汇总入对应 `(model, harness, effort)` 分组。
- **不要误用 `--fleet` 或 `--autopilot` 混用多模型**：内置 `explore`/`task` 等子代理默认指向不同模型，务必传 `--excluded-tools=task,skill` 禁用子代理委派。
- **企业策略与远程技能**：若账号受组织托管策略注入远程 skills/MCP 且无法在本地屏蔽，请将 `setup` 如实填为 `"custom"`。
