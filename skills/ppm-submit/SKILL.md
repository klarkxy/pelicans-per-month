---
name: ppm-submit
description: Orchestrate a clean, isolated PPM v1 pelican submission using any local coding-agent CLI as the worker, parse and normalize token usage per docs/SPEC.md, run official acceptance/validation checks, and open a compliant PR to klarkxy/pelicans-per-month:submissions. Use when asked to run a PPM v1 benchmark submission, draw a pelican via a target CLI in a clean sandbox, or package and submit a pelican entry.
---

# PPM v1 纯净跑分与投稿编排指南

> **核心原则**：表层使用什么 Agent 无所谓——你**只当考官、计时员与裁判，绝不自己下场画鹈鹕**，也不替底层 CLI 修改作品或代写答案。

本 Skill 定义了用任意本地 Agent 编排任意底层 CLI 完成一次 **PPM v1** 投稿的标准 6 步协议，确保：
1. **环境隔离可核查**：满足独立空沙箱 + 官方纯净启动配置时标 `"setup": "clean"`（9/9 达标且计量完整可参与正式榜聚合）；存在未隔离的个人规则/插件/MCP 或 GUI 手动操作时，如实标 `"setup": "custom"`（9/9 达标后仍可在默认图鉴展出）。
2. **浏览器渲染验收提前就绪**：计时开始前确认本机已安装锁定版本的 Playwright Chromium、Pillow 与 NumPy，确保底层 CLI 在沙箱内运行 `python3 acceptance.py pelican.html` 时能执行完整的 9 项浏览器运动终审（而非报退出码 `2` 缺少浏览器）。
3. **Token 计量口径一致**：通过内置 [parse_usage.py](scripts/parse_usage.py) 按 [docs/SPEC.md](../../docs/SPEC.md) 精确归一化四栏互斥 Token（`input`、`cache_read`、`cache_write`、`output`）。
4. **两条公平红线不可逾越**：
   - **禁止外部模型代打**：严禁通过 MCP、插件、脚本或子 Agent 调用其他外部 LLM、VLM、视觉评审模型或生图模型代画、代改或代审；全程仅使用本次申报的同一底层模型与客户端自带能力。
   - **禁止针对本题的专用外挂**：严禁预先安装或注入针对本题（独轮车鹈鹕、抛接三球、公开验收器）的专用 Skill、答案模板、预制生成器或作弊提示词；允许底层 CLI 在独立作画会话内现场读题并自行编写临时脚本生成或自测。

Windows 环境可将下文命令中的 `python3` 替换为 `python`。

---

## 支持的底层 CLI 配方清单

所有预置配方均位于 `references/` 目录，按「官方纯净隔离（`setup: "clean"`）」与「条件纯净 / 需人工核查」清楚区分；凡未彻底隔离用户全局规则/插件/MCP 的运行，一律如实标 `"setup": "custom"`（9/9 达标后照常进入默认图鉴）。

| 底层 CLI | 建议 `harness` ID | 纯净隔离分级 | 推荐原始日志 | `parse_usage.py` | 配方文件 |
| --- | --- | --- | --- | --- | --- |
| Claude Code | `claude-code` | 原生 `clean`（`--safe-mode` 保留登录态；勿用 `--bare`） | `--output-format json` / `stream-json` | 支持 | [claude.md](references/claude.md) |
| Codex CLI | `codex-cli` | 原生 `clean`（独立 `CODEX_HOME` + `skills.include_instructions=false` + `skills.bundled.enabled=false`，零挪动宿主机配置） | `codex exec --json` | 支持 | [codex.md](references/codex.md) |
| Gemini CLI | `gemini-cli` | `clean`（`GEMINI_CLI_SYSTEM_SETTINGS_PATH` + `-e none`） | **`-o json`**（勿用 `stream-json`） | 支持 | [gemini.md](references/gemini.md) |
| Antigravity CLI | `agy-cli` | 条件 `clean`（需核查 `~/.gemini/config/` 无生效自定义规则/插件/Hooks，否则 `custom`） | `--output-format json` / `stream-json` | 支持 | [agy.md](references/agy.md) |
| OpenCode | `opencode` | 原生 `clean`（v2.x：`--standalone --title` + 独立 `HOME`/`USERPROFILE`/`XDG_*`/`APPDATA` + `skill:deny` + `auth export/import`；v1.x：`XDG_CONFIG_HOME` + `OPENCODE_CONFIG_DIR`） | `opencode run --standalone --format json` | 支持 | [opencode.md](references/opencode.md) |
| Devin CLI | `devin-cli` | 条件 `clean`（需核查原生全局 rules/skills 为空；Windows 原生无 `--sandbox`） | `--export <file.json>` (ATIF-v1.7) | 支持 | [devin.md](references/devin.md) |
| Qwen Code | `qwen-code` | 原生 `clean`（`--safe-mode` 保留登录态） | `--output-format json`（`stats.models`） | 支持 | [qwen.md](references/qwen.md) |
| Factory Droid CLI | `factory-droid` | 条件 `clean`（须确认 `~/.factory/`、`~/.agents/skills/` 无个人自定义技能/插件且无组织托管规则/hooks，并配合 `--only-tools` 或清空 MCP；否则 `custom`） | `droid exec -o json` / `stream-json` | 支持 | [droid.md](references/droid.md) |
| Amp CLI | `amp-cli` | 条件 `clean`（需核查 `~/.config/amp/{skills,plugins}` 与网页端 Global 配置为空，否则 `custom`） | `amp -x --stream-json` | 支持 | [amp.md](references/amp.md) |
| GitHub Copilot CLI | `copilot-cli` | 条件 `clean`（独立 `COPILOT_HOME` + `ignoredSkillsLocations`，复用 `~/.copilot` 标 `custom`） | `--output-format=json` / `events.jsonl` | 支持 | [copilot.md](references/copilot.md) |
| Goose CLI | `goose-cli` | 原生 `clean`（绝对路径 `GOOSE_PATH_ROOT` + `--with-builtin developer`） | `goose run --output-format json` / `stream-json` | 支持 | [goose.md](references/goose.md) |
| Kimi Code CLI | `kimi-code` | 条件 `clean`（独立 `KIMI_CODE_HOME` + `--skills-dir <空目录>`，且确认无 `~/.agents/AGENTS.md`） | 会话 `agents/main/wire.jsonl` | 支持 | [kimi.md](references/kimi.md) |
| MiniMax Code CLI | `mcode` | 条件 `clean`（独立纯净 `--profile <name>` + `--config` + `--advisor off` + `--no-ptc`；复用日常 `~/.minimax` 标 `custom`） | `mcode exec --output-format stream-json` / `json` | 支持 | [mcode.md](references/mcode.md) |
| Cursor / Grok Build CLI | `cursor-cli` | 条件 `clean`（独立 `GROK_HOME` 或 `grok inspect --json` 核查，否则 `custom`） | `--output-format json` | 手工核对 / `null` 进馆 | [cursor.md](references/cursor.md) |
| Aider | `aider` | 原生 `clean`（API Key 模式，无 MCP/skills/插件） | 文本日志（缺精确缓存拆分） | 手工核对 / `null` 进馆 | [aider.md](references/aider.md) |

> **未在表中的新 CLI**：同样支持！按下方第 2 步先执行 `<cli> --help` 核实真实纯净参数与输出格式，绝不瞎猜参数；无法确认彻底隔离全局配置时如实标 `"setup": "custom"`。

---

## 6 步标准协议

### 第 1 步：准备、Playwright 预检与隔离（全部在计时前完成）

1. **检查基础工具与区分试跑/投稿**：
   - `python3 --version`（需 Python 3.11+）
   - `git --version`
   - **正式提 PR**：检查 `gh auth status`，并用 `gh api user --jq .login` 获取本人 GitHub 登录名（转小写）。
   - **仅本地试跑 / 匿名邮件打包**：可跳过 `gh auth status`，临时使用合规的小写占位登录名（例如 `localtest`）命名目录以便运行 `python3 scripts/ppm.py`（匿名 ZIP 根目录只放两个文件，不带此目录名）；若后续决定公开提 PR，**必须**将投稿目录重命名为真实小写 GitHub 登录名 `<login>_<UTC>` 并重新执行第 5 步复测。
2. **拉取仓库到独立目录 A（`repo_dir`）并完成浏览器验收环境预检**：
   ```sh
   git clone --branch submissions https://github.com/klarkxy/pelicans-per-month.git <repo_dir>
   ```
   先阅读 `<repo_dir>/docs/SPEC.md` 与 `<repo_dir>/docs/CONTRIBUTING.md`，并在**开始作画计时之前**确保本机已完成锁定依赖安装与 Playwright Chromium 可用性预检（此步骤不计入 `duration_ms`）：
   ```sh
   pip install -r <repo_dir>/requirements.txt
   python3 -m playwright install chromium
   python3 -c "import playwright, PIL, numpy; from playwright.sync_api import sync_playwright; p = sync_playwright().start(); b = p.chromium.launch(); b.close(); p.stop(); print('Chromium OK')"
   ```
   - 若该预检失败，**切勿启动计时或开跑**！因为缺少匹配 Chromium 时 `acceptance.py` 会返回退出码 `2`（仅预检、未做浏览器运动终审），会导致模型无法得到真实运动反馈且 CI 拒绝合入。
3. **为本次运行创建唯一临时根目录 `$RUN_DIR`（供全部配方直接复用）**：
   - 在任何 Git 仓库和用户规则目录（如含 `AGENTS.md`/`CLAUDE.md`/`.cursor/` 的上层目录）之外，每次运行创建**独立且唯一**的临时根目录并划分三个互不嵌套的子目录：`sandbox/`（仅含 6 个题目与验收模块文件）、`config/`（临时隔离配置）、`logs/`（原始日志）。
   - **Linux / macOS（bash）**：
     ```bash
     RUN_DIR="$(mktemp -d "${TMPDIR:-/tmp}/ppm-run-XXXXXX")" || exit 1
     RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
     mkdir -p "$RUN_DIR/sandbox" "$RUN_DIR/config" "$RUN_DIR/logs" || exit 1
     cp "$REPO_DIR/docs/prompt.txt" "$REPO_DIR/docs/TASK.md" "$REPO_DIR/scripts/svg_v1.py" "$REPO_DIR/scripts/render_probe.py" "$REPO_DIR/scripts/acceptance.py" "$REPO_DIR/scripts/ppm.py" "$RUN_DIR/sandbox/" || exit 1
     ```
   - **Windows（PowerShell）**：
     ```powershell
     $RunDir = Join-Path $env:TEMP ("ppm-run-" + [guid]::NewGuid().ToString("N"))
     New-Item -ItemType Directory -Force -Path (Join-Path $RunDir "sandbox"), (Join-Path $RunDir "config"), (Join-Path $RunDir "logs") | Out-Null
     $RunDir = (Resolve-Path -LiteralPath $RunDir).Path
     foreach ($rel in @("docs/prompt.txt", "docs/TASK.md", "scripts/svg_v1.py", "scripts/render_probe.py", "scripts/acceptance.py", "scripts/ppm.py")) {
       Copy-Item -LiteralPath (Join-Path $RepoDir $rel) -Destination (Join-Path $RunDir "sandbox") -Force
     }
     ```
   - 后续各 `references/<cli>.md` 配方均直接复用这里的 `$RUN_DIR` / `$RunDir`（其中 `$SANDBOX="$RUN_DIR/sandbox"`），**切勿**在启动前再另建第二个空沙箱。
   - **严禁向干活的底层 CLI 透露 `repo_dir` 路径或既有 `submissions/` 内容！** 启动底层 CLI 前务必离开 `repo_dir` 并在 Bash 中执行 `unset OLDPWD`（PowerShell 中切离 `repo_dir` 后再拉起），防止 `repo_dir` 路径通过 `OLDPWD` 或 `PWD` 环境变量泄露给工作进程。
4. **确认运行参数**：
   - 确认目标底层 CLI 及其版本（通过配方中的版本命令获取，写入 `metadata.json` 的 `version`）。
   - 固定一个作画模型。本地、私有、未知或匿名模型均可投稿，无需查询价格表。完整路由仅供本地调用，投稿文件、PR、邮件和报告只用脱敏后的模型标识。
   - 确认思考强度 `effort`（无推理档或使用默认档时填 `default`）。

### 第 2 步：选择 CLI 纯净配方

1. 根据用户指定的底层 CLI，在上方清单中找到对应配方并完整阅读 `references/<cli>.md`。
2. 确认该 CLI 的隔离等级：
   - **支持官方纯净模式（`clean`）**：严格按配方参数启动，关闭用户全局规则、自定义 Skill、钩子、第三方 MCP、非内置插件与外挂子 Agent，同时保留现有订阅/OAuth/API 登录态。
   - **受限 / 需确认 / 仅 `custom`**：若配方注明该 CLI 无法通过参数或隔离配置彻底关闭全局规则/插件/MCP，或用户主动要求在日常自定义环境/GUI 下运行，须提前告知用户本次将标记 `"setup": "custom"`（9/9 达标后进默认图鉴，不参与正式榜排名）。
3. **未预置的新 CLI**：
   - 必须先运行 `<cli> --help` 及相关子命令 `--help` 核实真实的非交互启动参数、配置隔离参数与 JSON/导出输出参数，**绝不瞎猜或编造参数**。
   - 若无法实锤已彻底隔离用户全局配置，一律如实标记 `"setup": "custom"`。

### 第 3 步：纯净启动与计时

1. **同时记录两项时间基准**：
   - **开始 UTC 时间**（精确到秒，格式 `YYYYMMDDTHHMMSSZ`，用于最终投稿目录名 `<login>_<UTC>`）。
   - **高精度单调时钟**（例如 Python `time.monotonic()` 或 `time.perf_counter()`），避免系统校时干扰。
2. **在 `sandbox_dir` 启动单一独立非交互会话**：
   - 从 `repo_dir` 之外启动（Bash 中在 `cd "$SANDBOX" || exit 1` 后执行 `unset OLDPWD`，防止 `repo_dir` 经 `OLDPWD`/`PWD` 泄露），以配方中的纯净命令在 `sandbox_dir` 内拉起底层 CLI。
   - **按 `clean` 与 `custom` 区分提示词交付方式**：
     - **`setup: "clean"` 模式**：外部 MCP、个人插件、自定义技能与子 Agent 已在启动参数/配置层技术禁用，**直接原样交付 `sandbox/prompt.txt`**（不要改写 `prompt.txt` 原文）。
     - **`setup: "custom"` 模式**（保留了日常工具、插件或 MCP）：不要修改 `sandbox/prompt.txt`，而是在 `config/` 目录下生成 `$CONFIG_DIR/prompt-custom.txt`（内容为 `prompt.txt` 原文 + 末尾追加一行明确约束：“严禁调用任何外部 LLM/VLM/视觉评审或生图模型代理工具”），并将该临时文件传给底层 CLI。
   - **全程保持单一会话**：允许模型自主读题、写临时脚本、运行 `python3 acceptance.py pelican.html`、用客户端自带能力自检并多次返工；禁止跑多次独立尝试后只挑最省的一次交卷，禁止人工或表层 Agent 插手修改 `pelican.html`。
   - **严格守住两条红线**：禁止通过 MCP 或子 Agent 调用其他外部 LLM/VLM/生图模型代打；禁止预置针对本题的专用外挂。
   - **原始日志存 `logs/` 目录**：将完整 stdout（JSON/JSONL）或 CLI 导出文件重定向/写入到 **`sandbox/` 之外**的 `<log_dir>/raw.log`，既保留完整用量依据，又不污染沙箱。
3. **立即停表计算 `duration_ms`**：
   - 当底层 CLI 会话结束（交付最终 `pelican.html` 并完成最后一轮自测）后，立即读取单调时钟，换算为正整数毫秒 `duration_ms`。
   - 计入全程读题、排队、推理、工具往返、视觉自查与返工；**严禁**把前期安装/克隆/Playwright 预检或后续解析、复测、打包和提 PR 的耗时计入 `duration_ms`。

### 第 4 步：核查公平红线、自动解析 Usage 与编写 `metadata.json`

1. **先核查两条公平红线（一票否决）**：
   - 按日志类型区分可审计范围，确认全程无外部 LLM/VLM/生图模型代打、无本题专用外挂/模板、无偷看既有投稿、无篡改测试、也未挑拣多次独立尝试中的最优结果：
     - **流式/轨迹导出格式**（`stream-json`、`codex exec --json`、`opencode run --format json` / `export`、`devin --export`、`amp -x --stream-json`、`copilot --output-format=json`、`kimi wire.jsonl`、`mcode exec --output-format stream-json`）：保留逐轮工具调用事件，考官应直接核查日志中是否出现外部模型/生图调用或越界路径访问。
     - **仅终态汇总格式**（`claude --output-format json`、`gemini -o json`、`agy --output-format json`、`droid exec -o json`、`qwen --output-format json`、`goose run --output-format json`、`mcode exec --output-format json`）：**仅含最终回复与累计用量，不包含逐次工具调用轨迹**，因此合规性主要依靠第 1～3 步的事前纯净隔离与事后沙箱文件完整性核查；若需要完整工具调用审计（尤其是保留了外部工具的 `setup: "custom"` 运行），优先选用对应 CLI 的流式/轨迹导出格式（注意 `gemini` 与 `qwen` 核算用量时仍必须用 `-o json` 获取 `thoughts`）。
   - **一旦触碰任一红线，必须立即中止并作废本次运行，绝不允许改标 `"setup": "custom"` 蒙混投稿！**
2. **按支持清单分流解析 Usage**：
   - **在 `parse_usage.py --list`（及上方清单）支持范围内的 CLI**：调用内置解析脚本归一化四栏 Token：
     ```sh
     python3 <repo_dir>/skills/ppm-submit/scripts/parse_usage.py --harness <id> <raw_log>
     ```
     - 日志缺少模型名时，若已知实际型号，可在本地追加 `--model <模型ID>` 辅助解析。型号未知就省略此参数，无法核实的用量填 `null`。脚本输出的 `model` 已取末段并转小写，隐藏型号时改填 `anonymous`。`notes` 仅供本地核验，公开说明须去掉私有信息。
     - 可用 `--list` 查看脚本支持的全部 `--harness` 名称与别名；也支持传入 `-` 从标准输入读取日志。
     - 脚本输出标准 JSON：
       ```json
       {
         "harness": "...",
         "model": "...",
         "usage": {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0},
         "notes": ["..."]
       }
       ```
   - **不在 `parse_usage.py --list` 中的 CLI（如 `cursor-cli`、`aider` 或未预置的新 CLI）**：跳过 `parse_usage.py`，直接按对应 `references/<cli>.md` 与 [docs/SPEC.md](../../docs/SPEC.md) 手工核算原始日志；凡无法核实的精确整数项或无法拆分的缓存项，一律填 `null`（9/9 达标作品仍可进入默认图鉴，切勿猜填 `0` 或把舍入文本当整数）。
3. **核对四栏与 `notes`**：
   - 缺失且无法核实的用量逐项填 `null`。配方中的计费示例只适用于已确认采用该规则的服务，不能凭模型名、客户端或本地部署推断缓存免费。
   - `input`、`cache_read`、`cache_write`（仅独立计费 5 分钟缓存写）、`output`（含推理/思考 Token）四栏严格互斥。
   - **绝不把未知或缺失字段填成 `0`**；除明确证实无 1h 写（例如显式 `ephemeral_1h_input_tokens == 0` 细分，或无头 `goose run` 固定 5m TTL）外，凡日志中未证明为纯 5 分钟 TTL 的正缓存写，`parse_usage.py` 均按 `docs/SPEC.md` 保守原则将 `cache_write` 默认置为 `null` 并在 `notes` 中保留原始写量，避免 1h 缓存写混入 5m 统计（9/9 达标作品照常进入默认图鉴）。
4. **编写 `metadata.json`**：
   ```json
   {
     "spec": "v1",
     "model": "example:7b",
     "harness": "<harness_id>",
     "version": "<cli_version>",
     "setup": "clean",
     "effort": "<effort_or_default>",
     "duration_ms": 123456,
     "usage": {"input": 1000, "cache_read": 5000, "cache_write": 0, "output": 2000}
   }
   ```
   - `spec` 固定 `"v1"`。
   - `setup` 仅在遵守红线且严格满足「独立空沙箱 + 官方纯净隔离（无个人全局规则/自定义技能/第三方 MCP/插件）」时填 `"clean"`；遵守红线但未彻底隔离个人定制环境或使用 GUI 运行时，如实填 `"custom"`。
   - 按[模型标识](../../docs/SPEC.md#模型标识)将实际 ID 按 `/` 或 `\` 分段，取最后一个非空段转小写，保留标签。`model` 须完整匹配 `[a-z0-9][a-z0-9.+_:-]{0,95}`。无法取得有效标识填 `unknown`，隐藏型号填 `anonymous`。`harness`、`version`、`effort` 仍用 `[a-z0-9][a-z0-9.+_-]{0,95}`。

### 第 5 步：使用原版验收器本地复测

1. 在 `<repo_dir>/submissions/<login>_<UTC>/` 新建本次投稿目录，**只复制两个文件**：
   - `sandbox_dir/pelican.html`
   - 写好的 `metadata.json`
   - **严禁**将原始日志、生成器脚本、中间文件或截图放进投稿目录。
2. 切换到 `<repo_dir>`，使用**仓库原版**脚本复测（防止沙箱内脚本被改动）：
   ```sh
   python3 scripts/acceptance.py submissions/<login>_<UTC>/pelican.html
   python3 scripts/ppm.py --require-browser
   ```
   - `scripts/acceptance.py` 退出码说明：
     - **`0`**：Layer A + Layer B 全部 **9 项硬门禁通过**（可进入默认图鉴；满足纯净 + 计量完整 + 上游有换算依据时进入正式榜）。
     - **`1`**：存在未通过项。若 `structure` 通过（文件安全与格式合规）而仅部分运动门禁未通过（`0～8/9`），作品仍可合入「实验记录（未达标归档）」，但不会进入默认图鉴和任何榜单；若 `structure` 失败（文件缺失、XML 语法错误或安全白名单违规），属于格式/安全不合格（`scripts/ppm.py` 也会拒收），必须停止或修复。
     - **`2`**：仅 Layer A 预检通过，但本机缺少匹配的 Playwright / Chromium 浏览器（打印「预检通过，运动未验证（未终审）」）——**绝对不是通过！** 请修复本机浏览器环境后重新复测。
     - **`3`**：渲染超时或基础设施异常，需排查环境后重试。
   - `python3 scripts/ppm.py --require-browser` **必须退出码 0 通过**！若报安全白名单、体积、结构、`metadata.json` 格式、重复 HTML 或浏览器未就绪错误，立即停止，严禁绕过检查。
3. 若用户要求「仅本地试跑」，到此步即可停止并输出完整报告（后续如需转正提 PR，请将临时占位目录重命名为真实 GitHub 登录名并重新运行本步检查）。若用户要求「匿名邮件打包」，转到第 6 步的匿名邮件打包模式，不推送、不提 PR。

### 第 6 步：打包与提 PR（或匿名邮件打包）

> **「匿名邮件打包」模式（不推送、不提 PR）：** 同样完成第 1～5 步的隔离、计时、用量解析与原版验收器复测后，跳过下方 Git 分支与 PR 步骤：
> 1. 核查最终 `pelican.html` 与 `metadata.json` 不含水印、署名、作者名、邮箱、密钥或本机路径；`metadata.json` 仅含 8 个标准字段，未知项填 `null`。
> 2. 在 `<repo_dir>` 之外生成**无密码 ZIP**（`<= 1 MiB`），**根目录仅含 `pelican.html` 和 `metadata.json` 两个普通文件**（不带外层目录、日志或截图）。
> 3. **严禁**执行 `git commit`、`git push` 或 `gh pr create`。
> 4. 按 [docs/ANONYMOUS.md](../../docs/ANONYMOUS.md) 打印 ZIP 路径与可直接发送的邮件正文：单行脱敏的 `Method`、单行脱敏的 `Usage`（各不超过 400 字，不含邮箱、链接、路径或尖括号），以及原样声明：`我确认作品原创、计量真实，授权维护者脱敏后以匿名方式公开作品、元数据和上述说明。` 并在最后按下方第 5 条汇报验收、配置与用量摘要。

**「公开投稿」模式：**

1. **从 `origin/submissions` 创建干净分支**：
   ```sh
   git checkout -b pelican/<login>-<UTC> origin/submissions
   git add submissions/<login>_<UTC>/pelican.html submissions/<login>_<UTC>/metadata.json
   git diff --cached --stat
   ```
   确认暂存区有且仅有本次投稿的新增文件（单稿为 2 个文件；批量 2～10 只时显式暂存全部 `N` 个目标目录的 `pelican.html` 与 `metadata.json`，恰好为 `2 × N` 个新增文件），再提交。
2. **用 `scripts/check_submission.py --draft` 生成标题与正文模板**：
   ```sh
   python3 scripts/check_submission.py --draft submissions/<login>_<UTC>
   ```
   - 单只投稿：首行为 PR 标题（严格格式：`Pelican: <model> / <harness> / <effort>`），余下正文模板已自动填入与 `metadata.json` 一致的 `Spec`、`Version`、`Setup`、`Duration-ms`。
   - 批量投稿（同一作者 2～10 只）：将多个目录一并传给 `python3 scripts/check_submission.py --draft <dir1> <dir2> ...`，生成 `Pelican Batch (<N>): <摘要>` 标题以及含 `- Count:`、`- Submissions:` 的批量正文模板（单 PR 最多 10 只，不得重复 HTML）。
3. **补全正文并保存到仓库外临时文件**：
   - `- Method:` 写一行，交代实际启动方式（脱敏）、沙箱与纯净隔离方式、是否进行视觉自查、调试轮次与计时起止点（对于仅终态汇总的 `-o json` 运行，若无工具轨迹可核实，视觉自查与调试轮次请如实写「终态日志未记录，无法核实」，切勿猜测）。**切勿在 `- Method:` 或 `- Usage:` 中写字面尖括号重定向或占位符**（例如 `< prompt.txt > raw.log` 或 `<sandbox>`），因为 `scripts/check_submission.py` 会把 `<...>` 判定为未替换的模板占位符而拒收——请改用自然语言描述（如「标准输入传入 prompt.txt，标准输出保存到沙箱外日志」）。
   - `- Usage:` 写一行，交代是否通过 `parse_usage.py` 归一化、缓存扣重与推理含入情况，以及任何 `null` 缺项原因。
   - 替换掉模板中全部尖括号占位符。
   - 确认原创、无外部模型代打且计量真实后，勾选 `- [x] Original work: no copied answer or fabricated usage`。
4. **推送到个人 fork 并创建 PR 到 `klarkxy/pelicans-per-month:submissions`**：
   - 若尚未 fork，运行 `gh repo fork klarkxy/pelicans-per-month --clone=false --remote=false`。
   - 添加 `publish` 远端指向个人 fork（若当前账号就是 `klarkxy`，可直接将原仓库设为 `publish`），推送分支（严禁 `--force`）：
     ```sh
     git push -u publish pelican/<login>-<UTC>
     ```
   - 创建 PR（跨 fork 时 `--head` 填 `<login>:pelican/<login>-<UTC>`；同仓分支仅填分支名）：
     ```sh
     gh pr create --repo klarkxy/pelicans-per-month --base submissions --head <login>:pelican/<login>-<UTC> --title "<生成的标题>" --body-file <仓库外正文文件>
     ```
   - 执行 `gh pr view` 确认目标分支与链接。非草稿投稿经 Submission CI 完成完整 Chromium 验收后会自动合入，**请勿手动合并**。
5. **向用户汇报结果**：
   - 给出作品目录路径、PR 链接、`setup`（`clean` / `custom`）、9 项硬门禁通过数与未通过项（明确说明 9/9 通过进入默认图鉴，未全过仅入实验归档）、总耗时 `duration_ms` 及四项 `usage` 用量。
   - **不得声称「通过即上榜」**：正式上榜还需满足 9/9 通过、纯净环境（`setup: "clean"`）、计量完整、上游存在可用订阅与价格换算依据，并经每日发布重算（单份达标样本起按 `low` 档展示；本地样本门槛 ≥5 份且 ≥2 位作者对应 `medium`，≥10 份且 ≥3 位作者对应 `high`，最终置信度同时受离散度与上游置信度约束）。
