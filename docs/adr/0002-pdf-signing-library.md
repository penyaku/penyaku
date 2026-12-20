# ADR 0002：PDF 签署库（PyHanko）与签署策略

- 状态：已采纳（2026-12-20）

## 决策

- 使用 **PyHanko 0.38.x**（MIT）作为唯一的 PDF 签署实现：`IncrementalPdfFileWriter` + `PdfSigner`。
- 子过滤默认 **`adbe.pkcs7.detached`**（`SigSeedSubFilter.ADOBE_PKCS7_DETACHED`，显式设置），`--pades` 切换为 `ETSI.CAdES.detached`（PAdES B-B 级别，无 TSA、无 DSS/VRI）。两者都被 poppler `pdfsig` 校验为 `Signature is Valid`。
- **增量保存**：每次输出 = 输入原始字节 + 一次增量更新（`IncrementalPdfFileWriter.write` 先复制原始数据再写新对象），原有签名保持有效，输入文件不被修改。
- 输出原子写入：临时文件 + `os.replace`，失败不留半成品；输出不得等于输入。
- **可见外观自己实现**：PyHanko 的 stamp style 不处理页面 `/Rotate`，会把外观跟着页面转 90°。`infrastructure/.../signature_appearance.py` 用一个满足 PyHanko `BaseStampStyle` 协议（`create_stamp`）的小类 `SignatureImageStampStyle`，其 `SignatureImageStamp.as_form_xobject()` 给 form 加 `/Matrix`，把「图片正立」的 form 空间映射到视觉矩形（公式见 `docs/architecture.md` §8）。poppler 对注释 appearance 的 `/Matrix` 处理正确，`pdftoppm` 像素验证通过。
- **图片签署**（无数字签名）：同一个 appearance form 挂到 `/Subtype /Stamp` 注释上，`writer.register_annotation`；不改页面 `/Contents`，与证书可见签的外观机制一致。
- **凭据加载不使用 PyHanko 的 `SimpleSigner.load/load_pkcs12`**：它们吞掉异常返回 `None` 并写日志，无法区分「没给口令」和「口令错误」。`CertificateLoader` 先用 `cryptography` 校验（PEM 加密私钥缺口令 → `TypeError`；口令错误 → `ValueError`；PKCS#12 两种失败都是 `ValueError`，靠消息区分「无法反序列化」与「密码错误」），核对私钥与证书公钥一致，再把已验证的材料交给 PyHanko 的公开接口（`SimpleSigner.load_pkcs12_data`、`pyhanko.keys` 的 data loader + `SimpleCertificateStore`）。
- 签名字段名自动取 `Signature<N>`（扫描已有 `/AcroForm /Fields`），同一文件可反复签署。
- 加密 PDF：pypdf 检测 `is_encrypted` → `ENCRYPTED_PDF_UNSUPPORTED`，不进入签署流程。

## 明确排除

| 库 | 许可 | 排除原因 |
|---|---|---|
| PyMuPDF | AGPL-3.0 | copyleft |
| iText（Java/.NET） | AGPL / 商业 | copyleft 或商业 |
| pikepdf（qpdf） | MPL-2.0 | copyleft（任务书明确排除） |
| endesive | MIT | 备选；coordinator 已 spike PyHanko，功能覆盖更完整（外观、多签、PAdES、字段管理） |

## 后果

- 独立校验：poppler `pdfsig` 显示两个签名均 `Signature is Valid`（自签测试根 CA 显示 `Certificate issuer isn't Trusted`，预期）；`openssl cms -verify` 对 ByteRange 拼接内容校验成功。
- PyHanko 内部模块布局随版本变化（0.38 把 signers 拆成子包），适配器把版本相关 import 收敛在 `pdf_signer.py`、`certificate_loader.py`、`signature_appearance.py` 三处。
