# ADR 0001：语言与技术栈（Python 3.12 + uv + PyHanko/pypdf/Pillow）

- 状态：已采纳（2026-12-20）
- 决策人：[NUC]PSN-Developer（coordinator 选型、spike 验证；本 ADR 记录落地结论）

## 背景

Penyaku 是 e-signature 的本地命令行核心：签署 PDF、Office 转 PDF、生成签名图。它被 GUI 以子进程方式调用，必须离线、可复现、许可宽松、易于在 Linux/macOS/Windows 分发。

## 决策

- **Python 3.12**，`uv` 管理依赖与虚拟环境（`pyproject.toml` + `uv.lock` + `.python-version`），hatchling 构建，console script `penyaku = "penyaku.gateway.cli.main:main"`。
  - 与任务书里写的 `penyaku.cli.main:main` 有一点出入：入口模块放在 `gateway/cli/main.py`，以符合整洁架构分层（CLI 是 gateway）。命令名、包名、项目名、版本不变。
- 直接运行时依赖：`pyhanko 0.38.x`（签署）、`pypdf 6.x`（读取）、`pillow 12.x`（图片）、`fonttools 4.x`（字体 cmap）。CLI 解析用标准库 `argparse`。
- 开发依赖：`pytest`、`cryptography`（夹具证书）、`openpyxl`/`python-docx`/`python-pptx`（只用于生成夹具，生成的文件提交进仓库）。
- 可复现：`uv.lock` 提交；`make verify` = `uv sync --locked` + `uv run pytest` + `uv build`。

## 备选比较

| 方案 | 签署能力 | 分发 | 许可 | 结论 |
|---|---|---|---|---|
| **Python + PyHanko** | 原生 PKCS#7 detached / PAdES、增量更新、可见外观、多签；MIT | 单 wheel，~16 MB（字体为主），无系统依赖（convert 需本机 LibreOffice） | 全链路宽松（`certifi` 例外见 ADR 0005） | **采纳** |
| Node.js（@signpdf / pdf-lib） | 需要自己拼 CMS（node-forge），PAdES/多签/外观手工实现，生态零散 | 需 Node 运行时 | 多为 MIT | 签署细节太多，风险高 |
| Go（unidoc/unipdf） | 商业许可 | 二进制分发最简单 | **AGPL / 商业** | 排除（许可） |
| Java（iText / PDFBox） | 成熟 | 需要 JVM | iText AGPL/商业；PDFBox Apache-2.0 但需 JVM | 运行时太重，GUI 侧不便于子进程分发 |
| Python + PyMuPDF / pikepdf | 可做部分签署/读取 | wheel 大 | PyMuPDF **AGPL**、pikepdf **MPL** | 排除（许可） |

## 后果

- GUI 只需调用 `penyaku` 可执行文件；Python 运行时随 wheel 的虚拟环境分发。
- `convert` 依赖用户机器上的 LibreOffice，这是与语言选择无关的外部依赖，通过端口隔离（ADR 0003）。
- `pyhanko` 的传递依赖 `certifi` 是 MPL-2.0，是本栈唯一与「零 copyleft」目标冲突之处，详见 ADR 0005；owner 已确认接受该唯一例外（2026-12-20）。
