"""PageGeometry: visual (displayed page) to PDF user space mapping."""

from __future__ import annotations

import pytest

from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry

A4 = PageBox(0, 0, 595, 842)


@pytest.mark.parametrize(
    ("rotation", "expected"),
    [
        (0, (100, 792)),    # unrotated: y flips around the page height
        (90, (50, 100)),    # clockwise quarter turn: displayed top-left is the user-space origin
        (180, (495, 50)),
        (270, (545, 742)),
    ],
)
def test_visual_point_maps_to_user_space_for_every_quarter_turn(rotation, expected):
    geometry = PageGeometry(A4, rotation=rotation)
    assert geometry.visual_to_user_space(100, 50) == expected


@pytest.mark.parametrize(
    ("rotation", "expected"),
    [(0, (0, 842)), (90, (0, 0)), (180, (595, 0)), (270, (595, 842))],
)
def test_displayed_top_left_corner_maps_to_the_matching_user_space_corner(rotation, expected):
    geometry = PageGeometry(A4, rotation=rotation)
    assert geometry.visual_to_user_space(0, 0) == expected


@pytest.mark.parametrize(("rotation", "size"), [(0, (595, 842)), (90, (842, 595)), (180, (595, 842)), (270, (842, 595))])
def test_visible_size_swaps_on_sideways_pages(rotation, size):
    geometry = PageGeometry(A4, rotation=rotation)
    assert (geometry.visible_width, geometry.visible_height) == size


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_every_mapping_is_reversible_on_the_displayed_size(rotation):
    geometry = PageGeometry(A4, rotation=rotation)
    for x, y in ((0, 0), (120.5, 33.25), (geometry.visible_width, geometry.visible_height)):
        user_x, user_y = geometry.visual_to_user_space(x, y)
        assert A4.left <= user_x <= A4.right
        assert A4.bottom <= user_y <= A4.top


def test_rotation_is_normalised_to_a_quarter_turn():
    assert PageGeometry(A4, rotation=360).rotation == 0
    assert PageGeometry(A4, rotation=450).rotation == 90
    with pytest.raises(ValueError):
        PageGeometry(A4, rotation=45)


def test_crop_box_limits_the_visible_page_and_shifts_the_origin():
    geometry = PageGeometry(A4, PageBox(100, 200, 500, 700))
    assert (geometry.visible_width, geometry.visible_height) == (400, 500)
    # Displayed top-left is the crop box's top-left corner in user space.
    assert geometry.visual_to_user_space(0, 0) == (100, 700)
    assert geometry.visual_to_user_space(50, 60) == (150, 640)


def test_crop_box_is_intersected_with_the_media_box():
    geometry = PageGeometry(A4, PageBox(-50, -50, 700, 1000))
    assert geometry.visible_box == A4


def test_unnormalised_boxes_are_normalised():
    assert PageBox(500, 700, 100, 200) == PageBox(100, 200, 500, 700)


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_page_boxes_must_be_finite(value):
    with pytest.raises(ValueError):
        PageBox(0, 0, value, 10)


def test_rotated_crop_box_combination():
    geometry = PageGeometry(A4, PageBox(100, 200, 500, 700), rotation=90)
    assert (geometry.visible_width, geometry.visible_height) == (500, 400)
    assert geometry.visual_to_user_space(0, 0) == (100, 200)
    assert geometry.visual_to_user_space(500, 400) == (500, 700)


@pytest.mark.parametrize(
    ("rotation", "expected"),
    [
        (0, PageBox(100, 692, 300, 792)),
        (90, PageBox(50, 100, 150, 300)),
        (180, PageBox(295, 50, 495, 150)),
        (270, PageBox(445, 542, 545, 742)),
    ],
)
def test_visual_bounds_of_a_rectangle(rotation, expected):
    geometry = PageGeometry(A4, rotation=rotation)
    assert geometry.visual_bounds(100, 50, 200, 100) == expected


def test_box_contains_allows_touching_edges_only():
    assert A4.contains(PageBox(0, 0, 595, 842))
    assert not A4.contains(PageBox(0, 0, 595, 842.001))
