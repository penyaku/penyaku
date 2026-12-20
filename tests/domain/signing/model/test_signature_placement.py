"""SignaturePlacement validation and the fit-inside-the-page rule."""

from __future__ import annotations

import pytest

from penyaku.domain.signing.errors import (
    InvalidSignaturePlacementError,
    PlacementOutOfBoundsError,
)
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.signature_placement import SignaturePlacement

A4 = PageGeometry(PageBox(0, 0, 595, 842))


def test_valid_placement_exposes_its_edges():
    placement = SignaturePlacement(page=2, x=10, y=20, width=100, height=50)
    assert (placement.right, placement.bottom) == (110, 70)
    assert placement.describe() == "(x=10, y=20, width=100, height=50 pt)"


@pytest.mark.parametrize(
    "values",
    [
        {"page": 0},
        {"page": -1},
        {"page": 1.5},
        {"page": True},
        {"x": -1},
        {"y": -0.5},
        {"width": 0},
        {"height": -3},
        {"x": float("nan")},
        {"y": float("inf")},
        {"width": float("nan")},
        {"height": float("-inf")},
    ],
)
def test_invalid_values_are_refused(values):
    with pytest.raises(InvalidSignaturePlacementError):
        SignaturePlacement(**{"page": 1, "x": 0, "y": 0, "width": 10, "height": 10, **values})


def test_edge_touching_placement_is_allowed_even_with_float_noise():
    placement = SignaturePlacement(page=1, x=0, y=0, width=595 + 1e-9, height=842)
    placement.ensure_within(A4)


@pytest.mark.parametrize(
    ("placement", "fragment"),
    [
        (SignaturePlacement(page=1, x=500, y=800, width=200, height=100), "right edge 700 pt"),
        (SignaturePlacement(page=1, x=0, y=800, width=100, height=100), "bottom edge 900 pt"),
        (SignaturePlacement(page=1, x=0, y=0, width=600, height=10), "width 600 pt"),
    ],
)
def test_out_of_bounds_placement_names_the_violation(placement, fragment):
    with pytest.raises(PlacementOutOfBoundsError) as excinfo:
        placement.ensure_within(A4)
    assert fragment in str(excinfo.value)
    assert "595 x 842 pt" in str(excinfo.value)
    assert excinfo.value.code == "PLACEMENT_OUT_OF_BOUNDS"


def test_bounds_are_checked_against_the_displayed_page():
    sideways = PageGeometry(PageBox(0, 0, 595, 842), rotation=90)
    SignaturePlacement(page=1, x=700, y=10, width=100, height=50).ensure_within(sideways)
    with pytest.raises(PlacementOutOfBoundsError):
        SignaturePlacement(page=1, x=10, y=600, width=100, height=50).ensure_within(sideways)
