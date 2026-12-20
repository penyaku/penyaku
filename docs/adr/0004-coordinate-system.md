# ADR 0004：坐标系契约与旋转/CropBox 映射

- 状态：已采纳（2026-12-20）

## 决策

所有工具（CLI、GUI、文档）只用一种坐标表达：

- 页码 **1-based**；原点是**用户看到的页面左上角**（先应用 `/CropBox`，再应用 `/Rotate`）；单位 **pt**；X 向右、Y 向下；`(x, y)` 是矩形左上角，`width/height` 向右/向下；矩形必须完全落在可见页面内（可贴边，容差 1e-6）。
- 图片按矩形**拉伸填满**，不保持纵横比；比例由 GUI 计算。

## 为什么

- 用户在 GUI 里看到和点选的就是显示后的页面，直接用显示坐标最不易出错；PDF 用户空间（左下原点、y 向上、未旋转）对使用者是反直觉的。
- 「拉伸填满」让 `sign` 的行为完全可预测（GUI 把生成图的纵横比算进矩形即可）；如果 CLI 自己保持比例，用户给的矩形与实际落点就会不一致。

## 数学

可见框 `visible = MediaBox ∩ CropBox = [cx0, cy0, cx1, cy1]`，`W = cx1-cx0`，`H = cy1-cy0`，页面顺时针旋转 `R`。视觉 `(vx, vy)` → 裁剪框未旋转坐标：

| R | fx | fy |
|---|---|---|
| 0 | `vx` | `H - vy` |
| 90 | `vy` | `vx` |
| 180 | `W - vx` | `vy` |
| 270 | `W - vy` | `H - vx` |

用户空间 = `(cx0 + fx, cy0 + fy)`。推导要点：`/Rotate 90` 表示页面**顺时针**转 90°显示，所以原左下角 `(0,0)` 来到显示页左上角，显示宽高互换。实现在 `domain/signing/model/page_geometry.py`，不依赖 pypdf；`/MediaBox`、`/CropBox`、`/Rotate` 的继承由 pypdf `get_inherited` 在适配器里解析。

## 外观方向

PDF 注释外观画在页面**未旋转**的用户空间，会随页面一起转。为了让签名图在旋转页上正立，appearance form 用「图片正立、左下角为原点」的 form 空间绘制，再用 `/Matrix`（由 TL/TR/BL 三点对应解出的仿射）映射到视觉矩形对应的用户空间角点。验证：`pdftoppm -r 72` 渲染 R=0/90/180/270 与 CropBox 偏移页，蓝/绿上下各半的测试图精确落在给定矩形且不颠倒（`tests/e2e/test_sign_e2e.py`）。

## 后果

- `pdftoppm` 默认按 MediaBox 渲染；带 CropBox 的页面验证位置时要加 `-cropbox`（Viewer 显示的是 CropBox）。
- 越界、页不存在都在领域对象里拒绝并给出可见尺寸与越界值，CLI 映射为退出码 2。
