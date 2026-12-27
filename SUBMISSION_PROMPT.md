# 复制以下整段给本地 Agent

表层使用任意本地 Agent 都行——它只负责当「考官与裁判」，按仓库内置的 [ppm-submit Skill](skills/ppm-submit/SKILL.md) 建好隔离空沙箱、纯净拉起你指定的底层 CLI 完成作画、自动核算 Token 并打包提 PR。

会使用你当前已授权的模型服务，允许多轮生成和返工，可能消耗较多额度。此提示词授权向公开仓库创建一份投稿 PR；若只想本地试跑，把末尾发布要求改成“仅本地复测交付，不推送、不提 PR”。

```text
请代我完成一次 PPM v1 投稿。

【目标配置（可按需修改，留空则先检查本机已安装的 CLI 再与我确认）】
- 底层 CLI：<例如 claude / codex / gemini / agy / opencode / devin / qwen / droid / amp / copilot / goose / kimi / cursor / aider 等>
- 目标模型：<例如 claude-opus-5.5 / gpt-5.6-luna / gemini-4-neon 等；留空则用 CLI 默认模型>
- 思考强度：<例如 high / xhigh / medium / default；留空则按所选 CLI 默认>

【你的角色与红线】
1. 你只负责担任考官、计时员与裁判，绝不要自己下场画鹈鹕，也不要修改作品或帮底层 CLI 代改。
2. 只使用我本机当前已授权的模型、客户端与额度，禁止另购服务、注册账号或向外发送凭据。
3. 严禁向干活的底层 CLI 透露仓库目录或既有 submissions/ 路径；严禁通过 MCP、插件或子 Agent 调用其他外部 LLM/VLM/生图模型代打；严禁预置针对本题的专用 Skill、答案模板或作弊生成器。

【执行步骤】
1. 在临时目录拉取 submissions 分支：
   git clone --branch submissions https://github.com/klarkxy/pelicans-per-month.git <repo_dir>
2. 完整阅读并严格遵循仓库内的 skills/ppm-submit/SKILL.md、SPEC.md 与 CONTRIBUTING.md 执行全部 6 步流程：
   - 准备与隔离：检查 Python 3.11+、Git、gh auth status；在 Git 仓库和用户规则目录之外创建互不嵌套的独立空沙箱目录，仅复制 prompt.txt、TASK.md、acceptance.py、ppm.py 四个文件。
   - 选择 CLI 配方：读取对应的 skills/ppm-submit/references/<cli>.md；若是未预置的新 CLI，必须先运行 <cli> --help 核实真实纯净参数与输出格式，绝不瞎猜参数。
   - 纯净启动与计时：记录 UTC 开始时间（YYYYMMDDTHHMMSSZ）与单调时钟，以配方中的纯净非交互命令在沙箱目录内启动单一独立会话（保留登录态、关闭个人全局规则/Skill/第三方 MCP/外挂子 Agent），将原始输出保存到沙箱外日志路径，会话结束即停表计算 duration_ms。
   - 自动解析用量：优先使用 skills/ppm-submit/scripts/parse_usage.py --harness <id> <raw_log> 按 SPEC.md 精确归一化四栏 Token（未知或不可分离的非 5 分钟缓存写填 null，不把未知填 0）；如实标注 setup（严格满足纯净隔离填 "clean"，否则填 "custom" 进展览馆）；model 尽量对齐上游 Fei-Craft/real-api-pricing 的 data/adopted.csv 中 served_model 列。
   - 原版复测与提 PR：使用仓库原版 acceptance.py 和 ppm.py 复测，确保 ppm.py 退出码为 0；在 origin/submissions 新建分支，仅提交 submissions/<login>_<UTC>/ 下的 pelican.html 与 metadata.json；用 check_submission.py --draft 生成标题与正文，如实写清 Method 与 Usage 并勾选 Original work，推送个人 fork 并向 klarkxy/pelicans-per-month:submissions 创建 PR（由 Submission CI 自动校验并合入，不手工合并）。
3. 完成后向我汇报：作品目录路径、PR 链接、setup（clean / custom）、验收通过数与失败项、总耗时 duration_ms 与四项 usage 用量；不得声称「通过即上榜」（还需纯净环境、计量完整且上游有换算依据，经每日发布后按 low / medium / high 档展示）。
```
