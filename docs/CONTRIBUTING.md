# 投稿一只鹈鹕

**[让本地 Agent 代办（推荐）](../SUBMISSION_PROMPT.md)** · [题面和检查细则](TASK.md) · [计量规则](SPEC.md) · [开发网站或改文档](DEVELOPMENT.md)

> **推荐标准投稿路径**：直接打开 [本地 Agent 提示词](../SUBMISSION_PROMPT.md) 交给能运行命令的本地 Agent，自动完成沙箱隔离、计时、用量归一化、验收与打包（支持公开 PR、匿名邮件 ZIP 和仅本地试跑）。下文为手动执行的完整步骤与格式参考。

**作品投到 `submissions`，每个 PR 默认提交 1 只鹈鹕（1 个目录、2 个文件），也支持同一作者批量提交 2～10 只鹈鹕（每个目录 2 个文件）。** 只想本地试跑，可以做到第 4 步，在本机保留结果。

本地、私有、型号未知或希望隐藏型号的模型均可投稿，无需查价。投稿文件和 PR 只写公开模型标识，省去私有路由、端点和本机路径。

希望对公众隐藏作者身份时，请按[邮件匿名投稿](ANONYMOUS.md)发送两个附件，由仓库所有者代开 PR。请勿先从个人账号公开提交。

## 1. 计时前准备环境

需要 Git、Python 3.11+ 和一个已授权的模型客户端。以下是 Bash 示例。Windows 可用 `python` 代替 `python3`，并按系统调整目录命令。

```sh
git clone --branch submissions https://github.com/klarkxy/pelicans-per-month.git ppm-repo
cd ppm-repo
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
```

在仓库和个人规则目录之外准备一个独立空目录。只把以下六个文件交给作画模型。下面的命令从仓库根目录执行。

```sh
work=$(mktemp -d)
cp docs/prompt.txt docs/TASK.md scripts/svg_v1.py scripts/render_probe.py scripts/acceptance.py scripts/ppm.py "$work/"
```

- **想参与排名**，按[客户端操作手册](../skills/ppm-submit/SKILL.md)检查 Chromium 启动和客户端隔离参数。保留认证，关闭个人规则、插件等扩展，符合条件才填 `clean`。
- **日常环境作画**，填 `custom`。同样可以进图鉴。
- 两种环境都禁止看其他投稿、预置答案、找其他模型代画或代审、由人改图。原始用量日志留在作画目录外。

## 2. 开始一次挑战

在模型读题前记录 UTC 开始时间和单调时钟。在独立目录中启动一次会话，交给它 [prompt.txt](prompt.txt)。固定模型、客户端和思考强度。允许自己写生成器、测试和返工。

交付最终 HTML 和最后一次自测结果时停表。计入中间失败与工具调用，打包和提 PR 的时间不计。用[用量解析器](../skills/ppm-submit/scripts/parse_usage.py)整理原始日志，按[四项用量规则](SPEC.md#四项用量)核对。

## 3. 用原版验收器复测

回到仓库根目录，运行完整验收。不要在带有账号或凭据的浏览器里打开陌生投稿。

```sh
python3 scripts/acceptance.py "$work/pelican.html"
```

| 退出码 | 接下来做什么 |
| --- | --- |
| `0` | 完整验收 9/9，可以打包。单独用 `--preflight-only` 得到的 0 只表示预检通过 |
| `1` | 查看失败项。结构或安全违规不能收录。文件合规但动作未全过，只能进入实验记录 |
| `2` | 缺少匹配的浏览器，回到第 1 步安装后复测 |
| `3` | 浏览器启动、渲染或运行异常，排查环境后重试 |

## 4. 打包两个文件

目录名为小写 GitHub 登录名、下划线和**开始作画时**的 UTC 时间。将示例换成自己的值。仅试跑可暂用 `localtest`，公开前换成真实账号并复测。

```sh
sample=submissions/alice_20261226T091703Z
mkdir -p "$sample"
cp "$work/pelican.html" "$sample/"
```

在同一目录写入 `metadata.json`。下面是虚构数据，所有值都要按实际记录填写。

```json
{
  "spec": "v1",
  "model": "example-model",
  "harness": "example-cli",
  "version": "1.0.0",
  "setup": "clean",
  "effort": "high",
  "duration_ms": 48231,
  "usage": {"input": 1250, "cache_read": 800, "cache_write": 0, "output": 3200}
}
```

| 字段 | 填写方法 |
| --- | --- |
| `spec` / `version` | 协议固定填 `v1`，版本填实际客户端版本 |
| `model` | 按[模型标识](SPEC.md#模型标识)取 `/` 或 `\` 分隔的最后一个非空段，转小写并保留标签。型号未知填 `unknown`，隐藏型号填 `anonymous` |
| `harness` / `effort` | 客户端 ID 和实际思考档，无思考档填 `default` |
| `setup` | 按第 1 步填 `clean` 或 `custom` |
| `duration_ms` / `usage` | 总耗时毫秒和四项 Token。未知用 JSON `null`，确认为零才填 `0` |

文件不超过 4096 字节。模型可含冒号，如 `example:7b`。客户端、版本和思考档各为 1 至 96 个字符，使用小写字母、数字、点、加号、连字符或下划线，以字母或数字开头。缺少 `model` 时按 `unknown` 收录，其余字段均须保留。`unknown` 和 `anonymous` 的达标作品逐份展示，仅供图鉴浏览和作品对照，不参与套餐统计。耗时和输出量已知时必须为正整数。运行收录检查，确认输出中自己的目录与验收状态正确。

```sh
python3 scripts/ppm.py --require-browser
```

## 5. 公开投稿

从 `origin/submissions` 新建分支，只提交自己的两个文件。不要附日志、凭据、生成器或截图。确认有权公开作品后，生成 PR 文案。

```sh
git switch -c "pelican/${sample##*/}" origin/submissions
python3 scripts/check_submission.py --draft "$sample"
```

首行是标题 `Pelican: <model> / <harness> / <effort>`，其余是正文。保留模板标签，核对版本、环境和耗时。将 `Method` 和 `Usage` 各写成一行，分别说明启动与隔离方式、视觉自查和计时范围，以及用量来源、换算和缺项。替换占位符，如实勾选原创与计量声明。

同一作者需要批量提交 2～10 只鹈鹕时，可在同一分支下新增 2～10 个 `submissions/<login>_<UTC>/` 目录，并传入全部目录生成批量文案：

```sh
python3 scripts/check_submission.py --draft submissions/alice_20261226T091703Z submissions/alice_20261226T092500Z
```

批量 PR 标题须遵循 `Pelican Batch (<N>): <摘要>`，正文保留 `- Spec: v1`、`- Count: <N>`、`- Submissions: <逗号分隔目录名>`、`- Method:`、`- Usage:` 和原创确认勾选。单 PR 上限为 10 只鹈鹕，且批内和基线均不得包含重复 HTML。

已有个人 fork 且配置了 GitHub CLI 时，可在核对文件后运行以下命令。没有 fork 时，先在 GitHub 创建一个。

```sh
login=$(gh api user --jq .login)
# 单稿：暂存该目录的 2 个文件
git add -- "$sample/pelican.html" "$sample/metadata.json"
# 批量（2～10 只）：显式暂存每个目标目录的 pelican.html 与 metadata.json（共 2 × N 个新增文件）
# git add -- submissions/alice_20261226T091703Z/{pelican.html,metadata.json} submissions/alice_20261226T092500Z/{pelican.html,metadata.json}
git diff --cached --name-only
```

确认暂存区仅包含本次投稿的 2 个文件（批量投稿时恰好为对应的 `2 × N` 个新增文件），再提交并推送。

```sh
git commit -m "Add ${sample##*/}"
git push "https://github.com/$login/pelicans-per-month.git" "HEAD:refs/heads/pelican/${sample##*/}"
```

向 **[klarkxy/pelicans-per-month 的 submissions 分支](https://github.com/klarkxy/pelicans-per-month/tree/submissions)** 提 PR。非草稿投稿通过 Submission CI 后自动合入。查看 CI 摘要确认作品去向，等每日发布后再查[榜单和图鉴](https://klarkxy.github.io/pelicans-per-month/)。

没有找到作品或排名时，按[报告排查指南](REPORT.md)查询。举报抄袭、隐藏替身或计量问题时，请提供作品路径和可复核证据。
