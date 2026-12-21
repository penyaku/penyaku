# 第三方许可清单（Third-Party Licenses）

本文件登记 `penyaku` 运行时与开发期依赖、以及随包字体的许可证。审计方法与结论见 `docs/adr/0005-dependency-licenses.md`（页面渲染依赖 pypdfium2 的理由见 `docs/adr/0008-pdf-page-rendering.md`）；审计由 `tests/test_dependency_licenses.py` 自动守护（任何非宽松许可的新依赖都会让测试失败）。

规则：直接依赖与全部传递依赖必须是 MIT / Apache-2.0 / BSD / PSF 等宽松许可；**不引入 AGPL/GPL/MPL 等 copyleft**。唯一例外见下方「已知例外」。（pypdfium2 的 musllinux wheel 内随附 GCC 运行时库，带 GCC Runtime Library Exception，见下方「pypdfium2 / PDFium」一节。）

## 1. 运行时依赖（随 `penyaku` 一起安装）

来源：`uv.lock`（锁定版本）+ 各发行包 metadata 的 `License-Expression` / `License` / classifier。

| 包 | 版本 | 许可 (SPDX) | 引入路径 | 宽松 |
|---|---|---|---|---|
| pyhanko | 0.38.2 | MIT | 直接依赖（PDF 签署） | 是 |
| pypdf | 6.21.4 | BSD-3-Clause | 直接依赖（PDF 读取/夹具） | 是 |
| pillow | 12.3.0 | MIT-CMU | 直接依赖（图片解码/渲染） | 是 |
| pypdfium2 | 5.15.2 | Apache-2.0 OR BSD-3-Clause | 直接依赖（`preview` 页面栅格化；wheel 内置 PDFium，BSD-3-Clause） | 是 |
| fonttools | 4.69.1 | MIT | 直接依赖（字体 cmap 覆盖检查） | 是 |
| mcp | 2.4.0 | MIT | 直接依赖（`penyaku mcp`：官方 MCP server SDK，stdio transport） | 是 |
| mcp-types | 2.4.0 | MIT | mcp（协议类型，SDK 精确锁定同版本） | 是 |
| pydantic | 2.14.4 | MIT | mcp（tool 输入/输出 schema） | 是 |
| pydantic-core | 2.50.5 | MIT | pydantic | 是 |
| annotated-types | 0.8.0 | MIT | pydantic | 是 |
| typing-inspection | 0.4.5 | MIT | pydantic, typing-extensions | 是 |
| anyio | 4.16.0 | MIT | mcp（asyncio 抽象） | 是 |
| httpx2 | 2.18.1 | BSD-3-Clause | mcp（HTTP 客户端，httpx 的后继 fork） | 是 |
| httpcore2 | 2.18.1 | BSD-3-Clause | httpx2 | 是 |
| h11 | 0.16.0 | MIT | httpcore2, uvicorn | 是 |
| truststore | 0.10.5 | MIT | httpcore2 | 是 |
| jsonschema | 4.26.0 | MIT | mcp（schema 校验） | 是 |
| jsonschema-specifications | 2025.9.1 | MIT | jsonschema | 是 |
| referencing | 0.37.0 | MIT | jsonschema | 是 |
| rpds-py | 2026.9.1 | MIT | referencing | 是 |
| opentelemetry-api | 1.46.2 | Apache-2.0 | mcp（trace 传播 API，仅 API 无实现） | 是 |
| pyjwt | 2.15.1 | MIT | mcp（auth，含 crypto extra：cryptography，见上） | 是 |
| python-multipart | 0.0.37 | Apache-2.0 | mcp（HTTP 表单解析） | 是 |
| sse-starlette | 4.0.1 | BSD-3-Clause | mcp（HTTP transport 的 SSE 支持；stdio 不经过它） | 是 |
| starlette | 1.11.2 | BSD-3-Clause | mcp, sse-starlette | 是 |
| uvicorn | 0.58.0 | BSD-3-Clause | mcp（HTTP transport 的服务器；stdio 不经过它） | 是 |
| click | 8.5.1 | BSD-3-Clause | uvicorn | 是 |
| pywin32 | 312 | Python Software Foundation License | mcp（仅 Windows 安装） | 是 |
| httpx2-jsfetch | 1.0 | BSD-3-Clause | httpx2（仅 emscripten 安装；许可读自 PyPI 元数据） | 是 |
| asn1crypto | 1.5.1 | MIT | pyhanko, pyhanko-certvalidator, oscrypto | 是 |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | pyhanko, pyhanko-certvalidator | 是 |
| cffi | 2.1.1 | MIT-0 | cryptography | 是 |
| pycparser | 3.12 | BSD-3-Clause | cffi | 是 |
| lxml | 6.2.1 | BSD-3-Clause | pyhanko | 是 |
| tzlocal | 5.4.5 | MIT | pyhanko | 是 |
| tzdata | 2026.6 | Apache-2.0 | tzlocal（仅 Windows/macOS 安装） | 是 |
| pyhanko-certvalidator | 0.33.1 | MIT | pyhanko | 是 |
| oscrypto | 1.3.0 | MIT | pyhanko-certvalidator | 是 |
| uritools | 7.0.3 | MIT | pyhanko-certvalidator | 是 |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | pyhanko, pyhanko-certvalidator | 是 |
| aiohappyeyeballs | 2.7.1 | PSF-2.0 | aiohttp | 是 |
| aiosignal | 1.4.0 | Apache-2.0 | aiohttp | 是 |
| attrs | 26.1.0 | MIT | aiohttp | 是 |
| frozenlist | 1.8.0 | Apache-2.0 | aiohttp, aiosignal | 是 |
| multidict | 7.3.0 | Apache-2.0 | aiohttp | 是 |
| yarl | 1.25.1 | Apache-2.0 | aiohttp | 是 |
| propcache | 0.5.4 | Apache-2.0 | aiohttp, yarl | 是 |
| idna | 3.22 | BSD-3-Clause | yarl | 是 |
| typing-extensions | 4.16.0 | PSF-2.0 | aiohttp, aiosignal | 是 |
| **certifi** | 2026.11.20 | **MPL-2.0** | pyhanko-certvalidator（硬依赖） | **否（copyleft，见例外）** |

### 已知例外：certifi（MPL-2.0）——本交付保留 PyHanko，owner 已确认（2026-12-20）

- **用途**：`certifi` 是 `pyhanko-certvalidator`（PyHanko 0.38 的硬依赖）的强制传递依赖，内容是 Mozilla 根证书包 `cacert.pem` 加一个 `where()` 函数；`pyhanko_certvalidator/fetchers/aiohttp_fetchers/util.py` 在 import 时就 `import certifi`，而签署路径会间接 import 该模块，去掉后 PyHanko 无法导入（已实测）。
- **未修改说明**：本项目通过 PyPI 原样安装并分发 `certifi 2026.11.20`，未做任何修改。
- **许可性质**：MPL-2.0 是**文件级弱 copyleft**：义务限于随分发保留许可证与版权声明、对该包自身的源码保持 MPL；**不会**传染到 Penyaku 的代码。Penyaku 不做证书链校验（不调用 PyHanko 的 validation context），也从不执行 certifi 的业务代码路径。
- **本交付的处理**：选择保留 PyHanko，并把 certifi（MPL-2.0，`pyhanko-certvalidator` 硬依赖、未修改）作为**唯一非宽松许可项**登记；它是全部依赖里唯一的 MPL/copyleft 组件，其余依赖均为 MIT / Apache-2.0 / BSD / PSF-2.0。该例外已在交付报告中向 owner 明确标注，owner 已确认接受（2026-12-20）；若日后不再接受，只能更换签名库（或维护去掉 certifi 的分支，见下一条）。
- **若不接受时的替换影响**：PyHanko 没有去掉 certifi 的版本，只能更换整个签名库（Python 生态里宽松许可的替代很少，需重新 spike 并重做签署/可见外观/多签验证），或维护一个去掉 certifi 的 `pyhanko-certvalidator` 分支（MIT，允许 fork）。
- 许可证全文与版权声明见文末「附录 A」。`tests/test_dependency_licenses.py` 把它登记为唯一允许的 copyleft 例外，其他任何非宽松依赖都会让测试失败。

### pypdfium2 / PDFium：页面渲染（Apache-2.0 OR BSD-3-Clause / BSD-3-Clause）

- **用途**：`penyaku preview` 把签署页栅格化成图片（合成图模式，以及交互模式页面里的页面图）。pypdfium2 是 PDFium（Chromium 的 PDF 引擎）的 ctypes 绑定，以 `py3-none-<platform>` wheel 形式发布，wheel 内自带编译好的 `libpdfium`（Linux 为 `libpdfium.so`，macOS 为 `libpdfium.dylib`，Windows 为 `pdfium.dll`）；无传递依赖，不做网络请求。
- **许可**：pypdfium2 自身按其 `LICENSES/Apache-2.0.txt`、`LICENSES/BSD-3-Clause.txt` 与 `REUSE.toml` 为 `Apache-2.0 OR BSD-3-Clause`（二选一）；PDFium 为 BSD-3-Clause（其 LICENSE 同时附有 Apache-2.0 文本）。二者均为宽松许可。
- **PDFium 内编译的第三方组件**：FreeType（FTL）、HarfBuzz（Old MIT）、libjpeg-turbo（IJG/BSD/zlib）、libopenjpeg、libpng、libtiff（libtiff 许可）、zlib（Zlib）、brotli（MIT）、ICU（Unicode-3.0）、lcms（MIT）、highway / abseil / simdutf（Apache-2.0）、libyuv（BSD-3-Clause）等，全部为宽松许可；它们的许可文本随 wheel 一起分发，位于 `pypdfium2-<version>.dist-info/licenses/BUILD_LICENSES/`。
- **metadata 说明**：pypdfium2 在 PyPI metadata 里用文字描述许可（"BSD-3-Clause, Apache-2.0, dependency licenses"）而不是 SPDX 表达式，`tests/test_dependency_licenses.py` 因此把它映射为其自带许可文件所声明的 `Apache-2.0 OR BSD-3-Clause`，并断言这些许可文件确实随安装包存在。
- **GCC 运行时**：manylinux（glibc）、macOS、Windows 的 wheel 里只有 PDFium 一个二进制，glibc 构建在运行时动态加载系统自带的 `libgcc_s.so.1`，不捆绑任何 GPL 许可的代码（已用 `readelf` 核对 5.15.2 的 wheel）。仅 `musllinux` 的 wheel 额外捆绑了改名的 `libgcc_s` 与 `libstdc++` 副本——GPL-3.0 **附带 GCC Runtime Library Exception**（所有 GCC 编译程序的通用分发条款，对仅链接它们的代码不产生义务）；该例外全文随包分发（`BUILD_LICENSES/cibw_musl/libgcc_and_libstdc++.txt`）。ICU 的许可文件提到 GPL 的部分只是 ICU 自己的 autoconf 构建脚本，不进入二进制。
- 本项目未修改 pypdfium2 与 PDFium，按 PyPI 原样安装。PDFium 的许可文本与 pypdfium2 的版权声明见文末「附录 B」。

## 2. 开发期依赖（`dependency-groups.dev`，不进入运行时）
## 2. 开发期依赖（`dependency-groups.dev`，不进入运行时）

| 包 | 版本 | 许可 (SPDX) | 用途 |
|---|---|---|---|
| pytest | 8.4.2 | MIT | 测试框架 |
| iniconfig | 2.3.1 | MIT | pytest 依赖 |
| pluggy | 1.7.0 | MIT | pytest 依赖 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | pytest 依赖 |
| pygments | 2.21.0 | BSD-2-Clause | pytest 依赖 |
| colorama | 0.4.6 | BSD-3-Clause | pytest 依赖（仅 Windows） |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | 生成测试证书夹具 |
| openpyxl | 3.1.5 | MIT | 生成 `.xlsx` 夹具 |
| et-xmlfile | 2.0.0 | MIT | openpyxl 依赖 |
| python-docx | 1.2.0 | MIT | 生成 `.docx` 夹具 |
| python-pptx | 1.0.2 | MIT | 生成 `.pptx` 夹具 |
| xlsxwriter | 3.3.7 | BSD-2-Clause | python-pptx 依赖 |

## 3. 随包字体（SIL Open Font License 1.1，可商用）

字体文件与各自的 `OFL.txt` 位于 `src/penyaku/assets/fonts/<family>/`，随 wheel 一起打包。全部来自 Google Fonts 仓库（`https://github.com/google/fonts`，目录 `ofl/`），文件未做任何修改。SPDX：`OFL-1.1`。

| 字体 | 文件 | 来源 URL | 版权声明（来自 OFL.txt 首行） |
|---|---|---|---|
| Zhi Mang Xing（志莽行书） | `zhimangxing/ZhiMangXing-Regular.ttf` | https://raw.githubusercontent.com/google/fonts/main/ofl/zhimangxing/ZhiMangXing-Regular.ttf | Copyright 2018 The Zhi Mang Xing Project Authors (https://github.com/googlefonts/zhimangxing) |
| Long Cang（龙藏体） | `longcang/LongCang-Regular.ttf` | https://raw.githubusercontent.com/google/fonts/main/ofl/longcang/LongCang-Regular.ttf | Copyright 2018 The Long Cang Project Authors (https://github.com/googlefonts/longcang) |
| Great Vibes | `greatvibes/GreatVibes-Regular.ttf` | https://raw.githubusercontent.com/google/fonts/main/ofl/greatvibes/GreatVibes-Regular.ttf | Copyright 2015 The Great Vibes Pro Project Authors (https://github.com/googlefonts/great-vibes) |
| Dancing Script | `dancingscript/DancingScript[wght].ttf` | https://raw.githubusercontent.com/google/fonts/main/ofl/dancingscript/DancingScript%5Bwght%5D.ttf | Copyright 2016 The Dancing Script Project Authors (https://github.com/googlefonts/DancingScript), with Reserved Font Name 'Dancing Script'. |
| Caveat | `caveat/Caveat[wght].ttf` | https://raw.githubusercontent.com/google/fonts/main/ofl/caveat/Caveat%5Bwght%5D.ttf | Copyright 2014 The Caveat Project Authors (https://github.com/googlefonts/caveat) |
| ZCOOL XiaoWei（站酷小薇） | `zcoolxiaowei/ZCOOLXiaoWei-Regular.ttf` | https://raw.githubusercontent.com/google/fonts/main/ofl/zcoolxiaowei/ZCOOLXiaoWei-Regular.ttf | Copyright 2018 The ZCOOL XiaoWei Project Authors (https://github.com/googlefonts/zcool-xiaowei/) |

说明：Dancing Script 的 OFL 声明了 Reserved Font Name；本项目原样再分发、不修改、不单独售卖字体，符合 OFL 1.1。字体总体积约 16.5 MB。

## 4. 外部程序（不随包分发，运行时调用）

| 程序 | 许可 | 用途 |
|---|---|---|
| LibreOffice (`soffice`) | MPL-2.0（LibreOffice 自身） | `convert` 子命令通过子进程调用用户机器上已安装的 LibreOffice；不分发、不链接其代码。owner 已确认对以子进程调用 LibreOffice 无异议（2026-12-20）。 |
| poppler（`pdfsig`/`pdfinfo`/`pdftotext`/`pdftoppm`/`pdfimages`） | GPL-2.0-or-later | 仅测试期作为独立校验工具在子进程中调用，不分发、不链接。 |
| OpenSSL | Apache-2.0 | 仅测试期用 `openssl cms -verify` 交叉校验签名。 |

## 附录 B：pypdfium2 / PDFium 的许可文本与版权声明

### B.1 pypdfium2（版权声明来自其源文件 SPDX 头与 REUSE.toml）

```text
SPDX-FileCopyrightText: 2026 geisserml <geisserml@gmail.com>
SPDX-License-Identifier: Apache-2.0 OR BSD-3-Clause
```

pypdfium2 自身按 Apache License 2.0 或 BSD 3-Clause 许可（二选一）；两份许可全文见 wheel 内 `pypdfium2-<version>.dist-info/licenses/LICENSES/Apache-2.0.txt` 与 `LICENSES/BSD-3-Clause.txt`。

### B.2 PDFium 的 LICENSE（原文，见 wheel 内 `licenses/BUILD_LICENSES/pdfium.txt`）

```text
// Copyright 2014 The PDFium Authors
//
// Redistribution and use in source and binary forms, with or without
// modification, are permitted provided that the following conditions are
// met:
//
//    * Redistributions of source code must retain the above copyright
// notice, this list of conditions and the following disclaimer.
//    * Redistributions in binary form must reproduce the above
// copyright notice, this list of conditions and the following disclaimer
// in the documentation and/or other materials provided with the
// distribution.
//    * Neither the name of Google Inc. nor the names of its
// contributors may be used to endorse or promote products derived from
// this software without specific prior written permission.
//
// THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
// "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
// LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
// A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
// OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
// SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
// LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
// DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
// THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
// (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
// OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

PDFium 的 LICENSE 文件在此之后附有 Apache License 2.0 的全文（`#include ./SHARED/Apache-2.0.txt`），同样随 wheel 分发。PDFium 内编译的第三方组件的许可文本见同一目录下的其余文件（`freetype.txt`、`harfbuzz.txt`、`libjpeg_turbo.*`、`libopenjpeg.txt`、`libpng.txt`、`libtiff.txt`、`zlib.txt`、`icu.txt`、`lcms.txt` 等）。

## 附录 A：certifi 的许可文本与版权声明
## 附录 A：certifi 的许可文本与版权声明

### A.1 certifi 包内 `LICENSE`（原文）

```text
This package contains a modified version of ca-bundle.crt:

ca-bundle.crt -- Bundle of CA Root Certificates

This is a bundle of X.509 certificates of public Certificate Authorities
(CA). These were automatically extracted from Mozilla's root certificates
file (certdata.txt).  This file can be found in the mozilla source tree:
https://hg.mozilla.org/mozilla-central/file/tip/security/nss/lib/ckfw/builtins/certdata.txt
It contains the certificates in PEM format and therefore
can be directly used with curl / libcurl / php_curl, or with
an Apache+mod_ssl webserver for SSL client authentication.
Just configure this file as the SSLCACertificateFile.#

***** BEGIN LICENSE BLOCK *****
This Source Code Form is subject to the terms of the Mozilla Public License,
v. 2.0. If a copy of the MPL was not distributed with this file, You can obtain
one at http://mozilla.org/MPL/2.0/.

***** END LICENSE BLOCK *****
@(#) $RCSfile: certdata.txt,v $ $Revision: 1.80 $ $Date: 2011/11/03 15:11:58 $
```

### A.2 Mozilla Public License Version 2.0（全文，来源 https://www.mozilla.org/media/MPL/2.0/index.txt）

```text
Mozilla Public License Version 2.0
==================================

1. Definitions
--------------

1.1. "Contributor"
    means each individual or legal entity that creates, contributes to
    the creation of, or owns Covered Software.

1.2. "Contributor Version"
    means the combination of the Contributions of others (if any) used
    by a Contributor and that particular Contributor's Contribution.

1.3. "Contribution"
    means Covered Software of a particular Contributor.

1.4. "Covered Software"
    means Source Code Form to which the initial Contributor has attached
    the notice in Exhibit A, the Executable Form of such Source Code
    Form, and Modifications of such Source Code Form, in each case
    including portions thereof.

1.5. "Incompatible With Secondary Licenses"
    means

    (a) that the initial Contributor has attached the notice described
        in Exhibit B to the Covered Software; or

    (b) that the Covered Software was made available under the terms of
        version 1.1 or earlier of the License, but not also under the
        terms of a Secondary License.

1.6. "Executable Form"
    means any form of the work other than Source Code Form.

1.7. "Larger Work"
    means a work that combines Covered Software with other material, in
    a separate file or files, that is not Covered Software.

1.8. "License"
    means this document.

1.9. "Licensable"
    means having the right to grant, to the maximum extent possible,
    whether at the time of the initial grant or subsequently, any and
    all of the rights conveyed by this License.

1.10. "Modifications"
    means any of the following:

    (a) any file in Source Code Form that results from an addition to,
        deletion from, or modification of the contents of Covered
        Software; or

    (b) any new file in Source Code Form that contains any Covered
        Software.

1.11. "Patent Claims" of a Contributor
    means any patent claim(s), including without limitation, method,
    process, and apparatus claims, in any patent Licensable by such
    Contributor that would be infringed, but for the grant of the
    License, by the making, using, selling, offering for sale, having
    made, import, or transfer of either its Contributions or its
    Contributor Version.

1.12. "Secondary License"
    means either the GNU General Public License, Version 2.0, the GNU
    Lesser General Public License, Version 2.1, the GNU Affero General
    Public License, Version 3.0, or any later versions of those
    licenses.

1.13. "Source Code Form"
    means the form of the work preferred for making modifications.

1.14. "You" (or "Your")
    means an individual or a legal entity exercising rights under this
    License. For legal entities, "You" includes any entity that
    controls, is controlled by, or is under common control with You. For
    purposes of this definition, "control" means (a) the power, direct
    or indirect, to cause the direction or management of such entity,
    whether by contract or otherwise, or (b) ownership of more than
    fifty percent (50%) of the outstanding shares or beneficial
    ownership of such entity.

2. License Grants and Conditions
--------------------------------

2.1. Grants

Each Contributor hereby grants You a world-wide, royalty-free,
non-exclusive license:

(a) under intellectual property rights (other than patent or trademark)
    Licensable by such Contributor to use, reproduce, make available,
    modify, display, perform, distribute, and otherwise exploit its
    Contributions, either on an unmodified basis, with Modifications, or
    as part of a Larger Work; and

(b) under Patent Claims of such Contributor to make, use, sell, offer
    for sale, have made, import, and otherwise transfer either its
    Contributions or its Contributor Version.

2.2. Effective Date

The licenses granted in Section 2.1 with respect to any Contribution
become effective for each Contribution on the date the Contributor first
distributes such Contribution.

2.3. Limitations on Grant Scope

The licenses granted in this Section 2 are the only rights granted under
this License. No additional rights or licenses will be implied from the
distribution or licensing of Covered Software under this License.
Notwithstanding Section 2.1(b) above, no patent license is granted by a
Contributor:

(a) for any code that a Contributor has removed from Covered Software;
    or

(b) for infringements caused by: (i) Your and any other third party's
    modifications of Covered Software, or (ii) the combination of its
    Contributions with other software (except as part of its Contributor
    Version); or

(c) under Patent Claims infringed by Covered Software in the absence of
    its Contributions.

This License does not grant any rights in the trademarks, service marks,
or logos of any Contributor (except as may be necessary to comply with
the notice requirements in Section 3.4).

2.4. Subsequent Licenses

No Contributor makes additional grants as a result of Your choice to
distribute the Covered Software under a subsequent version of this
License (see Section 10.2) or under the terms of a Secondary License (if
permitted under the terms of Section 3.3).

2.5. Representation

Each Contributor represents that the Contributor believes its
Contributions are its original creation(s) or it has sufficient rights
to grant the rights to its Contributions conveyed by this License.

2.6. Fair Use

This License is not intended to limit any rights You have under
applicable copyright doctrines of fair use, fair dealing, or other
equivalents.

2.7. Conditions

Sections 3.1, 3.2, 3.3, and 3.4 are conditions of the licenses granted
in Section 2.1.

3. Responsibilities
-------------------

3.1. Distribution of Source Form

All distribution of Covered Software in Source Code Form, including any
Modifications that You create or to which You contribute, must be under
the terms of this License. You must inform recipients that the Source
Code Form of the Covered Software is governed by the terms of this
License, and how they can obtain a copy of this License. You may not
attempt to alter or restrict the recipients' rights in the Source Code
Form.

3.2. Distribution of Executable Form

If You distribute Covered Software in Executable Form then:

(a) such Covered Software must also be made available in Source Code
    Form, as described in Section 3.1, and You must inform recipients of
    the Executable Form how they can obtain a copy of such Source Code
    Form by reasonable means in a timely manner, at a charge no more
    than the cost of distribution to the recipient; and

(b) You may distribute such Executable Form under the terms of this
    License, or sublicense it under different terms, provided that the
    license for the Executable Form does not attempt to limit or alter
    the recipients' rights in the Source Code Form under this License.

3.3. Distribution of a Larger Work

You may create and distribute a Larger Work under terms of Your choice,
provided that You also comply with the requirements of this License for
the Covered Software. If the Larger Work is a combination of Covered
Software with a work governed by one or more Secondary Licenses, and the
Covered Software is not Incompatible With Secondary Licenses, this
License permits You to additionally distribute such Covered Software
under the terms of such Secondary License(s), so that the recipient of
the Larger Work may, at their option, further distribute the Covered
Software under the terms of either this License or such Secondary
License(s).

3.4. Notices

You may not remove or alter the substance of any license notices
(including copyright notices, patent notices, disclaimers of warranty,
or limitations of liability) contained within the Source Code Form of
the Covered Software, except that You may alter any license notices to
the extent required to remedy known factual inaccuracies.

3.5. Application of Additional Terms

You may choose to offer, and to charge a fee for, warranty, support,
indemnity or liability obligations to one or more recipients of Covered
Software. However, You may do so only on Your own behalf, and not on
behalf of any Contributor. You must make it absolutely clear that any
such warranty, support, indemnity, or liability obligation is offered by
You alone, and You hereby agree to indemnify every Contributor for any
liability incurred by such Contributor as a result of warranty, support,
indemnity or liability terms You offer. You may include additional
disclaimers of warranty and limitations of liability specific to any
jurisdiction.

4. Inability to Comply Due to Statute or Regulation
---------------------------------------------------

If it is impossible for You to comply with any of the terms of this
License with respect to some or all of the Covered Software due to
statute, judicial order, or regulation then You must: (a) comply with
the terms of this License to the maximum extent possible; and (b)
describe the limitations and the code they affect. Such description must
be placed in a text file included with all distributions of the Covered
Software under this License. Except to the extent prohibited by statute
or regulation, such description must be sufficiently detailed for a
recipient of ordinary skill to be able to understand it.

5. Termination
--------------

5.1. The rights granted under this License will terminate automatically
if You fail to comply with any of its terms. However, if You become
compliant, then the rights granted under this License from a particular
Contributor are reinstated (a) provisionally, unless and until such
Contributor explicitly and finally terminates Your grants, and (b) on an
ongoing basis, if such Contributor fails to notify You of the
non-compliance by some reasonable means prior to 60 days after You have
come back into compliance. Moreover, Your grants from a particular
Contributor are reinstated on an ongoing basis if such Contributor
notifies You of the non-compliance by some reasonable means, this is the
first time You have received notice of non-compliance with this License
from such Contributor, and You become compliant prior to 30 days after
Your receipt of the notice.

5.2. If You initiate litigation against any entity by asserting a patent
infringement claim (excluding declaratory judgment actions,
counter-claims, and cross-claims) alleging that a Contributor Version
directly or indirectly infringes any patent, then the rights granted to
You by any and all Contributors for the Covered Software under Section
2.1 of this License shall terminate.

5.3. In the event of termination under Sections 5.1 or 5.2 above, all
end user license agreements (excluding distributors and resellers) which
have been validly granted by You or Your distributors under this License
prior to termination shall survive termination.

************************************************************************
*                                                                      *
*  6. Disclaimer of Warranty                                           *
*  -------------------------                                           *
*                                                                      *
*  Covered Software is provided under this License on an "as is"       *
*  basis, without warranty of any kind, either expressed, implied, or  *
*  statutory, including, without limitation, warranties that the       *
*  Covered Software is free of defects, merchantable, fit for a        *
*  particular purpose or non-infringing. The entire risk as to the     *
*  quality and performance of the Covered Software is with You.        *
*  Should any Covered Software prove defective in any respect, You     *
*  (not any Contributor) assume the cost of any necessary servicing,   *
*  repair, or correction. This disclaimer of warranty constitutes an   *
*  essential part of this License. No use of any Covered Software is   *
*  authorized under this License except under this disclaimer.         *
*                                                                      *
************************************************************************

************************************************************************
*                                                                      *
*  7. Limitation of Liability                                          *
*  --------------------------                                          *
*                                                                      *
*  Under no circumstances and under no legal theory, whether tort      *
*  (including negligence), contract, or otherwise, shall any           *
*  Contributor, or anyone who distributes Covered Software as          *
*  permitted above, be liable to You for any direct, indirect,         *
*  special, incidental, or consequential damages of any character      *
*  including, without limitation, damages for lost profits, loss of    *
*  goodwill, work stoppage, computer failure or malfunction, or any    *
*  and all other commercial damages or losses, even if such party      *
*  shall have been informed of the possibility of such damages. This   *
*  limitation of liability shall not apply to liability for death or   *
*  personal injury resulting from such party's negligence to the       *
*  extent applicable law prohibits such limitation. Some               *
*  jurisdictions do not allow the exclusion or limitation of           *
*  incidental or consequential damages, so this exclusion and          *
*  limitation may not apply to You.                                    *
*                                                                      *
************************************************************************

8. Litigation
-------------

Any litigation relating to this License may be brought only in the
courts of a jurisdiction where the defendant maintains its principal
place of business and such litigation shall be governed by laws of that
jurisdiction, without reference to its conflict-of-law provisions.
Nothing in this Section shall prevent a party's ability to bring
cross-claims or counter-claims.

9. Miscellaneous
----------------

This License represents the complete agreement concerning the subject
matter hereof. If any provision of this License is held to be
unenforceable, such provision shall be reformed only to the extent
necessary to make it enforceable. Any law or regulation which provides
that the language of a contract shall be construed against the drafter
shall not be used to construe this License against a Contributor.

10. Versions of the License
---------------------------

10.1. New Versions

Mozilla Foundation is the license steward. Except as provided in Section
10.3, no one other than the license steward has the right to modify or
publish new versions of this License. Each version will be given a
distinguishing version number.

10.2. Effect of New Versions

You may distribute the Covered Software under the terms of the version
of the License under which You originally received the Covered Software,
or under the terms of any subsequent version published by the license
steward.

10.3. Modified Versions

If you create software not governed by this License, and you want to
create a new license for such software, you may create and use a
modified version of this License if you rename the license and remove
any references to the name of the license steward (except to note that
such modified license differs from this License).

10.4. Distributing Source Code Form that is Incompatible With Secondary
Licenses

If You choose to distribute Source Code Form that is Incompatible With
Secondary Licenses under the terms of this version of the License, the
notice described in Exhibit B of this License must be attached.

Exhibit A - Source Code Form License Notice
-------------------------------------------

  This Source Code Form is subject to the terms of the Mozilla Public
  License, v. 2.0. If a copy of the MPL was not distributed with this
  file, You can obtain one at https://mozilla.org/MPL/2.0/.

If it is not possible or desirable to put the notice in a particular
file, then You may include the notice in a location (such as a LICENSE
file in a relevant directory) where a recipient would be likely to look
for such a notice.

You may add additional accurate notices of copyright ownership.

Exhibit B - "Incompatible With Secondary Licenses" Notice
---------------------------------------------------------

  This Source Code Form is "Incompatible With Secondary Licenses", as
  defined by the Mozilla Public License, v. 2.0.
```
