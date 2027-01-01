# 邮件匿名投稿

无需 GitHub 账号。仓库所有者代开 PR，网站署名「匿名」。**收件人和邮件服务商仍能看到发件地址和邮件内容。** 建议使用专用邮箱并关闭自动签名。请勿在 Issue、评论或个人 fork 上传匿名稿。

## 投稿者

1. 在[网站](https://klarkxy.github.io/pelicans-per-month/)打开「投一只 → 匿名邮件投稿」查看收件地址。显示「暂未开放」时请勿发送。
2. 告诉 [Agent](../SUBMISSION_PROMPT.md)「匿名邮件打包」，或手动完成[投稿指南](CONTRIBUTING.md)前四步。使用[同一份元数据模板](CONTRIBUTING.md#4-打包两个文件)，只保留八个字段。耗时或用量未知填 `null`。
3. 附上 `pelican.html`（≤ 512,000 字节）和 `metadata.json`（≤ 4,096 字节），也可将这两个普通文件放在无密码 ZIP 根目录（≤ 1 MiB）。去掉署名、水印、邮箱、私有路由、密钥和机器路径，不附日志或截图。
4. 自行发送下列正文。将 Method 和 Usage 各写成一行，每行最多 400 字，不含邮箱、链接、路径或尖括号。保留授权声明原文。

```text
Method（运行方式、隔离、自查及计时范围）
Usage（用量来源、拆分与缺项）
我确认作品原创、计量真实，授权维护者脱敏后以匿名方式公开作品、元数据和上述说明。
```

**公开范围**包括画面、脱敏后的 HTML、元数据与运行说明。草稿也公开，未达标作品可能进入实验记录。熟人仍可能认出作品，公开内容可能被长期保存。

隐藏作者不影响统计。如需同时隐藏型号，将 `model` 填为 `anonymous`，并从附件及说明移除型号。此时达标作品只进图鉴，详见[模型标识](SPEC.md#模型标识)。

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
