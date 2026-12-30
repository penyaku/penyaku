# Penyaku

[English](https://github.com/penyaku/penyaku/blob/main/README.md) | 简体中文

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/penyaku/penyaku/blob/main/LICENSE) ![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg) [![Model Context Protocol](https://img.shields.io/badge/MCP-compatible-5C2D91.svg)](https://modelcontextprotocol.io) [![PyPI](https://img.shields.io/pypi/v/penyaku)](https://pypi.org/project/penyaku/) [![penyaku MCP server](https://glama.ai/mcp/servers/@penyaku/penyaku/badges/score.svg)](https://glama.ai/mcp/servers/@penyaku/penyaku)

文档与落地页：https://www.penyaku.com/

**Penyaku 是 local-first 的电子签名 CLI，也是面向 AI Agent 的 MCP server。** 用图片或证书签署 PDF（含 PAdES 子过滤选项），签署前精确预览签名落点，Office 转 PDF，生成艺术签名图。全部离线运行在自己机器上，GUI / 服务只需把 `penyaku` 当黑盒子进程调用。

![Penyaku 演示：生成签名图，预览落点，签署 PDF](https://github.com/penyaku/penyaku/blob/main/docs/demo.gif)

## 为什么选 Penyaku

- **本地优先，离线运行。** 文档与签名图不出本机：无账号、无常驻服务、无网络请求。`preview --ui` 的页面只由 `127.0.0.1` 提供、不从外部加载任何东西；唯一的外部程序 LibreOffice 也只在本机为 `convert` 运行。
- **人签在环。** AI Agent 无法自行完成一次可见签署：`preview` 先渲染给定落点的合成图，人在图上批准之前 MCP server 拒绝可见落点，`sign` 随后必须带上为这次预览铸造的一次性确认 token（人签门禁）。
- **确定性。** `--json` 每次运行只输出一个稳定的 JSON 对象（成功与失败皆然），退出码与错误码稳定，`generate` 对同一 `--seed` 逐字节复现同样的 PNG。

## 安装与升级

前提：Python 3.12 或更新——用 uv 则连 Python 都不用装（uv 会自动拉取）。

**方式 A——uvx（推荐：零安装，永远最新）。** 先装 uv：macOS/Linux `curl -LsS https://astral.sh/uv/install.sh | sh`，Windows `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`。然后运行：

```sh
uvx penyaku --version        # penyaku 0.4.1
```

升级无需操作——uvx 总是运行最新版。要固定版本复现：`uvx --from penyaku==0.4.1 penyaku <verb>`。如果刚发布几分钟、uv 索引缓存还停在旧版，强制刷新：`uvx --refresh-package penyaku <verb>`。

**方式 B——uv tool（常驻 `penyaku` 命令）。** `uv tool install penyaku`——不要带 `==` pin：带 pin 的安装会拒绝 `uv tool upgrade`，提示改用 `uv tool install penyaku@latest` 重装。升级：`uv tool upgrade penyaku`。

**方式 C——pip / venv（已有 Python 3.12+）。**

```sh
python3 -m venv ~/.venvs/penyaku && ~/.venvs/penyaku/bin/pip install penyaku
```

升级速查表：

| 安装方式 | 升级命令 |
| --- | --- |
| uvx | 无需操作（总是最新）；缓存滞后加 `--refresh-package penyaku` |
| uv tool | `uv tool upgrade penyaku`（安装时勿带 pin） |
| pip | `pip install -U penyaku` |

只有 `convert`（Office → PDF）需要 LibreOffice；报 `CONVERSION_ENGINE_NOT_FOUND` 时装 LibreOffice，或用 `--soffice PATH` / `PENYAKU_SOFFICE` 指路。

## 快速开始

```sh
uvx penyaku --version
uvx penyaku generate --list-styles
uvx penyaku generate "Alice" --seed 7
```

第一张签名图只要一条命令：`uvx penyaku generate "Alice" --seed 7` 会在当前目录写出一张透明 PNG，风格按文本语种自动选择。源码检出是开发者路径：`uv sync --locked` 按 `uv.lock` 精确安装（含 dev 依赖），`uv run penyaku …` 在该虚拟环境里运行 CLI，`make verify` 一条命令跑完 `uv sync --locked` + `pytest` + `uv build`（需要 LibreOffice、poppler 或 OpenSSL 的 e2e 用例在缺少对应工具时 skip；`uv build` 把 wheel 和 sdist 放进 `dist/`）。

`convert` 需要本机安装 LibreOffice（`soffice`）；`sign`/`preview`/`generate` 不需要任何外部程序。

六条命令跑完整个流程（输出目录须先存在）：

```sh
mkdir -p ./sig
penyaku generate "张伟" --seed 2024 --out-dir ./sig
penyaku convert contract.docx
penyaku preview contract.pdf --image ./sig/张伟-chinese-running-*.png \
    --page 1 --x 400 --y 700 --width 150 --height 60 --grid -o preview.png
penyaku sign contract.pdf --image ./sig/张伟-chinese-running-*.png \
    --page 1 --x 400 --y 700 --width 150 --height 60
penyaku sign contract.pdf --pkcs12 signer.p12 --password-file pw.txt
```

1. 生成签名图（透明 PNG）。
2. （可选）Office → PDF。
3. 签署前先确认签名图落在哪里：`preview` 生成合成图给 Agent 看，`preview --ui` 打开本地页面让人把签名图拖到位置上并得到最终参数。
4. 把签名图贴到 PDF 的指定位置。
5. （可选）加数字签名。

## 面向 AI Agent 的 MCP server

对 Agent 宿主，Penyaku 同时是一个 MCP server：`penyaku mcp` 通过 stdio 说 Model Context Protocol（官方 `mcp` Python SDK，MIT），四个动词——sign、convert、generate、preview——成为同名 tools，Agent 不需要任何桌面环境就能签 PDF、转文档、生成签名图（设计记录见 [ADR 0010](https://github.com/penyaku/penyaku/blob/main/docs/adr/0010-mcp-server.md)）。

```console
$ penyaku mcp --help
usage: penyaku mcp [-h]

Serve the Model Context Protocol on stdio until the client closes the connection. The tools mirror the CLI verbs and return structured JSON; signing a visible placement requires a one-time confirmation token that 'preview' mints (the human-approval gate). Point your MCP host (Claude Desktop, Claude Code, ...) at 'penyaku mcp'.

options:
  -h, --help  show this help message and exit

tools: sign, convert, generate, preview (the names mirror the CLI verbs; every tool
  argument mirrors the matching penyaku CLI option, snake_case: password_file,
  confirm_token, ...). Results and failures are single JSON documents with the same
  fields as 'penyaku <command> --json' (plus "tool" instead of "command", and a "hint"
  inside "error").

human-approval gate (visible signatures):
  1. call preview with the signer's name in 'name': the result carries
     confirmation.confirmToken, a one-time token bound to that signer, the document
     content, the image content and the placement (it expires; see
     confirmation.expiresInSeconds and confirmation.binding).
  2. show the composite to a human and get their approval.
  3. call sign for exactly that placement, repeating 'name' and passing the token as
     confirm_token. Without a valid token a visible sign is refused (error category
     "confirmation": CONFIRMATION_REQUIRED, CONFIRMATION_TOKEN_INVALID,
     CONFIRMATION_MISMATCH). --invisible signatures are not gated.

configuration:
  Claude Code:            claude mcp add penyaku -- penyaku mcp
  Claude Desktop (JSON):  {"mcpServers": {"penyaku": {"command": "penyaku", "args": ["mcp"]}}}

PENYAKU_MCP_TOKEN_TTL_SECONDS: token lifetime in seconds (default 900; values <= 0 fall
  back to the default); at most 128 tokens are pending at once, the oldest is dropped.

startup: transport stdio; the server prints nothing at startup and waits on stdin -
  silence is normal.

process exit codes (a failing tool does not exit the process):
  0    the client closed the connection (stdin EOF)
  130  interrupted (Ctrl-C)
  1    unexpected internal error (reported on stderr)
  every tool failure comes back inside the protocol as a tool result
  {"ok": false, ..., "error": {"code", "category", "message", "hint"}}.

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

examples:
  printf '' | penyaku mcp
  claude mcp add penyaku -- penyaku mcp
```

每个 tool 参数与 CLI 选项一一对应（`input`、`output`、`page`、`x`、`y`、`width`、`height`、`image`、`pkcs12`、`password_file`、`password_env`……），每个结果是 `--json` 输出的同一份 JSON 文档——只是用 `tool` 代替 `command`——失败时携带 `code`、`category`、`message` 和一个告诉 Agent 下一步怎么做的 `hint`。坐标系契约与全产品一致。除门禁的内存 token（见下）之外，server 不保存任何状态，也不发出任何网络请求。

`preview` 的结果（合成图同时作为 image content block 返回，人可以在宿主界面里直接看到）：

```json
{
  "ok": true,
  "tool": "preview",
  "input": "/contracts/contract.pdf",
  "page": 1,
  "pageCount": 3,
  "output": "/contracts/contract.preview.png",
  "imageWidth": 1190,
  "imageHeight": 1684,
  "pageWidth": 595.0,
  "pageHeight": 842.0,
  "x": 200.0,
  "y": 300.0,
  "width": 150.0,
  "height": 50.0,
  "scale": 2.0,
  "grid": false,
  "confirmation": {
    "confirmToken": "u3Kx8sQ2pLmV_y7NwRtZ0aBcD9eF1gHi4jKl6mNo8pQr",
    "expiresInSeconds": 900,
    "binding": {
      "signer": "",
      "sourceSha256": "abd28c8914581ffede25da871e8ed085b057882393d3886cc67bc540108b9a8c",
      "imageSha256": "28be3537e9575cb773b49152d1b0aecff3fb552c9f8c834a54f5ab37d6a6a5e1",
      "page": 1,
      "x": 200.0,
      "y": 300.0,
      "width": 150.0,
      "height": 50.0
    }
  }
}
```

### 人签门禁

通过 MCP 签署默认分两步：凡是可见落点，没有任何一次调用能直接签成。

1. `preview` 渲染合成图，并在 `confirmation.confirmToken` 里铸造一次性 token，绑定签署人（`name`，缺省为空）、预览时文档与签名图的 SHA-256（绑定内容而非路径：移动文件没问题，改动内容不行），以及落点。token 900 秒后过期；环境变量 `PENYAKU_MCP_TOKEN_TTL_SECONDS`（> 0 的秒数）可覆盖 TTL，同时最多挂起 128 个 token（最旧的先淘汰）。
2. 人查看合成图并确认（或不确认）。
3. `sign` 用完全相同的参数加上 `confirm_token` 重复调用。server 在签署时对实际文件重新计算哈希并比对全部绑定：任何差异——文档内容、图片内容、落点、签署人——都以 `CONFIRMATION_MISMATCH` 失败，且 token 对真正被确认过的绑定仍然有效。未知、过期或已使用的 token 以 `CONFIRMATION_TOKEN_INVALID` 失败；缺 token 以 `CONFIRMATION_REQUIRED` 失败。第一次通过校验的签署调用会消耗 token，即使随后的签署本身失败。token 只存在于 server 进程内存中：server 重启即清空，也不写入任何地方。

token 按签署人区分：`sign` 必须重复铸造 token 时用的 `name`，两个并行任务无法花掉彼此的确认。错误 JSON（门禁有自己的 `confirmation` 类别）：

```json
{"ok": false, "tool": "sign", "error": {"code": "CONFIRMATION_REQUIRED", "category": "confirmation", "message": "a visible signature needs a human-approved confirmation token, and none was given", "hint": "call the 'preview' tool with exactly these arguments; show the returned composite picture to a human; then repeat this call with 'confirm_token' set to the preview result's confirmation.confirmToken"}}
```

不可见证书签名（`invisible`，不画任何东西）在本版本**不在门禁范围内**：没有给人看的落点，而只基于元数据的确认可以被 Agent 自己完成。这是 v1 的明确范围决定；设计记录与备选方案见 [ADR 0010](https://github.com/penyaku/penyaku/blob/main/docs/adr/0010-mcp-server.md)。

### 接入 Claude Desktop / Claude Code

Penyaku 已发布到 PyPI（或用 `uvx` 即用即取：首次使用时自动下载并缓存）：

```json
{
  "mcpServers": {
    "penyaku": {
      "command": "uvx",
      "args": ["penyaku", "mcp"]
    }
  }
}
```

Claude Code 使用同样的结构；最快的方式是：

```console
$ claude mcp add penyaku -- uvx penyaku mcp
```

开发者从源码检出运行时把命令指向检出：`"command": "uv", "args": ["run", "--directory", "/absolute/path/to/this/repo", "penyaku", "mcp"]`，以及 `claude mcp add penyaku -- uv run --directory /absolute/path/to/this/repo penyaku mcp`。

证书私钥的口令永远不经过模型：用 `password_file` 传文件，或用 `password_env` 传环境变量——该变量必须设置在 `penyaku mcp` 进程的环境中。

## 命令

其余命令面，每个命令一节：顶层 `penyaku`（全局选项与退出码）、`sign`、`convert`、`generate`、`preview`；`penyaku mcp` 见上文。

每个小节先给出该命令的完整 `--help` 输出（在 80 列终端宽度下捕获；argparse 按终端宽度给帮助文本折行），再补充帮助文本没有说明的内容。

### `penyaku` — 顶层命令

```console
$ penyaku --version
penyaku 0.4.1
```

```console
$ penyaku --help
usage: penyaku [-h] [--json] [--version] COMMAND ...

Penyaku: sign PDFs (image or certificate), preview where a signature goes, convert Office documents to PDF and generate signature artwork. Errors go to stderr, results to stdout.

positional arguments:
  COMMAND
    sign      sign a PDF with an image, a certificate, or both
    convert   convert an Office document to PDF with LibreOffice
    generate  generate signature artwork (artistic signature pictures) from a
              name
    preview   preview where a signature image lands: a composite picture, or a
              local page to move it
    mcp       run the MCP server (stdio): the four tools sign, convert,
              generate, preview

options:
  -h, --help  show this help message and exit
  --json      print the result (or the failure) as one JSON object on stdout;
              envelope: {"ok": true|false, "command": ..., on failure "error":
              {"code", "category", "message"}}
  --version   show program's version number and exit

quick start (copy and run: artwork -> PDF -> placement check -> signed copy):
  penyaku generate "Alice" --seed 7
  penyaku convert report.docx
  penyaku preview report.pdf --image Alice-english-calligraphy-*.png --page 1 --x 72 --y 650 --width 160 --height 120 --grid
  penyaku sign report.pdf --image Alice-english-calligraphy-*.png --page 1 --x 72 --y 650 --width 160 --height 120
  no desktop (agent workflow): penyaku preview report.pdf --image sig.png --page 1 --ui --no-open --timeout 600 --json

json (--json): success {"ok": true, "command": ..., ...}; failure {"ok": false, "command": ...,
  "error": {"code", "category", "message"}}. Exit code 0 exactly when "ok" is true.

run "penyaku <command> --help" for a command's options, JSON keys and examples.

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)
```

`--json` 放在子命令前后均可：`penyaku --json sign …` 与 `penyaku sign --json …` 等价。

### `penyaku sign` — 签署 PDF

```console
$ penyaku sign --help
usage: penyaku sign [-h] [--json] [-o PATH] [--page N] [--x PT] [--y PT]
                    [--width PT] [--height PT] [--image PATH] [--max-ppi N]
                    [--invisible] [--pkcs12 PATH] [--cert PATH] [--key PATH]
                    [--password-file PATH] [--password-env VAR] [--name NAME]
                    [--location LOCATION] [--reason REASON]
                    [--contact-info INFO] [--pades]
                    INPUT

Write a signed copy of INPUT (never modified). Three ways, at least one
(--image may be combined with credentials):
  1. --image PATH with the five placement options (all five or none): the picture is drawn.
  2. --invisible: certificate signature with nothing drawn (excludes --image/placement).
  3. --pkcs12 PATH, or --cert PATH with --key PATH: certificate signature.

positional arguments:
  INPUT                 PDF document to sign

options:
  -h, --help            show this help message and exit
  --json                print the result (or the failure) as one JSON object
                        on stdout; envelope: {"ok": true|false, "command":
                        ..., on failure "error": {"code", "category",
                        "message"}}
  -o PATH, --output PATH
                        output PDF (default: <INPUT stem>.signed.pdf; not
                        INPUT)
  --name NAME           signer name in the signature dictionary
  --location LOCATION   signing location
  --reason REASON       signing reason
  --contact-info INFO   signer contact info
  --pades               use the PAdES subfilter (default: adbe.pkcs7.detached)

placement:
  the rectangle, required with --image

  --page N              1-based page number
  --x PT                left edge, points from the page's left
  --y PT                top edge, points from the page's top
  --width PT            rectangle width, points (> 0)
  --height PT           rectangle height, points (> 0)
  --image PATH          PNG (alpha supported) or JPEG drawn in the rectangle,
                        stretched to fill
  --max-ppi N           resampling cap in ppi (LANCZOS); 0 = never (default:
                        600)
  --invisible           certificate signature with nothing drawn (excludes
                        --image/placement)

credentials:
  certificate signature: one of two forms

  --pkcs12 PATH         PKCS#12/PFX file: certificate and private key
  --cert PATH           PEM certificate (leaf first, then chain)
  --key PATH            PEM private key (encrypted or not)

passphrase:
  the key's passphrase comes from one of these (exclusive)

  --password-file PATH  read the passphrase from a file ("-" = stdin)
  --password-env VAR    passphrase from environment variable VAR (unset or
                        empty: PASSPHRASE_MISSING)

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

resolution of --image: ppi = pixels / (points / 72) per axis (pHYs/JFIF ignored); above 600 ppi
  an axis is resampled to it ('resampled'; --max-ppi 0 keeps every pixel), below 72 ppi warns
  low-resolution, aspect off >= 2 percent warns stretched (docs/adr/0011).

json (--json) keys: input, output (absolute paths), signatureKind (image/certificate), visible
  (anything drawn?), page, pageCount, imageSizePx, imagePpi, imageWarnings (--image only).

output: atomic incremental update; INPUT never modified. Encrypted PDFs: ENCRYPTED_PDF_UNSUPPORTED.

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50
  penyaku sign contract.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --pkcs12 me.p12 --password-file pass.txt
  penyaku sign contract.pdf --invisible --pkcs12 me.p12 --password-file pass.txt
  penyaku sign contract.pdf --cert me.crt --key me.key --password-env PENYAKU_PASSPHRASE
```

三种签署方式：

| 方式 | 参数 | 效果 |
|---|---|---|
| 图片签署 | `--image` + 位置（无证书） | 把图贴到矩形，不做数字签名 |
| 可见证书签署 | 证书 + `--image` + 位置 | 数字签名 + 在矩形显示签名图 |
| 不可见证书签署 | 证书，无图/无位置（`--invisible` 可选） | 只有数字签名 |

- 输出：`-o/--output`，默认 `<INPUT stem>.signed.pdf`（同目录）；**不得等于输入，也不得是 `--image` 文件**（`OUTPUT_EQUALS_INPUT`）。写入是原子的（临时文件 + rename），输入永不修改；输出 = 输入字节 + 一次增量更新，已有签名保持有效。
- 证书二选一：`--pkcs12` 指向 `.p12` 或 `.pfx` 文件，或 `--cert chain.pem --key key.pem`（PEM，叶子在前；私钥可加密）。
- 签名字典元数据：`--name`、`--location`、`--reason`、`--contact-info`。
- `--pades`：用 `ETSI.CAdES.detached` 子过滤（PAdES），默认 `adbe.pkcs7.detached`。
- `--image` 与位置必须成对出现；五个位置选项 `--page`、`--x`、`--y`、`--width`、`--height` 要么全给，要么都不给。
- `--json` 成功输出：

```json
{"ok": true, "command": "sign", "input": "/abs/in.pdf", "output": "/abs/in.signed.pdf",
 "signatureKind": "image", "visible": true, "page": 1, "pageCount": 3}
```

`signatureKind` 取 `image` 或 `certificate`；没有位置时 `page` 为 `null`。

#### 坐标系契约（所有工具唯一）

- 页码 **从 1 开始**（`--page 1` 是第一页）。
- 原点是**用户看到的页面的左上角**：先应用 `/CropBox` 可见区域，再应用 `/Rotate` 旋转。
- 单位 **pt**（1 pt = 1/72 inch），X 向右、Y 向下。`--x`/`--y` 是矩形左上角，`--width`/`--height` 向右/向下（> 0）。
- 矩形必须完全落在可见页面内（允许贴边，浮点容差 1e-6），否则 `PLACEMENT_OUT_OF_BOUNDS`。
- 图片按矩形**拉伸填满**，不保持纵横比（由调用方计算比例）。
- 旋转/裁剪页上签名图仍然**正立**地出现在给定视觉位置（通过 appearance `/Matrix` 反向预旋转实现）。

#### 密码（口令永远不出现在命令行）

| 来源 | 说明 |
|---|---|
| `--password-file PATH` | 读文件，去掉末尾一个换行；`-` 表示从 stdin 读 |
| `--password-env VAR` | 读环境变量 `VAR`（未设置/为空 → 签署失败，`PASSPHRASE_MISSING`，退出码 5） |
| 都不给 | 私钥需要口令且 stdin 是 TTY 时用 `getpass` 交互提示（提示走 stderr）；否则 `PASSPHRASE_MISSING` |

两个选项互斥。私钥未加密时不会强求密码（给了也忽略）。口令不会进入 stdout/stderr/JSON/异常文本。

### `penyaku convert` — Office 转 PDF

```console
$ penyaku convert --help
usage: penyaku convert [-h] [--json] [-o PATH] [--soffice PATH]
                       [--timeout SECONDS]
                       INPUT

Write INPUT converted to PDF (INPUT itself is never modified). Supported: .docx .xlsx .pptx .doc .xls .ppt (case-insensitive).

positional arguments:
  INPUT                 Office document: .docx .xlsx .pptx .doc .xls .ppt

options:
  -h, --help            show this help message and exit
  --json                print the result (or the failure) as one JSON object
                        on stdout; envelope: {"ok": true|false, "command":
                        ..., on failure "error": {"code", "category",
                        "message"}}
  -o PATH, --output PATH
                        output PDF (default: <INPUT stem>.pdf next to INPUT)
  --soffice PATH        LibreOffice executable (default: $PENYAKU_SOFFICE,
                        then soffice/libreoffice on PATH and the usual
                        installation locations)
  --timeout SECONDS     seconds to tolerate LibreOffice before killing it (>
                        0; default: 120.0)

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

json (--json) keys: input, output (absolute paths), pages (page count of the PDF).

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku convert report.docx
  penyaku convert report.docx -o report-copy.pdf
  penyaku convert report.docx --timeout 300 --json
```

- 支持扩展名（大小写不敏感）：`.docx .xlsx .pptx .doc .xls .ppt`；输出默认 `<INPUT stem>.pdf`，不得等于输入，原子写入。
- LibreOffice 查找顺序：`--soffice` > 环境变量 `PENYAKU_SOFFICE` > 自动探测（PATH 里的 `soffice`/`libreoffice`，以及常见安装位置：macOS `/Applications/LibreOffice.app/Contents/MacOS/soffice`，Windows `C:\Program Files\LibreOffice\program\soffice.exe` 与 `C:\Program Files (x86)\LibreOffice\program\soffice.exe`）。找不到/不可执行 → `CONVERSION_ENGINE_NOT_FOUND`。
- `--timeout SECONDS`（默认 120，必须 > 0）：超时后 kill 整个 LibreOffice 进程组（`CONVERSION_TIMEOUT`）。
- 每次转换在独立临时目录、独立用户 profile 下运行 `soffice --headless --norestore --convert-to pdf`（`-env:UserInstallation=file://…`）：并发互不干扰，不在用户目录留痕。
- 结果必须以 `%PDF-` 开头且可解析，否则 `CONVERSION_FAILED`；LibreOffice 非零退出同样是 `CONVERSION_FAILED`（消息里带其 stderr 末尾）。
- `--json` 成功输出：

```json
{"ok": true, "command": "convert", "input": "/abs/hello.docx", "output": "/abs/hello.pdf", "pages": 1}
```

### `penyaku generate` — 生成艺术签名图

```console
$ penyaku generate --help
usage: penyaku generate [-h] [--json] [--list-styles] [--style STYLE]
                        [--count N] [--seed N] [--out-dir DIR] [--width PX]
                        [--height PX] [--ink COLOR] [--background COLOR]
                        [--font PATH] [--padding PX]
                        [TEXT]

Draw TEXT as a handwritten-looking signature picture: transparent RGBA PNG, reproducible with --seed, ready for 'penyaku sign --image'.

positional arguments:
  TEXT                name or short text to draw (1-40 characters: CJK, Latin,
                      digits, punctuation)

options:
  -h, --help          show this help message and exit
  --json              print the result (or the failure) as one JSON object on
                      stdout; envelope: {"ok": true|false, "command": ..., on
                      failure "error": {"code", "category", "message"}}
  --list-styles       list the built-in styles (id, name, category, scripts,
                      fonts) and exit
  --style STYLE       style id or auto (default: chosen by the text's script)
  --count N           number of candidates, 1-20 (default 1)
  --seed N            base seed, 0-2147483647; the same seed reproduces the
                      same picture (random when omitted)
  --out-dir DIR       existing directory for the PNG files (default: current
                      directory)
  --width PX          picture width in pixels, 64-4096 (default 600); height
                      follows the ink
  --height PX         picture height in pixels, 64-4096; with --width the ink
                      is fitted inside the box
  --ink COLOR         ink colour #RGB, #RRGGBB or #RRGGBBAA (default #111111)
  --background COLOR  background colour (same forms) or 'transparent' (default
                      transparent)
  --font PATH         user font (TTF/OTF/TTC) tried before the style's fonts;
                      repeat to build a fallback chain
  --padding PX        margin around the ink in pixels (default about 7.5% of
                      the ink height)

styles (see --list-styles): chinese-running, chinese-freehand, english-calligraphy, english-cursive, business-clean, casual-scrawl
  --style auto picks by the script of the text: Chinese or mixed text uses
  chinese-running, pure Latin/digit text uses english-calligraphy.

output:
  PNG files with an alpha channel (transparent background unless --background is given),
  named <text-slug>-<style>-<seed>.png in --out-dir; written atomically. With --count N
  one file per candidate, each drawn with its own seed derived from the base seed. The
  seed in a file name is that derived per-candidate seed, not the --seed value
  (--seed 7 gives names like Alice-english-calligraphy-358550648.png); take the file
  name from --json's images[].path (or stderr) instead of assembling it.

determinism:
  the same text, style, seed, size, colours and fonts always give byte-identical PNG
  files. Without --seed a random seed is chosen and reported (stderr and JSON).

fonts and missing characters:
  each character is drawn by the first font that has it: --font files first, then the
  style's fonts, then the bundled fallback fonts. Characters the primary font lacks are
  reported as missingGlyphs/fallbackFonts (and warned about on stderr); characters no
  font can draw, or that are not letters/digits/punctuation (emoji, control characters),
  fail with MISSING_GLYPH or UNSUPPORTED_CHARACTER and nothing is written.

limits: text 1..40 characters, --count 1..20, --seed 0..2147483647,
  --width/--height 64..4096 px (default width 600), --padding 0..1024 px.

json (--json) keys: text, style, seed, count, images[] (path, style, seed, width, height,
  missingGlyphs, fallbackFonts, usedFonts); with --list-styles: styles[] (id, name,
  description, category, scripts, fonts).

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku generate "Alice" --seed 7
  penyaku generate "Alice" --style chinese-running --count 3
  penyaku generate --list-styles --json
```

| 选项 | 说明 |
|---|---|
| `TEXT` | 姓名或短文本（1–40 个字符：中文、英文、数字、常规标点、单个空格） |
| `--style STYLE` | 风格 id 或 `auto`（默认）：纯中文/混合 → `chinese-running`，纯拉丁/数字 → `english-calligraphy` |
| `--count N` | 候选数量 1–20（默认 1），每个候选用由基础 seed 派生的独立 seed |
| `--seed N` | 0–2147483647；同 seed 字节级可复现。省略时随机并在 stderr/JSON 回报实际 seed |
| `--out-dir DIR` | 输出目录，必须已存在（默认当前目录） |
| `--width/--height PX` | 64–4096 px。只给一个则另一边按墨迹比例，两个都给则按比例 fit 进盒子；默认宽 600 px |
| `--ink COLOR` | 墨色 `#RGB`/`#RRGGBB`/`#RRGGBBAA`，默认 `#111111` |
| `--background COLOR` | 背景色（同上格式）或 `transparent`（默认透明，RGBA 真实 alpha） |
| `--font PATH` | 用户字体（TTF/OTF/TTC），可重复形成回退链，优先于风格字体 |
| `--padding PX` | 墨迹四周留白像素，0–1024；默认约为墨迹高度的 7.5% |
| `--list-styles` | 列出风格（不需要 `TEXT`） |

输出：透明背景 RGBA PNG（除非给出 `--background`），自动裁到墨迹并留白，3× 超采样后 LANCZOS 缩小，原子写入。文件名 `<text slug>-<style>-<seed>.png`（slug 把空格/文件名非法字符换成 `-`，最多 24 字符）。非 `--json` 时 stdout 每行一个输出文件绝对路径，摘要在 stderr。

`--json` 成功输出：

```json
{"ok": true, "command": "generate", "text": "张伟", "style": "chinese-running", "seed": 2024, "count": 2,
 "images": [{"path": "/abs/张伟-chinese-running-1515668215.png", "style": "chinese-running", "seed": 1515668215,
             "width": 600, "height": 368, "missingGlyphs": [], "fallbackFonts": [], "usedFonts": ["Zhi Mang Xing"]},
            {"path": "/abs/张伟-chinese-running-1726514324.png", "style": "chinese-running", "seed": 1726514324,
             "width": 600, "height": 392, "missingGlyphs": [], "fallbackFonts": [], "usedFonts": ["Zhi Mang Xing"]}]}
```

`missingGlyphs` / `fallbackFonts` 的含义见下文「文本校验与缺字回退」。

```console
$ penyaku generate --list-styles
chinese-running    中文行书手写  [handwriting; cjk+latin]  fonts: Zhi Mang Xing, Dancing Script
                   Flowing Chinese running-script handwriting with linked strokes and a forward lean.
chinese-freehand   中文随性手写  [handwriting; cjk+latin]  fonts: Long Cang, Caveat
                   Loose, brushy Chinese freehand with a wandering baseline and uneven ink.
english-calligraphy 英文花体  [calligraphy; latin+cjk]  fonts: Zhi Mang Xing, Great Vibes
                   Ornate Latin calligraphy with swashes and a continuous baseline stroke.
english-cursive    英文连笔手写  [handwriting; latin+cjk]  fonts: Long Cang, Dancing Script
                   Joined-up Latin cursive with a strong slant and lively baseline.
business-clean     简约商务  [business; cjk+latin]  fonts: ZCOOL XiaoWei
                   Restrained, legible strokes with only a hint of hand movement; suits CJK and Latin.
casual-scrawl      随性潦草  [casual; cjk+latin]  fonts: Long Cang, Caveat
                   Quick, uneven scrawl: strong per-character rotation, tight spacing and ink variation.
```

`--list-styles --json`：`{"ok": true, "command": "generate", "styles": [{"id", "name", "description", "category", "scripts", "fonts"}]}`。

#### 生成签名图 → 签署

```sh
penyaku generate --list-styles
penyaku generate "张伟" --style chinese-running --seed 2024 --out-dir ./sig
penyaku generate "Zhang San" --count 3 --seed 7 --out-dir ./candidates
penyaku generate "王小明" --style business-clean --ink "#1a2b3c" --background "#ffffff" --width 900
penyaku generate "José García" --font /path/to/MyHandwriting.ttf --seed 3
penyaku convert contract.docx -o contract.pdf
penyaku sign contract.pdf --image "./sig/张伟-chinese-running-1515668215.png" \
    --page 1 --x 400 --y 700 --width 150 --height 60 -o contract-signed.pdf
```

1. 先看看各风格的效果。
2. 单张（输出目录须先存在：先 `mkdir -p ./sig ./candidates`）。
3. 3 个候选。
4. 自定墨色、背景色与宽度。
5. 用户字体 + 内置回退。
6. 需要时先转 PDF。
7. 贴到签名位置。

#### 风格清单

| id | 中文名 | 分类 | 适用文本 | 字体 | 样例（seed 2024） |
|---|---|---|---|---|---|
| `chinese-running` | 中文行书手写 | handwriting | 中文为主，兼容拉丁/数字 | Zhi Mang Xing + Dancing Script | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/chinese-running-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/chinese-running-en.png) |
| `chinese-freehand` | 中文随性手写 | handwriting | 中文为主，兼容拉丁/数字 | Long Cang + Caveat | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/chinese-freehand-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/chinese-freehand-en.png) |
| `english-calligraphy` | 英文花体 | calligraphy | 拉丁/数字为主，兼容中文 | Zhi Mang Xing + Great Vibes | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/english-calligraphy-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/english-calligraphy-en.png) |
| `english-cursive` | 英文连笔手写 | handwriting | 拉丁/数字为主，兼容中文 | Long Cang + Dancing Script | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/english-cursive-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/english-cursive-en.png) |
| `business-clean` | 简约商务 | business | 中英皆可 | ZCOOL XiaoWei | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/business-clean-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/business-clean-en.png) |
| `casual-scrawl` | 随性潦草 | casual | 中英皆可 | Long Cang + Caveat | [zh](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/casual-scrawl-zh.png) · [en](https://github.com/penyaku/penyaku/blob/main/docs/examples/signatures/casual-scrawl-en.png) |

每个风格有自己的扰动参数（整体倾斜 0–16°、全局旋转 ±1.5–6°、逐字旋转 ±1.2–12°、基线波浪与抖动、字距压缩/重叠、逐字大小与墨色浓度变化、模拟笔压的双笔描画、花体/连笔的连接笔锋），全部由 seed 驱动：同风格不同 seed 肉眼可辨，`business-clean` 变化克制但可感知。样例图由 `penyaku generate "<text>" --style <id> --seed 2024` 生成，文本为 `张伟`（`-zh`）与 `Zhang San`（`-en`）；`tests/e2e/test_examples.py` 校验可逐字节复现。

#### 字体授权

随包字体全部是 **SIL Open Font License 1.1**（可商用），原样来自 Google Fonts。文件与 `OFL.txt` 在 `src/penyaku/assets/fonts/`，总体积约 16.5 MB。字体名、文件、来源 URL、许可证、版权声明逐个登记在 [THIRD_PARTY_LICENSES.md](https://github.com/penyaku/penyaku/blob/main/THIRD_PARTY_LICENSES.md) §3。三个中文字体各自覆盖全部 GB2312 汉字（6763 字）+ ASCII + 常用中文标点。

#### 文本校验与缺字回退

- 退出码 2 的拒绝项：空/纯空白 → `EMPTY_TEXT`；超过 40 字符 → `TEXT_TOO_LONG`；换行/制表/控制字符/emoji/符号（Unicode 类别以 `C` 开头的全部类别，外加 `So`、`Sk`、`Me`，以及普通空格以外的空白）→ `UNSUPPORTED_CHARACTER`；不存在的风格 → `UNKNOWN_STYLE`；count/seed/尺寸/颜色/留白越界 → `INVALID_COUNT` / `INVALID_SEED` / `INVALID_SIZE` / `INVALID_COLOR` / `INVALID_PADDING`；无法加载的 TrueType/OpenType 字体文件 → `INVALID_FONT`。文本会先做规范化（NFC、连续空白合并为一个空格、去掉首尾空白）。
- 字形解析顺序：`--font` 用户字体 → 风格对应脚本的主字体 → 风格另一字体 → 其余内置字体。主字体缺、回退字体有的字符正常渲染，并写入 JSON 的 `missingGlyphs`（字符）与 `fallbackFonts`（字体），stderr 同时给警告；**绝不画方框**。
- 所有字体都没有的字符（例如生僻字 `龘`）→ `MISSING_GLYPH`，不生成任何文件。

### `penyaku preview` — 预览签名落点

```console
$ penyaku preview --help
usage: penyaku preview [-h] [--json] [-o PATH] --image PATH [--scale N]
                       [--grid] [--max-ppi N] [--ui] --page N [--x PT]
                       [--y PT] [--width PT] [--height PT] [--host ADDR]
                       [--port N] [--timeout SECONDS] [--no-open]
                       INPUT

Show page --page of INPUT with --image in the signature rectangle, at --x/--y/--width/--height (INPUT itself is never modified).

positional arguments:
  INPUT                 PDF document to preview (never modified)

options:
  -h, --help            show this help message and exit
  --json                print the result (or the failure) as one JSON object
                        on stdout; envelope: {"ok": true|false, "command":
                        ..., on failure "error": {"code", "category",
                        "message"}}
  -o PATH, --output PATH
                        output PNG of the composite (default: <INPUT
                        stem>.preview.png); not with --ui
  --image PATH          PNG (transparency supported) or JPEG, stretched to
                        fill the rectangle
  --scale N             pixels per point, > 0, at most 8 (default: 2.0 = 144
                        dpi)
  --grid                overlay a coordinate grid labelled in points and the
                        rectangle outline
  --max-ppi N           resampling cap in ppi (LANCZOS); 0 = never (default:
                        600)
  --ui                  interactive mode: a local web page to move the
                        signature, not a composite picture

placement:
  signature rectangle: required without --ui, the starting rectangle with it

  --page N              1-based page number to show
  --x PT                left edge, points from the page's left (default --ui:
                        centred)
  --y PT                top edge, points from the page's top (default --ui:
                        centred)
  --width PT            rectangle width in points (> 0; default --ui: 150,
                        shrunk to fit)
  --height PT           rectangle height in points (> 0; default --ui: --width
                        times the image's aspect)

ui:
  interactive mode (--ui)

  --host ADDR           address to serve the page on (default: 127.0.0.1;
                        other addresses need a URL token)
  --port N              TCP port to serve the page on (default: a free port
                        chosen by the OS)
  --timeout SECONDS     seconds to wait for the position to be confirmed or
                        cancelled (> 0; default: none)
  --no-open             do not open the page in a browser; just print the URL

coordinates (all commands): pages are 1-based; origin = the top-left of the page as
  displayed (CropBox first, then /Rotate); units are points (1/72 inch), x rightwards,
  y downwards. --x/--y is the rectangle's top-left; --width/--height extend right and
  down (> 0). The rectangle must lie inside the visible page (edges fine); the image is
  stretched to fill it (aspect ratio not kept; drawn upright on rotated/cropped pages).

how the composite is made (default mode): the image is stamped onto a temporary copy of INPUT
  exactly as 'penyaku sign --image' stamps it (same rules, CropBox and /Rotate applied,
  stretched to fill, at --scale px per point), written atomically.

--ui serves a self-contained local page (no network request) and blocks until the
  position is confirmed or cancelled (cancel: exit code 130); the URL goes to stderr,
  even with --json. The signature is draggable and resizable (aspect kept); confirm
  applies the rule of sign. default bind 127.0.0.1; any other --host serves with a
  per-run URL token and refuses (403) requests without it (--no-open skips the browser).

json (--json) keys, composite mode: input, page, pageCount, output, imageWidth,
  imageHeight, pageWidth, pageHeight, x, y, width, height, scale, grid, imageSizePx,
  imagePpi, imageWarnings (the image's pixels, ppi and warnings; same rules as sign).
json (--json) keys, --ui: input, page, pageCount, x, y, width, height (the
  --page/--x/--y/--width/--height of sign; without --json stdout is that line).

exit codes:
  0  success
  2  usage error (bad options, unsupported format, placement or output conflicts, bad scale)
  3  input missing or unreadable (document, image, certificate, key, password file)
  4  conversion failed (soffice missing, timeout, LibreOffice error, invalid PDF produced)
  5  signing or preview failed (bad PDF/image, credentials, passphrase, rendering, server)
  1  unexpected internal error
  130  interrupted (Ctrl-C, or Cancel on the preview page)

examples:
  penyaku preview report.pdf --image sig.png --page 1 --x 72 --y 720 --width 150 --height 50 --grid
  no desktop (agent workflow; the JSON's page, x, y, width, height feed back to sign):
  penyaku preview report.pdf --image sig.png --page 1 --ui --no-open --timeout 600 --json
```

两种模式，同一套坐标系。`preview` 永不修改 INPUT，也从不签名。

- **合成图（默认模式）**：签名图通过 `sign --image` 的同一段代码贴到 INPUT 的临时副本上（同样的落点规则，先 CropBox 再 `/Rotate`，拉伸填满矩形），再把这一页按阅读器显示的样子栅格化。因此图片展示的就是 `sign` 将要产生的结果；e2e 测试在普通页、旋转页和带 CropBox 的页上，把它与 poppler 对已签署 PDF 的渲染逐像素比对。加 `--grid` 时在页面上叠加浅色坐标网格（按 pt 标注，原点在左上，即上文契约的坐标）和矩形轮廓，可以直接从图上读出坐标。
- **交互模式（`--ui`）**：CLI 自己（仅标准库）在本地提供的一个网页。页面显示渲染后的签署页，签名图作为可拖拽元素放在上面：鼠标或触摸拖动；拖右下角在宽、高两个方向**自由缩放**（按住 Shift 拖动则保持矩形开始拖动时的形状；右下角 24 × 24 px 命中区按下一定是缩放，不会变成整体移动）；在 x、y、width、height（pt，允许小数）里直接输入数字后按回车让四个值一起生效——非数字、负数或超出页面的值会被原地拒绝并提示，矩形保持不变；点击页面空白处（输入框和按钮以外）把键盘还给签名图，再用方向键微调（1 pt，Shift + 方向键 10 pt）；提示行开头的加粗文字始终说明当前键盘处于哪个状态。移动、缩放或输入生效时每个值取整到 0.1 pt，矩形始终保持在页内，因此页面显示的数字就是**确认**发送的数字（贴到页边时保留页面自身的尺寸，例如 A4 页的 595.276 pt）；用 `--x/--y` 给出的位置在你动它之前原样发送。**确认**用 `sign` 的规则校验矩形（必须完全在可见页内）并输出位置；**取消**则什么都不放。CLI 阻塞到二者之一发生。URL 单独一行打到 stderr，`--json` 下也是如此；有桌面环境时自动打开浏览器（`--no-open` 跳过；找不到浏览器不算错误）。

| 选项 | 含义 |
|---|---|
| `--page N` | 必填：要显示的页，从 1 起 |
| `--image PATH` | 必填：PNG 或 JPEG 签名图，即 `sign` 将使用的文件 |
| `-o/--output PATH` | 仅合成图模式：输出 PNG，默认 `<INPUT stem>.preview.png`（与 INPUT 同目录）；不得是 INPUT 或 `--image` 文件；原子写入 |
| `--x`、`--y`、`--width`、`--height` | 矩形（pt）。不带 `--ui` 时四个都必须给；带 `--ui` 时可选（四个一起给或都不给）：都不给表示居中，`--width` 为 150 pt，`--height` 按签名图的比例，页面较小时整体缩小以放下 |
| `--scale N` | 每 pt 的像素数，> 0 且不超过 8（默认 2 = 144 dpi；A4 页为 1190 × 1684 px）：合成图的尺寸，也是 `--ui` 页面图的尺寸 |
| `--grid` | 仅合成图模式：叠加浅色坐标网格（按 pt 标注）和矩形轮廓 |
| `--ui` | 交互模式，代替合成图；不能与 `-o/--output`、`--grid` 同用 |
| `--host ADDR` | 仅 `--ui`：页面服务监听的地址（默认 `127.0.0.1`）。绑定其他地址时 URL 带本次运行随机生成的 token，无 token 的请求一律拒绝 |
| `--port N` | 仅 `--ui`：TCP 端口，0–65535（默认 0：由操作系统选一个空闲端口） |
| `--timeout SECONDS` | 仅 `--ui`：等待这么多秒后以 `PREVIEW_TIMEOUT` 放弃（> 0；默认一直等） |
| `--no-open` | 仅 `--ui`：不打开浏览器，只打印 URL |

`--json` 成功输出，合成图模式：

```json
{"ok": true, "command": "preview", "input": "/abs/in.pdf", "page": 2, "pageCount": 3, "output": "/abs/preview.png",
 "imageWidth": 1190, "imageHeight": 1684, "pageWidth": 595.0, "pageHeight": 842.0,
 "x": 100.0, "y": 100.0, "width": 200.0, "height": 100.0, "scale": 2.0, "grid": true}
```

`pageWidth`/`pageHeight` 是页面可见尺寸（pt），`imageWidth`/`imageHeight` 是 PNG 的像素尺寸（页面尺寸 × `scale`），`x`/`y`/`width`/`height` 是矩形（pt）：与 `sign` 收到的值相同。

`--json` 成功输出，交互模式（确认之后）：

```json
{"ok": true, "command": "preview", "input": "/abs/in.pdf", "page": 3, "pageCount": 3,
 "x": 120.5, "y": 240.0, "width": 150.0, "height": 60.0}
```

非 `--json` 时交互模式把位置输出为一行参数，可直接粘在 `penyaku sign INPUT --image PATH` 之后：

```text
--page 3 --x 120.5 --y 240 --width 150 --height 60
```

无桌面的 Agent：运行 `penyaku preview … --ui --no-open --timeout 600 --json`，把 stderr 里的 URL 转给人（或用浏览器工具打开），对方确认后从 stdout 读 JSON。

页面服务只提供四样东西——页面、页面图、签名图、确认/取消接口——其余一律 404，没有目录浏览。页面是一份自包含的 HTML 文档，其 Content-Security-Policy 不允许任何外部资源和网络请求。默认只绑定 `127.0.0.1`，`Host` 头既不是回环名也不是实际绑定地址的请求被拒绝（例如 `--host 127.0.0.2` 时只接受 `127.0.0.2` 和回环名）。绑定其他 `--host` 时，每个 URL 都带本次运行随机生成的 token（192 位），无 token 的请求一律拒绝。

#### 从预览到签署

```sh
penyaku preview contract.pdf --image ./sig/张伟-chinese-running-*.png \
    --page 3 --x 120.5 --y 240 --width 150 --height 60 --grid
penyaku preview contract.pdf --image ./sig/张伟-chinese-running-*.png --page 3 --ui
penyaku sign contract.pdf --image ./sig/张伟-chinese-running-*.png \
    --page 3 --x 120.5 --y 240 --width 150 --height 60
```

1. 给 Agent 的合成图，用来核对（或调整）坐标。
2. 给人的本地页面，用来摆放签名图；它输出 `--page 3 --x 120.5 --y 240 --width 150 --height 60`。
3. 用与预览完全相同的参数签署。

## 输出、JSON 与退出码

### stdout 与 stderr

- **stdout** 只有结果。`--json` 模式：恰好一个 JSON 对象，成功与失败皆然。非 `--json`：失败时为空；成功时是输出文件的绝对路径，`sign`、`convert` 和 `preview` 的合成图各一行，`generate` 每张图一行，`preview --ui` 则是一行 `sign` 参数，便于 `out=$(penyaku sign …)`。
- **stderr**：人类可读状态/警告/错误（含交互提示）。成功的 `--json` 运行下 stderr 为空，只有 `generate` 的回退字体警告和 `preview --ui` 的 URL 行例外（页面服务开始监听就打印，便于 Agent 转给人）。
- 非 `--json` 失败时 stderr 输出 `penyaku <command>: error: <message>`，用法错误再跟一行 `(run "penyaku <command> --help" for usage)`；命令尚未确定时（无参数或未知命令）输出 `penyaku: error: <message>` 再跟一行 `(run "penyaku --help" for usage)`。内部错误绝不输出 traceback。

### JSON

每次运行一个对象，单行；非 ASCII 字符（例如中文姓名）原样输出，不做 `\u` 转义。

成功对象的键：

| 命令 | 键 |
|---|---|
| `sign` | `ok`、`command`、`input`、`output`、`signatureKind`、`visible`、`page`、`pageCount` |
| `convert` | `ok`、`command`、`input`、`output`、`pages` |
| `generate` | `ok`、`command`、`text`、`style`、`seed`、`count`、`images` |
| `generate --list-styles` | `ok`、`command`、`styles` |
| `preview` | `ok`、`command`、`input`、`page`、`pageCount`、`output`、`imageWidth`、`imageHeight`、`pageWidth`、`pageHeight`、`x`、`y`、`width`、`height`、`scale`、`grid` |
| `preview --ui` | `ok`、`command`、`input`、`page`、`pageCount`、`x`、`y`、`width`、`height` |

`images` 的每个元素有 `path`、`style`、`seed`、`width`、`height`、`missingGlyphs`、`fallbackFonts`、`usedFonts`；`styles` 的每个元素有 `id`、`name`、`description`、`category`、`scripts`、`fonts`。

`--json` 失败：

```json
{"ok": false, "command": "sign", "error": {"code": "PAGE_OUT_OF_RANGE", "category": "usage", "message": "page 4 does not exist: the document has 3 page(s)"}}
```

解析阶段就失败时 `command` 为 `null`。人类可读错误同时写到 stderr。

### 退出码与稳定错误码

| 退出码 | 含义 | category | 稳定错误码 |
|---|---|---|---|
| `0` | 成功 | — | — |
| `2` | 用法错误：参数组合、不支持格式、页码/坐标越界、输出等于输入或签名图、文本/缩放/超时不合法 | `usage` | `USAGE_ERROR` `INVALID_SIGNATURE_REQUEST` `INVALID_PLACEMENT` `PAGE_OUT_OF_RANGE` `PLACEMENT_OUT_OF_BOUNDS` `OUTPUT_EQUALS_INPUT` `UNSUPPORTED_FORMAT` `INVALID_TIMEOUT` `INVALID_SCALE` `EMPTY_TEXT` `TEXT_TOO_LONG` `UNSUPPORTED_CHARACTER` `MISSING_GLYPH` `UNKNOWN_STYLE` `INVALID_COUNT` `INVALID_SEED` `INVALID_SIZE` `INVALID_PADDING` `INVALID_COLOR` `INVALID_FONT` |
| `3` | 输入不存在或不可读；输出路径不可写 | `input` | `INPUT_NOT_FOUND` `INPUT_UNREADABLE` `OUTPUT_UNWRITABLE` |
| `4` | 转换失败 | `conversion` | `CONVERSION_ENGINE_NOT_FOUND` `CONVERSION_TIMEOUT` `CONVERSION_FAILED` |
| `5` | 签署或预览失败：加密/损坏的 PDF、无效图片、证书或口令问题、页面无法渲染、预览页面无法提供服务、预览等待超时 | `signing` | `ENCRYPTED_PDF_UNSUPPORTED` `INVALID_PDF` `INVALID_IMAGE` `PASSPHRASE_MISSING` `CREDENTIALS_ERROR` `SIGNING_FAILED` `PREVIEW_FAILED` `PREVIEW_TIMEOUT` |
| `1` | 未预期内部错误（不输出 traceback） | `internal` | `INTERNAL_ERROR` |
| `130` | 被中断：Ctrl-C（不输出任何内容），或在 `preview --ui` 页面上点取消（报告 `PREVIEW_CANCELLED`） | `signing` | `PREVIEW_CANCELLED` |

JSON 失败对象的 `category` 即第三列：`usage` / `input` / `conversion` / `signing` / `internal`。被 Ctrl-C 中断时退出码为 `130`，且不输出任何内容；在 `preview --ui` 页面上点取消同样退出 `130`，并报告 `PREVIEW_CANCELLED`。

## 已知局限

- 不支持加密 PDF：检测到 `/Encrypt` 即报 `ENCRYPTED_PDF_UNSUPPORTED`，不尝试打开。
- 无 TSA 时间戳、无 PAdES-LT/LTA、无证书吊销检查（`--pades` 仅切换子过滤）。
- `convert` 每次只处理一个文件；无批量、无 server。唯一的 UI 是 `preview --ui` 的一次性本地页面：只在一页上摆放一张图，从不签名。
- `preview` 只预览图片签名；证书签名的外观就是 `--image` 给的图片，落点方式相同，因此没有单独的预览。
- 图片按矩形拉伸，不保持纵横比；可见证书签署必须提供图片（没有默认签名外观）。
- 签名图是字体 + 扰动的手写风格渲染，不是笔迹合成/AI 生成；每个候选只有一行文字。
- **依赖许可唯一例外**：PyHanko 的硬依赖链带入了 `certifi`（MPL-2.0，未修改的根证书包，文件级弱 copyleft，不传染本项目代码）。本交付保留 PyHanko 并把它登记为唯一非宽松许可项，owner 已确认接受该例外（2026-12-20）；若日后不再接受，只能更换签名库（或维护去掉 certifi 的分支）。许可证全文与版权声明见 [THIRD_PARTY_LICENSES.md](https://github.com/penyaku/penyaku/blob/main/THIRD_PARTY_LICENSES.md)「已知例外」与「附录 A」。
- 转换保真度取决于本机 LibreOffice 与字体；旧版 `.doc`/`.xls`/`.ppt` 尤其如此。

## 文档

- **教程**（英文，命令可直接复制运行）：[docs 索引](https://github.com/penyaku/penyaku/blob/main/docs/README.md) 列出全部教程——[Getting started](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/getting-started.md)、[Signing PDFs](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/signing.md)、[Converting documents](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/converting.md)、[Generating artwork](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/generating-artwork.md)、[Previewing a placement](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/previewing-placement.md)、[Running the MCP server](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/mcp-server.md)、[Scripting and CI](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/scripting-and-ci.md)、[Troubleshooting and FAQ](https://github.com/penyaku/penyaku/blob/main/docs/tutorials/troubleshooting.md)。
- 设计：[docs/architecture.md](https://github.com/penyaku/penyaku/blob/main/docs/architecture.md) 与[决策记录](https://github.com/penyaku/penyaku/blob/main/docs/adr/0010-mcp-server.md)（索引：[docs/README.md](https://github.com/penyaku/penyaku/blob/main/docs/README.md)）。

## 开发与测试

> 两份 README 一起维护：命令面（选项、帮助文本、输出、退出码）有变化时，同时修改 `README.md` 与 `README_ZH.md`。`tests/gateway/cli/test_readme_consistency.py` 会把这里记录的命令输出与真实 CLI 逐字核对。

```sh
make verify
make test
make fixtures
make build
```

- `make verify`：`uv sync --locked` + `pytest` + `uv build`。
- `make test`：只跑测试；`PYTEST_ARGS="-k sign"` 缩小范围。
- `make fixtures`：重新生成 `tests/fixtures`（需要 `soffice`）。
- `make build`：wheel + sdist 到 `dist/`。

- 分层与限界上下文见 [docs/architecture.md](https://github.com/penyaku/penyaku/blob/main/docs/architecture.md)。决策记录在 [docs/adr/](https://github.com/penyaku/penyaku/blob/main/docs/adr/)：[0001 语言与技术栈](https://github.com/penyaku/penyaku/blob/main/docs/adr/0001-language-and-stack.md)、[0002 PDF 签署库](https://github.com/penyaku/penyaku/blob/main/docs/adr/0002-pdf-signing-library.md)、[0003 LibreOffice 转换适配器](https://github.com/penyaku/penyaku/blob/main/docs/adr/0003-libreoffice-conversion-adapter.md)、[0004 坐标系](https://github.com/penyaku/penyaku/blob/main/docs/adr/0004-coordinate-system.md)、[0005 依赖许可](https://github.com/penyaku/penyaku/blob/main/docs/adr/0005-dependency-licenses.md)、[0006 签名图生成](https://github.com/penyaku/penyaku/blob/main/docs/adr/0006-signature-artwork-generation.md)、[0007 随包字体与许可](https://github.com/penyaku/penyaku/blob/main/docs/adr/0007-fonts-and-licenses.md)、[0008 PDF 页面渲染](https://github.com/penyaku/penyaku/blob/main/docs/adr/0008-pdf-page-rendering.md)。
- 测试在根目录 `tests/`，目录镜像 `src/penyaku`；`tests/fakes/` 是按规范分类的测试替身（Fake / Spy / Stub）；`tests/e2e/` 通过子进程跑真实 CLI、PyHanko、PDFium、LibreOffice，并用 poppler（`pdfsig`/`pdfinfo`/`pdftotext`/`pdftoppm`/`pdfimages`）与 `openssl cms -verify` 做独立校验。缺少平台工具时对应用例 skip，本机全部真实执行。
- 夹具说明见 [tests/fixtures/README.md](https://github.com/penyaku/penyaku/blob/main/tests/fixtures/README.md)（所有证书/口令均为 TEST ONLY）。
- 依赖许可审计由 `tests/test_dependency_licenses.py` 守护；依赖规则（domain 只 import 标准库等）由 `tests/domain/test_architecture_rules.py` 守护。两份 README 由 `tests/gateway/cli/test_readme_consistency.py` 与真实 CLI 核对。

## 依赖许可表

| 直接依赖 | 版本 | 许可 | 用途 |
|---|---|---|---|
| pyhanko | 0.38.x | MIT | PDF 签署（PKCS#7 detached / PAdES）、增量更新 |
| pypdf | 6.x | BSD-3-Clause | 读取页数/页面几何/加密检测 |
| pillow | 12.x | MIT-CMU | PNG/JPEG 解码、签名图渲染 |
| fonttools | 4.x | MIT | 字体 cmap 字形覆盖检查 |
| pypdfium2 | 5.x | Apache-2.0 OR BSD-3-Clause（内置 PDFium：BSD-3-Clause） | `preview` 的页面渲染 |

传递依赖（asn1crypto、cryptography、lxml、aiohttp 等）全部为宽松许可（MIT、Apache-2.0、BSD-3-Clause、PSF-2.0、MIT-0）；pypdfium2 没有自己的依赖，其 glibc Linux、macOS、Windows 的 wheel 只内置 PDFium 一个二进制，musl Linux 的 wheel 另外随附 GCC 运行时库（GPL-3.0 附带 GCC Runtime Library Exception，即 GCC 编译程序的通用条款），见 [ADR 0008](https://github.com/penyaku/penyaku/blob/main/docs/adr/0008-pdf-page-rendering.md)；**唯一非宽松许可项是 `certifi`（MPL-2.0）**：`pyhanko-certvalidator` 的强制传递依赖，未修改的根证书包，文件级弱 copyleft，不传染本项目代码。本交付保留 PyHanko 并登记该例外，owner 已确认接受（2026-12-20）；若日后不再接受，只能更换签名库（或维护去掉 certifi 的分支）（见 [THIRD_PARTY_LICENSES.md](https://github.com/penyaku/penyaku/blob/main/THIRD_PARTY_LICENSES.md)「已知例外」与「附录 A」的许可证全文）。完整审计表（运行时 + 开发期 + 字体）也在该文件。

**LibreOffice 是外部进程，不是依赖。** `convert` 通过子进程调用用户机器上已安装的 LibreOffice 可执行文件：既不随 Penyaku 分发，也不链接进 Penyaku，因此 LibreOffice 自身的 MPL-2.0 许可不对本项目产生义务。owner 已确认对以子进程调用 LibreOffice 无异议（2026-12-20）。

## 常见问题

**Penyaku 需要账号、常驻服务或联网吗？**
不需要。纯本地离线运行，无网络请求，也没有常驻服务——每条命令就是一个进程。只有 `convert` 需要外部程序（LibreOffice，`soffice`）；`preview --ui` 的页面只由 `127.0.0.1` 提供，不从外部加载任何东西。

**AI Agent 能绕过人直接签署吗？**
可见落点不能：走 MCP 时必须先由 `preview` 把合成图给人看，`sign` 需要为这次预览铸造的一次性确认 token。不可见证书签名（`--invisible`）在本版本不在门禁范围内——这是 v1 的明确范围决定（见 [ADR 0010](https://github.com/penyaku/penyaku/blob/main/docs/adr/0010-mcp-server.md)）。

**Penyaku 上 PyPI 了吗？**
上了：[pypi.org/project/penyaku](https://pypi.org/project/penyaku/)——用 `uvx penyaku …`（免安装）或 `pip install penyaku` 安装；源码检出（`uv sync --locked`，然后 `uv run penyaku …`）也可以，那是开发者路径。

**支持哪些格式？**
`sign` 与 `preview` 处理 PDF；`convert` 把 `.docx .xlsx .pptx .doc .xls .ppt` 转成 PDF；签名图为 PNG（支持透明）或 JPEG；`generate` 绘制 1–40 个字符的文本。

**生成的签名是 AI 笔迹合成吗？**
不是。它是内置 SIL-OFL 字体加 seed 扰动的手写风格渲染——同一文本、风格与 `--seed` 永远得到逐字节相同的 PNG。
