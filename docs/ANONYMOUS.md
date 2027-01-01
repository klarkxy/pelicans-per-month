# 邮件匿名投稿

[返回项目](../README.md) · [投稿格式](CONTRIBUTING.md) · [公开规则](SPEC.md)

无需 GitHub 账号。公开的 PR 由仓库所有者代开，网站和报告显示“匿名”。**收件人、邮件服务商仍能看到你的发件地址和邮件内容。** 建议使用专用地址，关闭自动签名。请勿在公开 Issue、评论或个人 fork 中上传匿名稿。

> **想上排行榜，开跑前先计时并记录原始用量。** 只有 `pelican.html` 无法收件或上榜；每次投稿都必须同时提交 `pelican.html` 和 `metadata.json`。若耗时或四栏 Token 用量未知，请填 `null`（达标后仅进图鉴，不参与排名）。

## 投稿者

**省心方式：** 打开[本地 Agent 提示词](../SUBMISSION_PROMPT.md)，把第一行的「公开投稿」改为「匿名邮件打包」，让 Agent 按隔离、计时与验收流程自动产出合规 ZIP 和邮件正文，核对无误后自行发送。

手动准备步骤：

1. 按[投稿指南](CONTRIBUTING.md)的要求独立完成作品、记录开始时间与原始用量日志。无需建分支。
2. 打开[网站](https://klarkxy.github.io/pelicans-per-month/)的「投一只」→「匿名邮件投稿」。入口显示「暂未开放」时尚不收件。
3. 附件仅限 `pelican.html` 和 `metadata.json`，也可将这两个文件直接放在**无密码 ZIP 根目录**。HTML 至多 512,000 字节，JSON 至多 4,096 字节，ZIP 至多 1 MiB。不要附日志、截图、邮件转发链、作者字段、密钥或机器路径。
4. 按下方模板编写 `metadata.json`（只保留这 8 个字段，**不要写入作者名、邮箱或本机路径**；以下为虚构示例，请替换为实际值）：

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

- `spec` 固定填 `v1`；`model`、`harness`、`version`、`effort` 为 1～96 位小写字母、数字、点、加号、连字符或下划线（以字母或数字开头），无思考档填 `default`。
- `setup` 满足隔离要求才填 `clean`，日常环境或含个人规则、插件、MCP 时填 `custom`。
- `duration_ms` 为总耗时毫秒正整数；`usage` 四栏互斥（`input`、`cache_read`、`cache_write` 为非负整数，`output` 为正整数），所有已知整数均须小于 `10^12`，未知项填 `null`（确认为零才填 `0`）。

5. 补充以下内容（`Method` 与 `Usage` 各写脱敏后的单行简述，不超过 400 字，不含邮箱、链接、路径或尖括号），确认无署名、水印或其他个人信息后自行发送。

```text
Method（运行方式、隔离、自查及计时范围）
Usage（用量来源、拆分与缺项）
我确认作品原创、计量真实，授权维护者脱敏后以匿名方式公开作品、元数据和上述说明。
```

邮件代投隐藏作者身份，已知型号仍按正常规则参与统计。若还想隐藏型号，请将 `model` 填为 `anonymous`，并从附件及邮件说明中移除型号和私有路由。型号隐藏或未知时，达标作品在图鉴中独立展示，不参与套餐统计。详见[模型标识](SPEC.md#模型标识)。

审核后，作品画面、脱敏后的 HTML、模型、客户端、版本、思考档、环境、耗时、Token 用量和公开的运行说明会出现在 GitHub。草稿也公开。即使未通过全部运动验收，合规稿也可能进入实验归档。画面、模型组合、用量等仍可能被熟人识别。公开记录可能被复制和长期保留。

## 仓库所有者

### 开放收件

建议新建一个可转发到私人邮箱的投稿别名。GitHub 仓库 Settings → Secrets and variables → Actions → Variables 新增 **公开仓库变量** `PPM_SUBMISSION_EMAIL`，值为单个收件地址。此值会出现在静态 HTML 中，不能用作秘密。下次网站构建成功后生效。删除变量并重新构建即可关闭入口，已有网页副本可能保留旧地址。

### 本地审核

使用可信的最新 `main`，按[开发指南](DEVELOPMENT.md)安装 Python 依赖和 Chromium，并配置 Git 和 GitHub CLI。工具不会连接邮箱。把邮件导出为 `.eml`，或将两个文件、单个 ZIP 保存到仓库外的私有目录。若邮件带有额外的内嵌图片或签名附件，请只另存两个标准文件。不要在仓库中保存原件，切勿直接打开原始投稿 HTML。

```sh
python3 scripts/relay.py prepare /private/inbox/message.eml /private/review/item-1 \
  --method "核对后填写的运行与计时说明" --usage "核对后填写的用量说明"
```

第一个路径也可以是 ZIP 或仅含两个文件的目录。第二个路径是**尚不存在**的审核目录。两个参数由维护者另写，不能直接转录原邮件、签名、联系方式或本地路径。工具不读取邮件主题和正文来生成公开文案。

核对发件人的原创及代投授权，检查审核包中的 `PR.md`、`anon--…/metadata.json`、`anon--…/pelican.html` 及本地 `preview.svg`、`preview.png`。若内容可识别、计量有疑问或说明需修改，请停止并重新准备，不能替作者修改画面。审核包中的预览不提交。

### 公开代投

```sh
python3 scripts/relay.py publish /private/review/item-1 --reviewed 审核码
```

用 `prepare` 输出的完整审核码替换末项，表示已获授权、已核对即将公开的两个文件和文案。工具检查 GitHub 当前用户为本仓库所有者，基于最新 `submissions` 在临时仓库重新检查格式、安全、重复和 Chromium 终审，通过后推送单个 `relay/anon--…` 分支并开草稿 PR。**推送分支时文件就已公开**。如果只完成了推送，可用原分支、输出的标题和 `PR.md` 在 GitHub 创建草稿，目标为 `submissions`。不要再推一份。

核对公开内容与 CI 后再将草稿标记为 Ready for review，按普通投稿流程自动验收合入。若基线已变化，重新校验最新基线。收件与审核材料在私下按需保留并及时清理。仓库不保存发件地址、邮件原文或发件人映射。
