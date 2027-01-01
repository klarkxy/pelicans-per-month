# Factory Droid CLI（`factory-droid`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `factory-droid` |
| 版本查看命令 | `droid --version`（或 `droid -v`，取纯版本号写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **条件纯净 / 需人工确认**（`--settings` 为合并覆盖而非替换 `~/.factory/`，且 `--disable-builtin-skills` 仅关闭内置 skills、不关闭个人 `~/.factory/skills/`、`~/.agents/skills/` 与已装插件；确认本机无个人定制与外挂后才标 `"clean"`，否则标 `"custom"` 进展览馆） |
| 推荐原始输出 | `droid exec -o json`（单条最终 JSON，含完整 `usage` 对象）或 `-o stream-json` |
| 凭据与登录态 | 支持 `droid` 本地交互登录及 `FACTORY_API_KEY` 环境变量（CI/脚本推荐）；BYOK 自定义模型使用 `custom:<id>` |

## 纯净/非交互启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`（其下 `sandbox/` 已仅复制 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`，且上层目录无 `AGENTS.md` / `.factory/`），并在同级 `config/` 中写入临时隔离配置（关闭 hooks、云同步与自定义输出风格）：

```json
{
  "hooks": { "hooksDisabled": true },
  "cloudSessionSync": false,
  "outputStyle": "default"
}
```

关键参数说明（均来自 `docs.factory.com` 官方 `droid exec` 与 CLI Reference 文档）：

- `droid exec`：一次性非交互无头执行模式，任务结束后自动退出。
- `-f` / `--file <path>`：直接从文件读取提示词（传入 `<sandbox>/prompt.txt`）。
- `--cwd <abs_path>`：指定绝对路径工作目录为 `<sandbox>`。
- `--auto medium`：默认 `droid exec` 为只读模式；`medium` 档允许在沙箱内编辑文件与运行本地测试（`python3 acceptance.py pelican.html`）。请勿随意在非容器环境使用 `--skip-permissions-unsafe`。
- `--disable-builtin-skills`：关闭 Factory 预置内置 skills（注意：不会关闭用户/插件 skills，需另行核查）。
- `--settings <path>`：本次运行叠加合并的设置文件（优先级高于项目与用户设置，可确保 `hooks.hooksDisabled: true` 生效）。
- `--only-tools <ids>`：可选强约束，先运行 `droid exec --auto medium --list-tools` 查看当前模型可用的内置工具名，再显式只放行基础读写与命令工具（不包含任何 `MCP:*` 或自定义子代理工具），从而阻断已配置的用户 MCP server（但仍须同步核实个人 skills/插件/组织策略均为空）。
- `--no-telemetry`、`--no-cloud-sync`（需 CLI 1.29.0+）：关闭本次遥测与云端会话同步。
- `-o json`（或 `--output-format json`）：输出单行结构化 JSON 结果到标准输出，并重定向至 `logs/` 路径。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
ppm_effort_args=()
if [ -n "${PPM_EFFORT:-}" ]; then ppm_effort_args=(-r "$PPM_EFFORT"); fi
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
CLEAN_CFG="$RUN_DIR/config/droid-settings.json"
RAW_LOG="$RUN_DIR/logs/droid-raw.json"
mkdir -p "$RUN_DIR/config" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

cat > "$CLEAN_CFG" <<'EOF'
{
  "hooks": { "hooksDisabled": true },
  "cloudSessionSync": false,
  "outputStyle": "default"
}
EOF

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  droid exec \
    --cwd "$SANDBOX" \
    -f "$PPM_PROMPT" \
    --auto medium \
    --disable-builtin-skills \
    --settings "$CLEAN_CFG" \
    --no-telemetry \
    --no-cloud-sync \
    -m "$PPM_MODEL" \
    "${ppm_effort_args[@]}" \
    -o json \
    > "$RAW_LOG"
)
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
$PpmEffortArgs = @()
if ($PpmEffort) { $PpmEffortArgs = @("-r", $PpmEffort) }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir   = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox  = Join-Path $RunDir "sandbox"
$CfgDir   = Join-Path $RunDir "config"
$LogDir   = Join-Path $RunDir "logs"
$CleanCfg = Join-Path $CfgDir "droid-settings.json"
$RawLog   = Join-Path $LogDir "droid-raw.json"
New-Item -ItemType Directory -Force -Path $CfgDir, $LogDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

@'
{
  "hooks": { "hooksDisabled": true },
  "cloudSessionSync": false,
  "outputStyle": "default"
}
'@ | Out-File -LiteralPath $CleanCfg -Encoding utf8

$PrevConsoleEncoding = [Console]::OutputEncoding
$pushed = $false
try {
  [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  droid exec `
    --cwd $Sandbox `
    -f $PpmPrompt `
    --auto medium `
    --disable-builtin-skills `
    --settings $CleanCfg `
    --no-telemetry `
    --no-cloud-sync `
    -m $PpmModel `
    @PpmEffortArgs `
    -o json `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  [Console]::OutputEncoding = $PrevConsoleEncoding
}
```

## 模型与思考档参数

- **模型**：`-m` / `--model <id>`，支持 Factory 托管模型 ID 或 BYOK 自定义模型（`custom:<id>`，可通过 `droid exec --help` 查看精确列表）。为固定单一模型，关闭 `--mission` 和 `--spec-model`。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：`-r` / `--reasoning-effort <level>`（注意：在 `droid exec` 中 `-r` 表示 `--reasoning-effort`，与交互模式下 `-r` 表示 `--resume` 不同）。支持档位视模型而定（官方目录涵盖 `none`、`off`、`dynamic`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max`）；对 `custom:` BYOK 模型该参数不生效。如实填写到 `metadata.json` 的 `effort`，未支持时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

`droid exec -o json` 结束后输出单条 JSON 对象（`-o stream-json` 则在末尾输出带 `usage` 的 `type: "completion"` 事件）：

```json
{
  "type": "result",
  "subtype": "success",
  "is_error": false,
  "duration_ms": 5657,
  "num_turns": 1,
  "result": "...",
  "session_id": "8af22e0a-d222-42c6-8c7e-7a059e391b0b",
  "usage": {
    "input_tokens": 4,
    "output_tokens": 18,
    "cache_read_input_tokens": 13528,
    "cache_creation_input_tokens": 17913,
    "factory_credits": 36947,
    "ttft_ms": 2609
  }
}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

| PPM 字段 | 原始字段来源 | 处理规则 |
| --- | --- | --- |
| `input` | `usage.input_tokens` | 官方示例与文档表明 `input_tokens` **不含**缓存读与缓存写，**直接取值，不要扣减** |
| `cache_read` | `usage.cache_read_input_tokens` | 直接取值；缺失时记 `null` |
| `cache_write` | `usage.cache_creation.ephemeral_5m_input_tokens` / `usage.cache_creation_input_tokens` | **仅当存在明确 5 分钟缓存写明细且 `ephemeral_1h_input_tokens == 0`（且与总额一致）时保留正数**；显式 `0` 记 `0`；若仅有正数 `cache_creation_input_tokens` 而无 `cache_creation` TTL 拆分（无法证明全为 5 分钟写），`parse_usage.py` 默认将 `cache_write` 置为 `null` 并在 `notes` 保留原始写总量 |
| `output` | `usage.output_tokens` | 直接取值（`factory_credits` 为 Factory 平台积分，切勿混入 Token 计数） |

去重规则：

1. 使用 `-o json` 时直接读取唯一的顶层 `usage`；使用 `-o stream-json` 时仅读取最后一条 `type == "completion"`（或 `type == "result"`）事件的 `usage`，避免重复累加。
2. 如日志中出现 `usage.cache_creation.ephemeral_1h_input_tokens > 0`，或正数 `cache_creation_input_tokens` 缺少 5 分钟 TTL 证明，`cache_write` 一律置为 `null`。

### 使用 `parse_usage.py` 解析示例

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness factory-droid "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness factory-droid $RawLog
```

## 官方文档与注意事项

- Droid Exec 文档：[Droid Exec (Headless)](https://docs.factory.com/droid-exec/overview)
- CLI 参数参考：[Droid CLI Reference](https://docs.factory.com/droid-cli/cli-reference)
- 配置文件说明：[Droid Settings](https://docs.factory.com/droid-cli/settings)
- MCP 与 Skills 加载路径：[MCP](https://docs.factory.com/harness/mcp) · [Skills](https://docs.factory.com/harness/skills)
- **诚实标注 `setup`**：运行前请检查 `~/.factory/mcp.json`（或 `droid mcp list`）、`~/.factory/skills/`、`~/.agents/skills/` 与已启用插件；若存在活跃用户 MCP/插件/自定义 skills 且未通过 `--only-tools` 与 `disabledSkills` 彻底屏蔽，或存在组织托管 hooks/skills，请将 `metadata.json` 中的 `setup` 如实填为 `"custom"`（作品照常进入展览馆）。
- **禁止使用 `--mission`**：Mission 模式会拉起多模型 worker / validator 编排，不符合单次挑战固定单一模型的计量边界。
- **计时边界**：请以本地单调时钟记录整个 `droid exec` 进程执行耗时作为 `duration_ms`，不要依赖局部 `ttft_ms` 或仅模型 API 耗时。
