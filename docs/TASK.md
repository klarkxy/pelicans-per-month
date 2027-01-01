# PPM v1 · 动画验收规范

按 [prompt.txt](prompt.txt) 创作 6 秒无缝循环动画，只交付 `pelican.html`。构图、画风、配色、比例、车轮位置和大小、场景及生成方式自定。作画目录里的验收脚本与本文件同级。

## 1. 文件与结构约束

- **离线单文件、零脚本 HTML/SVG**：UTF-8 编码，`0 < 体积 ≤ 512000 字节`（512 KB），元素总数 `≤ 3000`，DOM 嵌套深度 `≤ 40`。
- **XML 兼容结构**：允许文件开头写 `<!doctype html>`，禁止其他 `<!` 声明与 `<?` 处理指令；空标签（如 `<meta charset="utf-8"/>`）必须自闭合。
- **固定画布**：结构为 `html` → 可选 `head`（仅允许 `meta`、`title`）+ 唯一 `body` → 唯一直接子元素 `svg`。`<svg>` 须声明 `xmlns="http://www.w3.org/2000/svg"`、`width="1200"`、`height="900"`、`viewBox="0 0 1200 900"`，且根 `<svg>` 不可附加 `transform`。
- **HTML 标签与属性白名单**：仅允许 `html`、`head`、`meta`、`title`、`body`，属性仅限 `lang`、`charset`、`style`；其中 `style` **仅允许**写在 `body` 上且严格匹配 `margin:0` / `margin:0px`（可选尾分号）。
- **SVG 标签白名单**：仅允许 `svg`、`g`、`defs`、`path`、`rect`、`ellipse`、`circle`、`polygon`、`polyline`、`line`、`desc`、`linearGradient`、`radialGradient`、`stop`、`animateTransform`、`animate`。
- **严格禁用项**：`<script>`、`<style>`、CSS 动画、`<use>`、`<filter>`、`<image>`、`<foreignObject>`、`<text>`、`href` / `xlink:href`、`on*` 事件属性、任何外部 URL、`display`、`visibility`、`opacity`、`fill-opacity`、`stroke-opacity`、`stop-opacity`、`clip-path`、`mask`、`<set>`、`<animateMotion>`。
- **颜色规则**：支持 `none`、不透明十六进制 `#rgb` / `#rrggbb`、不透明 `rgb(r,g,b)`、标准不透明 SVG 命名色（禁止 `transparent`），以及同文档渐变引用 `url(#grad-id)`（指向 `<defs>` 内校验通过的 `<linearGradient>` / `<radialGradient>`）。禁止 `rgba(...)`、`#rgba`、`#rrggbbaa`、`hsla(...)`。

## 2. 16 个必选语义角色 ID 与归属规则

全图所有 `id` 必须全局唯一。以下 **16 个语义角色 ID** 全部必须存在于 `<svg>` 内，且**不得位于 `<defs>` 内**：

| 分类 | 必选 ID | 说明 |
| --- | --- | --- |
| 鹈鹕主体 | `body`、`bill` | 鹈鹕躯干/头颈与长喙喉囊 |
| 双腿与双脚 | `leg-left`、`leg-right`、`foot-left`、`foot-right` | 真实连接身体并跟随脚踏的双腿与双脚 |
| 双翅 | `wing-left`、`wing-right` | 锚定身体并交替抛接三球的左右双翅 |
| 独轮车与地面 | `wheel`、`rim`、`pedal-left`、`pedal-right`、`ground` | `rim` 必须为 `wheel` 的后代节点（不限具体图元类型） |
| 杂技三球 | `ball-red`、`ball-yellow`、`ball-blue` | 红、黄、蓝三颗杂技球 |

**最近角色祖先归属规则（Nearest-Role-Ancestor Ownership）**：
- 允许自由嵌套与组合层级（例如 `foot-left` 嵌套在 `leg-left` 内，`bill` / `wing-*` / `leg-*` 嵌套在 `body` 内，`pedal-*` 嵌套在 `wheel` 内等）。
- 每个叶子绘制图元（`path`、`rect`、`ellipse`、`circle`、`polygon`、`polyline`、`line`）仅归属于离它**最近**且 `id` 在上述 16 个角色 ID 中的祖先节点（或自身）；其余装饰与背景图元归为普通场景元素（`__other__`）。
- 上述 16 个必选角色各自至少拥有 1 个叶子绘制图元。描边（stroke）与填充（fill）画法均支持。

## 3. 允许的 SMIL 动画子集

仅支持以下原生 SMIL 白名单：

- **`<animateTransform>`**：
  - `attributeName="transform"`，`type` 仅限 `translate`、`rotate`、`scale`、`skewX`、`skewY`。
  - 全部参数须为有限数值；禁止奇异缩放（接近 `0`）或倾斜角度跨越 `±85°`。
- **`<animate>`**（按父元素严格限定可动画几何属性）：
  - `path`：`d`、`stroke-dashoffset`
  - `polygon` / `polyline`：`points`、`stroke-dashoffset`
  - `circle`：`cx`、`cy`、`r`、`stroke-dashoffset`
  - `ellipse`：`cx`、`cy`、`rx`、`ry`、`stroke-dashoffset`
  - `rect`：`x`、`y`、`width`、`height`、`rx`、`ry`、`stroke-dashoffset`
  - `line`：`x1`、`y1`、`x2`、`y2`、`stroke-dashoffset`
  - 动画 `d` 形变在全部关键帧中必须保持**同拓扑**（命令序列与参数数量完全一致），且**动画 `d` 内禁止圆弧命令 `A`/`a`**（静态 `<path>` 可自由使用圆弧）；动画 `points` 形变各帧顶点数必须一致。
- **时序与组合规则**（同时适用于 `<animateTransform>` 与 `<animate>`）：
  - 必须使用 `values` 且不少于 2 个关键帧（禁止 `from`、`to`、`by`）。
  - `calcMode` 可省略，或仅限 `linear` / `spline`（禁止 `discrete`、`paced`）。若提供 `keyTimes`，须在 `[0, 1]` 内单调非递减、以 `0` 起以 `1` 止、长度与 `values` 一致。若 `calcMode="spline"`，须提供长度等于 `len(values) - 1` 的合法 `keySplines`（每段 4 个有限数且 `x1, x2 ∈ [0, 1]`）。
  - 同一 `(元素, attributeName)` 至多挂 1 条动画轨道（禁止 `additive`、`accumulate`；多级变换请通过嵌套 `<g>` 组合）。
  - `begin` 可省略，或为单个非正数值时间偏移（如 `0s`、`-1.5s`、`-500ms`，有限且 `≤ 0`；禁止事件或同步基触发）。
  - 必须声明 `repeatCount="indefinite"`。
  - `dur` 解析为正整数毫秒，须**整除 `6000` 毫秒**且 `≥ 50 ms`（`6000 % dur_ms == 0`）。
- **复杂度预算**：全图动画节点总数 `≤ 250`，全部动画关键帧段总数 `≤ 4000`，单帧动画 `d` 路径命令数 `≤ 2000`。

## 4. 九项验收

[svg_v1.py](../scripts/svg_v1.py) 先检查结构并重建 SVG，再由 [render_probe.py](../scripts/render_probe.py) 在隔离的 Chromium 中按固定时刻渲染。

1. **`structure`（结构与安全预检）**：通过 Layer A 文件体积、结构、16 语义角色归属、SMIL 白名单与复杂度预算校验。
2. **`visibility`（真实像素可见性）**：16 个必选角色在其活动窗口内均须产生足够的独立真彩色像素贡献；允许短暂合理遮挡，拒绝常驻被遮挡或与背景同色伪装。
3. **`bird_beak`（鹈鹕主体与长喙喉囊）**：`body` 位于 `wheel` 上方；`bill` 与上部 `body` 连续连接、向一侧明显水平伸出，并具有非退化的下部喉囊轮廓。
4. **`wheel_road`（车轮旋转与无滑移地面）**：`rim` 近似圆形、拟合半径 `R` 稳定且底部贴近 `ground`；车轮表面具备可追踪的角相位视觉纹理（拒绝纯光面无纹理圆盘），`ground` 具备可见移动纹理，且满足带符号无滑移滚动关系 `v_ground ≈ v_center − ωR`（车轮顺时针转动、地面相对轮心向左移动）。
5. **`pedals`（左右脚踏曲柄运动）**：`pedal-left` 与 `pedal-right` 保持非零且近似相等的曲柄半径（约 `0.18R..0.85R`）、相位大致相对（约 `180°`）、与车轮角旋转锁定并完成整周旋转。
6. **`pedaling`（双腿双脚真实踩踏）**：双腿近端锚定于 `body` 附近、远端连接各自 `foot-*`；双脚在各曲柄相位上通过真实着色局部面积接触跟随对应脚踏（面积支撑接触，拒绝 1px 细丝桥接或覆盖曲柄圆的静态大色块）。
7. **`wings`（双翅锚定与有效挥动）**：`wing-left` 与 `wing-right` 持续锚定在 `body` 上，具备非退化的可见翅展与周期扫掠幅度（拒绝静态翅膀 + 独立漂浮圆点），并形成可区分的左右接球区域。
8. **`juggling`（三球交替抛接与同时腾空）**：分别追踪 `ball-red`、`ball-yellow`、`ball-blue`，每球完成至少一次左→右与一次右→左完整传球；持球阶段随翅膀协同移动，腾空阶段具备真实水平跨度、高点位于出手点与鹈鹕上方、向下加速度（`g > 0`）、近匀速水平速度与低抛物线残差，且存在明显的多球同时腾空窗口（拒绝串行单球伪杂技）。
9. **`loop`（6 秒无缝循环与无瞬移）**：跨 `6s` 接缝（`t=0+ε` 与 `t=6−ε`）在视觉与运动学上平滑衔接（位置与单侧速度连续，合理接球冲量除外），且周期内与子周期重置处无隐藏瞬移跳变（允许地面纹理周期性无缝循环）。

额外输出的 `profile` 记录翼端位移、球腾空占比等观测值，仅供展示。

## 5. 本地验收命令与退出码

在作画目录运行以下命令。仓库根目录下改用 `python3 scripts/acceptance.py 路径/pelican.html`。Windows 可用 `python`。

```sh
python3 acceptance.py pelican.html
```

[验收器](../scripts/acceptance.py)支持 `--json` 输出详情。`--preflight-only` 只检查结构，即使返回 0 也未验证动画。

| 退出码 | 完整验收结果 |
| ---: | --- |
| 0 | 九项全部通过 |
| 1 | 结构、安全或运动检查未通过 |
| 2 | 仅预检通过，缺少匹配的 Playwright 或 Chromium，安装后重测 |
| 3 | 浏览器启动失败、渲染超时或内部错误，排查后重测 |
