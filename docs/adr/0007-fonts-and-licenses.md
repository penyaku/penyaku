# ADR 0007：随包字体与许可

- 状态：已采纳（2026-12-20）

## 决策

随包分发 6 个 SIL OFL 1.1 字体（可商用），放在 `src/penyaku/assets/fonts/<family>/`，每个目录附该字体的 `OFL.txt`；hatchling 把 `penyaku` 包目录下所有文件打进 wheel（`tests/e2e/test_generate_e2e.py::test_wheel_contains_the_font_assets` 检查 wheel 内容）。字体文件原样取自 Google Fonts 仓库 `ofl/` 目录，未做子集化或修改。

| 字体 | 文件 | 大小 | 用途 | 覆盖 |
|---|---|---|---|---|
| Zhi Mang Xing（志莽行书） | `ZhiMangXing-Regular.ttf` | 4.06 MB | `chinese-running` CJK；`english-calligraphy` CJK | GB2312 全部 6763 汉字、ASCII 95/95、常用中文标点 23/24 |
| Long Cang（龙藏体） | `LongCang-Regular.ttf` | 5.16 MB | `chinese-freehand` CJK；`english-cursive`/`casual-scrawl` CJK | 同上 |
| Great Vibes | `GreatVibes-Regular.ttf` | 0.46 MB | `english-calligraphy` 拉丁 | ASCII、拉丁扩展 |
| Dancing Script（可变字重） | `DancingScript[wght].ttf` | 0.13 MB | `english-cursive` 拉丁；`chinese-running` 拉丁 | ASCII、拉丁扩展 |
| Caveat（可变字重） | `Caveat[wght].ttf` | 0.40 MB | `chinese-freehand`/`casual-scrawl` 拉丁 | ASCII、拉丁扩展 |
| ZCOOL XiaoWei（站酷小薇） | `ZCOOLXiaoWei-Regular.ttf` | 6.31 MB | `business-clean` 中英；全风格最终回退 | GB2312 全部、ASCII、常用中文标点 |

合计约 16.5 MB，低于 30 MB 上限；wheel 中字体约压缩一半。

## 为什么是这六个

- 任务书建议的志莽行书/龙藏体 + Great Vibes/Dancing Script/Caveat 覆盖中文行书、中文随性、英文花体、英文连笔、英文随性五类，且都是 Google Fonts `ofl/` 下可直接获取的 OFL 字体。
- 简约商务需要在同一字体内同时给出干净的中英字形：`Noto Sans SC` 可变字体 17.8 MB 会让总量接近 28 MB；`ZCOOL XiaoWei`（任务书亦列出）6.3 MB 覆盖 GB2312 全集并带 ASCII，同时充当全风格最终回退字体，总量更可控。实测 Pillow 可正常加载，渲染清晰。
- 可变字体按默认实例（Regular）使用，Pillow `ImageFont.truetype` 直接支持；fontTools 对可变字体与 TTC（`fontNumber=0`）均可读 cmap。

## 体积与安装

- 字体是 wheel 体积的主要来源；不做子集化以避免 OFL 下的修改/重命名问题，也保证 GB2312 级覆盖。
- `importlib.resources.files("penyaku.assets")` 定位字体，兼容 zip 安装；`font_library.BUNDLED_FONTS` 是唯一的字体清单来源，README 风格表、`--list-styles`、`THIRD_PARTY_LICENSES.md` 与测试都从它派生或校验。

## 许可登记

每个字体的来源 URL、许可证（SPDX `OFL-1.1`）、版权声明见 `THIRD_PARTY_LICENSES.md` §3。Dancing Script 的 OFL 声明了 Reserved Font Name，本项目原样再分发、不修改、不单独售卖，符合 OFL 1.1。

## 备选与排除

- `Noto Sans SC`：体积过大（17.8 MB），作为回退字体收益有限。
- `LXGW WenKai`、`Inter`：Google Fonts 仓库路径不稳定（本次探测 404），未采用。
- Make Me a Hanzi / Arphic：许可非宽松且任务书要求不要擅自引入，未使用。
- 任何授权不明的字体一律不带入。
