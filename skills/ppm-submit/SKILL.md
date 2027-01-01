---
name: ppm-submit
description: Orchestrate a clean, isolated PPM v1 pelican submission using any local coding-agent CLI as the worker, parse and normalize token usage per docs/SPEC.md, run official acceptance/validation checks, and open a compliant PR to klarkxy/pelicans-per-month:submissions. Use when asked to run a PPM v1 benchmark submission, draw a pelican via a target CLI in a clean sandbox, or package and submit a pelican entry.
---

# PPM v1 · Agent 操作手册

按[用户指定的配置和发布方式](../../SUBMISSION_PROMPT.md)运行。你负责组织和复测，只有指定 CLI 中的模型可以作画、修改和自查。禁止借助其他模型代画或评审、预置答案或专用生成器、参考其他投稿、篡改测试或多次独立运行后择优提交。违规即作废，不能改标 `custom` 投稿。

## CLI 配方

只读本次使用的配方。用量解析一栏仅说明怎样读取日志。[套餐映射](../../docs/SPEC.md#客户端与套餐)单独核对，不能为上榜改填其他客户端。Windows 可用 `python` 替代 `python3`。

| CLI 配方 | `harness` | 用量解析 |
| --- | --- | --- |
| [Claude Code](references/claude.md) | `claude-code` | `parse_usage.py` |
| [Codex CLI](references/codex.md) | `codex-cli` | `parse_usage.py` |
| [Gemini CLI](references/gemini.md) | `gemini-cli` | `parse_usage.py` |
| [Antigravity CLI](references/agy.md) | `agy-cli` | `parse_usage.py` |
| [OpenCode](references/opencode.md) | `opencode` | `parse_usage.py` |
| [Devin CLI](references/devin.md) | `devin-cli` | `parse_usage.py` |
| [Qwen Code](references/qwen.md) | `qwen-code` | `parse_usage.py` |
| [Factory Droid CLI](references/droid.md) | `factory-droid` | `parse_usage.py` |
| [Amp CLI](references/amp.md) | `amp-cli` | `parse_usage.py` |
| [GitHub Copilot CLI](references/copilot.md) | `copilot-cli` | `parse_usage.py` |
| [Goose CLI](references/goose.md) | `goose-cli` | `parse_usage.py` |
| [Kimi Code CLI](references/kimi.md) | `kimi-code` | `parse_usage.py` |
| [MiniMax Code CLI](references/mcode.md) | `mcode` | `parse_usage.py` |
| [Cursor CLI](references/cursor.md) | `cursor-cli` | 手动核对 |
| [Grok Build CLI](references/cursor.md) | `grok-build` | 手动核对 |
| [Aider](references/aider.md) | `aider` | 手动核对 |

## 第 1 步 · 计时前准备

1. **检查基础工具与区分试跑/投稿**：
   - `python3 --version`（需 Python 3.11+）
   - `git --version`
   - **正式提 PR**：检查 `gh auth status`，并用 `gh api user --jq .login` 获取本人 GitHub 登录名（转小写）。
   - **仅本地试跑 / 匿名邮件打包**：可跳过 `gh auth status`，临时使用合规的小写占位登录名（例如 `localtest`）命名目录以便运行 `python3 scripts/ppm.py`（匿名 ZIP 根目录只放两个文件，不带此目录名）；若后续决定公开提 PR，**必须**将投稿目录重命名为真实小写 GitHub 登录名 `<login>_<UTC>` 并重新执行第 5 步复测。
2. 从空的临时目录检出 `submissions`，安装依赖并验证 Chromium。浏览器启动失败时，先修复环境再计时。

   ```sh
   git clone --branch submissions https://github.com/klarkxy/pelicans-per-month.git ppm-repo
   cd ppm-repo
   python3 -m pip install -r requirements.txt
   python3 -m playwright install chromium
   python3 -c "import playwright, PIL, numpy; from playwright.sync_api import sync_playwright; p = sync_playwright().start(); b = p.chromium.launch(); b.close(); p.stop(); print('Chromium OK')"
   ```

3. 在仓库和用户规则目录之外创建临时目录。作画、配置和日志分开存放。
   - **Linux / macOS（bash）**：
     ```bash
     REPO_DIR="$(pwd -P)"
     RUN_DIR="$(mktemp -d "${TMPDIR:-/tmp}/ppm-run-XXXXXX")" || exit 1
     RUN_DIR="$(cd "$RUN_DIR" && pwd -P)" || exit 1
     mkdir -p "$RUN_DIR/sandbox" "$RUN_DIR/config" "$RUN_DIR/logs" || exit 1
     cp "$REPO_DIR/docs/prompt.txt" "$REPO_DIR/docs/TASK.md" "$REPO_DIR/scripts/svg_v1.py" "$REPO_DIR/scripts/render_probe.py" "$REPO_DIR/scripts/acceptance.py" "$REPO_DIR/scripts/ppm.py" "$RUN_DIR/sandbox/" || exit 1
     ```
   - **Windows（PowerShell）**：
     ```powershell
     $RepoDir = (Get-Location).Path
     $RunDir = Join-Path $env:TEMP ("ppm-run-" + [guid]::NewGuid().ToString("N"))
     New-Item -ItemType Directory -Force -Path (Join-Path $RunDir "sandbox"), (Join-Path $RunDir "config"), (Join-Path $RunDir "logs") | Out-Null
     $RunDir = (Resolve-Path -LiteralPath $RunDir).Path
     foreach ($rel in @("docs/prompt.txt", "docs/TASK.md", "scripts/svg_v1.py", "scripts/render_probe.py", "scripts/acceptance.py", "scripts/ppm.py")) {
       Copy-Item -LiteralPath (Join-Path $RepoDir $rel) -Destination (Join-Path $RunDir "sandbox") -Force
     }
     ```
   - 配方复用上述目录。作画模型只能看到六个初始文件，不得透露仓库路径和已有投稿。
4. 核对 CLI 版本及模型列表，在当前 shell 设置下表变量。在新的 shell 中运行，变量只供本次调用，不写入用户配置。按配方核对实际参数，日志样例中的型号和数值仅用于解释格式。

| Bash | PowerShell | 取值 |
| --- | --- | --- |
| `PPM_MODEL` | `$PpmModel` | CLI 接受的完整模型参数。OpenCode v2 包含指定的 `#variant`，Antigravity、Devin 使用对应档位的 slug 或 UID |
| `PPM_EFFORT` | `$PpmEffort` | 单独传入的思考档。使用默认档时清空，省略参数，不传字面量 `default` |
| `PPM_PROVIDER` | `$PpmProvider` | 仅 Goose 需要，填实际服务提供方 |
| `PPM_CLI` | `$PpmCli` | 仅 Cursor / Grok Build 共享配方需要，填核实过的命令入口 |
| `SETUP` | `$Setup` | 第 2 步确认的 `clean` 或 `custom` |
| `PPM_PROMPT` | `$PpmPrompt` | 第 3 步确定的题目文件绝对路径 |

用户未指定型号时先解析客户端默认值。示例均按已知型号编写。若能固定单一默认模型但查不到名称，按 CLI 的默认调用方式改写示例，去掉型号检查、模型参数和解析器的模型提示，记录 `unknown`。不支持独立思考档的 CLI 按对应配方处理。用户指定的强度无法落实时停止，不按默认档继续。不要把私有路由、凭据或本地路径写入投稿。

## 第 2 步 · 核对隔离配置

按配方保留已有认证，关闭个人规则、技能、钩子、第三方 MCP、插件和外部子 Agent。新 CLI 先用 `--help` 核对非交互启动、隔离和导出参数。只有确认符合[隔离条件](../../docs/SPEC.md#作画环境与计时)才填 `clean`。无法确认、使用 GUI 或保留日常扩展时，提前说明本次为 `custom`，只能进图鉴或实验记录。

## 第 3 步 · 启动与计时

1. 在计时前确定题目路径。用 `clean` 时直接读取原文。用 `custom` 时在配置目录另存一份，附加禁止外部代画和评审的约束。保留沙箱内原文件不变。

   ```bash
   PPM_PROMPT="$RUN_DIR/sandbox/prompt.txt"
   case "${SETUP:?请先确定 clean 或 custom}" in
     clean) ;;
     custom)
       { cat "$PPM_PROMPT" && printf '\n%s\n' '严禁调用任何外部 LLM/VLM/视觉评审或生图模型代理工具'; } > "$RUN_DIR/config/prompt-custom.txt" || exit 1
       PPM_PROMPT="$RUN_DIR/config/prompt-custom.txt" ;;
     *) exit 1 ;;
   esac
   ```

   ```powershell
   $PpmPrompt = Join-Path $RunDir "sandbox/prompt.txt"
   if ($Setup -eq "custom") {
     $text = [IO.File]::ReadAllText($PpmPrompt)
     $PpmPrompt = Join-Path $RunDir "config/prompt-custom.txt"
     [IO.File]::WriteAllText($PpmPrompt, $text + "`n严禁调用任何外部 LLM/VLM/视觉评审或生图模型代理工具`n", [Text.UTF8Encoding]::new($false))
   } elseif ($Setup -ne "clean") { throw "请先确定 clean 或 custom" }
   ```

2. 在实际作画命令启动前按配方切到沙箱，Bash 另执行 `unset OLDPWD`。在模型读题前记录 UTC 开始时间（`YYYYMMDDTHHMMSSZ`）和单调时钟（如 `time.perf_counter()`），启动一个独立非交互会话。
   - 允许模型现场写脚本、运行 `python3 acceptance.py pelican.html` 和反复返工。
   - 完整日志或 CLI 导出文件保存在沙箱外的 `logs/`，供第 4 步核查。
3. **立即停表计算 `duration_ms`**：
   - 当作画会话结束（交付最终 `pelican.html` 并完成最后一轮自测）后，立即读取单调时钟，换算为正整数毫秒 `duration_ms`。
   - 计入全程读题、排队、推理、工具往返、视觉自查与返工；**严禁**把前期安装/克隆/Playwright 预检或后续解析、复测、打包和提 PR 的耗时计入 `duration_ms`。

## 第 4 步 · 核查日志和用量

1. 有逐轮轨迹时检查工具调用与访问路径。只有终态汇总时核查启动隔离和沙箱文件完整性，不推测自查或调试次数。需要审计工具时优先保留轨迹，Gemini 和 Qwen 仍需用 `-o json` 获取 `thoughts`。
2. **按支持清单分流解析 Usage**：
   - **在 `parse_usage.py --list`（及上方清单）支持范围内的 CLI**：调用内置解析脚本归一化四栏 Token：
     ```sh
     python3 <repo_dir>/skills/ppm-submit/scripts/parse_usage.py --harness <id> <raw_log>
     ```
     - 日志缺少模型名时，若已知实际型号，可在本地追加 `--model <模型ID>` 辅助解析。型号未知就省略此参数，无法核实的用量填 `null`。脚本输出的 `model` 已取末段并转小写，隐藏型号时改填 `anonymous`。`notes` 仅供本地核验，公开说明须去掉私有信息。
     - 可用 `--list` 查看脚本支持的全部 `--harness` 名称与别名；也支持传入 `-` 从标准输入读取日志。
   - **不在 `parse_usage.py --list` 中的 CLI（如 `cursor-cli`、`grok-build`、`aider` 或未预置的新 CLI）**：跳过 `parse_usage.py`，直接按对应 `references/<cli>.md` 与 [docs/SPEC.md](../../docs/SPEC.md) 手工核算原始日志；凡无法核实的精确整数项或无法拆分的缓存项，一律填 `null`（9/9 达标作品仍可进入默认图鉴，切勿猜填 `0` 或把舍入文本当整数）。
3. **核对四栏与 `notes`**：
   - 缺失且无法核实的用量逐项填 `null`。配方中的计费示例只适用于已确认采用该规则的服务，不能凭模型名、客户端或本地部署推断缓存免费。
   - `input`、`cache_read`、`cache_write`（仅独立计费 5 分钟缓存写）、`output`（含推理/思考 Token）四栏严格互斥。
   - **绝不把未知或缺失字段填成 `0`**；除明确证实无 1h 写（例如显式 `ephemeral_1h_input_tokens == 0` 细分，或无头 `goose run` 固定 5m TTL）外，凡日志中未证明为纯 5 分钟 TTL 的正缓存写，`parse_usage.py` 均按 `docs/SPEC.md` 保守原则将 `cache_write` 默认置为 `null` 并在 `notes` 中保留原始写量，避免 1h 缓存写混入 5m 统计（9/9 达标作品照常进入默认图鉴）。
4. 核对日志中的实际型号和档位。只有配方确认的档位后缀才拆到 `effort`，保留模型自身标签。若实际配置与请求不符，说明偏差并停止投稿。按[投稿模板](../../docs/CONTRIBUTING.md#4-打包两个文件)填写 `metadata.json`，核对[模型标识](../../docs/SPEC.md#模型标识)。日志和解析器的 `notes` 留在本地。

## 第 5 步 · 用仓库原版脚本复测

回到仓库根目录，将 `sample` 设为本次目录 `submissions/<login>_<UTC>`，其中只放最终的 `pelican.html` 和 `metadata.json`。

```sh
python3 scripts/acceptance.py "$sample/pelican.html"
python3 scripts/ppm.py --require-browser
```

按[退出码](../../docs/TASK.md#5-本地验收命令与退出码)核对第一次检查。结构违规停止投稿，环境异常先修复再测。仅动作未通过可进实验记录。第二条命令必须成功才能投稿。

## 第 6 步 · 按指定方式交付

三种方式都要返回[结果摘要](../../SUBMISSION_PROMPT.md#结果摘要)。图鉴要求 9/9，排名还要满足[计量与套餐条件](../../docs/SPEC.md#哪些作品参与计算)。

- **仅本地试跑或未指定**。保留本地文件，到此结束。
- **匿名邮件打包**。按[匿名投稿要求](../../docs/ANONYMOUS.md#投稿者)脱敏，在仓库外生成无密码 ZIP，根目录仅放两个文件。返回 ZIP 路径和填好的邮件正文，原样保留授权声明。不要提交、推送、开 PR 或代发邮件。
- **公开投稿**。核对账号及公开授权，再执行以下步骤。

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
