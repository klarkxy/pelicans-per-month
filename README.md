# Pelicans Per Month 🎪🐦

[![Live Dashboard](https://img.shields.io/badge/Live_Dashboard-GitHub_Pages-143f38?logo=githubpages&logoColor=white)](https://klarkxy.github.io/pelicans-per-month/)
[![PPM](https://github.com/klarkxy/pelicans-per-month/actions/workflows/ppm.yml/badge.svg)](https://github.com/klarkxy/pelicans-per-month/actions/workflows/ppm.yml)
[![Submission CI](https://github.com/klarkxy/pelicans-per-month/actions/workflows/submission.yml/badge.svg)](https://github.com/klarkxy/pelicans-per-month/actions/workflows/submission.yml)
[![Python 3.11+ · 零依赖](https://img.shields.io/badge/Python_3.11%2B-%E9%9B%B6%E4%BE%9D%E8%B5%96-227563?logo=python&logoColor=white)](#本地复算)

> **纯娱乐，不构成任何购买建议。**
>
> 开卷挑战，允许返工。只用达标作品统计产量，不统计成功率。

**你的 AI 订阅，一个月能画多少只骑独轮车、抛接三球的鹈鹕？**

脱胎于经典的「鹈鹕骑自行车（Pelican on a Bicycle）」测试，但 **PPM v1** 觉得两个轮子还是太稳了——直接拆掉一个轮子换上独轮车，再给鹈鹕塞进红、黄、蓝三个杂技球！

这里不考「一发入魂」，而是**全开卷挑战**：题目、几何公式和 14 项验收源码全都摊在桌上，画歪了就自己改、车飞了就推倒重来，一直调到过关为止。最后我们只关心一件事——**为了交出这只活蹦乱跳的杂技鹈鹕，一共烧了多少 Token、花了几分钟？**

**[🎪 围观月产量榜与鹈鹕展览馆 ↗](https://klarkxy.github.io/pelicans-per-month/)**　·　**[⚡ 30 秒让 Agent 投一只 →](SUBMISSION_PROMPT.md)**　·　[题面与验收细则](TASK.md)　·　[14 项公开验收](acceptance.py)　·　[规则与换算说明](SPEC.md)

---

## 这只鹈鹕要完成什么绝活？

画风完全放飞（马戏团、像素风、水彩感随你玩），但每只参赛鹈鹕都要用同一份公开脚本闯过 **14 项硬核几何与运动验收**：

- **🛞 独轮车稳稳顺时针转圈**：带辐条的 120 px 车轮每秒顺时针旋转 180°，左右脚踏沿曲柄交替画圆，鹈鹕稳坐轮上、长喙喉囊清晰可见。
- **🛣️ 地面无滑动匀速后退**：固定镜头，地面以每秒 120π px 向左滑行，与车轮线速度严丝合缝，绝不打滑漂移。
- **🔴🟡🔵 双翅抛接三球无缝循环**：每 0.5 秒左右翅交替发球，红、黄、蓝三球沿抛物线凌空飞越（最高点 `y=80`），双翅尖精准迎球、托球 0.3 秒再抛起，6 秒循环、121 个关键帧逐帧核对（坐标误差 ≤ 2 px，角度误差 ≤ 0.5°）。
- **🛡️ 纯原生 SMIL 零脚本安全展出**：单文件 `pelican.html`，仅用 9 条原生 `<animateTransform>` 轨道驱动，零 JavaScript、零外部引用、零隐藏替身；验收只解析 XML，展览馆只展示安全重建的静态 SVG 预览。

## 展览馆 vs 正式榜

没全过 14 项？Token 没凑齐？不是纯净沙箱跑的？完全别怕，**只要文件安全合规，每一只鹈鹕都能在展览馆亮相！**

| 最终交付 | 鹈鹕展览馆 | 正式月产量榜 |
| --- | --- | --- |
| 文件安全合规，但 0～13 项通过、计量缺失或非纯净环境（`setup: custom`） | 🎪 照常展出，并列出原因 | 不计入 |
| 14 项全过、计量完整且为纯净隔离环境（`setup: clean`），但上游暂无订阅套餐或缺少可靠价格换算依据 | 🎪 展出 | 不计入 |
| 14 项全过、计量完整且为纯净隔离环境（`setup: clean`），且上游有可靠换算依据 | 🎪 展出 | 🏆 计入（按样本/作者数与离散度如实标出 `low` / `medium` / `high`） |
| 不安全、抄袭、外部模型代打或伪造 | 🚫 拒收或移除 | 不计入 |

## 30 秒投一只

**[📋 复制整段提示词给本地 Agent →](SUBMISSION_PROMPT.md)**　·　**[🧰 内置纯净跑分 Skill](skills/ppm-submit/SKILL.md)**　·　[手动投稿指南](CONTRIBUTING.md)　·　[题面原文](prompt.txt)　·　[规则与换算说明](SPEC.md)

1. **表层用什么 Agent 都行，按内置 Skill 纯净拉起底层 CLI 开跑**：把提示词交给手头的任意本地 Agent，它只当考官与裁判不自己下场画——自动按 [skills/ppm-submit/SKILL.md](skills/ppm-submit/SKILL.md) 建好隔离空沙箱、查 CLI 配方纯净拉起底层客户端、用内置 `parse_usage.py` 归一化四栏 Token，并产出 `pelican.html` 与 `metadata.json`。（也支持按 [手动投稿指南](CONTRIBUTING.md) 自己编排。）
2. **零门槛参展，纯净沙箱上榜**：不需要订阅截图、账号账单或价格表，直接用 API 跑出来的也能投；哪怕只过了一部分测试、拿不到完整用量，或是在个人日常/自定义插件环境（`setup: custom`）里随手画的，一样进馆展示；严格走纯净隔离沙箱（`setup: clean`）且全过、计量完整的样本参与正式榜统计。
3. **自动验收合入**：向 `submissions` 分支提 PR，Submission CI 校验通过后会自动合入，坐等每日发榜！

## 榜单指标怎么读

前往 **[月产量排行与鹈鹕展览馆](https://klarkxy.github.io/pelicans-per-month/)** 查看最新榜单与作品卡片，或在 [Actions → PPM](https://github.com/klarkxy/pelicans-per-month/actions/workflows/ppm.yml) 下载最新 `ppm-report`（含 `report.json` 与上游版本号）。单份纯净达标样本且上游有换算依据即可按 `low` 档上榜展示，欢迎继续补样校准中位数并提升置信度。

| 指标 | 读法 |
| --- | --- |
| **PPM** | 假定整个月的订阅额度全拿来画鹈鹕，理论上每月约能画几只 |
| **per_usd** | 每花 1 美元月费对应的理论鹈鹕只数 |
| **PPH** | 单会话连续作画、不计限流时，每小时约能画几只 |

榜单按「模型 × 客户端 × 思考强度」聚合：只在同客户端支持相同模型的套餐之间换算。自由比较可手动开启「跨客户端估算」，用来源客户端的实际消耗推算其他套餐的理论产量。开关默认关闭，分享链接与本地配置不会自动开启它；共享额度的套餐各自独立估算，不能相加。月费、额度、置信度、负载与计价权重来自 [Fei-Craft/real-api-pricing](https://github.com/Fei-Craft/real-api-pricing)，PPM 独立维护样本与换算方法。

<details>
<summary><strong>🕒 每日更新与安全展出说明</strong></summary>

- **投稿通道**：从 `submissions` 分支创建新分支，PR 目标选 `submissions`。非草稿投稿经 Submission CI 校验通过后自动合入。
- **每日发榜**：北京时间每天 `00:00` 自动汇总新投稿并使用最新上游价格重算榜单（即使当天没有新投稿也会同步最新价格；GitHub 定时调度可能存在延迟）。
- **安全预览**：网站仅输出经 XML 安全校验后重新生成的独立静态 SVG 预览文件（`_site/previews/*.svg`，懒加载），绝不执行投稿 HTML。

</details>

<details>
<summary><strong>🧾 report.json 字段与置信度细节</strong></summary>

线上页面顶部与 [PPM 发布工作流](https://github.com/klarkxy/pelicans-per-month/actions/workflows/ppm.yml) 的 `ppm-report` 产物均提供完整 `report.json`（含六个顶层列表）：

- `works`：收录的全部作品及 14 项逐项验收结果与原因。
- `ranked`：同客户端可换算组合的正式榜条目，按样本/作者数与离散度如实标注置信度（`high`：≥10 份样本且 ≥3 位作者；`medium`：≥5 份样本且 ≥2 位作者；`low`：≥1 份样本且 ≥1 位作者；`n ≥ 3` 且 `Q3 − Q1 > 50% × M` 时降一级，最低保留 `low` 档不移出榜单）。
- `projections`：仅供自由比较手动启用的跨客户端估算，含来源客户端和样本，不进正式榜。
- `estimates`：保留为空列表以保持数据结构向后兼容。
- `gallery`：仅存作品 ID 字符串（验收未全过、计量不完整或非纯净环境 `setup: custom` 的作品）。
- `skipped`：无法换算（缺订阅套餐、缺分项价、非等比分档、无限额、带促销期限、无月费或可用样本均含无价缓存写等）而未出数的套餐组合及原因。

完整计数、缓存 Token 归一化与换算公式见 [SPEC.md](SPEC.md)。

</details>

## 本地复算

只需 **Python 3.11+** 和 **Git**，零第三方 Python 依赖（Windows 用户可将下方命令中的 `python3` 替换为 `python`）：

```sh
python3 ppm.py
python3 -m unittest -v
git clone --depth 1 --filter=blob:none --sparse https://github.com/Fei-Craft/real-api-pricing.git .rap
git -C .rap sparse-checkout set --no-cone data/adopted.csv data/conventions.json
python3 ppm.py .rap > report.json
```

之后用 `git -C .rap pull --ff-only` 拉取最新上游价格即可；如果本地已有 `Fei-Craft/real-api-pricing` 仓库，直接把它的路径传给 `ppm.py` 就行。

## 本地预览交互首页

在上面的本地复算生成 `report.json` 后，使用 Node.js 22 和 npm 构建静态资源。

```sh
git -C .rap rev-parse HEAD > upstream.txt
npm ci --ignore-scripts
npm test
python3 build_site.py
npm run build
python3 -m http.server 8000 --directory _site
```

访问 http://localhost:8000/ 。Python 每次构建会重建 `_site`，请在它之后执行前端构建。资源随站点发布，浏览器只读取同源的报告与安全预览。关闭脚本或报告加载失败时仍可查看静态榜单和作品。

- **排行榜**默认精确匹配 high。价格轴从各套餐起购价绘制阶梯线，可按预算查看整份数量、实际月费和产量，关闭叠加后显示单份散点。时间轴展示 0–24 小时的单实例累计产量，默认 8 小时，完全重合的曲线合并显示，图例保留每档套餐的额度使用比例。不模拟并发、刷新或限速。拖动游标查看排名，图例同步显示动画缩略图，点图例查看样本，「本榜图鉴」汇总当前比较对象的作品。封面由 `web/app.js` 的 `featured` 投稿目录名列表维护。
- **自由比较**只显示至少 1 份的套餐，调高预算会恢复符合条件的行。统一预算默认按小数份等价折算，也可选择整份统一。每格展示对应的作品缩略图，「本表图鉴」按样本去重并列出关联套餐。每格按单元格、列、行、全局逐字段取值，缺少对应数据时留空。相对倍率以当前可见首行为基准。分享链接仅记录选择，打开时重新读取当期报告。本地保存仅在当前浏览器生效。
- **展览馆**可以按模型、作者、思考档筛选。仅展示经过校验和重建的 SVG，投稿 HTML 不进入发布目录。

报告中新增的 `ppm_ratio` 与 `speed_ratio` 是分子、分母的十进制整数字符串对，分别表示未取整的每月与每小时产量。多份订阅按独立额度线性叠加后取整，不放大速度、样本数或置信度。
