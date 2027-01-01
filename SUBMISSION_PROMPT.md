# 让本地 Agent 投一只鹈鹕

把下方整段交给能运行命令的本地 Agent。它负责准备环境、计时、验收和打包。真正画画的是你选定的客户端和模型。

**先选发布方式。** 第一行支持三种模式：「公开投稿」（默认，会向公开仓库提交 PR）、「匿名邮件打包」（只在仓库外生成匿名 ZIP 和邮件正文，不推送、不提 PR）、「仅本地试跑」（仅保留本地结果）。三种模式都可能因反复修改消耗较多额度。

```text
请按「公开投稿」模式完成一次 PPM v1 挑战。

客户端 CLI =
模型 =
思考强度 =

如果未指定客户端，请先列出本机可用的 CLI 和我确认。模型和思考强度留空时使用客户端默认值。本地或私有模型也可投稿，无需查价。按 docs/SPEC.md 记录模型 ID 的最后一个非空路径段，转小写并保留标签。型号未知填 unknown，需要隐藏时填 anonymous。投稿文件、PR、邮件与最终报告只用脱敏后的标识，省去私有路由。只使用本机已有授权，不购买服务、不注册账号、不泄露凭据。

在独立临时目录运行
git clone --branch submissions https://github.com/klarkxy/pelicans-per-month.git ppm-repo

阅读 ppm-repo 内的 docs/CONTRIBUTING.md、docs/SPEC.md 和 skills/ppm-submit/SKILL.md，按手册六步执行。选用对应的 references 配方，未覆盖的 CLI 先用 --help 核实参数。若选择「匿名邮件打包」，同时阅读 docs/ANONYMOUS.md。

1. 计时前装好并验证 Chromium 和锁定依赖。在仓库和用户规则目录之外新建独立空目录，将 docs/prompt.txt、docs/TASK.md 与 scripts/ 下的 svg_v1.py、render_probe.py、acceptance.py、ppm.py 平铺复制到该目录根目录。不要让作画模型看到仓库路径、其他投稿或答案模板。
2. 只启动一个独立作画会话。你不能代画、代改或提供答案，不调用其他模型代画或评审。按手册隔离环境，做不到就如实标 custom。记录 UTC 开始时间与单调时钟，计入全部自测和返工。原始日志保存在作画目录外。
3. 用 skills/ppm-submit/scripts/parse_usage.py 和 docs/SPEC.md 核对四项用量，未知填 null。用仓库原版 scripts/acceptance.py 完整复测。缺浏览器或运行异常先修复环境再测，不把预检当作通过。只打包最终 pelican.html 和 metadata.json，运行 python3 scripts/ppm.py --require-browser 核查。
4. 按第一行模式收尾：
   - 仅本地试跑：到此为止，不推送、不提 PR。
   - 匿名邮件打包：不推送、不提 PR。确认 pelican.html 和 metadata.json 无水印、署名、作者名、邮箱或本机路径，在仓库外生成一个根目录仅含这两个文件的无密码 ZIP（不超过 1 MiB）。输出 ZIP 路径，并按 docs/ANONYMOUS.md 打印可直接发送的邮件正文：单行脱敏的 Method、单行脱敏的 Usage（各不超过 400 字，不含邮箱、链接、路径或尖括号），以及原样声明“我确认作品原创、计量真实，授权维护者脱敏后以匿名方式公开作品、元数据和上述说明。”
   - 公开投稿：核实 GitHub 账号，从 origin/submissions 新建分支，按投稿指南用 scripts/check_submission.py --draft 生成并补全声明，只推送本次投稿到个人 fork，目标为 klarkxy/pelicans-per-month:submissions。由 CI 审核，不手工合并。

最后报告作品路径（匿名邮件打包另附 ZIP 路径和邮件正文）、实际配置、setup、验收通过数和失败项、duration_ms、四项 usage。已提 PR 则附链接。分别说明作品是否达标和是否具备参与统计的条件。
```

[手动步骤和退出码](docs/CONTRIBUTING.md) · [匿名邮件投稿](docs/ANONYMOUS.md) · [返回首页](README.md)
