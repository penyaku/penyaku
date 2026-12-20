# Penyaku

e-signature 的命令行核心：**签署 PDF**（图片签 / 证书签）、**Office 转 PDF**、**生成艺术签名图**。三条命令都遵循同一套约定：结果走 stdout、人类可读状态与错误走 stderr、`--json` 输出单个 JSON 对象、退出码稳定。GUI / 服务只需把 `penyaku` 当黑盒子进程调用。

```
penyaku generate "张伟" --seed 2024 --out-dir ./sig        # 1. 生成签名图（透明 PNG）
penyaku convert contract.docx                              # 2. （可选）Office → PDF
penyaku sign contract.pdf --image ./sig/张伟-chinese-running-*.png \
    --page 1 --x 400 --y 700 --width 150 --height 60        # 3. 贴到 PDF 指定位置
penyaku sign contract.pdf --pkcs12 signer.p12 --password-file pw.txt   # 4. （可选）加数字签名
```

- Python 3.12，`uv` 管理，PyHanko 签署，pypdf 读取，Pillow + 随包 OFL 字体渲染签名图，LibreOffice 转换。
- 纯本地离线运行，无网络请求；`generate` 对同一 seed 字节级可复现。
- 许可：MIT（本项目）。依赖与字体许可见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。

## 安装与验证

```sh
uv sync --locked      # 按 uv.lock 精确安装（含 dev 依赖）
make verify           # uv sync --locked + pytest + uv build，一条命令验证全部
```

构建产物在 `dist/`（wheel + sdist）。`convert` 需要本机安装 LibreOffice（`soffice`），`sign`/`generate` 不需要任何外部程序。

## 命令

### `penyaku sign` — 签署 PDF

```text
usage: penyaku sign [-h] [--json] [-o PATH] [--page N] [--x PT] [--y PT] [--width PT] [--height PT]
                     [--image PATH] [--invisible] [--pkcs12 PATH] [--cert PATH] [--key PATH]
                     [--password-file PATH] [--password-env VAR] [--name NAME] [--location LOCATION]
                     [--reason REASON] [--contact-info INFO] [--pades] INPUT
```

三种签署方式：

| 方式 | 参数 | 效果 |
|---|---|---|
| 图片签署 | `--image` + 位置（无证书） | 把图贴到矩形，不做数字签名 |
| 可见证书签署 | 证书 + `--image` + 位置 | 数字签名 + 在矩形显示签名图 |
| 不可见证书签署 | 证书，无图/无位置（可加 `--invisible`） | 只有数字签名 |

- 输出：`-o/--output`，默认 `<输入文件名>.signed.pdf`（同目录）；**不得等于输入**。写入是原子的（临时文件 + rename），输入永不修改；输出 = 输入字节 + 一次增量更新，已有签名保持有效。
- 证书二选一：`--pkcs12 file.p12|.pfx`，或 `--cert chain.pem --key key.pem`（PEM，叶子在前；私钥可加密）。
- 签名字典元数据：`--name`、`--location`、`--reason`、`--contact-info`。
- `--pades`：用 `ETSI.CAdES.detached` 子过滤（PAdES），默认 `adbe.pkcs7.detached`。
- `--json` 成功输出：
  ```json
  {"ok": true, "command": "sign", "input": "/abs/in.pdf", "output": "/abs/in.signed.pdf",
   "signatureKind": "image", "visible": true, "page": 1, "pageCount": 3}
  ```

#### 坐标系契约（所有工具唯一）

- 页码 **从 1 开始**（`--page 1` 是第一页）。
- 原点是**用户看到的页面的左上角**：先应用 `/CropBox` 可见区域，再应用 `/Rotate` 旋转。
- 单位 **pt**（1 pt = 1/72 inch），X 向右、Y 向下。`--x --y` 是矩形左上角，`--width --height` 向右/向下（> 0）。
- 矩形必须完全落在可见页面内（允许贴边，浮点容差 1e-6），否则 `PLACEMENT_OUT_OF_BOUNDS`。
- 图片按矩形**拉伸填满**，不保持纵横比（GUI 负责算比例）。
- 旋转/裁剪页上签名图仍然**正立**地出现在给定视觉位置（通过 appearance `/Matrix` 反向旋转实现）。

#### 密码（口令永远不出现在命令行）

| 来源 | 说明 |
|---|---|
| `--password-file PATH` | 读文件，去掉末尾一个换行；`-` 表示从 stdin 读 |
| `--password-env VAR` | 读环境变量 `VAR`（未设置/为空 → 签署失败，`PASSPHRASE_MISSING`，退出码 5） |
| 都不给 | 私钥需要口令且 stdin 是 TTY 时用 `getpass` 交互提示（提示走 stderr）；非 TTY → `PASSPHRASE_MISSING` |

私钥未加密时不会强求密码（给了也忽略）。口令不会进入 stdout/stderr/JSON/异常文本。

### `penyaku convert` — Office 转 PDF

```text
usage: penyaku convert [-h] [--json] [-o PATH] [--soffice PATH] [--timeout SECONDS] INPUT
```

- 支持扩展名（大小写不敏感）：`.docx .xlsx .pptx .doc .xls .ppt`；输出默认 `<输入文件名>.pdf`，不得等于输入，原子写入。
- LibreOffice 路径优先级：`--soffice` > 环境变量 `PENYAKU_SOFFICE` > 自动探测（PATH 里的 `soffice`/`libreoffice`，以及 macOS `/Applications/LibreOffice.app/Contents/MacOS/soffice`、Windows `C:\Program Files\LibreOffice\program\soffice.exe`）。找不到/不可执行 → `CONVERSION_ENGINE_NOT_FOUND`。
- `--timeout SECONDS`（默认 120，必须 > 0）：超时后 kill 整个进程组。
- 每次转换使用独立临时目录和独立用户 profile（`-env:UserInstallation=file://…`），并发互不干扰，不在用户目录留痕。
- `--json`：`{"ok": true, "command": "convert", "input": "/abs/hello.docx", "output": "/abs/hello.pdf", "pages": 1}`

### `penyaku generate` — 生成艺术签名图

```text
usage: penyaku generate [-h] [--json] [--list-styles] [--style STYLE] [--count N] [--seed N]
                         [--out-dir DIR] [--width PX] [--height PX] [--ink COLOR] [--background COLOR]
                         [--font PATH] [--padding PX] [TEXT]
```

| 选项 | 说明 |
|---|---|
| `TEXT` | 姓名或短文本（1–40 个字符：中文、英文、数字、常规标点、单个空格） |
| `--style STYLE` | 风格 id 或 `auto`（默认）：纯中文/混合 → `chinese-running`，纯拉丁/数字 → `english-calligraphy` |
| `--count N` | 候选数量 1–20，每个候选用由基础 seed 派生的独立 seed |
| `--seed N` | 0–2147483647；同 seed 字节级可复现。省略时随机并在 stderr/JSON 回报实际 seed |
| `--out-dir DIR` | 输出目录，必须已存在（默认当前目录） |
| `--width/--height PX` | 64–4096；只给一个则另一边按比例，两个都给则按比例 fit 进盒子；默认宽 600 px |
| `--ink COLOR` | 墨色 `#RGB`/`#RRGGBB`/`#RRGGBBAA`，默认 `#111111` |
| `--background COLOR` | 背景色或 `transparent`（默认透明，RGBA 真实 alpha） |
| `--font PATH` | 用户字体（TTF/OTF/TTC），可重复形成回退链，优先于风格字体 |
| `--padding PX` | 墨迹四周留白像素；默认约为墨迹高度的 7.5% |
| `--list-styles` | 列出风格（不需要 TEXT） |

输出：透明背景 RGBA PNG，自动裁到墨迹并留白，3× 超采样后 LANCZOS 缩小，原子写入。文件名 `<文本slug>-<style>-<seed>.png`（slug 把空格/非法字符换成 `-`，最多 24 字符）。非 `--json` 时 stdout 每行一个输出文件绝对路径，摘要在 stderr。

`--json` 成功输出：

```json
{"ok": true, "command": "generate", "text": "张伟", "style": "chinese-running", "seed": 2024, "count": 2,
 "images": [{"path": "/abs/张伟-chinese-running-1515668215.png", "style": "chinese-running", "seed": 1515668215,
             "width": 600, "height": 368, "missingGlyphs": [], "fallbackFonts": [], "usedFonts": ["Zhi Mang Xing"]}]}
```

`--list-styles --json`：`{"ok": true, "command": "generate", "styles": [{"id", "name", "description", "category", "scripts", "fonts"}]}`。

#### 生成签名图 → 签署

```sh
penyaku generate --list-styles
penyaku generate "张伟" --style chinese-running --seed 2024 --out-dir ./sig          # 单张
penyaku generate "Zhang San" --count 3 --seed 7 --out-dir ./candidates                # 3 个候选
penyaku generate "王小明" --style business-clean --ink "#1a2b3c" --background "#ffffff" --width 900
penyaku generate "José García" --font /path/to/MyHandwriting.ttf --seed 3              # 用户字体 + 内置回退
penyaku convert contract.docx -o contract.pdf                                          # 需要时先转 PDF
penyaku sign contract.pdf --image "./sig/张伟-chinese-running-1515668215.png" \
    --page 1 --x 400 --y 700 --width 150 --height 60 -o contract-signed.pdf            # 贴到签名位置
```

#### 风格清单

| id | 中文名 | 分类 | 适用文本 | 字体 | 样例（seed 2024） |
|---|---|---|---|---|---|
| `chinese-running` | 中文行书手写 | handwriting | 中文为主，兼容拉丁/数字 | Zhi Mang Xing + Dancing Script | [中文](docs/examples/signatures/chinese-running-zh.png) · [英文](docs/examples/signatures/chinese-running-en.png) |
| `chinese-freehand` | 中文随性手写 | handwriting | 中文为主，兼容拉丁/数字 | Long Cang + Caveat | [中文](docs/examples/signatures/chinese-freehand-zh.png) · [英文](docs/examples/signatures/chinese-freehand-en.png) |
| `english-calligraphy` | 英文花体 | calligraphy | 拉丁/数字为主，兼容中文 | Great Vibes + Zhi Mang Xing | [中文](docs/examples/signatures/english-calligraphy-zh.png) · [英文](docs/examples/signatures/english-calligraphy-en.png) |
| `english-cursive` | 英文连笔手写 | handwriting | 拉丁/数字为主，兼容中文 | Dancing Script + Long Cang | [中文](docs/examples/signatures/english-cursive-zh.png) · [英文](docs/examples/signatures/english-cursive-en.png) |
| `business-clean` | 简约商务 | business | 中英皆可 | ZCOOL XiaoWei | [中文](docs/examples/signatures/business-clean-zh.png) · [英文](docs/examples/signatures/business-clean-en.png) |
| `casual-scrawl` | 随性潦草 | casual | 中英皆可 | Long Cang + Caveat | [中文](docs/examples/signatures/casual-scrawl-zh.png) · [英文](docs/examples/signatures/casual-scrawl-en.png) |

每个风格有自己的扰动参数（整体倾斜 ±0–16°、全局旋转 ±1.5–6°、逐字旋转 ±1.2–12°、基线波浪与抖动、字距压缩/重叠、逐字大小与墨色浓度变化、模拟笔压的双笔描画、花体/连笔的连接笔锋），全部由 seed 驱动：同风格不同 seed 肉眼可辨，`business-clean` 变化克制但可感知。样例图由 `penyaku generate "<文本>" --style <id> --seed 2024` 生成（`tests/e2e/test_examples.py` 校验可复现）。

#### 字体授权

随包字体全部是 **SIL Open Font License 1.1**（可商用），原样来自 Google Fonts，文件与 `OFL.txt` 在 `src/penyaku/assets/fonts/`，总体积约 16.5 MB。字体名、文件、来源 URL、许可证、版权声明逐个登记在 [THIRD_PARTY_LICENSES.md §3](THIRD_PARTY_LICENSES.md)。三个中文字体覆盖全部 GB2312 汉字（6763 字）+ ASCII + 常用中文标点。

#### 文本校验与缺字回退

- 拒绝：空/纯空白 → `EMPTY_TEXT`；超过 40 字符 → `TEXT_TOO_LONG`；换行/制表/控制字符/emoji/符号（Unicode 类别 `So`/`Sk`、`Cc`、`Cf`、非普通空格的空白）→ `UNSUPPORTED_CHARACTER`；不存在的风格 → `UNKNOWN_STYLE`；count/seed/尺寸/颜色/留白越界 → `INVALID_COUNT` / `INVALID_SEED` / `INVALID_SIZE` / `INVALID_COLOR` / `INVALID_PADDING`。
- 字形解析顺序：`--font` 用户字体 → 风格对应脚本的主字体 → 风格另一字体 → 其余内置字体。主字体缺、回退字体有的字符正常渲染，并写入 JSON 的 `missingGlyphs`（字符）与 `fallbackFonts`（字体），stderr 同时给警告；**绝不画方框**。
- 所有字体都没有的字符（例如生僻字 `龘`）→ `MISSING_GLYPH`，不生成任何文件。

## 输出、JSON 与退出码

- **stderr**：人类可读状态/警告/错误（含交互提示）。非 `--json` 成功时 stdout 只有一行输出文件绝对路径，便于 `out=$(penyaku sign …)`。
- **`--json` 失败**：stdout 一个 JSON 对象，stderr 同时有人类可读错误：
  ```json
  {"ok": false, "command": "sign", "error": {"code": "PAGE_OUT_OF_RANGE", "category": "usage", "message": "page 4 does not exist: the document has 3 page(s)"}}
  ```
  解析阶段就失败时 `command` 可能为 `null`。无 `--json` 失败时 stdout 为空。

| 退出码 | 含义 | 稳定错误码 |
|---|---|---|
| `0` | 成功 | — |
| `2` | 用法错误：参数组合、不支持格式、页码/坐标越界、输出等于输入、文本/选项不合法 | `USAGE_ERROR` `INVALID_SIGNATURE_REQUEST` `INVALID_PLACEMENT` `PAGE_OUT_OF_RANGE` `PLACEMENT_OUT_OF_BOUNDS` `OUTPUT_EQUALS_INPUT` `UNSUPPORTED_FORMAT` `INVALID_TIMEOUT` `EMPTY_TEXT` `TEXT_TOO_LONG` `UNSUPPORTED_CHARACTER` `MISSING_GLYPH` `UNKNOWN_STYLE` `INVALID_COUNT` `INVALID_SEED` `INVALID_SIZE` `INVALID_PADDING` `INVALID_COLOR` `INVALID_FONT` |
| `3` | 输入不存在或不可读；输出路径不可写 | `INPUT_NOT_FOUND` `INPUT_UNREADABLE` `OUTPUT_UNWRITABLE` |
| `4` | 转换失败 | `CONVERSION_ENGINE_NOT_FOUND` `CONVERSION_TIMEOUT` `CONVERSION_FAILED` |
| `5` | 签署失败 | `ENCRYPTED_PDF_UNSUPPORTED` `INVALID_PDF` `INVALID_IMAGE` `PASSPHRASE_MISSING` `CREDENTIALS_ERROR` `SIGNING_FAILED` |
| `1` | 未预期内部错误（不输出 traceback，不泄漏敏感信息） | `INTERNAL_ERROR` |

JSON 的 `category` 取值：`usage` / `input` / `conversion` / `signing` / `internal`。`130` 表示被 Ctrl-C 中断。

## 已知局限

- 不支持加密 PDF（检测到 `/Encrypt` 直接 `ENCRYPTED_PDF_UNSUPPORTED`，不尝试破解）。
- 无 TSA 时间戳、无 PAdES-LT/LTA、无证书吊销检查（`--pades` 仅切换子过滤）。
- `convert` v1 单文件；无批量、无 GUI、无 server。
- 图片按矩形拉伸，不保持纵横比；可见证书签署必须提供图片（没有默认签名外观）。
- 签名图是字体 + 扰动的手写风格渲染，不是笔迹合成/AI 生成；每个候选只有一行文字。
- **依赖许可唯一例外**：PyHanko 的硬依赖链带入了 `certifi`（MPL-2.0，未修改的根证书包，文件级弱 copyleft，不传染本项目代码）。本交付选择保留 PyHanko 并把它登记为唯一非宽松许可项，已在交付报告中向 owner 明确标注、待 owner 确认；若不接受只能更换签名库（或维护去掉 certifi 的分支）。许可证全文与版权声明见 THIRD_PARTY_LICENSES.md「已知例外」与「附录 A」。
- 转换保真度取决于本机 LibreOffice 与字体；旧版 `.doc/.xls/.ppt` 尤其如此。

## 开发与测试

```sh
make verify        # uv sync --locked + pytest + uv build
make test          # 只跑测试；PYTEST_ARGS="-k sign" 缩小范围
make fixtures      # 重新生成 tests/fixtures（需要 soffice）
make build         # wheel + sdist 到 dist/
```

- 分层与限界上下文见 [docs/architecture.md](docs/architecture.md)，决策记录在 `docs/adr/`。
- 测试在根目录 `tests/`，目录镜像 `src/penyaku`；`tests/fakes/` 是按规范分类的测试替身（Fake / Spy / Stub）；`tests/e2e/` 通过子进程跑真实 CLI、PyHanko、LibreOffice，并用 poppler（`pdfsig`/`pdfinfo`/`pdftotext`/`pdftoppm`/`pdfimages`）与 `openssl cms -verify` 做独立校验。缺少平台工具时对应用例 skip，本机全部真实执行。
- 夹具说明见 [tests/fixtures/README.md](tests/fixtures/README.md)（所有证书/口令均为 TEST ONLY）。
- 依赖许可审计由 `tests/test_dependency_licenses.py` 守护；依赖规则（domain 只 import 标准库等）由 `tests/domain/test_architecture_rules.py` 守护。

## 依赖许可表

| 直接依赖 | 版本 | 许可 | 用途 |
|---|---|---|---|
| pyhanko | 0.38.x | MIT | PDF 签署（PKCS#7 detached / PAdES）、增量更新 |
| pypdf | 6.x | BSD-3-Clause | 读取页数/页面几何/加密检测 |
| pillow | 12.x | MIT-CMU | PNG/JPEG 解码、签名图渲染 |
| fonttools | 4.x | MIT | 字体 cmap 字形覆盖检查 |

传递依赖（asn1crypto、cryptography、lxml、aiohttp 等）全部为 MIT / Apache-2.0 / BSD / PSF-2.0；**唯一非宽松许可项是 `certifi`（MPL-2.0）**：`pyhanko-certvalidator` 的强制传递依赖，未修改的根证书包，文件级弱 copyleft，不传染本项目代码。本交付选择保留 PyHanko 并登记该例外，已在交付报告中向 owner 明确标注、待 owner 确认；若不接受只能更换签名库（或维护去掉 certifi 的分支）（见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)「已知例外」与附录 A 的许可证全文）。完整审计表（运行时 + 开发期 + 字体）也在该文件。
