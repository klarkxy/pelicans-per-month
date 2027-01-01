# Codex CLI（`codex-cli`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `codex-cli` |
| 版本查看命令 | `codex --version`（输出形如 `codex-cli 0.179.0`，取版本号 `0.179.0` 写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **原生 `clean`（零挪动宿主机配置）**——使用位于 `$TMPDIR`/`%TEMP%` 之外的独立 `CODEX_HOME`（仅含 `auth.json`），配合 `skills.include_instructions=false` 与 `skills.bundled.enabled=false`，无需修改或临时移走宿主机 `~/.codex` 或 `~/.agents/skills` |
| 推荐原始输出 | `codex exec --json`（stdout 输出 JSONL 事件流） |
| 凭据与登录态 | 在独立 `CODEX_HOME` 中仅复制 `auth.json` 并传 `-c 'cli_auth_credentials_store="file"'`；若宿主机使用系统钥匙串而无 `auth.json`，可用 `CODEX_HOME=<dir> codex -c 'cli_auth_credentials_store="file"' login` 单独登录一次（运行后清理临时 `CODEX_HOME`） |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步创建的独立临时目录 `$RUN_DIR`（Windows 为 `$RunDir`，内含 `sandbox/` 与 `logs/` 子目录，位于 Git 仓库外部；`sandbox/` 仅放入 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），并将 JSONL 事件流写入 `logs/` 目录下。

**零挪动隔离原理**：在 `codex-cli 0.179.0` 中，`-c project_doc_max_bytes=0` **不会**阻止读取 `$CODEX_HOME/AGENTS.md`，且默认仍会扫描宿主机 `~/.agents/skills` 与内置系统技能。为此，每次运行须将 `CODEX_HOME` 指向一个**位于 `$TMPDIR` / `%TEMP%` 之外**的全新空目录（放进系统临时目录会触发辅助二进制路径警告），仅拷贝认证文件 `auth.json`（不拷贝 `config.toml`、`AGENTS.md`、`AGENTS.override.md`、`skills/`、`rules/` 或记忆库），并关闭技能提示注入与内置技能。

关键隔离参数说明：

- `CODEX_HOME=<独立目录>`（位于 `$TMPDIR` / `%TEMP%` 之外，且仅含 `auth.json`）：在不改动宿主机 `~/.codex` 的前提下，彻底隔离全局 `AGENTS.md` / `AGENTS.override.md`、`config.toml`（含个人 MCP 与 Profile）、本地规则与跨会话状态。
- `-c 'cli_auth_credentials_store="file"'`：强制使用独立 `CODEX_HOME/auth.json` 文件凭据，不混用宿主机钥匙串。
- `-c project_doc_max_bytes=0`：将工作区及祖先目录的 `AGENTS.md` / `AGENTS.override.md` 读取上限设为 `0`，防止向上扫描项目文档。
- `-c skills.include_instructions=false` 与 `-c skills.bundled.enabled=false`：禁止将宿主机全局技能（如 `~/.agents/skills`、`$CODEX_HOME/skills`）及内置系统技能注入提示词，无需临时挪动宿主机技能目录。
- `--ignore-rules`：不加载任何用户或项目 execpolicy `.rules` 文件。
- `--no-subagents` 与 `--disable multi_agent`：禁用子 Agent 工具，确保单会话直接作画。
- `--disable plugins`、`--disable hooks`、`--disable apps`：关闭插件、Hooks 与外部应用连接器。
- `--disable memories`、`--disable image_generation`：关闭默认启用的跨会话个人记忆（`memories`）与内置生图能力（`image_generation`），防止引入历史上下文或内置生图干扰。
- `-c 'approval_policy="never"'` 与 `-s workspace-write`（Linux / macOS 优先）：空白独立 `CODEX_HOME` 下，非交互 `codex exec` 默认审批策略仍会要求人工确认并拒绝执行，因此须显式关闭审批提示，同时将命令执行限制在工作区可写沙箱内。
- `--dangerously-bypass-approvals-and-sandbox`（Windows 及未受信任临时目录降级场景）：在未受信任的新建临时目录（尤其是 Windows 原生终端）下，`-s workspace-write` 会静默降级为 `read-only` 沙箱并拦截写入；此时须改用该参数，并严格留在独立空沙箱内运行且事后审计 `codex-raw.jsonl` 中的全部 `command_execution` 事件。
- `--skip-git-repo-check`：允许在非 Git 仓库的空沙箱目录执行。
- `--ephemeral`：不将本次会话落盘持久化。
- `-C <sandbox_dir>`：指定独立沙箱工作根目录。
- `--json`：以 JSONL 格式输出结构化事件（含 `turn.completed` 用量）。

### 启动前 0-Token 纯净自检（强烈推荐）

在正式启动 `codex exec` 之前，可用零 Token 消耗的 `login status` 与 `debug prompt-input` 核实登录态正常且模型可见提示词中不含个人 `AGENTS.md` 或宿主机技能目录：

```bash
# 假设已按下方脚本准备好 ISOLATED_CODEX_HOME（位于 $TMPDIR 之外，仅含 auth.json）与 SANDBOX
CODEX_HOME="$ISOLATED_CODEX_HOME" codex -c 'cli_auth_credentials_store="file"' login status

CODEX_HOME="$ISOLATED_CODEX_HOME" codex \
  -c 'cli_auth_credentials_store="file"' \
  -c project_doc_max_bytes=0 \
  -c skills.include_instructions=false \
  -c skills.bundled.enabled=false \
  --disable multi_agent \
  --disable plugins \
  --disable hooks \
  --disable apps \
  --disable memories \
  --disable image_generation \
  -C "$SANDBOX" \
  -m "$PPM_MODEL" \
  debug prompt-input "hello"
```

核查要点：
1. `login status` 输出已登录状态且无辅助二进制路径警告。
2. `debug prompt-input` 输出的 JSON 数组中，各条目的 `content_item_kinds` **不含** `agents_md.instructions` 与 `host_skills.instructions`，且全文不含个人 `AGENTS.md` 或宿主机技能名。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
ppm_effort_args=()
if [ -n "${PPM_EFFORT:-}" ]; then ppm_effort_args=(-c "model_reasoning_effort=\"$PPM_EFFORT\""); fi
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
RAW_LOG="$RUN_DIR/logs/codex-raw.jsonl"
mkdir -p "$RUN_DIR/logs" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

(
  # 独立 CODEX_HOME 必须放在 $TMPDIR 之外，并在专用子 Shell 内创建与清理，避免污染调用方 trap
  TMP_REAL="$(cd "${TMPDIR:-/tmp}" && pwd -P)" || exit 1
  CACHE_CANDIDATE="${XDG_CACHE_HOME:-$HOME/.cache}"
  mkdir -p "$CACHE_CANDIDATE" || exit 1
  CACHE_ROOT="$(cd "$CACHE_CANDIDATE" && pwd -P)" || exit 1
  case "$CACHE_ROOT/" in
    "$TMP_REAL"/*)
      mkdir -p "$HOME/.cache" || exit 1
      CACHE_ROOT="$(cd "$HOME/.cache" && pwd -P)" || exit 1
      case "$CACHE_ROOT/" in
        "$TMP_REAL"/*)
          echo "缓存目录 $CACHE_ROOT 仍位于临时目录 $TMP_REAL 内，请改用其外部目录" >&2
          exit 1
          ;;
      esac
      ;;
  esac

  ISOLATED_CODEX_HOME="$(mktemp -d "$CACHE_ROOT/ppm-codex-home-XXXXXX")" || exit 1
  ISOLATED_CODEX_HOME="$(cd "$ISOLATED_CODEX_HOME" && pwd -P)" || exit 1
  trap 'rm -rf "$ISOLATED_CODEX_HOME"' EXIT

  SRC_AUTH="${CODEX_HOME:-$HOME/.codex}/auth.json"
  if [ -f "$SRC_AUTH" ]; then
    cp "$SRC_AUTH" "$ISOLATED_CODEX_HOME/auth.json" || exit 1
  else
    # 宿主机使用系统钥匙串而无 auth.json 时，直接在本次独立目录完成一次登录并随本次运行自动清理
    CODEX_HOME="$ISOLATED_CODEX_HOME" codex -c 'cli_auth_credentials_store="file"' login || exit 1
  fi

  cd "$RUN_DIR" || exit 1
  unset OLDPWD
  CODEX_HOME="$ISOLATED_CODEX_HOME" codex exec \
    -c 'cli_auth_credentials_store="file"' \
    -c project_doc_max_bytes=0 \
    -c skills.include_instructions=false \
    -c skills.bundled.enabled=false \
    -c 'approval_policy="never"' \
    "${ppm_effort_args[@]}" \
    --ignore-rules \
    --no-subagents \
    --disable multi_agent \
    --disable plugins \
    --disable hooks \
    --disable apps \
    --disable memories \
    --disable image_generation \
    --skip-git-repo-check \
    --ephemeral \
    -s workspace-write \
    -C "$SANDBOX" \
    -m "$PPM_MODEL" \
    --json \
    - \
    < "$PPM_PROMPT" \
    > "$RAW_LOG"
)
```

> **未受信任临时目录降级提示**：若当前环境在未受信任的新建临时目录中将 `-s workspace-write` 静默降级为 `read-only`（日志出现 `writing is blocked by read-only sandbox` 或写入被拒），请将上述 `-c 'approval_policy="never"'` 与 `-s workspace-write` 替换为 `--dangerously-bypass-approvals-and-sandbox`，严格保持空沙箱隔离，并在会话结束后审计 `codex-raw.jsonl` 中的全部 `command_execution` 事件（同时在 PR 的 `Method` 中说明实际参数）。

### Windows（PowerShell）

> **Windows 沙箱与审计提示**：在 Windows 原生终端的新建未受信任临时目录中，即使同时传入 `-s workspace-write` 与 `-c approval_policy="never"`，Codex 仍会静默降级为 `read-only` 沙箱并拦截写入。因此在 Windows 下直接使用 `--dangerously-bypass-approvals-and-sandbox`；**务必严格保持独立空沙箱 `$Sandbox` 隔离**，并在会话结束后逐条审计 `$RawLog`（`codex-raw.jsonl`）中的 `command_execution` 事件，确认无越界读写或外部模型调用（同时在 PR 的 `Method` 中说明实际参数）。

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
$PpmEffortArgs = @()
if ($PpmEffort) { $PpmEffortArgs = @("-c", ('model_reasoning_effort="' + $PpmEffort + '"')) }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir  = (Resolve-Path -LiteralPath $RunDir).Path
$Sandbox = Join-Path $RunDir "sandbox"
$LogsDir = Join-Path $RunDir "logs"
$RawLog  = Join-Path $LogsDir "codex-raw.jsonl"
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

# 独立 CODEX_HOME 必须放在 %TEMP% 之外（默认 $env:LOCALAPPDATA，回退 $HOME\.cache），避免辅助二进制路径警告
$TempReal = (Resolve-Path -LiteralPath ([System.IO.Path]::GetTempPath())).Path.TrimEnd('\') + '\'
$CacheCandidate = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $HOME ".cache" }
New-Item -ItemType Directory -Force -Path $CacheCandidate | Out-Null
$CacheRoot = (Resolve-Path -LiteralPath $CacheCandidate).Path.TrimEnd('\')
if (($CacheRoot + '\').StartsWith($TempReal, [System.StringComparison]::OrdinalIgnoreCase)) {
  $FallbackRoot = Join-Path $HOME ".cache"
  New-Item -ItemType Directory -Force -Path $FallbackRoot | Out-Null
  $CacheRoot = (Resolve-Path -LiteralPath $FallbackRoot).Path.TrimEnd('\')
  if (($CacheRoot + '\').StartsWith($TempReal, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "缓存目录 $CacheRoot 仍位于系统临时目录 $TempReal 内，请改用其外部目录"
  }
}

$BaseCodexHome     = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
$SrcAuth           = Join-Path $BaseCodexHome "auth.json"
$IsolatedCodexHome = Join-Path $CacheRoot ("ppm-codex-home-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $IsolatedCodexHome | Out-Null

$pushed            = $false
$prevCodexHome     = $env:CODEX_HOME
$prevOutEnc        = $OutputEncoding
$prevConsoleOutEnc = [Console]::OutputEncoding
try {
  $env:CODEX_HOME = $IsolatedCodexHome
  if (Test-Path -LiteralPath $SrcAuth -PathType Leaf) {
    Copy-Item -LiteralPath $SrcAuth -Destination (Join-Path $IsolatedCodexHome "auth.json") -Force
  } else {
    # 宿主机使用系统凭据管理器而无 auth.json 时，在 try/finally 保护下于本次独立目录完成一次登录
    codex -c 'cli_auth_credentials_store="file"' login
    if ($LASTEXITCODE -ne 0) { throw "独立目录 codex login 失败（退出码 $LASTEXITCODE）" }
  }

  $utf8NoBom = [System.Text.UTF8Encoding]::new($false)
  $OutputEncoding = $utf8NoBom
  [Console]::OutputEncoding = $utf8NoBom
  Push-Location -LiteralPath $RunDir -ErrorAction Stop
  $pushed = $true
  Get-Content -LiteralPath $PpmPrompt -Raw -Encoding utf8 |
    codex exec `
      -c 'cli_auth_credentials_store="file"' `
      -c project_doc_max_bytes=0 `
      -c skills.include_instructions=false `
      -c skills.bundled.enabled=false `
      @PpmEffortArgs `
      --ignore-rules `
      --no-subagents `
      --disable multi_agent `
      --disable plugins `
      --disable hooks `
      --disable apps `
      --disable memories `
      --disable image_generation `
      --skip-git-repo-check `
      --ephemeral `
      --dangerously-bypass-approvals-and-sandbox `
      -C $Sandbox `
      -m $PpmModel `
      --json `
      - `
    | Out-File -LiteralPath $RawLog -Encoding utf8
} finally {
  if ($pushed) { Pop-Location }
  if ($null -eq $prevCodexHome) { Remove-Item Env:CODEX_HOME -ErrorAction SilentlyContinue } else { $env:CODEX_HOME = $prevCodexHome }
  $OutputEncoding = $prevOutEnc
  [Console]::OutputEncoding = $prevConsoleOutEnc
  for ($attempt = 1; $attempt -le 3 -and (Test-Path -LiteralPath $IsolatedCodexHome); $attempt++) {
    try {
      Remove-Item -LiteralPath $IsolatedCodexHome -Recurse -Force -ErrorAction Stop
    } catch {
      if ($attempt -lt 3) { Start-Sleep -Milliseconds 300 }
    }
  }
  if (Test-Path -LiteralPath $IsolatedCodexHome) {
    Write-Warning "未能删除临时 CODEX_HOME，请手动清理其中凭据文件: $IsolatedCodexHome"
  }
}
```

## 模型与思考档参数

- **模型**：`-m <model>`（或 `--model <model>`）。按[模型标识](../../../docs/SPEC.md#模型标识)填写 `model`。
- **思考档**：`-c 'model_reasoning_effort="<level>"'`（常用值：`low`、`medium`、`high`、`xhigh`、`max`，以所选模型实际支持档位为准），并将对应档位写入 `metadata.json` 的 `effort`；模型无思考档时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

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

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

| PPM 字段 | 原始字段来源 | 处理规则 |
| --- | --- | --- |
| `input` | `usage.input_tokens`、`usage.cached_input_tokens`（及可选 `usage.cache_write_input_tokens`） | OpenAI 口径中 `input_tokens` **已包含**缓存读取（及若存在的缓存写），**必须扣减**：`max(0, input_tokens - cached_input_tokens - cache_write_input_tokens)`；若通过代理接入 Anthropic 模型且缺少 `cache_write_input_tokens`，因无法拆分缓存写，`input` 亦记 `null` |
| `cache_read` | `usage.cached_input_tokens` | 直接取值；若缺失则按 `docs/SPEC.md` 记 `null` |
| `cache_write` | `usage.cache_write_input_tokens`（可选） | OpenAI 原生模型无独立缓存写费，字段缺失（或显式为 `0`）时填 **`0`**；若日志显式返回 `cache_write_input_tokens > 0`，因 `turn.completed` 无 5m/1h TTL 细分证明，`parse_usage.py` 默认置为 **`null`** 并在 `notes` 保留原始写量（同时仍从 `input` 中扣减该已知原始写量） |
| `output` | `usage.output_tokens` | OpenAI Responses API 口径中 `output_tokens` **已包含** `reasoning_output_tokens`，**直接取 `output_tokens`，切勿再加 `reasoning_output_tokens`** |

多轮去重规则：

- 每条 `turn.completed` 事件代表单个完整用户轮次的汇总用量。常规单次 `codex exec` 仅产生 1 条；若日志中存在多条 `turn.completed`，应**逐条累加**各 `turn.completed.usage`，切勿再把 `item.*` 事件中的局部计数重复相加。

### 使用 `parse_usage.py` 解析示例

由于 `codex exec --json` 的 `turn.completed` 事件不包含模型名，调用 `parse_usage.py` 时请**务必传入 `--model <id>`**（例如 `--model gpt-5.4`），以便确认当前模型无独立缓存写费（未传 `--model` 且日志不含 `cache_write_input_tokens` 时，`parse_usage.py` 会保守将 `cache_write` 与 `input` 置为 `null`）。

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness codex-cli --model "$PPM_MODEL" "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness codex-cli --model $PpmModel $RawLog
```

## 注意事项与常见坑

- **为什么必须用独立 `CODEX_HOME`（而非仅传 `--ignore-user-config` 与 `project_doc_max_bytes=0`）**：在 `codex-cli 0.179.0` 实测中，仅传 `--ignore-user-config` 和 `-c project_doc_max_bytes=0` **仍会无条件加载 `$CODEX_HOME/AGENTS.md`**（注入 `agents_md.instructions`）。使用独立空 `CODEX_HOME`（仅放 `auth.json`）配合 `-c skills.include_instructions=false` 与 `-c skills.bundled.enabled=false`，可以在不触碰宿主机 `~/.codex` 与 `~/.agents/skills` 的情况下同时隔离全局 `AGENTS.md`、个人配置/MCP 与全部宿主机/内置技能。若直接复用包含个人 `AGENTS.md` 或个人技能的日常 `CODEX_HOME`，须如实标记 `"setup": "custom"`（仅展出）；若存在任何针对鹈鹕题的专用解题技能或模板，则违反公平红线，**禁止投稿**。
- **独立 `CODEX_HOME` 不要放在 `$TMPDIR` / `%TEMP%` 内**：将 `CODEX_HOME` 建在系统临时目录下（如 `/tmp` 或 `%TEMP%`）会触发 Codex 辅助二进制路径警告；请改放在 `$HOME/.cache`（Linux / macOS）或 `%LOCALAPPDATA%`（Windows）等非临时缓存目录，并在运行结束后立即删除，避免遗留复制出的 `auth.json`。
- **关闭默认启用的 `memories` 与 `image_generation`**：`codex-cli 0.179.0` 中 `memories` 与 `image_generation` 均为默认开启的稳定特性；纯净跑分务必加上 `--disable memories --disable image_generation`，防止载入跨会话个人记忆或调用内置生图工具。
- **非交互审批策略与未受信任目录降级（不要误用 `-a` 传给 `codex exec`）**：`-a/--ask-for-approval` 是顶层 `codex` 参数而非 `codex exec` 子命令参数。在无 `config.toml` 的独立 `CODEX_HOME` 中，非交互 `codex exec` 默认审批策略仍为人工确认，会直接拒绝全部命令执行与文件写入（报错 `Rejected("approval request failed")`），因此**必须**显式传入 `-c 'approval_policy="never"'` 或 `--dangerously-bypass-approvals-and-sandbox`。此外，在未受信任的新建临时目录（尤其是 Windows 原生终端）下，即使同时传入 `-c approval_policy="never"`，`-s workspace-write` 仍会静默降级为 `read-only` 沙箱并拦截写入（`writing is blocked by read-only sandbox`），此时须改用 `--dangerously-bypass-approvals-and-sandbox`。
- **Windows 沙箱与事件审计**：由于 Windows 原生终端在未受信任临时目录下 `-s workspace-write` 会降级为 `read-only`，Windows 配方直接使用 `--dangerously-bypass-approvals-and-sandbox`。采用该参数时，必须严格留在仓库外的独立空沙箱目录内运行，并在会话结束后逐条核查 `codex-raw.jsonl` 中的全部 `command_execution` 事件以及沙箱内新生成的临时脚本（确认无越界访问或外部模型/网络调用；若轨迹缺失导致无法核实合规性，则不得标记 `"setup": "clean"`，若触犯公平红线须直接作废），同时在 PR 的 `Method` 中说明实际参数与审计结果。
- **关于 `-c` 弃用提示**：部分版本会提示 `-c/--config` 为 legacy 覆盖方式，但在 `codex exec` 中仍是目前覆盖 `cli_auth_credentials_store`、`project_doc_max_bytes`、`skills.*`、`approval_policy` 与 `model_reasoning_effort` 的有效参数。
