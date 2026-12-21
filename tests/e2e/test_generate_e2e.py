"""End-to-end artwork generation (D1-D8): real renderer, determinism, fonts, fallbacks, and the generate→sign chain."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from penyaku.domain.artwork.model.artwork_style import ARTWORK_STYLES
from penyaku.domain.artwork.model.artwork_text import ArtworkText
from tests.conftest import pdf_pages, pdf_text, render_page
from tests.support.pixels import (
    composite_over_white,
    count_pixels,
    ink_bbox,
    pixel_difference,
    pixels,
    region_is_color,
)

pytestmark = pytest.mark.e2e

STYLE_IDS = [style.id for style in ARTWORK_STYLES]
TEXTS = {"zh": "张伟", "en": "Zhang San", "mixed": "张伟 Zhang", "digits": "20241105"}
INK = (17, 17, 17)
WHITE = (255, 255, 255)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> Image.Image:
    with Image.open(path) as image:
        image.load()
        return image


def images_of(result) -> list[Path]:
    return [Path(image["path"]) for image in json.loads(result.stdout)["images"]]


# --- D1/D7: every style renders every kind of text into a valid transparent picture ------------------


@pytest.mark.parametrize("style_id", STYLE_IDS)
@pytest.mark.parametrize("kind", ["zh", "en", "mixed", "digits"])
def test_every_style_draws_every_kind_of_text(run_cli, tmp_path, style_id, kind):
    result = run_cli("generate", TEXTS[kind], "--style", style_id, "--seed", 11, "--out-dir", tmp_path, "--json")
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert (document["ok"], document["command"], document["style"], document["seed"], document["count"]) == (True, "generate", style_id, 11, 1)
    (image_record,) = document["images"]
    assert image_record["missingGlyphs"] == [] and image_record["fallbackFonts"] == []
    style = next(style for style in ARTWORK_STYLES if style.id == style_id)
    assert image_record["usedFonts"] and set(image_record["usedFonts"]) <= set(style.fonts)
    path = Path(image_record["path"])
    slug = ArtworkText.from_user_input(TEXTS[kind]).slug
    assert path.parent == tmp_path and path.name == f"{slug}-{style_id}-{image_record['seed']}.png"
    picture = load(path)
    assert picture.mode == "RGBA"
    assert (picture.width, picture.height) == (image_record["width"], image_record["height"])
    assert picture.width == 600
    alpha = picture.getchannel("A")
    lowest, highest = alpha.getextrema()
    assert lowest == 0 and highest >= 150                # transparent paper, clearly visible ink
    assert count_pixels(alpha, (0, 0, 0)) > 0 and count_pixels(alpha, (255, 255, 255), tolerance=127) > 0
    # Every inked pixel carries exactly the requested colour; only its density varies.
    assert all(pixel[:3] == INK for pixel in pixels(picture) if pixel[3] > 0)
    assert ink_bbox(composite_over_white(picture)) is not None


def test_default_style_resolves_by_script_and_reports_it(run_cli, tmp_path):
    for text, expected in (("张伟", "chinese-running"), ("张伟 Zhang", "chinese-running"), ("Zhang San", "english-calligraphy"), ("2024", "english-calligraphy")):
        result = run_cli("generate", text, "--seed", 1, "--out-dir", tmp_path, "--json")
        assert result.exit_code == 0, result.stderr
        assert json.loads(result.stdout)["style"] == expected


# --- D1: colours, background, size, padding ---------------------------------------------------------------


def test_background_colour_makes_an_opaque_picture_and_ink_colour_is_applied(run_cli, tmp_path):
    result = run_cli("generate", "张伟", "--seed", 5, "--out-dir", tmp_path, "--ink", "#1a2b3c", "--background", "#ffeedd", "--json")
    assert result.exit_code == 0, result.stderr
    picture = load(images_of(result)[0])
    assert picture.mode == "RGBA"
    assert picture.getchannel("A").getextrema() == (255, 255)
    assert picture.getpixel((0, 0)) == (255, 238, 221, 255)
    assert count_pixels(picture, (255, 238, 221)) > 0
    over = composite_over_white(picture)
    # Ink pixels are darkened #1a2b3c over the background; sample the darkest pixel.
    darkest = min(pixels(over), key=sum)
    assert sum(darkest) < 200


def test_short_hex_and_alpha_forms(run_cli, tmp_path):
    result = run_cli("generate", "Zhang", "--seed", 5, "--out-dir", tmp_path, "--ink", "#f00", "--background", "#00ff0080", "--json")
    assert result.exit_code == 0, result.stderr
    picture = load(images_of(result)[0])
    reds = [pixel for pixel in pixels(picture) if pixel[0] > 200 and pixel[1] < 80 and pixel[2] < 80]
    assert reds


def test_width_height_and_padding_controls(run_cli, tmp_path):
    result = run_cli("generate", "Zhang San", "--seed", 3, "--out-dir", tmp_path, "--width", "300", "--json")
    assert result.exit_code == 0, result.stderr
    assert load(images_of(result)[0]).size[0] == 300
    result = run_cli("generate", "Zhang San", "--seed", 3, "--out-dir", tmp_path, "--height", "80", "--json")
    picture = load(images_of(result)[0])
    assert picture.size[1] == 80
    result = run_cli("generate", "Zhang San", "--seed", 3, "--out-dir", tmp_path, "--width", "300", "--height", "80", "--json")
    picture = load(images_of(result)[0])
    assert picture.size[0] <= 300 and picture.size[1] <= 80 and (picture.size[0] == 300 or picture.size[1] == 80)
    result = run_cli("generate", "张伟", "--seed", 3, "--out-dir", tmp_path, "--padding", "0", "--json")
    picture = load(images_of(result)[0])
    assert picture.getchannel("A").getbbox() == (0, 0, picture.width, picture.height)


# --- D2: count and seeds ------------------------------------------------------------------------------------


def test_count_produces_distinct_candidates_with_derived_seeds(run_cli, tmp_path):
    result = run_cli("generate", "张伟", "--count", "3", "--seed", "77", "--out-dir", tmp_path, "--json")
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert document["seed"] == 77 and document["count"] == 3
    paths = images_of(result)
    assert len(set(paths)) == 3 and all(path.is_file() for path in paths)
    seeds = [image["seed"] for image in document["images"]]
    assert len(set(seeds)) == 3 and all(seed != 77 for seed in seeds)
    assert len({sha256(path) for path in paths}) == 3


def test_human_mode_prints_one_path_per_line(run_cli, tmp_path):
    result = run_cli("generate", "Zhang San", "--count", "2", "--seed", "4", "--out-dir", tmp_path)
    assert result.exit_code == 0, result.stderr
    lines = result.stdout.splitlines()
    assert len(lines) == 2 and all(Path(line).is_file() for line in lines)
    assert "base seed 4" in result.stderr


@pytest.mark.parametrize("arguments", [["--count", "0"], ["--count", "21"], ["--seed", "-1"], ["--seed", "2147483648"], ["--width", "10"], ["--width", "5000"], ["--height", "abc"], ["--padding", "-3"], ["--padding", "2000"], ["--ink", "purple"], ["--background", "#12"]])
def test_option_ranges_are_enforced(run_cli, arguments):
    result = run_cli("generate", "张伟", *arguments, "--json")
    assert result.exit_code == 2, arguments
    document = json.loads(result.stdout)
    assert document["error"]["category"] == "usage"
    assert document["error"]["code"] in {"INVALID_COUNT", "INVALID_SEED", "INVALID_SIZE", "INVALID_PADDING", "INVALID_COLOR", "USAGE_ERROR"}


def test_text_validation_rules(run_cli, tmp_path):
    cases = [
        ("", "EMPTY_TEXT"),
        ("   ", "EMPTY_TEXT"),
        ("a" * 41, "TEXT_TOO_LONG"),
        ("张伟\nZhang", "UNSUPPORTED_CHARACTER"),
        ("张\t伟", "UNSUPPORTED_CHARACTER"),
        ("hi 😀", "UNSUPPORTED_CHARACTER"),
        ("龘龗", "MISSING_GLYPH"),
    ]
    for text, code in cases:
        result = run_cli("generate", text, "--out-dir", tmp_path, "--json")
        assert result.exit_code == 2, (text, result.stderr)
        document = json.loads(result.stdout)
        assert document["error"]["code"] == code, (text, document)
    assert list(tmp_path.iterdir()) == []


def test_unknown_style_and_missing_text(run_cli, tmp_path):
    result = run_cli("generate", "张伟", "--style", "fancy", "--json")
    assert result.exit_code == 2 and json.loads(result.stdout)["error"]["code"] == "UNKNOWN_STYLE"
    result = run_cli("generate", "--json")
    assert result.exit_code == 2 and json.loads(result.stdout)["error"]["code"] == "USAGE_ERROR"


def test_list_styles_human_and_json(run_cli):
    human = run_cli("generate", "--list-styles")
    assert human.exit_code == 0 and human.stderr == ""
    for style in ARTWORK_STYLES:
        assert style.id in human.stdout and style.name in human.stdout and style.description in human.stdout
    machine = run_cli("generate", "--list-styles", "--json")
    document = json.loads(machine.stdout)
    assert document["ok"] is True and document["command"] == "generate"
    assert [style["id"] for style in document["styles"]] == STYLE_IDS
    assert {style["category"] for style in document["styles"]} >= {"handwriting", "calligraphy", "business", "casual"}


# --- D4: determinism -----------------------------------------------------------------------------------------


def test_same_seed_gives_byte_identical_pngs_across_processes_and_hash_seeds(run_cli, tmp_path):
    first = run_cli("generate", "张伟 Zhang", "--style", "chinese-running", "--seed", "12345", "--out-dir", tmp_path, "--json", env={"PYTHONHASHSEED": "0"})
    second = run_cli("generate", "张伟 Zhang", "--style", "chinese-running", "--seed", "12345", "--out-dir", tmp_path, "--json", env={"PYTHONHASHSEED": "31337"})
    assert first.exit_code == 0 and second.exit_code == 0
    assert sha256(images_of(first)[0]) == sha256(images_of(second)[0])


def test_random_seed_is_reported_and_reproduces_the_picture(run_cli, tmp_path):
    first = run_cli("generate", "Zhang San", "--out-dir", tmp_path, "--json")
    assert first.exit_code == 0, first.stderr
    seed = json.loads(first.stdout)["seed"]
    assert isinstance(seed, int)
    second = run_cli("generate", "Zhang San", "--seed", str(seed), "--out-dir", tmp_path, "--json")
    assert sha256(images_of(first)[0]) == sha256(images_of(second)[0])
    more = {json.loads(run_cli("generate", "Zhang San", "--out-dir", tmp_path, "--json").stdout)["seed"] for _ in range(3)}
    assert len(more | {seed}) >= 2


def test_png_has_no_time_or_random_metadata(run_cli, tmp_path):
    path = images_of(run_cli("generate", "张伟", "--seed", "1", "--out-dir", tmp_path, "--json"))[0]
    chunks = _png_chunks(path.read_bytes())
    assert not {"tIME", "tEXt", "iTXt", "zTXt"} & chunks


def _png_chunks(data: bytes) -> set[str]:
    chunks = set()
    offset = 8
    while offset < len(data):
        length = int.from_bytes(data[offset : offset + 4], "big")
        chunks.add(data[offset + 4 : offset + 8].decode("latin-1"))
        offset += 12 + length
    return chunks


# --- D3: seeds visibly differ ---------------------------------------------------------------------------------


@pytest.mark.parametrize("style_id", STYLE_IDS)
def test_different_seeds_produce_visibly_different_pictures(run_cli, tmp_path, style_id):
    outputs = []
    for seed in (1, 2, 3):
        outputs.append(images_of(run_cli("generate", "张伟 Wei", "--style", style_id, "--seed", str(seed), "--out-dir", tmp_path, "--json"))[0])
    assert len({sha256(path) for path in outputs}) == 3
    pictures = [composite_over_white(load(path)) for path in outputs]
    boxes = [ink_bbox(picture) for picture in pictures]
    # Every seed changes the picture measurably: ink coverage and/or ink bounding box differ,
    # and equal-sized outputs differ pixel by pixel.
    coverage = [sum(1 for (value,) in pixels(picture.convert("L")) if value < 128) for picture in pictures]
    for i in range(3):
        for j in range(i + 1, 3):
            differs = coverage[i] != coverage[j] or boxes[i] != boxes[j]
            if pictures[i].size == pictures[j].size:
                differs = differs or pixel_difference(pictures[i], pictures[j]) > 0
            assert differs, (i, j, coverage, boxes)


# --- D5: user fonts, fallback and missing glyphs -----------------------------------------------------------------


def _user_font() -> Path:
    """A system font without CJK glyphs (DejaVu Sans when present)."""
    dejavu = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if dejavu.is_file():
        return dejavu
    pytest.skip("DejaVu Sans is not installed; the --font fallback test needs a Latin-only font")


def test_user_font_falls_back_for_missing_glyphs_and_reports_them(run_cli, tmp_path):
    font = _user_font()
    result = run_cli("generate", "张伟 Zhang", "--style", "business-clean", "--font", font, "--seed", "2", "--out-dir", tmp_path, "--json")
    assert result.exit_code == 0, result.stderr
    (image,) = json.loads(result.stdout)["images"]
    assert "张" in image["missingGlyphs"] and "伟" in image["missingGlyphs"]
    assert image["fallbackFonts"] == ["ZCOOL XiaoWei"]
    assert "ZCOOL XiaoWei" in image["usedFonts"] and "DejaVu Sans" in image["usedFonts"]
    assert "warning" in result.stderr and "张" in result.stderr
    assert ink_bbox(composite_over_white(load(Path(image["path"])))) is not None


def test_missing_user_font_is_an_input_error_and_invalid_font_is_a_usage_error(run_cli, tmp_path):
    result = run_cli("generate", "张伟", "--font", tmp_path / "missing.ttf", "--out-dir", tmp_path, "--json")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "INPUT_NOT_FOUND"
    broken = tmp_path / "broken.ttf"
    broken.write_bytes(b"not a font")
    result = run_cli("generate", "张伟", "--font", broken, "--out-dir", tmp_path, "--json")
    assert result.exit_code == 2 and json.loads(result.stdout)["error"]["code"] == "INVALID_FONT"


def test_output_directory_errors_are_input_errors(run_cli, tmp_path):
    result = run_cli("generate", "张伟", "--out-dir", tmp_path / "missing-dir", "--json")
    assert result.exit_code == 3 and json.loads(result.stdout)["error"]["code"] == "OUTPUT_UNWRITABLE"
    assert "output directory" in json.loads(result.stdout)["error"]["message"]
    assert "mkdir -p" in json.loads(result.stdout)["error"]["message"]
    human = run_cli("generate", "张伟", "--out-dir", tmp_path / "missing-dir")
    assert human.exit_code == 3 and "mkdir -p" in human.stderr


# --- assets, licenses, wheel -------------------------------------------------------------------------------------

def test_bundled_fonts_and_their_licenses_are_present_and_registered():
    from penyaku.infrastructure.impl.core.artwork.acl.font_library import (
        BUNDLED_FONTS,
        bundled_font_path,
    )

    licenses = (Path(__file__).resolve().parents[2] / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    for font in BUNDLED_FONTS:
        path = bundled_font_path(font)
        assert path.is_file() and path.stat().st_size > 100_000, path
        license_text = (path.parent / "OFL.txt").read_text(encoding="utf-8")
        assert "SIL Open Font License, Version 1.1" in license_text
        assert font.family in licenses and font.file_name in licenses
        assert font.family in readme
    families = {font.family for font in BUNDLED_FONTS}
    for style in ARTWORK_STYLES:
        assert style.cjk_font in families and style.latin_font in families


def test_wheel_contains_the_bundled_assets(tmp_path):
    if shutil.which("uv") is None:
        pytest.skip("uv not installed")
    project = Path(__file__).resolve().parents[2]
    built = subprocess.run(["uv", "build", "--wheel", "--out-dir", str(tmp_path)], cwd=project, capture_output=True, text=True, timeout=600)
    assert built.returncode == 0, built.stderr
    (wheel,) = tmp_path.glob("penyaku-*.whl")
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    from penyaku.infrastructure.impl.core.artwork.acl.font_library import BUNDLED_FONTS

    for font in BUNDLED_FONTS:
        assert f"penyaku/assets/fonts/{font.directory}/{font.file_name}" in names
        assert f"penyaku/assets/fonts/{font.directory}/OFL.txt" in names
    assert "penyaku/assets/preview/placement_editor.html" in names


# --- the chain: generate → sign → PDF -----------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["张伟", "Zhang San"])
def test_generated_picture_can_be_signed_onto_a_pdf_at_the_requested_place(run_cli, pdf_fixtures, tmp_path, text):
    generated = images_of(run_cli("generate", text, "--seed", "21", "--style", "business-clean", "--out-dir", tmp_path, "--json"))[0]
    source = pdf_fixtures / "three-pages-a4.pdf"
    signed = tmp_path / "signed.pdf"
    x, y, width, height = 150, 300, 200, 60
    result = run_cli(
        "sign", source, "--image", generated, "--page", "2", "--x", str(x), "--y", str(y), "--width", str(width), "--height", str(height), "-o", signed, "--json",
    )
    assert result.exit_code == 0, result.stderr
    assert pdf_pages(signed) == 3 and pdf_text(signed) == pdf_text(source)
    page = render_page(signed, 2)
    inside = ink_bbox(page.crop((x, y, x + width, y + height)))
    assert inside is not None
    assert region_is_color(page, (x - 40, y, x - 10, y + height), WHITE)
    assert region_is_color(page, (x + width + 10, y, x + width + 40, y + height), WHITE)
    # The page's own text is untouched.
    assert ink_bbox(page.crop((70, 90, 300, 118))) is not None
