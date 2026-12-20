# 测试夹具（TEST ONLY）

全部夹具由 `scripts/make_fixtures.py` 离线生成并提交进仓库（`make fixtures` 可重建；旧版 Office 格式需要本机 `soffice`）。e2e 测试只读取这里的文件，不依赖生成脚本或生成库。

> **所有密钥、口令、证书都只用于测试，公开可见，绝不用于保护任何真实资料。**
>
> - 私钥 / PKCS#12 口令：`test-only-passphrase`
> - 加密 PDF 的用户口令：`test-only-pdf-password`

## `pdf/`

| 文件 | 内容 | 生成方式 |
|---|---|---|
| `three-pages-a4.pdf` | 3 页 A4（595×842 pt），每页有文本 `Hello page N`（Helvetica 24pt，位于 72,750） | pypdf 空白页 + 手写内容流 |
| `rotated-270-inherited.pdf` | 2 页，`/Rotate 270` 写在 `/Pages` 节点上（两页**继承**），每页文本 `Rotated page N` | pypdf，修改 `/Pages /Rotate` |
| `cropbox-offset.pdf` | 1 页，MediaBox `[0 0 595 842]`，CropBox `[100 200 500 700]`（非零原点） | pypdf，页面写 `/CropBox` |
| `rotated-90-cropbox.pdf` | 1 页，`/Rotate 90` + CropBox `[100 200 500 700]` 同时存在（页面自身声明） | pypdf |
| `encrypted.pdf` | 1 页加密 PDF（用户口令 `test-only-pdf-password`） | `PdfWriter.encrypt()` |
| `not-a-pdf.pdf` | 不是 PDF 的文本文件（34 字节） | 直接写入 |

## `images/`

| 文件 | 内容 |
|---|---|
| `signature-transparent.png` | 200×100 RGBA：透明背景，不透明绿色 `(0,200,0)` 矩形覆盖像素 **40..160 × 20..80（含端点）** |
| `signature-top-bottom.png` | 200×100 RGB：上半 `(0,0,220)` 蓝、下半（第 50 行起）`(0,200,0)` 绿，用于检查方向 |
| `signature-red.jpg` | 200×100 JPEG，纯色 `(220,0,0)` |
| `broken.png` | 不是图片的文本文件 |

## `certificates/`

自签测试根 CA `CN=Core CLI TEST ONLY Root CA` 签发两张叶子证书（RSA 2048，SHA-256，10 年有效期，KeyUsage digitalSignature+contentCommitment，EKU emailProtection + id-kp-documentSigning）。

| 文件 | 内容 |
|---|---|
| `test-root-ca.crt.pem` | 根 CA 证书（自签） |
| `test-signer-a.crt.pem`、`test-signer-b.crt.pem` | 叶子证书 + 根证书链（叶子在前） |
| `test-signer-a.key.pem`、`test-signer-b.key.pem` | 未加密 PKCS#8 私钥 |
| `test-signer-a.enc.key.pem`、`test-signer-b.enc.key.pem` | 加密 PKCS#8 私钥（口令 `test-only-passphrase`，AES-256-CBC） |
| `test-signer-a.p12`、`test-signer-b.p12` | PKCS#12（叶子私钥 + 叶子证书 + 根），口令 `test-only-passphrase` |
| `not-a-certificate.pem` | 不是证书的文本文件 |

`poppler pdfsig` 校验这些签名会显示 `Signature is Valid` 但 `Certificate issuer isn't Trusted`（根 CA 不在系统信任库里），这是预期行为。

## `office/`

| 文件 | 内容 | 生成方式 |
|---|---|---|
| `hello.docx` | 一段 `Hello from docx` | python-docx |
| `hello.xlsx` | A1 = `Hello from xlsx` | openpyxl |
| `hello.pptx` | 一页标题 `Hello from pptx` | python-pptx |
| `hello.doc` / `hello.xls` / `hello.ppt` | 上述三者的旧版格式 | `soffice --headless --convert-to doc/xls/ppt` |
