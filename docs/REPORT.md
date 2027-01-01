# 我的鹈鹕去哪了？

打开[最新报告](https://klarkxy.github.io/pelicans-per-month/report.json)，搜索目录名（如 `alice_20261226T091703Z`，去掉 `submissions/`）。

| 遇到的问题 | 在报告里查什么 |
| --- | --- |
| 搜不到作品 | 在 `works` 查 `sample`。确认 PR 已合入 `submissions`，且[每日发布](DEVELOPMENT.md#两条发布路径)已包含该提交 |
| 没进图鉴 | 查 `evaluation_status` 和 `checks`。单项通过为 `null`，否则给出原因。9/9 进 `gallery`，其余进 `archive` |
| 达标却没上榜 | 查 `qualified` 和 `reasons`。核对[型号、隔离环境、耗时与用量](SPEC.md#哪些作品参与计算) |
| 少了某个套餐 | 在 `ranked` 各行的 `samples` 找作品 ID。有记录先检查页面思考档（默认 `high`），否则核对[客户端映射](SPEC.md#客户端与套餐)，再查 `projections` 和 `skipped` |
| 找不到跨客户端估算 | 查 `projections`，来源客户端是 `group[1]`。只在自由比较里手动开启。旧字段 `estimates` 为空 |

## 套餐行怎么读

邮件代投稿的 `author` 为「匿名」，`sample` 使用不含账号的随机编号和代投准备时间。`n` 包括可用匿名稿，`authors` 仅统计不同的署名作者。有匿名样本时另给 `anonymous_samples`，代表该行实际使用的匿名样本数。

| 字段 | 含义 |
| --- | --- |
| `group`、`samples`、`confidence` | 模型、客户端、思考强度组成的分组，实际用到的作品 ID，以及置信度 |
| `usd`、`monthly_tokens`、`standard_mix`、`weights` | 月费、标准月额度、标准用量构成、相对计价权重 |
| `weight_source`、`weight_evidence` | 权重来源类型及上游相对文件路径。`metered` 为独立标价，`list_price` 为结构化标价，`quota_coefficients` 为套餐系数，`channel_price` 为渠道价，`subscription_note` 为订阅折算记录 |
| `quota_note` | 可选。当某档月额度按上游同池 1:1 关系临时派生时，注明来源与待上游补齐状态 |
| `ppm`、`per_usd`、`pph` | 每月鹈鹕产量（`PPM`）、每美元鹈鹕产量（`PPU`，字段名保留 `per_usd`）、单会话每小时鹈鹕产量（`PPH`） |
| `ppm_ratio`、`speed_ratio` | 未取整的月产量与小时产量。各用两个十进制整数字符串保存分子和分母，方便先叠加再取整 |

跳过的候选套餐行中，`client_matched=false` 说明该套餐与样本客户端不匹配。`unverified plan weights` 表示补充权重和已采纳套餐记录无法互相校验。`no subscription` 是该模型连订阅行都没有。

## 运动数据

作品的 `profile` 用来观察动作，不评分、不加权、不影响上榜。无法测量时记为 `null`，页面显示「—」。R 指拟合轮圈的**半径**。

| 字段 | 读法 |
| --- | --- |
| `wheel_radius_px` | 轮圈半径，单位为像素 |
| `wing_sweep_r` | 翼端扫过的距离，以 R 为单位 |
| `post_catch_wing_response_r` | 接球后翼端的位移，以 R 为单位 |
| `ball_airborne_ratio` | 三球平均腾空时间占比，0 到 1 |
| `max_simultaneous_airborne` | 同时在空中的球数峰值，0 到 3 |
| `mean_simultaneous_airborne` | 同时在空中的球数均值，0 到 3 |
| `velocity_smoothness_r_per_s` | 非冲击段球速跳变中位数，单位为 R/s |
| `eval_ms` | 验收程序耗时，单位为毫秒。作画耗时看 `duration_ms` |
