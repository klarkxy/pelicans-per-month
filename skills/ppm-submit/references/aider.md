# Aider（`aider`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `aider` |
| 版本查看命令 | `aider --version`（取纯版本号写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **原生支持 `setup: "clean"`（API Key 模式）**（Aider 本身无 MCP、Skill、插件或 `AGENTS.md` 自动加载机制；在独立空沙箱中配合 `--config <empty.yml>`、`--no-git`、`--no-restore-chat-history` 与单模型设置即可保持纯净。**但因 Usage 限制，若无独立精确计量来源，样本仍因缺项仅进展览馆**） |
| 推荐原始输出 | 终端 stdout 仅输出近似舍入文本（`Tokens: 12k sent...`）；`--analytics-log <file.jsonl>` 仅含不含缓存拆分的近似统计，**无法单独构成精确四栏 Token** |
| 凭据与登录态 | API Key 环境变量（如 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY`、`DEEPSEEK_API_KEY`、`GEMINI_API_KEY` 或 `--api-key provider=key`） |

## 纯净/非交互启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`（其下 `sandbox/` 已仅复制 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），在同级 `config/` 放空白 YAML 配置文件（避免读取 `~/.aider.conf.yml`），并将日志输出到 `logs/`。同时在 `sandbox/` 内预先创建空的 `pelican.html` 供 Aider 编辑，并显式将 `--weak-model` 固定为与 `--model` 相同，防止长程 `--auto-test` 返工时触发历史摘要调用第二个辅助模型。

关键参数说明（均来自 `Aider-AI/aider` 官方 `options.md`）：

- `--config <empty.yml>`（简写 `-c`）：显式指定空配置文件，屏蔽主目录 `~/.aider.conf.yml`。
- `--weak-model <MODEL>`：设为与 `--model` 完全相同，杜绝自动聊天摘要时偷偷混用弱模型。
- `--message-file <path>`（简写 `-f`）：从文件读取单条提示词并非交互执行，处理完成后退出（关闭交互式聊天）。
- `--yes-always`：自动确认全部提示，防止无头运行挂起。
- `--no-git`、`--no-auto-commits`、`--no-dirty-commits`：禁止扫描外部 Git 仓库或自动提交。
- `--no-restore-chat-history`、`--no-check-update`、`--no-show-release-notes`、`--analytics-disable`、`--disable-playwright`：禁用历史恢复、更新检查、遥测与浏览器安装提示。
- `--no-pretty`、`--no-stream`：输出纯文本日志，便于保存到 `logs/` 路径。
- `--read TASK.md --read svg_v1.py --read render_probe.py --read acceptance.py --read ppm.py`：以只读上下文提供题面与验收脚本，`pelican.html` 作为可编辑目标文件。
- `--auto-test --test-cmd "python3 acceptance.py pelican.html"`（可选）：允许 Aider 写入 `pelican.html` 后自动执行验收脚本并根据失败原因自主返工（Windows 将 `python3` 换为 `python`）。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
ppm_effort_args=()
if [ -n "${PPM_EFFORT:-}" ]; then ppm_effort_args=(--reasoning-effort "$PPM_EFFORT"); fi
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
EMPTY_CFG="$RUN_DIR/config/aider-empty.yml"
RAW_LOG="$RUN_DIR/logs/aider-raw.log"
mkdir -p "$RUN_DIR/config" "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done
: > "$EMPTY_CFG"
touch "$SANDBOX/pelican.html"

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD
  aider \
    --config "$EMPTY_CFG" \
    --model "$PPM_MODEL" \
    --weak-model "$PPM_MODEL" \
    "${ppm_effort_args[@]}" \
    --yes-always \
    --no-git \
    --no-auto-commits \
    --no-dirty-commits \
    --no-restore-chat-history \
    --no-check-update \
    --no-show-release-notes \
    --no-auto-lint \
    --analytics-disable \
    --disable-playwright \
    --no-pretty \
    --no-stream \
    --auto-test \
    --test-cmd "python3 acceptance.py pelican.html" \
    --read TASK.md \
    --read svg_v1.py \
    --read render_probe.py \
    --read acceptance.py \
    --read ppm.py \
    --message-file "$PPM_PROMPT" \
    pelican.html \
    > "$RAW_LOG" 2>&1
)
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
$PpmEffortArgs = @()
if ($PpmEffort) { $PpmEffortArgs = @("--reasoning-effort", $PpmEffort) }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir   = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox  = Join-Path $RunDir "sandbox"
$CfgDir   = Join-Path $RunDir "config"
$LogDir   = Join-Path $RunDir "logs"
$EmptyCfg = Join-Path $CfgDir "aider-empty.yml"
$RawLog   = Join-Path $LogDir "aider-raw.log"
New-Item -ItemType Directory -Force -Path $CfgDir, $LogDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}
"" | Out-File -LiteralPath $EmptyCfg -Encoding utf8
if (-not (Test-Path -LiteralPath (Join-Path $Sandbox "pelican.html"))) {
  "" | Out-File -LiteralPath (Join-Path $Sandbox "pelican.html") -Encoding utf8
}

$PrevConsoleEncoding = [Console]::OutputEncoding
$pushed = $false
try {
  [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
  Push-Location -LiteralPath $Sandbox -ErrorAction Stop
  $pushed = $true
  aider `
    --config $EmptyCfg `
    --model $PpmModel `
    --weak-model $PpmModel `
    @PpmEffortArgs `
    --yes-always `
    --no-git `
    --no-auto-commits `
    --no-dirty-commits `
    --no-restore-chat-history `
    --no-check-update `
    --no-show-release-notes `
    --no-auto-lint `
    --analytics-disable `
    --disable-playwright `
    --no-pretty `
    --no-stream `
    --auto-test `
    --test-cmd "python acceptance.py pelican.html" `
    --read TASK.md `
    --read svg_v1.py `
    --read render_probe.py `
    --read acceptance.py `
    --read ppm.py `
    --message-file $PpmPrompt `
    pelican.html `
    2>&1 | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  [Console]::OutputEncoding = $PrevConsoleEncoding
}
```

## 模型与思考档参数

- **模型**：`--model <MODEL>`（例如 `openai/gpt-5.6-luna`、`anthropic/claude-opus-5.5`、`deepseek/deepseek-v4-pro`），并务必同时传 `--weak-model <同一 MODEL>`。**切勿启用 `--architect` 搭配不同的 `--editor-model`**，确保单次挑战只消耗单一模型。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：`--reasoning-effort <LEVEL>`（如 `low`、`medium`、`high`）或 `--thinking-tokens <N>`（思考预算，传 `0` 关闭）。如实写入 `metadata.json` 的 `effort`，模型不支持或未指定时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

**源码核实结论（缺项必须填 `null`，仅进入展览馆）**：

核查 `Aider-AI/aider` 源码 `aider/coders/base_coder.py`（`calculate_and_show_tokens_and_cost` 与 `show_usage_report`）确认：

1. **终端文本输出不是精确整数**：Aider 打印的 `Tokens: 12k sent, 3.4k cache write, 8.1k cache hit, 1.5k received.` 经 `format_tokens()` 做了 `k` / `M` 舍入展示，**无法还原精确非负整数**；且对 Anthropic 渠道，其 `sent` 已把 `cache_creation_input_tokens` 加进了 `message_tokens_sent`。
2. **`--analytics-log <file.jsonl>` 缺少缓存拆分**：`message_send` 事件仅写入 `prompt_tokens`、`completion_tokens`、`total_tokens`、`cost`、`total_cost`，**不包含 `cache_read` 与 `cache_write` 字段**；且在 Anthropic 渠道下 `prompt_tokens` 已混入 `cache_write`，在 OpenAI / DeepSeek 渠道下 `prompt_tokens` 已含 `cache_read`。

因此，**内置 `parse_usage.py` 不支持从 Aider 自身输出还原精确四栏**：

| PPM 字段 | 仅依赖 Aider 自身输出时的合规填法 | 说明 |
| --- | --- | --- |
| `input` | `null` | 终端为舍入值，`--analytics-log` 无法扣除缓存读/写 |
| `cache_read` | `null` | 终端为舍入值，`--analytics-log` 未记录 |
| `cache_write` | `null` | 终端为舍入值，`--analytics-log` 未记录 |
| `output` | `null`（若关闭缓存且通过 `--analytics-log` 确认了精确 `completion_tokens` 且含推理，可仅核实填入 `output`） | 无法核实精确整数或无法确认是否含推理 Token 时一律填 `null` |

> **如何获取完整四栏**：若你在本地通过透明 API 代理/网关或上游控制台单次调用明细记录了本次隔离会话全部 HTTP 响应的原始 `usage` JSON，可按 `docs/SPEC.md` 精确去重累加并在 PR 正文 `Usage` 行注明依据；仅凭 Aider 自身输出投稿时，缺项填 `null` 即可合法进入展览馆展出，切勿把舍入文本（如 `12k`）估算为整数提交！

## 官方文档与注意事项

- 官方仓库：[Aider-AI/aider](https://github.com/Aider-AI/aider)
- CLI 参数参考：[Aider Options Reference](https://aider.chat/docs/config/options.html)
- **检查环境变量残留**：运行前确认未全局导出 `AIDER_READ`、`AIDER_ARCHITECT`、`AIDER_EDITOR_MODEL`、`AIDER_WEAK_MODEL`、`AIDER_MODEL_SETTINGS_FILE` 等环境变量，避免向沙箱注入隐藏提示词或混用辅助模型。
- **提示词缓存开关**：Aider 默认 `--no-cache-prompts`（`False`）；若启用 `--cache-prompts`（或 `--cache-keepalive-pings`），缓存命中与写入同样无法从 Aider 自身日志精确拆分四栏。
- **计时边界**：从启动 `aider` 进程前记录单调时钟，待其退出并完成最后一轮自测后停表；不要包含事前创建空配置或事后打包耗时。
