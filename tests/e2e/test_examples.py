"""The committed example pictures are exactly what the documented commands produce (determinism proof)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from penyaku.domain.artwork.model.artwork_style import ARTWORK_STYLES

EXAMPLES = Path(__file__).resolve().parents[2] / "docs" / "examples" / "signatures"
EXAMPLE_SEED = "2024"
EXAMPLE_TEXTS = {"zh": "张伟", "en": "Zhang San"}


@pytest.mark.e2e
@pytest.mark.parametrize("style", [style.id for style in ARTWORK_STYLES], ids=[style.id for style in ARTWORK_STYLES])
@pytest.mark.parametrize("language", sorted(EXAMPLE_TEXTS))
def test_example_picture_is_reproduced_by_the_documented_command(run_cli, tmp_path, style, language):
    committed = EXAMPLES / f"{style}-{language}.png"
    assert committed.is_file(), committed
    result = run_cli("generate", EXAMPLE_TEXTS[language], "--style", style, "--seed", EXAMPLE_SEED, "--out-dir", tmp_path, "--json")
    assert result.exit_code == 0, result.stderr
    produced = next(tmp_path.glob("*.png"))
    assert hashlib.sha256(produced.read_bytes()).hexdigest() == hashlib.sha256(committed.read_bytes()).hexdigest()


def test_every_style_has_a_chinese_and_an_english_example():
    names = {path.name for path in EXAMPLES.glob("*.png")}
    assert names == {f"{style.id}-{language}.png" for style in ARTWORK_STYLES for language in EXAMPLE_TEXTS}
