# ADR 0005：依赖许可审计

- 状态：已采纳，附一项例外（certifi，MPL-2.0），owner 已确认（2026-12-20）
- 守护：`tests/test_dependency_licenses.py`（读 `uv.lock` + 安装 metadata，非宽松许可即失败）

## 规则

直接依赖与全部传递依赖必须是 MIT / Apache-2.0 / BSD / PSF 等宽松许可；不引入 AGPL/GPL/MPL 等 copyleft 或商业库。引入前查发行包 metadata 的 `License-Expression` / `License` / classifier；许可不清除的依赖不引入。

## 审计表（`uv.lock` 锁定版本）

### 运行时（随 `penyaku` 安装）

| 包 | 版本 | 许可 (SPDX) | 宽松 |
|---|---|---|---|
| pyhanko | 0.38.2 | MIT | 是 |
| pypdf | 6.21.4 | BSD-3-Clause | 是 |
| pillow | 12.3.0 | MIT-CMU | 是 |
| fonttools | 4.69.1 | MIT | 是 |
| asn1crypto | 1.5.1 | MIT | 是 |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | 是 |
| cffi | 2.1.1 | MIT-0 | 是 |
| pycparser | 3.12 | BSD-3-Clause | 是 |
| lxml | 6.2.1 | BSD-3-Clause | 是 |
| tzlocal | 5.4.5 | MIT | 是 |
| tzdata | 2026.6 | Apache-2.0（仅 Windows/macOS 安装） | 是 |
| pyhanko-certvalidator | 0.33.1 | MIT | 是 |
| oscrypto | 1.3.0 | MIT | 是 |
| uritools | 7.0.3 | MIT | 是 |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | 是 |
| aiohappyeyeballs | 2.7.1 | PSF-2.0 | 是 |
| aiosignal | 1.4.0 | Apache-2.0 | 是 |
| attrs | 26.1.0 | MIT | 是 |
| frozenlist | 1.8.0 | Apache-2.0 | 是 |
| multidict | 7.3.0 | Apache-2.0 | 是 |
| yarl | 1.25.1 | Apache-2.0 | 是 |
| propcache | 0.5.4 | Apache-2.0 | 是 |
| idna | 3.22 | BSD-3-Clause | 是 |
| typing-extensions | 4.16.0 | PSF-2.0 | 是 |
| **certifi** | 2026.11.20 | **MPL-2.0** | **否** |

### 开发期（`dependency-groups.dev`，不进入运行时）

pytest (MIT)、iniconfig (MIT)、pluggy (MIT)、packaging (Apache-2.0 OR BSD-2-Clause)、pygments (BSD-2-Clause)、colorama (BSD-3-Clause，仅 Windows)、cryptography (Apache-2.0 OR BSD-3-Clause)、openpyxl (MIT)、et-xmlfile (MIT)、python-docx (MIT)、python-pptx (MIT)、xlsxwriter (BSD-2-Clause)。

### 随包字体

全部 SIL OFL 1.1，见 ADR 0007 与 `THIRD_PARTY_LICENSES.md`。

## 明确排除

| 库 | 许可 | 排除原因 |
|---|---|---|
| PyMuPDF | AGPL-3.0 | copyleft |
| iText | AGPL / 商业 | copyleft 或商业 |
| pikepdf | MPL-2.0 | copyleft |
| Make Me a Hanzi / Arphic 笔画数据 | Arphic Public License（非宽松） | 未使用；字体方案已足够 |

## 结论

- 25 个运行时包中 24 个宽松许可；开发期 12 个全部宽松；随包字体 6 个全部 OFL-1.1。
- **唯一例外 `certifi`（MPL-2.0）**：它是 `pyhanko-certvalidator`（PyHanko 0.38 的硬依赖）的强制传递依赖，并且在 import 时被加载，去掉后 PyHanko 无法导入（已实测：屏蔽 `certifi` 后 `import pyhanko.sign.signers.pdf_signer` 失败）。它是未修改的 Mozilla 根证书包 + `where()`，文件级弱 copyleft，不传染本项目代码；Penyaku 不做证书链校验，不执行其代码路径。
- **本交付的处理（2026-12-20，owner 已确认）**：选择保留 PyHanko，把 certifi（MPL-2.0，`pyhanko-certvalidator` 硬依赖、未修改）作为唯一非宽松许可项登记——`THIRD_PARTY_LICENSES.md` 收录 MPL-2.0 全文与版权声明，README 依赖许可表标注，交付报告向 owner 明确标注该例外；`tests/test_dependency_licenses.py` 把它登记为唯一允许的例外。若日后不再接受，只能更换整个签名库（需重新 spike）或维护去掉 certifi 的 `pyhanko-certvalidator` 分支。
- 另外，`convert` 调用的外部程序 LibreOffice 本身是 MPL-2.0、测试期调用的 poppler 是 GPL：二者都只在用户/测试机器上以独立进程运行，不分发、不链接。owner 已确认对以子进程调用 LibreOffice 无异议（2026-12-20）。
