# 本地开发与发布

[返回首页](../README.md) · [报告字段](REPORT.md) · [提交作品](CONTRIBUTING.md)

代码和文档 PR 投到 `main`，作品投到 `submissions`。以下命令从仓库根目录运行。需要 Git、Python 3.11+（CI 用 3.12），前端另需 Node.js 22 和 npm。

## 验证投稿与运行测试

```sh
python3 -m pip install -r requirements.txt
python3 -m playwright install chromium
python3 -m unittest -v
python3 scripts/ppm.py --require-browser
```

Linux 缺少系统依赖时可按 CI 使用 `python3 -m playwright install --with-deps chromium`。只验证单件作品时用 `python3 scripts/acceptance.py 路径/pelican.html`，见[验收命令与退出码](TASK.md)。

## 生成报告

只验证作品可跳过本节。生成网站需要拉取价格数据。已有 `.rap` 时跳过克隆，更新稀疏检出路径后执行 `git -C .rap pull --ff-only`。

```sh
git clone --depth 1 --filter=blob:none --sparse https://github.com/Fei-Craft/real-api-pricing.git .rap
git -C .rap sparse-checkout set --no-cone /data/adopted.csv /data/conventions.json /derived/points.json /data/research/kimi-allegretto-k31-pro-coefficients-round1-2026-11-29.json /data/research/opencode-go-kimi-k31-pro-limit-round2-2026-11-25.json
```

[PPM 工作流](../.github/workflows/ppm.yml)的 `ppm-report` 包含 `report.json` 和价格提交号 `upstream.txt`。复算时使用相同的代码、投稿和价格提交。以下两步之间不要更新上游。

```sh
python3 scripts/ppm.py --require-browser .rap > report.json
git -C .rap rev-parse HEAD > upstream.txt
```

## 预览网站

```sh
npm ci --ignore-scripts
npm test
python3 scripts/build_site.py
npm run build
python3 -m http.server 8000 --directory _site
```

打开 [localhost:8000](http://localhost:8000/)。`scripts/build_site.py` 会重建 `_site`，每次运行后都要重新执行 `npm run build`。关闭脚本时仍可查看静态页面。

[结构检查](../scripts/svg_v1.py)读取 XML，按白名单重建 SVG。[浏览器验收](../scripts/render_probe.py)渲染重建后的内容。站点使用 `previews/<sample>.svg` 播放动画，使用 `previews/<sample>_strip.png` 展示六帧总览。不要直接执行或发布原始投稿 HTML。

## 两条发布路径

- [Submission CI](../.github/workflows/submission.yml)处理投往 `submissions` 的投稿。非草稿 PR 校验通过后自动合入，作品是否达标看摘要中的逐项结果。
- [PPM](../.github/workflows/ppm.yml)检查投往 `main` 的变更。主分支推送、手动运行和每日定时任务均可触发发布。定时任务计划在北京时间 00:00 汇总投稿。排查发布时，先核对该次运行中的构建、同步与 Pages 部署状态，再查[报告](REPORT.md)。
