# 架构（Penyaku）

整洁架构 + DDD，三个限界上下文，依赖只向内。本文描述最终落地的结构；为什么这样选见 `docs/adr/`。

## 1. 限界上下文与上下文映射

| 上下文 | 职责 | 核心模型 | 端口（ACL） | 适配器 |
|---|---|---|---|---|
| `signing` | PDF 签署：图片签、可见/不可见证书签、增量更新 | `SignatureRequest`、`SignaturePlacement`、`PageGeometry`、`PdfDocument`、`CertificateCredentials`、`SecretPassphrase` | `PdfInspectorClient`、`PdfSigningClient`、`PassphrasePromptClient` | `PypdfPdfInspectorClient`、`PyHankoPdfSigningClient`（+ `CertificateLoader`、`SignatureImageStamp`）、`TerminalPassphrasePromptClient` |
| `conversion` | Office 文档转 PDF | `OfficeDocument`、`DocumentFormat`、`ConversionRequest`、`ConversionTimeout` | `DocumentConversionClient` | `LibreOfficeDocumentConversionClient` |
| `artwork` | 生成艺术签名图 | `ArtworkText`、`ArtworkStyle`、`ArtworkColor`/`ArtworkPalette`、`ArtworkSize`、`SignatureArtworkRequest`、`ArtworkImage`/`GeneratedArtwork` | `SignatureArtworkGeneratorClient`、`ArtworkStoreClient` | `FontPerturbationArtworkGenerator`（+ `font_library`、`perturbation_renderer`）、`PngArtworkStoreClient` |
| `common`（共享内核） | 只放纯技术内容 | — | — | `CoreCliError` 及输入/输出路径错误、`reference_same_file`、`translated_read_errors` |

上下文关系：

- 三个业务上下文**互不 import、不共享业务模型**（`tests/domain/test_architecture_rules.py` 守护）。
- 「生成签名图 → 签署 → 转换」是**流程组合**而不是模型共享：`generate` 产出文件路径，`sign --image` 消费文件路径；组合发生在 CLI 使用者一侧。唯一共享的是文件路径这类基础类型与 `domain/common` 的技术异常。
- 共享内核刻意极小：只有异常基类和两个纯技术 helper，没有任何业务概念。`signing` 与 `conversion` 都需要「输出不得等于输入」「输入不可读」这样的技术规则，所以放在内核，避免各自复制一份。
- 三个上下文都是 **Customer/Supplier 关系中的下游**：PDF 是 Published Language（ISO 32000），`signing` 用 ACL（PyHanko/pypdf）与之交互；LibreOffice、字体文件、终端都是外部系统，经 ACL 隔离。

## 2. 分层与目录

```
src/penyaku/
├── __init__.py  __main__.py
├── composition.py                 # composition root：唯一 new 具体适配器的地方
├── config/                        # 环境变量、默认值、soffice 路径解析、超时默认
├── assets/fonts/<family>/         # 随包 OFL 字体 + OFL.txt（package data，进 wheel）
├── domain/                        # 纯标准库 + domain 内部（AST 测试守护）
│   ├── common/                    # 共享内核：errors.py / paths.py / io_errors.py
│   ├── signing/
│   │   ├── model/                 # page_geometry, signature_placement, pdf_document, credentials, signature_request
│   │   ├── application/           # SignPdf 用例 + param/（SignPdfParam, SignedPdf）
│   │   ├── acl/                   # pdf_clients.py：PdfInspectorClient / PdfSigningClient / PassphrasePromptClient
│   │   └── errors.py
│   ├── conversion/
│   │   ├── model/                 # office_document, conversion_request
│   │   ├── application/           # ConvertToPdf + param/
│   │   ├── acl/                   # DocumentConversionClient
│   │   └── errors.py
│   └── artwork/
│       ├── model/                 # artwork_text, artwork_style, artwork_seed, artwork_palette, artwork_size, signature_artwork_request, generated_artwork
│       ├── application/           # GenerateSignatureArtwork + param/
│       ├── acl/                   # SignatureArtworkGeneratorClient / ArtworkStoreClient
│       └── errors.py
├── infrastructure/
│   └── impl/core/                 # 与 domain 一一对应
│       ├── common/                # atomic_output（临时文件 + rename）
│       ├── signing/acl/           # pdf_inspector（pypdf）、pdf_signer（PyHanko）、signature_appearance、certificate_loader、passphrase_prompt
│       ├── conversion/acl/        # libreoffice_converter
│       └── artwork/acl/           # font_perturbation_generator、perturbation_renderer、font_library、png_artwork_store
└── gateway/cli/                   # argparse 入口
    ├── main.py                    # 解析 → 派发 → 展示 → 退出码
    ├── parser.py                  # 参数定义、--help/epilog、CliUsageError
    ├── passphrase.py              # --password-file / --password-env → SecretPassphrase
    ├── presenter.py               # human / JSON 输出、stdout/stderr 分离
    ├── error_mapper.py            # 异常 → (code, category, exit status)
    └── commands/                  # sign.py / convert.py / generate.py：参数 → 用例入参 → 结果
```

依赖方向（源码依赖）：

```
gateway/cli ──► composition ──► infrastructure/impl ──► domain ◄── config
     │                                                      ▲
     └──────────────────► domain ◄──────────────────────────┘
```

- `domain/` 只 import 标准库与 `penyaku.domain.*`。
- `application/` 连 `subprocess`、PIL、pypdf、pyhanko 都不认识，只用端口。
- `infrastructure/` 永不 import `gateway`；只有 `composition.py` 可以 import `infrastructure`。
- `gateway/` 只依赖标准库、`domain`、`config` 与 `composition`（通过它拿用例）。

## 3. 与主人 coding-standards 的映射

| 规范（TypeScript/NextJS） | 本项目（Python） |
|---|---|
| `src/server/domain/<biz>/{model,application,acl,repo}` | `src/penyaku/domain/<context>/{model,application,acl}`；无持久化需求，不建 `repo` |
| `domain/common` 显式共享内核 | `domain/common`：仅技术异常基类 + 两个纯技术 helper |
| `${business}.model.ts` / `.service.ts` / `.acl.ts` | `model/<business>.py`、`application/<use_case>.py`、`acl/<business>_clients.py`；文件名 snake_case |
| model 有行为、值对象不可变、区分 entity/VO/aggregate | `@dataclass(frozen=True)` 值对象 + `__post_init__` 守不变量；`PdfDocument` 实体；`SignatureRequest` / `SignatureArtworkRequest` 聚合根 |
| acl 以 `Client` 结尾、业务命名 | `PdfInspectorClient`、`PdfSigningClient`、`DocumentConversionClient`、`SignatureArtworkGeneratorClient`、`ArtworkStoreClient`、`PassphrasePromptClient`（`typing.Protocol`） |
| application 薄，方法名用业务词汇 | `SignPdf.sign`、`ConvertToPdf.convert`、`GenerateSignatureArtwork.generate` |
| infrastructure/impl/core 镜像 domain | `infrastructure/impl/core/<context>/acl/` |
| impl/application **导出实例不导出类** | Python 里构造需要运行期配置（soffice 路径、端口组合），映射为：**类只在 `composition.py` 被实例化**，其他模块不 import 任何具体实现（AST 测试守护）；用例类本身也不被 gateway 直接 new |
| gateway 协议接入层只做校验与组装 | `gateway/cli/commands/*`：参数 → 领域对象 → 用例入参；presenter 负责展示；退出码映射集中在 `error_mapper.py` |
| 测试放根目录 `test/`，镜像结构 | `tests/` 镜像 `src/penyaku`；`tests/fakes/` 放替身；`tests/e2e/` 跑真实 CLI |
| 替身分类 Dummy/Stub/Spy/Mock/Fake | `FakePdfInspectorClient`（Fake）、`SpyPdfSigningClient`（Spy）、`StubPassphrasePromptClient`（Stub）、`SpyDocumentConversionClient`、`SpySignatureArtworkGenerator`、`SpyArtworkStore` |
| 不轻易 export 源码 | 没有为测试放宽任何可见性；测试只通过公开 API 与 CLI 入口驱动 |

## 4. 领域模型与不变量

### signing

- `PageBox`：用户空间轴对齐矩形，构造时有限性检查 + 归一化（`left<=right`、`bottom<=top`）。
- `PageGeometry(media_box, crop_box=None, rotation)`：`/Rotate` 归一到 0/90/180/270；`visible_box` = MediaBox ∩ CropBox；`visible_width/height` 是**显示**尺寸；`visual_to_user_space(x, y)` 是视觉坐标 → PDF 用户空间的纯函数；`visual_bounds(...)` 返回视觉矩形覆盖的用户空间矩形。
- `SignaturePlacement(page, x, y, width, height)`：1-based 页码、有限数、`x,y>=0`、`width,height>0`；`ensure_within(geometry)` 允许贴边（容差 1e-6），越界时给出可见尺寸与越界边。
- `PdfDocument(path, page_geometries)`：实体，至少一页；`geometry_for(page)` 不存在即 `PageOutOfRangeError`。加密 PDF 永远不会成为 `PdfDocument`（检查阶段就拒绝）。
- `CertificateCredentials`：PKCS#12 或（证书 + 私钥）二选一，否则拒绝。
- `SecretPassphrase`：`__slots__` + `repr`/`str` 永远 `********`，只有 `reveal()` 给出原文。
- `SignatureRequest`（聚合根）：image ⇔ placement；无凭据无图 → 拒绝；`kind` 由凭据是否存在决定（`IMAGE` / `CERTIFICATE`），可见性由 placement 决定；输出不得等于输入（含 symlink/`samefile`）；`ensure_placeable_on(document)` 守「页存在 + 矩形在页内」。

### conversion

- `DocumentFormat.from_path`：扩展名大小写不敏感，不支持 → `UnsupportedDocumentFormatError`。
- `OfficeDocument.from_path`：目录 → `InputUnreadableError`；`default_pdf_output` 同名 `.pdf`。
- `ConversionTimeout(seconds)`：有限正数；`ConversionRequest(source, output)`：输出不得等于输入。

### artwork

- `ArtworkText.from_user_input`：NFC + 空白折叠；拒绝控制字符/换行/制表/NBSP/emoji/符号 → `UNSUPPORTED_CHARACTER`；空 → `EMPTY_TEXT`；> 40 字符 → `TEXT_TOO_LONG`；`script` 只看字母数字（标点不参与）；`slug` 文件系统安全。
- `ArtworkStyle`：内置目录 `ARTWORK_STYLES`（id、名称、描述、分类、脚本、CJK/Latin 字体）；`resolve_artwork_style("auto", text)` 按脚本确定性选择。
- `derive_candidate_seed(base, index)`：SHA-256 派生，不依赖 `hash()`；`random_seed()` 用 `secrets`。
- `ArtworkColor.parse`：`#RGB`/`#RRGGBB`/`#RRGGBBAA`；背景额外接受 `transparent`。
- `ArtworkSize.fit(content, margin)`：按比例 fit 进「盒子减去留白」，只给宽则结果宽 == 宽。
- `SignatureArtworkRequest`：seed 0..2^31-1、count 1..20；`candidate_seed(i)`、`file_name(seed)`。

## 5. 端口与适配器

| 端口（domain） | 实现（infrastructure） | 说明 |
|---|---|---|
| `PdfInspectorClient.inspect(path) -> PdfDocument` | `PypdfPdfInspectorClient` | pypdf 读页数与几何；`get_inherited` 处理 `/MediaBox`/`/CropBox`/`/Rotate` 继承；`is_encrypted` → `PdfEncryptedError`；解析失败 → `InvalidPdfError` |
| `PdfSigningClient.stamp_image(request, document)` | `PyHankoPdfSigningClient.stamp_image` | `IncrementalPdfFileWriter` + `/Stamp` 注释 + appearance form（含反向旋转 `/Matrix`）→ 原子写 |
| `PdfSigningClient.sign_with_certificate(request, document, passphrase)` | `PyHankoPdfSigningClient.sign_with_certificate` | `CertificateLoader` 载入凭据 → `PdfSigner`（显式 `subfilter`）→ 可见时用 `SignatureImageStampStyle` 作为外观 → `Signature2`, `Signature3`… 字段名 → 原子写 |
| `PassphrasePromptClient.ask_passphrase()` | `TerminalPassphrasePromptClient` | 非 TTY → `PassphraseRequiredError`；`getpass` 提示走 stderr |
| `DocumentConversionClient.convert_to_pdf(request, timeout) -> page_count` | `LibreOfficeDocumentConversionClient` | 独立临时目录 + 独立 profile；`start_new_session=True`，超时 `killpg`；校验 `%PDF-` 与可解析 |
| `SignatureArtworkGeneratorClient.generate(request) -> GeneratedArtwork` | `FontPerturbationArtworkGenerator` | 加载字体链 → `resolve_glyphs`（缺字回退/拒绝）→ 每个 candidate seed 渲染一张 PNG |
| `ArtworkStoreClient.save(image, target)` | `PngArtworkStoreClient` | 复用 `write_atomically` |

适配器边界把第三方异常翻译成领域异常（`translated_read_errors`、`CertificateLoader`、`InvalidPdfError` 等）；库日志被 `NullHandler` 吞掉，stderr 只留给 CLI 自己。

## 6. composition root

`composition.py` 是唯一实例化具体类的地方：`build_sign_pdf()`、`build_convert_to_pdf(settings)`、`build_generate_signature_artwork()`。`gateway/cli/commands/*` 只调用这些工厂拿用例；测试用 fake 端口直接构造用例。`config/settings.py` 只保存环境变量来源（`PENYAKU_SOFFICE`）和默认值（超时 120 s），soffice 的查找顺序（参数 > 环境变量 > PATH/常见安装位置）在 `config/soffice.py`，由转换适配器调用。

## 7. 流程

### 签署

1. CLI：参数 → `SignatureRequest`（默认输出名、placement 完整性、`--invisible` 互斥在 CLI 检查；其余组合由聚合根拒绝）→ `SignPdfParam(request, passphrase?)`。
2. `SignPdf.sign`：`inspector.inspect(source)`（加密/损坏/缺页在此拒绝）→ `request.ensure_placeable_on(document)` → 按类型调用 `stamp_image` 或 `sign_with_certificate`。
3. 锁定的私钥且没有口令 → `PassphraseRequiredError` → 用例调用 `passphrase_prompt.ask_passphrase()` 再试一次（非 TTY 时 prompt 自己抛错）。
4. 结果 `SignedPdf(source, output, kind, visible, page, page_count)` 由 presenter 输出。

### 转换

1. CLI：`OfficeDocument.from_path` → `ConversionRequest` → `ConvertToPdfParam(request, timeout)`。
2. 用例只调 `convert_to_pdf(request, timeout)`，返回 `ConvertedPdf(source, output, page_count)`。
3. 适配器：复制输入到临时目录（保留原名）→ `soffice --headless --norestore -env:UserInstallation=file://<tmp>/profile --convert-to pdf --outdir <tmp> <copy>` → 校验输出 → 原子落到目标路径。

### 生成签名图

1. CLI：`ArtworkText` → `resolve_artwork_style` → 随机/给定 seed → 调色板/尺寸/留白 → `SignatureArtworkRequest` → `GenerateSignatureArtworkParam(request, out_dir)`。
2. 用例：`generator.generate(request)` 一次拿到 count 个候选 → `request.file_name(seed)` 命名 → `store.save`。
3. 适配器：`FontChain`（用户字体 → 风格 CJK/Latin 字体 → 其余内置字体）→ `resolve_glyphs`（每个字符取链上第一个有该字形的字体；主字体缺的记入 `missingGlyphs`，用到的回退字体记入 `fallbackFonts`；全无 → `MissingGlyphError`，不渲染任何文件）→ `render_signature`（见 §9）→ `encode_png`。

## 8. 坐标转换

记可见框 `visible_box = MediaBox ∩ CropBox = [cx0, cy0, cx1, cy1]`，`W = cx1-cx0`，`H = cy1-cy0`，页面顺时针旋转 `R`。视觉坐标 `(vx, vy)` 原点在显示页面左上角，y 向下。先映射到「裁剪框自身的未旋转坐标系」（原点在裁剪框左下角）：

| R | fx | fy |
|---|---|---|
| 0 | `vx` | `H - vy` |
| 90 | `vy` | `vx` |
| 180 | `W - vx` | `vy` |
| 270 | `W - vy` | `H - vx` |

用户空间：`(ux, uy) = (cx0 + fx, cy0 + fy)`。显示尺寸：`R ∈ {90, 270}` 时为 `(H, W)`，否则 `(W, H)`。

注释 `/Rect` 取视觉矩形四角映射后的轴对齐包围盒（`PageGeometry.visual_bounds`）。为了让图片在旋转页上**正立**，appearance form 以「图片正立、左下角为原点」的 form 空间绘制（BBox `[0 0 w h]`），再用 `/Matrix [a b c d e f]` 映射到用户空间。取 form 空间的 BL=(0,0)、TL=(0,h)、TR=(w,h) 必须映射到视觉矩形的对应角：

```
(e, f) = BL_user
c = (TL_u.x - e)/h      d = (TL_u.y - f)/h
a = (TR_u.x - TL_u.x)/w b = (TR_u.y - TL_u.y)/w
```

e2e 用 `pdftoppm -r 72`（1 px = 1 pt，必要时 `-cropbox`）验证：R=0/90/180/270 与 CropBox 偏移页上，图都精确落在给定视觉矩形且上半/下半颜色不颠倒。

## 9. 签名图的扰动渲染与确定性

`perturbation_renderer.render_signature(glyphs, profile, seed, palette, size, padding)` 是纯函数：

1. 按「文本总 em 宽」选字号，使 3× 超采样后的行宽约为目标宽度的 3 倍。
2. 每个字符画在独立的 **L 模式墨迹遮罩**上；`random.Random(seed)` 决定逐字缩放（中文字形 ×1.22、拉丁 ×0.9 再叠加 ±3–20% 变化）、旋转（±1.2–12°）、墨色 alpha、笔压双描偏移。
3. 沿波浪 + 抖动基线排布，advance 系数 < 1 制造重叠；花体/连笔风格在相邻字符间画一条细的二次贝塞尔连接笔锋。
4. 整行做 x 剪切（倾斜）与整体旋转（±1.5–6°）。
5. LANCZOS 缩小、按 alpha 阈值裁到墨迹、按 `ArtworkSize.fit` 适配并留白（默认墨迹高度 7.5%）。
6. 最后一次性着色：RGB 全部取墨色、alpha 取遮罩 → 墨色精确、无颜色渗出；`--background` 时 `alpha_composite` 到实底。

确定性来源：只使用 `random.Random(seed)`、`secrets`（仅随机 seed）、SHA-256 派生候选 seed；不遍历集合/字典的未定义顺序；PNG 不写 `tIME`/`tEXt`；同机同版本 Pillow/FreeType 下字节级一致（e2e 用不同 `PYTHONHASHSEED` 的两次子进程断言 SHA-256 相同）。字体资产随 wheel 打包（`penyaku/assets/fonts/`），测试检查 wheel 内容。

AI 扩展点：`SignatureArtworkGeneratorClient` 是端口；新增 AI 生成只需再写一个适配器并在 `composition.py` 选择，领域层与用例不改。v1 不引入任何网络/模型依赖。

## 10. 错误与退出码模型

领域错误类只带稳定 `code`（类属性或 `InvalidArtworkOptionError` 的实例属性）；退出码与类别只在 `gateway/cli/error_mapper.py` 一处映射：

| 类别 | 退出码 | 错误类 |
|---|---|---|
| usage | 2 | `CliUsageError`、`InvalidSignatureRequestError`、`InvalidSignaturePlacementError`、`PageOutOfRangeError`、`PlacementOutOfBoundsError`、`OutputConflictsWithInputError`、`UnsupportedDocumentFormatError`、`InvalidConversionTimeoutError`、全部 `ArtworkError` |
| input | 3 | `InputNotFoundError`、`InputUnreadableError`、`OutputUnwritableError` |
| conversion | 4 | `ConversionError` 子类 |
| signing | 5 | `SigningError` 子类 |
| internal | 1 | 任何其他异常（CLI 边界 `except Exception`，不输出 traceback） |

`argparse` 的 `error()` 被重写为抛 `CliUsageError`，因此 `--json` 下参数错误也能输出统一 JSON。

## 11. 测试策略

- **单元（快、无外部进程）**：domain 值对象/聚合的全部合法与非法组合；`PageGeometry` 四种旋转 × CropBox 的映射表；application 用例用 Fake/Spy 端口验证调用参数、顺序与重试；CLI 解析/口令来源/错误映射/presenter 用 `capsys` 断言 stdout/stderr 分离与 JSON schema；适配器的纯函数部分（appearance 矩阵、凭据加载各失败分支）。
- **架构规则**：AST 检查 `domain` 只 import 标准库与 `domain` 内部、三个上下文互不 import、`application` 无技术依赖、只有 `composition.py` 接线 `infrastructure`、`gateway` 不碰第三方库；共享内核只允许四个文件。
- **许可审计**：`tests/test_dependency_licenses.py` 读 `uv.lock` + 安装 metadata，断言所有依赖宽松许可（`certifi` 为唯一显式登记的例外）。
- **端到端（真实 CLI 子进程）**：PyHanko 签署 + poppler `pdfsig` 校验（保留原始输出）、`openssl cms -verify` 交叉校验、`pdftoppm` 像素级位置/方向检查、双签与增量前缀、六种 Office 格式、soffice 参数/环境变量/缺失/超时/引擎失败/并发、六种风格 × 四类文本、确定性、seed 差异、用户字体回退、`--list-styles`、wheel 含字体、generate → sign 串联、样例图可复现。
