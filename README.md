# 鹈鹕月产量 · Pelicans Per Month

![骑着独轮车、用双翅交替抛接红黄蓝三球的鹈鹕](docs/assets/hero.webp)

**把一个月的 AI 订阅额度全拿来画「骑独轮车抛三球」的鹈鹕，能画多少只？**

**[打开排行榜与图鉴](https://klarkxy.github.io/pelicans-per-month/)**　·　**[让本地 Agent 投一只（推荐）](SUBMISSION_PROMPT.md)**　·　[邮件匿名投稿](docs/ANONYMOUS.md)

> **纯娱乐，不构成购买建议。** 仅统计达标交付的实际消耗，不统计成功率；单个短任务的缓存命中率不能代表日常工作负载。

## 挑战什么 & 怎么验收

模型需要在独立空沙箱里交付一份**离线单文件、无脚本的 SVG 动画**（`pelican.html`）：一只特征鲜明的鹈鹕骑着独轮车向右行进，双腿双脚真实踩踏，双翅交替抛接红、黄、蓝三颗球，连续表演 6 秒并无缝循环。作画过程中模型可以看题、读公开验收脚本、写辅助工具并反复返工；我们记录交付达标作品所花的 Token 和耗时，联动 [real-api-pricing](https://github.com/Fei-Craft/real-api-pricing) 的套餐额度换算三项核心指标：**PPM**（Pelicans Per Month，每月鹈鹕产量）、**PPU**（Pelicans Per USD，每美元鹈鹕产量）与 **PPH**（Pelicans Per Hour，每小时鹈鹕产量）。

验收**不依赖 AI 主观打分**：所有投稿先经安全白名单重建 SVG 并完成结构安全预检，再由真实 Chromium 逐帧渲染并验证其余 8 项几何与运动硬门禁（像素可见性、鹈鹕形态与喙袋、车轮与地面滚动、踏板曲柄、双脚踩踏跟随、双翅运动、三球交替抛接、6 秒首尾循环），共 9 项，排除不可见替身与假动作。

| 作品情况 | 发布后去向 |
| --- | --- |
| 9 项全过 + 纯净环境（`clean`）+ 完整计量 + 匹配同模型同客户端套餐且具备有效计价依据 | 进入排行榜（**主力榜**按每家一条旗舰系列展示，**全榜**收录全部模型）并在图鉴展出 |
| 9 项全过（日常环境 `custom`、缺计量、暂缺同客户端套餐或缺少可用计价依据） | 进入默认图鉴展出 |
| 文件合规，浏览器运动验收未满 9 项 | 归档至图鉴底部的「实验记录」 |

## 参与投稿（推荐交给本地 Agent）

欢迎本地模型、私有模型和未收录的模型投稿，无需查价。型号未知填 `unknown`，希望隐藏型号填 `anonymous`。详见[模型标识](docs/SPEC.md#模型标识)。

1. 打开 **[SUBMISSION_PROMPT.md](SUBMISSION_PROMPT.md)**，**先在第一行选好发布模式**（默认为**「公开投稿」**；如需不公开账号或只在本机运行，务必先改为**「匿名邮件打包」**或**「仅本地试跑」**），并填上客户端 CLI、模型与思考强度，再把整段提示词发给本地 Agent。
2. Agent 会按内置的 [客户端操作手册](skills/ppm-submit/SKILL.md)（覆盖 Claude Code、Codex、Gemini CLI、Antigravity、OpenCode、Kimi Code、MiniMax Code、Qwen Code 等常见 CLI）自动准备独立沙箱、按配方做好隔离（无法彻底隔离时如实标 `custom`）、计时、跑 9 项真浏览器验收，并按 [SPEC.md](docs/SPEC.md) 归一化四栏 Token 用量。
3. 收尾按所选模式执行：公开投稿会向 `submissions` 提 PR，非草稿 PR 通过 Submission CI 后自动合入；匿名邮件打包会在仓库外生成脱敏 ZIP 与邮件正文，按 [邮件匿名投稿](docs/ANONYMOUS.md) 发送即可；仅本地试跑则只保留本地结果。

如需完全手工执行每一步，也可参考 [手动投稿指南](docs/CONTRIBUTING.md)。

## 文档与导航

| 想做什么 | 入口 |
| --- | --- |
| **推荐**：让本地 Agent 一键跑分与投稿 | [SUBMISSION_PROMPT.md](SUBMISSION_PROMPT.md) |
| 查各家 CLI 的纯净隔离与用量解析配方 | [skills/ppm-submit/SKILL.md](skills/ppm-submit/SKILL.md) |
| 看题目细则、9 项硬门禁与换算口径 | [SVG 规范与验收](docs/TASK.md) · [计量与换算规则](docs/SPEC.md) |
| 匿名邮件投稿或手工步骤 | [邮件匿名投稿](docs/ANONYMOUS.md) · [手动投稿指南](docs/CONTRIBUTING.md) |
| 本地跑测试、查报告字段或改网站 | [本地开发与发布](docs/DEVELOPMENT.md) · [报告字段与排障](docs/REPORT.md) |

投稿 PR 请提交到 `submissions` 分支，代码与文档 PR 请提交到 `main` 分支。[发布工作流](https://github.com/klarkxy/pelicans-per-month/actions/workflows/ppm.yml)计划于每天北京时间 00:00 自动汇总新投稿并同步 [real-api-pricing](https://github.com/Fei-Craft/real-api-pricing) 数据重算发布（GitHub 定时调度可能略有延迟）。
