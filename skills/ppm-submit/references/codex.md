# Codex CLI（`codex-cli`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `codex-cli` |
| 版本查看命令 | `codex --version`（输出形如 `codex-cli 0.179.0`，取版本号 `0.179.0` 写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **有条件支持 `setup: "clean"`**（需配合配置/特性禁用参数，并在运行前确认 `$CODEX_HOME/skills` 与 `~/.agents/skills` 中无任何个人自定义技能） |
| 推荐原始输出 | `codex exec --json`（stdout 输出 JSONL 事件流） |
| 凭据与登录态 | `--ignore-user-config` 跳过 `$CODEX_HOME/config.toml`，同时保留 `$CODEX_HOME` 中的登录凭据 |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步创建的独立临时目录 `$RUN_DIR`（Windows 为 `$RunDir`，内含 `sandbox/` 与 `logs/` 子目录，位于 Git 仓库外部；`sandbox/` 仅放入 `prompt.txt`、`TASK.md`、`acceptance.py`、`ppm.py`），并将 JSONL 事件流写入 `logs/` 目录下。

关键隔离参数说明：

- `--ignore-user-config`：不加载 `$CODEX_HOME/config.toml`（同时屏蔽其中配置的用户 MCP 服务器、默认 profile 与自定义选项），保留 `$CODEX_HOME` 登录认证。
- `--ignore-rules`：不加载用户或项目 execpolicy `.rules` 文件。
- `--no-subagents` 与 `--disable multi_agent`：禁用子 Agent 工具，确保单会话直接作画。
- `--disable plugins`、`--disable hooks`、`--disable apps`：关闭插件、Hooks 与外部应用连接器。
- `--disable memories`、`--disable image_generation`：关闭默认启用的跨会话个人记忆（`memories`）与内置生图能力（`image_generation`），防止引入历史上下文或内置生图干扰。
- `-c project_doc_max_bytes=0`：将 `AGENTS.md` / `AGENTS.override.md` 读取上限设为 `0`，防止加载全局 `$CODEX_HOME/AGENTS.md`。
- `-c 'approval_policy="never"'` 与 `-s workspace-write`（Linux / macOS 优先）：配合 `--ignore-user-config` 时，非交互 `codex exec` 默认审批策略仍会要求人工确认并拒绝执行，因此须显式关闭审批提示，同时将命令执行限制在工作区可写沙箱内。
- `--dangerously-bypass-approvals-and-sandbox`（Windows 及未受信任临时目录降级场景）：在未受信任的新建临时目录（尤其是 Windows 原生终端）下，`-s workspace-write` 会静默降级为 `read-only` 沙箱并拦截写入；此时须改用该参数，并严格留在独立空沙箱内运行且事后审计 `codex-raw.jsonl` 中的全部 `command_execution` 事件。
- `--skip-git-repo-check`：允许在非 Git 仓库的空沙箱目录执行。
- `--ephemeral`：不将本次会话落盘持久化。
- `-C <sandbox_dir>`：指定独立沙箱工作根目录。
- `--json`：以 JSONL 格式输出结构化事件（含 `turn.completed` 用量）。

### Linux / macOS（bash）

```bash
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制四个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
RAW_LOG="$RUN_DIR/logs/codex-raw.jsonl"
mkdir -p "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

(
  cd "$RUN_DIR" || exit 1
  unset OLDPWD
  codex exec \
    --ignore-user-config \
    --ignore-rules \
    --no-subagents \
    --disable multi_agent \
    --disable plugins \
    --disable hooks \
    --disable apps \
    --disable memories \
    --disable image_generation \
    -c project_doc_max_bytes=0 \
    -c 'approval_policy="never"' \
    --skip-git-repo-check \
    --ephemeral \
    -s workspace-write \
    -C "$SANDBOX" \
    -m gpt-5.4 \
    -c model_reasoning_effort=high \
    --json \
    - \
    < "$SANDBOX/prompt.txt" \
    > "$RAW_LOG"
)
```

> **未受信任临时目录降级提示**：若当前环境在未受信任的新建临时目录中将 `-s workspace-write` 静默降级为 `read-only`（日志出现 `writing is blocked by read-only sandbox` 或写入被拒），请将上述 `-c 'approval_policy="never"'` 与 `-s workspace-write` 替换为 `--dangerously-bypass-approvals-and-sandbox`，严格保持空沙箱隔离，并在会话结束后审计 `codex-raw.jsonl` 中的全部 `command_execution` 事件（同时在 PR 的 `Method` 中说明实际参数）。

### Windows（PowerShell）

> **Windows 沙箱与审计提示**：在 Windows 原生终端的新建未受信任临时目录中，即使同时传入 `-s workspace-write` 与 `-c approval_policy="never"`，Codex 仍会静默降级为 `read-only` 沙箱并拦截写入。因此在 Windows 下直接使用 `--dangerously-bypass-approvals-and-sandbox`；**务必严格保持独立空沙箱 `$Sandbox` 隔离**，并在会话结束后逐条审计 `$RawLog`（`codex-raw.jsonl`）中的 `command_execution` 事件，确认无越界读写或外部模型调用（同时在 PR 的 `Method` 中说明实际参数）。

```powershell
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制四个题目文件到 `$RunDir\sandbox" }
$RunDir  = (Resolve-Path -LiteralPath $RunDir).Path
$Sandbox = Join-Path $RunDir "sandbox"
$LogsDir = Join-Path $RunDir "logs"
$RawLog  = Join-Path $LogsDir "codex-raw.jsonl"
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

$pushed            = $false
$prevOutEnc        = $OutputEncoding
$prevConsoleOutEnc = [Console]::OutputEncoding
try {
  $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
  $OutputEncoding = $utf8NoBom
  [Console]::OutputEncoding = $utf8NoBom
  Push-Location -LiteralPath $RunDir -ErrorAction Stop
  $pushed = $true
  Get-Content -LiteralPath (Join-Path $Sandbox "prompt.txt") -Raw -Encoding utf8 |
    codex exec `
      --ignore-user-config `
      --ignore-rules `
      --no-subagents `
      --disable multi_agent `
      --disable plugins `
      --disable hooks `
      --disable apps `
      --disable memories `
      --disable image_generation `
      -c project_doc_max_bytes=0 `
      --skip-git-repo-check `
      --ephemeral `
      --dangerously-bypass-approvals-and-sandbox `
      -C $Sandbox `
      -m gpt-5.4 `
      -c model_reasoning_effort=high `
      --json `
      - `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  $OutputEncoding = $prevOutEnc
  [Console]::OutputEncoding = $prevConsoleOutEnc
}
```

## 模型与思考档参数

- **模型**：`-m <model>`（或 `--model <model>`）。`metadata.json` 的 `model` 务必对齐上游 [Fei-Craft/real-api-pricing](https://github.com/Fei-Craft/real-api-pricing/blob/main/data/adopted.csv) 的 `served_model` 列（如 `gpt-5.4` 等小写规范 ID）。
- **思考档**：`-c model_reasoning_effort=<level>`（常用值：`low`、`medium`、`high`、`xhigh`，以所选模型实际支持档位为准），并将对应档位写入 `metadata.json` 的 `effort`；模型无思考档时填 `default`。

## 原始 Usage 输出结构与 SPEC.md 四栏映射

`codex exec --json` 向 stdout 输出 JSONL，每完成一轮会产生一条 `type: "turn.completed"` 事件，包含该轮的 `usage` 对象：

```json
{
  "type": "turn.completed",
  "usage": {
    "input_tokens": 24763,
    "cached_input_tokens": 24448,
    "output_tokens": 122,
    "reasoning_output_tokens": 0
  }
}
```

（部分版本或兼容后端可能不输出 `reasoning_output_tokens`，或额外附带可选的 `cache_write_input_tokens` 字段。）

### 归一化映射规则（严格遵循 `SPEC.md`）

| PPM 字段 | 原始字段来源 | 处理规则 |
| --- | --- | --- |
| `input` | `usage.input_tokens`、`usage.cached_input_tokens`（及可选 `usage.cache_write_input_tokens`） | OpenAI 口径中 `input_tokens` **已包含**缓存读取（及若存在的缓存写），**必须扣减**：`max(0, input_tokens - cached_input_tokens - cache_write_input_tokens)`；若通过代理接入 Anthropic 模型且缺少 `cache_write_input_tokens`，因无法拆分缓存写，`input` 亦记 `null` |
| `cache_read` | `usage.cached_input_tokens` | 直接取值；若缺失则按 `SPEC.md` 记 `null` |
| `cache_write` | `usage.cache_write_input_tokens`（可选） | OpenAI 原生模型无独立缓存写费，字段缺失（或显式为 `0`）时填 **`0`**；若日志显式返回 `cache_write_input_tokens > 0`，因 `turn.completed` 无 5m/1h TTL 细分证明，`parse_usage.py` 默认置为 **`null`** 并在 `notes` 保留原始写量（同时仍从 `input` 中扣减该已知原始写量） |
| `output` | `usage.output_tokens` | OpenAI Responses API 口径中 `output_tokens` **已包含** `reasoning_output_tokens`，**直接取 `output_tokens`，切勿再加 `reasoning_output_tokens`** |

多轮去重规则：

- 每条 `turn.completed` 事件代表单个完整用户轮次的汇总用量。常规单次 `codex exec` 仅产生 1 条；若日志中存在多条 `turn.completed`，应**逐条累加**各 `turn.completed.usage`，切勿再把 `item.*` 事件中的局部计数重复相加。

### 使用 `parse_usage.py` 解析示例

由于 `codex exec --json` 的 `turn.completed` 事件不包含模型名，调用 `parse_usage.py` 时请**务必传入 `--model <id>`**（例如 `--model gpt-5.4`），以便确认当前模型无独立缓存写费（未传 `--model` 且日志不含 `cache_write_input_tokens` 时，`parse_usage.py` 会保守将 `cache_write` 与 `input` 置为 `null`）。

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness codex-cli --model gpt-5.4 "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness codex-cli --model gpt-5.4 $RawLog
```

## 注意事项与常见坑

- **宿主机全局 skills 核查（决定 `clean` vs `custom`）**：即使同时传入 `--ignore-user-config`、`--disable plugins` 与 `-c project_doc_max_bytes=0`（可分别跳过 `$CODEX_HOME/config.toml`、关闭插件并拦截 `$CODEX_HOME/AGENTS.md`），Codex 仍会扫描并加载宿主机全局 skills 目录（`$CODEX_HOME/skills`、`~/.agents/skills`）。运行前必须确认这两个目录下**没有任何生效中的个人自定义技能**（或在运行期间临时移出/清空）方可标 `"setup": "clean"`；若仍保留普通个人技能，请如实标 `"setup": "custom"`（仅展出）；若存在任何针对鹈鹕题的专用解题技能或模板，则违反公平红线，**禁止投稿**。
- **关闭默认启用的 `memories` 与 `image_generation`**：`codex-cli 0.179.0` 中 `memories` 与 `image_generation` 均为默认开启的稳定特性；纯净跑分务必加上 `--disable memories --disable image_generation`，防止载入跨会话个人记忆或调用内置生图工具。
- **非交互审批策略与未受信任目录降级（不要误用 `-a` 传给 `codex exec`）**：`-a/--ask-for-approval` 是顶层 `codex` 参数而非 `codex exec` 子命令参数。在 `codex exec` 中使用 `--ignore-user-config` 时，默认审批策略仍为人工确认，非交互模式下无法弹窗确认，会直接拒绝全部命令执行与文件写入（报错 `Rejected("approval request failed")`），因此**必须**显式传入 `-c 'approval_policy="never"'` 或 `--dangerously-bypass-approvals-and-sandbox`。此外，在未受信任的新建临时目录（尤其是 Windows 原生终端）下，即使同时传入 `-c approval_policy="never"`，`-s workspace-write` 仍会静默降级为 `read-only` 沙箱并拦截写入（`writing is blocked by read-only sandbox`），此时须改用 `--dangerously-bypass-approvals-and-sandbox`。
- **Windows 沙箱与事件审计**：由于 Windows 原生终端在未受信任临时目录下 `-s workspace-write` 会降级为 `read-only`，Windows 配方直接使用 `--dangerously-bypass-approvals-and-sandbox`。采用该参数时，必须严格留在仓库外的独立空沙箱目录内运行，并在会话结束后逐条核查 `codex-raw.jsonl` 中的全部 `command_execution` 事件以及沙箱内新生成的临时脚本（确认无越界访问或外部模型/网络调用；若轨迹缺失导致无法核实合规性，则不得标记 `"setup": "clean"`，若触犯公平红线须直接作废），同时在 PR 的 `Method` 中说明实际参数与审计结果。
- **关于 `-c` 弃用提示**：部分版本会提示 `-c/--config` 为 legacy 覆盖方式，但在 `codex exec` 中仍是目前覆盖 `project_doc_max_bytes`、`approval_policy` 与 `model_reasoning_effort` 的有效参数。
