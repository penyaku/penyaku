# ADR 0003：LibreOffice 转换适配器

- 状态：已采纳（2026-12-20）

## 决策

- `conversion` 限界上下文只定义端口 `DocumentConversionClient.convert_to_pdf(request, timeout) -> page_count`；v1 唯一实现是 `LibreOfficeDocumentConversionClient`，由 `composition.py` 注入，用例测试用 spy 替身。
- 命令行：`soffice --headless --norestore -env:UserInstallation=file://<tmp>/profile --convert-to pdf --outdir <tmp> <copy-of-input>`。
  - **独立临时目录**：输入先复制到临时目录（保留原名与扩展名），输出也在临时目录里，验证后原子移动到目标路径；用户目录不留中间文件，并发不会因同名输出冲突。
  - **独立用户 profile**：`-env:UserInstallation=file://<tmp>/profile`（`Path.as_uri()` 负责 URI 编码），避免与用户正在运行的 LibreOffice 实例共享 profile 而挂起或弹窗。
  - **超时**：`subprocess.Popen(..., start_new_session=True)` 让 soffice 成为独立进程组/会话的组长；超时后 `os.killpg(pid, SIGKILL)` 杀整组（含 `oosplash` 等子进程），再 `wait()` 回收。
- 输出校验：文件存在、非空、以 `%PDF-` 开头、pypdf 可解析并取页数；任一不满足按 `CONVERSION_FAILED` 报错。
- 可执行文件来源：`--soffice` > `PENYAKU_SOFFICE` > 自动探测（PATH 里的 `soffice`、`libreoffice`，macOS `/Applications/LibreOffice.app/Contents/MacOS/soffice`，Windows `C:\Program Files\LibreOffice\program\soffice.exe`）。显式指定的路径不存在/不可执行时报错，不静默回退到自动探测（否则用户以为用的是指定版本）。找不到 → `CONVERSION_ENGINE_NOT_FOUND`（退出码 4）。
- 支持格式由领域 `DocumentFormat` 决定（`.docx .xlsx .pptx .doc .xls .ppt`，大小写不敏感），适配器不关心扩展名。

## 备选

- 在进程内调用 UNO API：复杂、需 LibreOffice 的 Python 环境、与我们的 Python 版本绑定 → 否。
- 其他转换引擎（如 docx→pdf 的纯 Python 库）：保真度差，且不覆盖旧格式 → 否。

## 已知限制

- 保真度完全取决于用户机器上的 LibreOffice 版本与字体；旧格式 `.doc/.xls/.ppt` 尤甚。
- v1 单文件转换，无批量、无进度。
- LibreOffice 冷启动约 1–2 s；并发转换各自独立 profile 互不阻塞（e2e 验证两个进程同时成功）。
