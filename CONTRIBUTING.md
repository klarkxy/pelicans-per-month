# 投稿一只鹈鹕

**纯娱乐，不构成任何购买建议。** 推荐直接 [复制提示词给任意本地 Agent](SUBMISSION_PROMPT.md)，让它按内置的 [ppm-submit Skill](skills/ppm-submit/SKILL.md) 纯净隔离拉起底层 CLI 开跑并自动核算；也可按下面步骤手动编排。Windows 环境可将下文命令中的 `python3` 替换为 `python`。

1. 从 [submissions](https://github.com/klarkxy/pelicans-per-month/tree/submissions) 分支开始。在仓库和既有 `submissions/` 之外的独立空目录给底层 CLI 提供 [题目](prompt.txt)、[题面细则](TASK.md)、[验收器](acceptance.py) 和 [ppm.py](ppm.py)。想参与正式排名时，请按 [ppm-submit Skill](skills/ppm-submit/SKILL.md) 中的纯净配置拉起会话并标 `"setup": "clean"`；若在日常工作区、GUI 或个人插件环境下作画，请如实标 `"setup": "custom"`（仍可进入展览馆）。计量边界、环境隔离与公平红线见 [SPEC.md](SPEC.md)。开卷挑战，允许自主修改。
2. 执行 `python3 acceptance.py pelican.html` 查看逐项结果。退出码 0 为全过，1 时查看原因。运动测试未全过仍可进入展览馆。格式错误、危险内容、重复投稿或作弊不能收录。原始 CLI 用量日志可用 [parse_usage.py](skills/ppm-submit/scripts/parse_usage.py) 归一化为四栏 Token。
3. 一个 PR 仅新增一个目录，例如 `submissions/alice_20261226T091703Z/`。名称为小写 GitHub 登录名、下划线、开始作画的 UTC 时间。只放最终 `pelican.html` 和 `metadata.json`，不附生成器、日志或测试截图。
4. 在根目录运行 `python3 ppm.py`，收录检查必须通过。执行 `python3 check_submission.py --draft submissions/alice_20261226T091703Z`，换成自己的目录。首行是标题，其余是正文。
5. 从个人 fork 提 PR 到 **klarkxy/pelicans-per-month:submissions**。保留模板标签，Spec、Version、Setup、Duration-ms 与文件一致。Method 和 Usage 分别写一行，说明实际调用方式/纯净隔离情况/是否视觉自查/计时范围、用量换算方式与缺项，并替换模板中的尖括号占位符。勾选原创与真实计量声明（`[x]` 或 `[X]` 均可）。标题严格为 `Pelican: <model> / <harness> / <effort>`。
6. 非草稿投稿 PR 经 Submission CI 校验通过后会自动合入，CI 摘要会列出验收信息，正式统计与榜单在每日发布时自动重算（1 份纯净、14 项全过、计量完整且上游有可用换算依据的达标样本即可按 `low` 档上榜；欢迎社区继续补样校准中位数，提升本地样本档位至 `medium` / `high`，最终档位同时受离散度与上游置信度约束）。

## metadata.json 示例

```json
{
  "spec": "v1",
  "model": "example-model",
  "harness": "example-cli",
  "version": "1.0.0",
  "setup": "clean",
  "effort": "high",
  "duration_ms": 48231,
  "usage": {"input": 1250, "cache_read": 800, "cache_write": 0, "output": null}
}
```

示例缺输出用量，只展出。其中 `spec` 为 PPM 规范版本（固定填 `"v1"`），`version` 为实际使用的客户端 / harness 版本，`setup` 必填且仅支持 `"clean"`（独立空沙箱 + 纯净客户端配置，可参与正式排名）或 `"custom"`（日常/GUI/自定义插件环境，仅在展览馆展出）。标识符用小写英文、数字、点、加号、连字符或下划线。`model` 请务必对齐 [Fei-Craft/real-api-pricing](https://github.com/Fei-Craft/real-api-pricing/blob/main/data/adopted.csv) 中 `data/adopted.csv` 的 `served_model` 列（例如 `claude-opus-5.5`、`gemini-4-neon`、`gpt-5.6-luna`、`deepseek-v4-pro`），避免同一模型因 ID 变体分裂而无法聚合；上游尚未收录时再用服务实际返回的小写规范 ID。无推理档填 `default`。耗时或用量未知用 JSON `null`（无法拆分的其他缓存写时长如 Anthropic 1 小时写亦填 `null`）。真实零值才填 `0`。计量不全无需放弃投稿。

投稿将公开，确认有权分享。不要在带账号或凭据的浏览器直接打开陌生 HTML。举报抄袭、伪造、隐藏替身或错误计量时请附作品路径及可复核证据。
