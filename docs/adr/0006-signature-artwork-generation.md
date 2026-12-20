# ADR 0006：签名图生成（字体 + 扰动渲染）

- 状态：已采纳（2026-12-20）

## 背景

owner 新增需求「生成各种签名图片（艺术签）」：输入姓名/短文本，输出透明 PNG，风格多样、有真实手写感、离线、确定、轻量，并能直接作为 `sign --image` 的输入。它是第三个限界上下文 `artwork`。

## 决策

**字体 + 参数扰动渲染**（Pillow 光栅化 + 每风格扰动参数），不做笔迹数据驱动合成、不做 AI 生成。

- 领域（`domain/artwork`，纯标准库）：`ArtworkText`（规范化/校验/slug/脚本判定）、`ArtworkStyle`（内置目录，`auto` 按脚本选择）、seed 派生（SHA-256）、`ArtworkColor`/`ArtworkPalette`、`ArtworkSize`、`SignatureArtworkRequest`、`ArtworkImage`/`GeneratedArtwork`；端口 `SignatureArtworkGeneratorClient`、`ArtworkStoreClient`；用例 `GenerateSignatureArtwork`。
- 适配器 `FontPerturbationArtworkGenerator`：fontTools 读 cmap 判定字形覆盖并构建回退链（用户字体 → 风格主字体 → 风格另一字体 → 其余内置字体），`perturbation_renderer` 渲染。
- 六种风格覆盖四类：`chinese-running`（中文行书）、`chinese-freehand`（中文随性）、`english-calligraphy`（英文花体）、`english-cursive`（英文连笔）、`business-clean`（简约商务，中英）、`casual-scrawl`（随性潦草，中英）。

## 为什么不是别的方案

| 方案 | 评价 |
|---|---|
| 只换字体打字 | 不满足「手写感」，同字体同文本所有输出一样 |
| 笔画数据驱动合成（Make Me a Hanzi / Arphic） | 数据许可非宽松；英文连笔/花体难以覆盖；实现量大。任务书明确不要擅自引入，未使用 |
| 在线/AI 生成 | 需要网络/模型/GPU，违背离线、确定、轻量；v1 不做，只保留端口扩展点 |
| **字体 + 扰动** | 字体承担字形美感，扰动参数承担手写感与多样性；完全离线、确定性、毫秒级；**采纳** |

## 扰动设计（D3）

每风格一个 `PerturbationProfile`，所有范围由 `random.Random(seed)` 采样：

- 整体倾斜（x 剪切 0–0.28）、整体旋转（±1.5–6°）、逐字旋转（±1.2–12°）；
- 基线波浪（幅度 0–12% 字号、频率、相位）+ 逐字竖向抖动；
- 字距 advance 系数 < 1（0.55–1.04，行书/连笔重叠更明显）；
- 逐字大小变化（±3–20%）、中英字形相对比例（CJK ×1.22，拉丁 ×0.9）；
- 墨色浓度逐字变化（alpha 160–255），笔压用两次轻描画、微小偏移叠加模拟（叠加处达到满浓度，一侧更重）；
- 花体/连笔风格在相邻字符间画细的二次贝塞尔连接笔锋；
- 3× 超采样 + LANCZOS 缩小；全部在单通道墨迹遮罩上完成，最后一次性着色（墨色精确、无颜色渗出）。

同风格不同 seed 的差异用 SHA-256、墨迹包围盒、墨迹覆盖率与像素差断言；`business-clean` 参数范围最小但非零。

## 确定性策略（D4）

- 随机源只有 `random.Random(seed)`；基础 seed 省略时用 `secrets.randbelow`，并在 stderr 与 JSON 回报。
- 候选 seed = SHA-256("Penyaku-artwork-seed-v1:" + base + ":" + index) 取低 31 位，不用 `hash()`。
- 不遍历集合/字典的未定义顺序；PNG 不写时间戳/文本块；同机同版本 Pillow/FreeType 下字节级一致，跨进程、不同 `PYTHONHASHSEED` 已验证。

## 缺字回退（D7）

- 文本层拒绝：空、超长、控制字符/换行/制表、emoji/符号（Unicode `So`/`Sk`、`Cc`、`Cf`、非普通空格）。
- 字形层：每个字符取回退链上第一个有该字形的字体；主字体缺的字符写入 `missingGlyphs`，回退字体写入 `fallbackFonts`，stderr 警告；所有字体都没有 → `MISSING_GLYPH`，不生成文件。绝不输出 tofu。

## 与坐标的关系

渲染与 PDF 坐标无关：输出是独立 PNG，像素坐标；贴到 PDF 的位置由 `sign` 的坐标系契约（ADR 0004）决定。默认宽 600 px 贴到 150–300 pt 区域相当于 2–4 倍分辨率。

## 扩展点

新增风格：在领域目录加 `ArtworkStyle`，在渲染器加 `PerturbationProfile` 与字体映射。新增 AI 生成：实现 `SignatureArtworkGeneratorClient` 的第二个适配器并在 `composition.py` 选择，领域层与用例不改。
