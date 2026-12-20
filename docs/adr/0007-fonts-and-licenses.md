# ADR 0007: Bundled fonts and licences

- Status: adopted (2026-12-20)

## Decision

Six SIL OFL 1.1 fonts (free for commercial use) are distributed with the package under `src/penyaku/assets/fonts/<family>/`, each directory carrying that font's `OFL.txt`; hatchling packs every file under the `penyaku` package directory into the wheel (`tests/e2e/test_generate_e2e.py::test_wheel_contains_the_font_assets` checks the wheel contents). The font files are taken unmodified from the `ofl/` directory of the Google Fonts repository, without subsetting or other changes.

| Font | File | Size | Used for | Coverage |
|---|---|---|---|---|
| Zhi Mang Xing (志莽行书) | `ZhiMangXing-Regular.ttf` | 4.06 MB | `chinese-running` CJK; `english-calligraphy` CJK | all 6763 GB2312 hanzi, ASCII 95/95, common Chinese punctuation 23/24 |
| Long Cang (龙藏体) | `LongCang-Regular.ttf` | 5.16 MB | `chinese-freehand` CJK; `english-cursive`/`casual-scrawl` CJK | same as above |
| Great Vibes | `GreatVibes-Regular.ttf` | 0.46 MB | `english-calligraphy` Latin | ASCII, Latin Extended |
| Dancing Script (variable weight) | `DancingScript[wght].ttf` | 0.13 MB | `english-cursive` Latin; `chinese-running` Latin | ASCII, Latin Extended |
| Caveat (variable weight) | `Caveat[wght].ttf` | 0.40 MB | `chinese-freehand`/`casual-scrawl` Latin | ASCII, Latin Extended |
| ZCOOL XiaoWei (站酷小薇) | `ZCOOLXiaoWei-Regular.ttf` | 6.31 MB | `business-clean` Chinese and English; final fallback for every style | all of GB2312, ASCII, common Chinese punctuation |

About 16.5 MB in total, below the 30 MB limit; inside the wheel the fonts compress to about half.

## Why these six

- The fonts suggested by the task brief, Zhi Mang Xing / Long Cang + Great Vibes / Dancing Script / Caveat, cover five kinds — Chinese running script, casual Chinese, English calligraphy, English cursive and casual English — and all are OFL fonts directly available under Google Fonts `ofl/`.
- The clean business style needs one font that provides clean Chinese and Latin glyphs at the same time: the `Noto Sans SC` variable font (17.8 MB) would push the total close to 28 MB; `ZCOOL XiaoWei` (also listed in the task brief, 6.3 MB) covers all of GB2312 and brings ASCII, and at the same time serves as the final fallback font for every style, which keeps the total better under control. Pillow was measured to load it and render it clearly.
- The variable fonts are used at their default instance (Regular), which Pillow's `ImageFont.truetype` supports directly; fontTools reads the cmap of both variable fonts and TTC files (`fontNumber=0`).

## Size and installation

- The fonts are the main source of the wheel size; they are not subsetted, to avoid the modification/renaming issues under the OFL and to guarantee GB2312-level coverage.
- `importlib.resources.files("penyaku.assets")` locates the fonts and is compatible with zip installs; `font_library.BUNDLED_FONTS` is the single source of the font list, from which the README style table, `--list-styles`, `THIRD_PARTY_LICENSES.md` and the tests are derived or against which they are validated.

## Licence registration

The source URL, the licence (SPDX `OFL-1.1`) and the copyright notice of every font are in `THIRD_PARTY_LICENSES.md` §3. The OFL of Dancing Script declares a Reserved Font Name; this project redistributes it unmodified, does not modify it and does not sell it on its own, complying with OFL 1.1.

## Alternatives and exclusions

- `Noto Sans SC`: too large (17.8 MB) for the limited benefit as a fallback font.
- `LXGW WenKai`, `Inter`: the paths in the Google Fonts repository were not stable (404 during this probe); not adopted.
- Make Me a Hanzi / Arphic: not permissively licensed, and the task brief asks not to introduce it on our own initiative; not used.
- Any font with an unclear licence is not brought in at all.
