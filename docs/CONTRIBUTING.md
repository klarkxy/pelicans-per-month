# 手动投稿

想让 Agent 代办，直接复制[首页的请求](../README.md#画一只鹈鹕)。手动操作时，前四步用于本地试跑。之后可选[匿名邮件](ANONYMOUS.md)或第 5 步公开投稿。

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

完整验收返回 `0` 表示 9/9 通过。返回 `1` 时检查 `structure`，结构或安全违规会拒收，仅动作未达标可进实验记录。返回 `2` 或 `3` 时先修复环境再测。详见[验收命令](TASK.md#5-本地验收命令与退出码)。

## 4. 打包两个文件

目录名为小写 GitHub 登录名、下划线和**开始作画时**的 UTC 时间。将示例换成自己的值。本地试跑和匿名打包可暂用 `localtest`，公开前换成真实账号并复测。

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
| `harness` / `effort` | [实际客户端 ID](SPEC.md#客户端与套餐) 和实际思考档，无思考档填 `default` |
| `setup` | 按第 1 步填 `clean` 或 `custom` |
| `duration_ms` / `usage` | 总耗时毫秒和四项 Token。未知用 JSON `null`，确认为零才填 `0` |

JSON 上限 4,096 字节。客户端、版本和思考档须匹配 `[a-z0-9][a-z0-9.+_-]{0,95}`。模型名另允许冒号，如 `example:7b`。已知数值均为小于 `10^12` 的非负整数，耗时和输出量须大于零。

检查收录结果，核对自己的目录和验收状态。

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

**批量投稿**时，同一作者可将 2～10 个目录一起传给 `--draft`。保留生成的 `Pelican Batch (<N>): <摘要>` 标题格式和正文标签，填好摘要与声明。每只单独计时，HTML 不得与批内或已有作品重复。

已有个人 fork 且配置了 GitHub CLI 时，可在核对文件后运行以下命令。没有 fork 时，先在 GitHub 创建一个。

```sh
login=$(gh api user --jq .login)
# 批量时逐个目录执行 git add
git add -- "$sample/pelican.html" "$sample/metadata.json"
git diff --cached --name-only
```

确认暂存区仅包含本次投稿的 2 个文件（批量投稿时恰好为对应的 `2 × N` 个新增文件），再提交并推送。

```sh
git commit -m "Add ${sample##*/}"
git push "https://github.com/$login/pelicans-per-month.git" "HEAD:refs/heads/pelican/${sample##*/}"
```

向 **[klarkxy/pelicans-per-month 的 submissions 分支](https://github.com/klarkxy/pelicans-per-month/tree/submissions)** 提 PR。非草稿投稿通过 Submission CI 后自动合入。查看 CI 摘要确认作品去向，等每日发布后再查[榜单和图鉴](https://klarkxy.github.io/pelicans-per-month/)。

没有找到作品或排名时，按[报告排查指南](REPORT.md)查询。举报抄袭、隐藏替身或计量问题时，请提供作品路径和可复核证据。
