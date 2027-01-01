# MiniMax Code CLI（`mcode`）纯净运行配方

## 概览

| 项目 | 说明 |
| --- | --- |
| 建议 `harness` ID | `mcode`（`parse_usage.py` 同时支持别名 `minimax-code`、`mcode-cli`） |
| 版本查看命令 | `mcode --version`（输出形如 `0.9.2`，直接写入 `metadata.json` 的 `version`） |
| 纯净隔离等级 | **条件纯净 `setup: "clean"`**（须使用独立纯净 `--profile <clean-name>` 或独立 `MINIMAX_DATA_DIR` 配合 `--config`、`--advisor off`、`--no-ptc`；复用日常 `~/.minimax` 会在提示词与工具列表中带入 `<user_profile>` 记忆、`mcp.json`、个人 `~/.minimax/skills/` 与本地插件，须如实标 `"custom"`） |
| 推荐原始输出 | `mcode exec --output-format stream-json`（保留逐步骤 `tool_call` 事件便于红线审计，末行 `exec.completed` 携带整场精确汇总 `result.usage`）；亦支持 `--output-format json`（仅终态 `exec.result`，无工具轨迹） |
| 凭据与登录态 | 支持 MiniMax OAuth（`mcode login --region global|cn --profile <name>`）及 `MINIMAX_API_KEY`；OAuth 凭据键绑定各配置目录的 `auth` 路径，因此纯净隔离应为专用 profile 完成一次独立登录，切勿直接复制主目录 `auth/` |

## 纯净沙箱启动命令

复用 `SKILL.md` 第 1 步在仓库外部创建的唯一临时根目录 `$RUN_DIR` / `$RunDir`（其下 `sandbox/` 已仅放入 `prompt.txt`、`TASK.md`、`svg_v1.py`、`render_probe.py`、`acceptance.py`、`ppm.py`），并确保在**登录、核查与执行前统一确定同一个专用纯净配置目录**（两种隔离方式二选一，不可混用）：

- **方式 A（推荐，独立 `--profile`）**：选用专用名称（如 `ppm-clean`，目录固定为 `~/.minimax-ppm-clean`，禁止沿用 `default`），确认其下无个人 `mcp.json`、无 `skills/`、无本地插件、无 `AGENTS.md`、无历史记忆，并在清除已继承的目录选择环境变量后完成一次独立登录：
  ```sh
  # Linux / macOS：清除继承的目录变量后再对专用 profile 登录（国内端改用 --region cn）
  env -u MINIMAX_PROFILE -u MINIMAX_DATA_DIR -u MAVIS_DATA_DIR \
    mcode login --region global --profile ppm-clean
  ```
- **方式 B（独立 `MINIMAX_DATA_DIR`）**：显式准备一个空目录 `<clean_data_dir>`，先清除 `MINIMAX_PROFILE` / `MAVIS_DATA_DIR` 并仅以 `MINIMAX_DATA_DIR="<clean_data_dir>" mcode login --region global` 完成登录，随后把该绝对路径作为唯一数据目录传给配置生成与 `mcode exec`（此时不要再传 `--profile`）。

在 `$RUN_DIR/config/mcode-clean.yaml` 中写入纯净运行时配置（并从**同一已确认纯净目录**的 `config.yaml` 仅提取官方 `provider.minimax` 目录区块；该临时配置文件位于仓库外 `$RUN_DIR/config/`，严禁提交或外传）：

```yaml
logLevel: info
dataContribution:
  enabled: false
telemetry:
  enabled: false

agents:
  default:
    tools: [read, write, edit, bash, grep, glob]
    builtinTools: []
    skills: []
    features:
      mavis: false
      delegation: false
      webSearch: false

memory:
  enabled: false
  proactive: false

nexus:
  enabled: false

askUser:
  enabled: false

skills:
  external:
    enabled: false

skillEvolve:
  enabled: false

plugins:
  onlyOfficial: true
  forbidden:
    - image-generation
    - video-creater

advisor:
  enabled: false

defaultAdvisor:
  enabled: false

taskSuggestion:
  enabled: false

promptSuggestion:
  enabled: false

nextStepBox:
  enabled: false

beta:
  autoMemory: false
  skillEvolve: false
  skillEvolveBuiltinMr: false
  skillProposal: false
  browserBridge: false
  filePanelBrowser: false
  filePanelBrowserMultiTab: false
  browserUseTooling: false
  browserAgentCursor: false
  desktopPlanMode: false
  keepAlive: false
  promptOverride: false
  asr: false
  taskHistoryProjectGrouping: false
  threadGoal: false
  mcodeTools: false
  codexOAuth: false
  ptc: false
  ptcScripts: false
  ptcStore: false
  pluginMarketplaces: false
  modelAccess: false
  reviewStatus: false
  compactionModel: false
```

关键参数与配置说明（均经 `mcode 0.9.2` 实测核实）：

- `--profile <clean-name>`（或独立 `MINIMAX_DATA_DIR`）：指向独立的纯净账户与数据目录，彻底隔离日常 Desktop/CLI 主目录 `~/.minimax` 中的个人记忆（`<user_profile>`）、`mcp.json`、个人 `skills/` 与本地插件。若确实要在日常 `default` 配置下运行，须在启动前按 `SKILL.md` 第 2～3 步转入 `setup: "custom"` 流程并改传 `config/prompt-custom.txt`。
- `--config <mcode-clean.yaml>`：替换运行时配置文件，通过 `skills.external.enabled: false` 关闭 `~/.agents/skills/`、`~/.claude/skills/`、`~/.codex/skills/` 与工作区外置技能自动扫描，通过 `plugins.onlyOfficial: true` 禁止本地插件，并通过 `plugins.forbidden` 屏蔽内置生图/生视频插件以在技术层守住公平红线。
- `--advisor off`：**显式关闭单次会话 Advisor 副模型复审**，确保全程单一模型。**重要坑点**：切勿在 `--config` 中同时写 `beta.advisor: false` 与 CLI 参数 `--advisor off`，否则 `mcode 0.9.2` 会在启动前直接报错退出（exit 3）；仅需在 YAML 中设置 `advisor.enabled: false` 与 `defaultAdvisor.enabled: false` 并保留 `--advisor off`。
- `--no-ptc`：关闭 Programmatic Tool Calling，保持标准原生工具调用。
- `--cwd <sandbox>` + `--permission full`：锁定独立空沙箱目录并在无头模式下自动放行沙箱内文件读写与 `acceptance.py` 自测。
- `--output-format stream-json` + `--diagnostics-dir <diag_dir>`：将完整 NDJSON 事件流保存到沙箱外的 `logs/mcode-stream.jsonl`，同时将执行诊断（步数、工具数、退出状态）写入全新的 `diag/` 目录（注意 `--diagnostics-dir` 目标目录必须为空或尚不存在）。
- `--input -`：以二进制文件直接重定向传入 `sandbox/prompt.txt` 原文（在 Windows 上优先用 Python `subprocess` 以二进制句柄直连标准输入，避免 PowerShell 5.1 默认 ASCII `$OutputEncoding` 把中文题面转为 `?` 或追加多余换行）。
- `MAVIS_REGION=en`（国际端）或 `cn`（国内端），配合 `MCODE_DISABLE_TELEMETRY=1` 与 `DO_NOT_TRACK=1` 固定区域并关闭遥测。

### Linux / macOS（bash）

```bash
: "${PPM_MODEL:?请按操作手册设置}" "${PPM_PROMPT:?请按操作手册设置}"
ppm_effort_args=()
if [ -n "${PPM_EFFORT:-}" ]; then ppm_effort_args=(--effort "$PPM_EFFORT"); fi
: "${RUN_DIR:?请先按 SKILL.md 第 1 步创建 RUN_DIR 并复制六个题目文件到 \$RUN_DIR/sandbox}"
RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
SANDBOX="$RUN_DIR/sandbox"
CLEAN_CFG="$RUN_DIR/config/mcode-clean.yaml"
RAW_LOG="$RUN_DIR/logs/mcode-stream.jsonl"
DIAG_DIR="$RUN_DIR/diag"
# 显式固定专用纯净配置名（禁止静默继承日常 default）；如改用独立 MINIMAX_DATA_DIR，请留空 CLEAN_PROFILE 并设置 CLEAN_DATA_DIR
CLEAN_PROFILE="ppm-clean"
CLEAN_DATA_DIR=""
REQUIRE_PROVIDER_BLOCK="${MCODE_REQUIRE_PROVIDER_BLOCK:-1}"
mkdir -p "$RUN_DIR/config" "$RUN_DIR/logs" "$DIAG_DIR" || exit 1
for f in prompt.txt TASK.md svg_v1.py render_probe.py acceptance.py ppm.py; do
  [ -f "$SANDBOX/$f" ] || { echo "缺少 $SANDBOX/$f" >&2; exit 1; }
done

if [ -n "$CLEAN_PROFILE" ] && [ -n "$CLEAN_DATA_DIR" ]; then
  echo "CLEAN_PROFILE 与 CLEAN_DATA_DIR 只能二选一" >&2
  exit 1
fi
if [ -n "$CLEAN_PROFILE" ]; then
  if [ "$CLEAN_PROFILE" = "default" ]; then
    echo "default 为日常配置，不可直接按 clean 模式启动；请改用专用纯净 profile 或按 SKILL.md 转入 custom 流程" >&2
    exit 1
  fi
  RESOLVED_DATA_DIR="$HOME/.minimax-$CLEAN_PROFILE"
elif [ -n "$CLEAN_DATA_DIR" ]; then
  RESOLVED_DATA_DIR="$(cd "$CLEAN_DATA_DIR" && pwd -P)" || exit 1
else
  echo "必须指定 CLEAN_PROFILE 或 CLEAN_DATA_DIR 之一" >&2
  exit 1
fi

cat > "$CLEAN_CFG" <<'EOF' || exit 1
logLevel: info
dataContribution:
  enabled: false
telemetry:
  enabled: false
agents:
  default:
    tools: [read, write, edit, bash, grep, glob]
    builtinTools: []
    skills: []
    features:
      mavis: false
      delegation: false
      webSearch: false
memory:
  enabled: false
  proactive: false
nexus:
  enabled: false
askUser:
  enabled: false
skills:
  external:
    enabled: false
skillEvolve:
  enabled: false
plugins:
  onlyOfficial: true
  forbidden:
    - image-generation
    - video-creater
advisor:
  enabled: false
defaultAdvisor:
  enabled: false
taskSuggestion:
  enabled: false
promptSuggestion:
  enabled: false
nextStepBox:
  enabled: false
beta:
  autoMemory: false
  skillEvolve: false
  skillEvolveBuiltinMr: false
  skillProposal: false
  browserBridge: false
  filePanelBrowser: false
  filePanelBrowserMultiTab: false
  browserUseTooling: false
  browserAgentCursor: false
  desktopPlanMode: false
  keepAlive: false
  promptOverride: false
  asr: false
  taskHistoryProjectGrouping: false
  threadGoal: false
  mcodeTools: false
  codexOAuth: false
  ptc: false
  ptcScripts: false
  ptcStore: false
  pluginMarketplaces: false
  modelAccess: false
  reviewStatus: false
  compactionModel: false
EOF

# 仅从同一已确认纯净目录的 config.yaml 提取官方 provider.minimax 区块（纯标准库，遇到其他提供方或非预期结构即停止）
python3 - "$RESOLVED_DATA_DIR" "$CLEAN_CFG" "$REQUIRE_PROVIDER_BLOCK" <<'PY' || exit 1
import pathlib, re, sys
data_dir, cfg_out, require_flag = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3] != "0"
src = data_dir / "config.yaml"
if not src.is_file():
    if require_flag:
        raise SystemExit(f"未找到纯净目录配置文件 {src}，请先完成该目录登录与模型目录同步（或显式设 MCODE_REQUIRE_PROVIDER_BLOCK=0 跳过）")
    raise SystemExit(0)
lines = src.read_text(encoding="utf-8").splitlines(keepends=True)
block, capture, sub_providers = [], False, []
for ln in lines:
    if not capture:
        if re.match(r"^provider:\s*(?:#.*)?$", ln):
            capture = True
            block.append("provider:\n")
        elif ln.startswith("provider:"):
            raise SystemExit(f"{src} 的 provider: 使用了非预期行内结构，请人工核查后再运行")
    else:
        if ln.strip() == "":
            block.append(ln)
            continue
        if not ln[0].isspace():
            break
        m = re.match(r"^  ([A-Za-z0-9_.-]+):(?:\s*(?:#.*)?$|\s+.+$)", ln)
        if m:
            sub_providers.append(m.group(1))
        block.append(ln)
if not block or sub_providers != ["minimax"]:
    if sub_providers and sub_providers != ["minimax"]:
        raise SystemExit(f"{src} 的 provider: 包含非官方提供方 ({sub_providers})，请人工核查纯净目录后再运行")
    if require_flag:
        raise SystemExit(f"{src} 中未提取到官方 provider.minimax 区块，请先同步托管模型目录（或显式设 MCODE_REQUIRE_PROVIDER_BLOCK=0 跳过）")
    raise SystemExit(0)
with cfg_out.open("a", encoding="utf-8") as fh:
    fh.write("\n" + "".join(block).rstrip() + "\n")
PY

(
  cd "$SANDBOX" || exit 1
  unset OLDPWD MINIMAX_PROFILE MINIMAX_DATA_DIR MAVIS_DATA_DIR
  PROFILE_ARGS=()
  if [ -n "$CLEAN_PROFILE" ]; then
    PROFILE_ARGS=(--profile "$CLEAN_PROFILE")
  else
    export MINIMAX_DATA_DIR="$RESOLVED_DATA_DIR"
  fi
  MAVIS_REGION="${MAVIS_REGION:-en}" \
  MCODE_DISABLE_TELEMETRY=1 \
  DO_NOT_TRACK=1 \
  mcode exec \
    "${PROFILE_ARGS[@]}" \
    --config "$CLEAN_CFG" \
    --cwd "$SANDBOX" \
    --model "$PPM_MODEL" \
    "${ppm_effort_args[@]}" \
    --advisor off \
    --no-ptc \
    --permission full \
    --output-format stream-json \
    --diagnostics-dir "$DIAG_DIR" \
    --timeout 1500s \
    --input - \
    < "$PPM_PROMPT" \
    > "$RAW_LOG"
)
MCODE_EXIT=$?
if [ "$MCODE_EXIT" -eq 6 ]; then
  echo "mcode exec 超时退出 (exit=6)；保留日志与已有产物，若 pelican.html 合法可按 docs/SPEC.md 填 null 耗时与用量进展览馆" >&2
elif [ "$MCODE_EXIT" -ne 0 ]; then
  echo "mcode exec 退出失败 (exit=$MCODE_EXIT)" >&2
  exit "$MCODE_EXIT"
fi
```

### Windows（PowerShell）

```powershell
if (-not $PpmModel) { throw '请按操作手册设置 $PpmModel' }
if (-not $PpmPrompt) { throw '请按操作手册设置 $PpmPrompt' }
if (-not $RunDir) { throw "请先按 SKILL.md 第 1 步创建 `$RunDir 并复制六个题目文件到 `$RunDir\sandbox" }
$RunDir        = (Resolve-Path -LiteralPath $RunDir -ErrorAction Stop).Path
$Sandbox       = Join-Path $RunDir "sandbox"
$CfgDir        = Join-Path $RunDir "config"
$LogDir        = Join-Path $RunDir "logs"
$DiagDir       = Join-Path $RunDir "diag"
$CleanCfg      = Join-Path $CfgDir "mcode-clean.yaml"
$RawLog        = Join-Path $LogDir "mcode-stream.jsonl"
# 使用 $McodeProfile（切勿命名为 $Profile，避免覆盖 PowerShell 自动变量 $PROFILE）
# 显式固定专用纯净配置名；如改用独立数据目录，请留空 $McodeProfile 并设置 $McodeDataDir
$McodeProfile  = "ppm-clean"
$McodeDataDir  = ""
$RequireProv   = if ($env:MCODE_REQUIRE_PROVIDER_BLOCK -eq "0") { "0" } else { "1" }
$Region        = if ($env:MAVIS_REGION) { $env:MAVIS_REGION } else { "en" }
New-Item -ItemType Directory -Force -Path $CfgDir, $LogDir, $DiagDir | Out-Null
foreach ($f in @("prompt.txt", "TASK.md", "svg_v1.py", "render_probe.py", "acceptance.py", "ppm.py")) {
  $p = Join-Path $Sandbox $f
  if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少 $p" }
}

if ($McodeProfile -and $McodeDataDir) { throw "McodeProfile 与 McodeDataDir 只能二选一" }
if ($McodeProfile) {
  if ($McodeProfile -eq "default") {
    throw "default 为日常配置，不可直接按 clean 模式启动；请改用专用纯净 profile 或按 SKILL.md 转入 custom 流程"
  }
  $ResolvedDataDir = Join-Path $env:USERPROFILE (".minimax-" + $McodeProfile)
} elseif ($McodeDataDir) {
  $ResolvedDataDir = (Resolve-Path -LiteralPath $McodeDataDir -ErrorAction Stop).Path
} else {
  throw "必须指定 McodeProfile 或 McodeDataDir 之一"
}

@'
logLevel: info
dataContribution:
  enabled: false
telemetry:
  enabled: false
agents:
  default:
    tools: [read, write, edit, bash, grep, glob]
    builtinTools: []
    skills: []
    features:
      mavis: false
      delegation: false
      webSearch: false
memory:
  enabled: false
  proactive: false
nexus:
  enabled: false
askUser:
  enabled: false
skills:
  external:
    enabled: false
skillEvolve:
  enabled: false
plugins:
  onlyOfficial: true
  forbidden:
    - image-generation
    - video-creater
advisor:
  enabled: false
defaultAdvisor:
  enabled: false
taskSuggestion:
  enabled: false
promptSuggestion:
  enabled: false
nextStepBox:
  enabled: false
beta:
  autoMemory: false
  skillEvolve: false
  skillEvolveBuiltinMr: false
  skillProposal: false
  browserBridge: false
  filePanelBrowser: false
  filePanelBrowserMultiTab: false
  browserUseTooling: false
  browserAgentCursor: false
  desktopPlanMode: false
  keepAlive: false
  promptOverride: false
  asr: false
  taskHistoryProjectGrouping: false
  threadGoal: false
  mcodeTools: false
  codexOAuth: false
  ptc: false
  ptcScripts: false
  ptcStore: false
  pluginMarketplaces: false
  modelAccess: false
  reviewStatus: false
  compactionModel: false
'@ | Set-Content -LiteralPath $CleanCfg -Encoding utf8 -ErrorAction Stop

# 将运行脚本以无 BOM UTF-8 写入仓库外临时目录后执行（避免 PowerShell 5.1 默认 ASCII 管道乱码与空位置参数丢失）
$RunnerPy = Join-Path $CfgDir "run_mcode.py"
$RunnerCode = @'
import os, pathlib, re, shutil, subprocess, sys

data_dir = pathlib.Path(sys.argv[1])
cfg_out = pathlib.Path(sys.argv[2])
require_flag = sys.argv[3] != "0"
sandbox = pathlib.Path(sys.argv[4])
raw_log = pathlib.Path(sys.argv[5])
diag_dir = pathlib.Path(sys.argv[6])
profile_arg = sys.argv[7]
region = sys.argv[8]
if not profile_arg.startswith("--profile="):
    raise SystemExit(f"参数格式错误: {profile_arg!r}")
profile = profile_arg.split("=", 1)[1]

src = data_dir / "config.yaml"
if not src.is_file():
    if require_flag:
        raise SystemExit(f"未找到纯净目录配置文件 {src}，请先完成该目录登录与模型目录同步（或设 MCODE_REQUIRE_PROVIDER_BLOCK=0 跳过）")
else:
    lines = src.read_text(encoding="utf-8").splitlines(keepends=True)
    block, capture, sub_providers = [], False, []
    for ln in lines:
        if not capture:
            if re.match(r"^provider:\s*(?:#.*)?$", ln):
                capture = True
                block.append("provider:\n")
            elif ln.startswith("provider:"):
                raise SystemExit(f"{src} 的 provider: 使用了非预期行内结构，请人工核查后再运行")
        else:
            if ln.strip() == "":
                block.append(ln)
                continue
            if not ln[0].isspace():
                break
            m = re.match(r"^  ([A-Za-z0-9_.-]+):(?:\s*(?:#.*)?$|\s+.+$)", ln)
            if m:
                sub_providers.append(m.group(1))
            block.append(ln)
    if sub_providers and sub_providers != ["minimax"]:
        raise SystemExit(f"{src} 的 provider: 包含非官方提供方 ({sub_providers})，请人工核查纯净目录后再运行")
    if not block or sub_providers != ["minimax"]:
        if require_flag:
            raise SystemExit(f"{src} 中未提取到官方 provider.minimax 区块，请先同步托管模型目录（或设 MCODE_REQUIRE_PROVIDER_BLOCK=0 跳过）")
    else:
        with cfg_out.open("a", encoding="utf-8") as fh:
            fh.write("\n" + "".join(block).rstrip() + "\n")

mcode_cmd = shutil.which("mcode")
if not mcode_cmd:
    raise SystemExit("未在 PATH 中找到 mcode")

cmd = [mcode_cmd, "exec"]
env = os.environ.copy()
for k in ("PWD", "OLDPWD", "MINIMAX_PROFILE", "MINIMAX_DATA_DIR", "MAVIS_DATA_DIR"):
    env.pop(k, None)
if profile:
    cmd += ["--profile", profile]
else:
    env["MINIMAX_DATA_DIR"] = str(data_dir)
env["MAVIS_REGION"] = region
env["MCODE_DISABLE_TELEMETRY"] = "1"
env["DO_NOT_TRACK"] = "1"

cmd += [
    "--config", str(cfg_out),
    "--cwd", str(sandbox),
    "--model", sys.argv[9],
    *(["--effort", sys.argv[11]] if len(sys.argv) > 11 and sys.argv[11] else []),
    "--advisor", "off",
    "--no-ptc",
    "--permission", "full",
    "--output-format", "stream-json",
    "--diagnostics-dir", str(diag_dir),
    "--timeout", "1500s",
    "--input", "-",
]

with open(sys.argv[10], "rb") as fin, open(raw_log, "wb") as fout:
    proc = subprocess.run(cmd, cwd=str(sandbox), stdin=fin, stdout=fout, env=env)
raise SystemExit(proc.returncode)
'@
[System.IO.File]::WriteAllText($RunnerPy, $RunnerCode, [System.Text.UTF8Encoding]::new($false))
python $RunnerPy $ResolvedDataDir $CleanCfg $RequireProv $Sandbox $RawLog $DiagDir ("--profile=" + $McodeProfile) $Region $PpmModel $PpmPrompt $PpmEffort
$McodeExit = $LASTEXITCODE
if ($McodeExit -eq 6) {
  Write-Warning "mcode exec 超时退出 (exit=6)；已保留日志与沙箱产物，若 pelican.html 合法可按 docs/SPEC.md 填 null 耗时与用量进展览馆"
} elseif ($McodeExit -ne 0) {
  throw "mcode exec 退出失败 (exit=$McodeExit)"
}
```

## 模型与思考档参数

- **模型**：`--model <provider/model>`。以下是[模型标识](../../../docs/SPEC.md#模型标识)示例。
  - `minimax/MiniMax-M3.1-Flash` → `metadata.json` 填 `"model": "minimax-m3.1-flash"`
  - `minimax/MiniMax-M4` → `metadata.json` 填 `"model": "minimax-m4"`
  - `minimax/DeepSeek-Flash` → `metadata.json` 填 `"model": "deepseek-flash"`
  - `minimax/MiniMax-M3` → `metadata.json` 填 `"model": "minimax-m3"`
- **思考档**：`--effort <level>`。支持档位以所选模型目录为准（例如 `MiniMax-M4` 支持 `low`/`medium`/`high`/`xhigh`/`max`；`MiniMax-M3.1-Flash` 与 `DeepSeek-Flash` 支持 `low`/`medium`/`high`/`xhigh`/`max`/`default`）；未支持思考档时填 `default`。

## 原始 Usage 输出结构与 docs/SPEC.md 四栏映射

使用 `--output-format stream-json` 时，stdout 按行输出 `exec.started`、`session.started`、`turn.started`、逐步骤 `item.started` / `item.updated` / `item.completed`（含全部 `tool_call` 与思考轨迹）、`turn.completed`（或 `turn.failed`），并在末行输出一条 `type: "exec.completed"`，其 `result` 与 `--output-format json` 输出的单条 `exec.result` 完全同构：

```json
{
  "schemaVersion": 1,
  "sequence": 1420,
  "runId": "exec_turn_example",
  "sessionId": "mvs_example",
  "turnId": "turn_example",
  "type": "exec.completed",
  "result": {
    "schemaVersion": 1,
    "type": "exec.result",
    "runId": "exec_turn_example",
    "sessionId": "mvs_example",
    "turnId": "turn_example",
    "status": "succeeded",
    "requestedModel": {
      "providerId": "minimax",
      "modelId": "MiniMax-M3.1-Flash",
      "variant": "thinking",
      "providerSource": "provider",
      "providerKind": "minimax-managed"
    },
    "model": {
      "providerId": "minimax",
      "modelId": "MiniMax-M3.1-Flash",
      "variant": "thinking",
      "providerSource": "provider",
      "providerKind": "minimax-managed"
    },
    "usage": {
      "inputTokens": 29583,
      "outputTokens": 25329,
      "cacheReadTokens": 521728,
      "totalTokens": 576640
    },
    "usageSource": "completed_responses",
    "usageIncomplete": false,
    "usageTotalIncludesCacheRead": true,
    "durationMs": 285811
  }
}
```

### 归一化映射规则（严格遵循 `docs/SPEC.md`）

经 `mcode 0.9.2` 源码与多模型实测逐轮核对（并与会话 SQLite 账本逐 token 对账一致），`mcode` 内部在汇总 `exec.result.usage` 时满足恒等式：

- `totalTokens == inputTokens + outputTokens + cacheReadTokens + cacheWriteTokens`（同时 `usageTotalIncludesCacheRead: true`）
- **`inputTokens` 本身已排除 `cacheReadTokens` 与 `cacheWriteTokens`**，为纯非缓存输入
- **`outputTokens` 已包含全部推理/思考 Token**（MiniMax 托管模型与 OpenAI Responses / Anthropic 适配器均将思考量计入 `outputTokens`）

| PPM 字段 | 原始字段来源（`exec.completed.result.usage` / `exec.result.usage`） | 处理规则 |
| --- | --- | --- |
| `input` | `usage.inputTokens` | **已是非缓存输入，直接取值，切勿再减 `cacheReadTokens` 或 `cacheWriteTokens`** |
| `cache_read` | `usage.cacheReadTokens` | 直接取值；若缺失但 `usageTotalIncludesCacheRead == true` 且 `inputTokens + outputTokens + cacheWriteTokens == totalTokens`，则可证实为 `0`，否则记 `null` |
| `cache_write` | `usage.cacheWriteTokens` | 显式 `0` 记 `0`；对 MiniMax / DeepSeek / OpenAI / Gemini 等无独立缓存写费模型，字段缺省时记 `0`；若出现正值 `cacheWriteTokens > 0`，因 `mcode` 未区分 5 分钟与 1 小时缓存写 TTL，按 `docs/SPEC.md` 保守原则默认置为 `null` 并在 `notes` 保留原始写量；Anthropic 或未知模型缺少该字段时记 `null` |
| `output` | `usage.outputTokens` | **已包含 `reasoningTokens`，直接取值，切勿重复相加** |

完整性与去重规则：

1. **只取最终 `exec.completed.result`（或 `--output-format json` 的 `exec.result`）**：不要把 `turn.completed` 与 `exec.completed` 重复相加，也不要采信缺少末条 `exec.completed` 的截断流或混合格式日志。
2. **严查 `status`、`usageIncomplete` 与 `usageSource`**：仅当 `status == "succeeded"`、`usageIncomplete != true` 且 `usageSource != "unavailable"` 时保留计量；其余状态（如超时 `timeout`、缺项或状态缺失）四栏统一置为 `null`。
3. **核查 `modelReplacement` 与 `advisor`**：若日志出现 `model.replaced` 事件、`result.modelReplacement`，或 `result.advisor` 存在实际副模型活动证据（如正 `stepCount`/`toolCallCount`、非空 `calls`/`reviews` 或其他激活状态字段），说明发生了模型回退或副模型介入，不符合 `docs/SPEC.md` 单次挑战固定单一模型的约束；仅包含显式关闭标记或零活动计数（如 `enabled: false`、`mode: "off"`、`stepCount: 0`）的对象不构成违规。

### 使用 `parse_usage.py` 解析示例

Linux / macOS（bash）：

```bash
python3 skills/ppm-submit/scripts/parse_usage.py --harness mcode "$RAW_LOG"
```

Windows（PowerShell）：

```powershell
python skills/ppm-submit/scripts/parse_usage.py --harness mcode $RawLog
```

## 注意事项与常见坑

- **独立纯净 Profile 是 `setup: "clean"` 的硬条件**：复用日常主目录 `~/.minimax` 时，即便传入 `--config`，运行时仍会读取该目录的 `mcp.json`、个人 `skills/`、本地插件与历史 `<user_profile>` 记忆；必须使用独立的纯净 `--profile`（或 `MINIMAX_DATA_DIR`）并通过会话记录核实 0 外部 MCP、0 个人技能、0 个人记忆后才可标 `"setup": "clean"`，否则须如实标 `"setup": "custom"`。
- **切勿混用 `beta.advisor: false` 与 `--advisor off`**：两者同时设置会在启动阶段触发配置冲突报错（exit 3）；保留 `advisor.enabled: false`、`defaultAdvisor.enabled: false` 与 `--advisor off` 即可。
- **单调时钟计时**：`result.durationMs` 仅记录 Runtime 内部耗时，请仍以编排侧单调时钟起止差作为 `metadata.json` 中的 `duration_ms`；若运行超时（exit 6，`status: "timeout"`）但沙箱已产出合法 `pelican.html`，按 `docs/SPEC.md` 将 `duration_ms` 与四项 `usage` 均填 `null` 提交进展览馆。
- **事后红线审计**：`--output-format stream-json` 保留全部 `item.completed`（`item.type == "tool_call"`）记录，提交前应核查全程无 `mcp__*`、无 `skill` 生图/外挂调用、无越界读取外部仓库或既有 `submissions/`。
