"""PreviewSignaturePlacement use case: the same placement rules as SignPdf, through fake ports."""

from __future__ import annotations

from pathlib import Path

import pytest

from penyaku.domain.common.errors import OutputConflictsWithInputError
from penyaku.domain.signing.application.param.preview_signature_placement_param import (
    ChoosePlacementParam,
    ChosenPlacement,
    PreviewParam,
    SignaturePreview,
)
from penyaku.domain.signing.application.param.sign_pdf_param import SignPdfParam
from penyaku.domain.signing.application.preview_signature_placement import (
    PreviewSignaturePlacement,
)
from penyaku.domain.signing.application.sign_pdf import SignPdf
from penyaku.domain.signing.errors import (
    InvalidSignatureImageError,
    PageOutOfRangeError,
    PlacementOutOfBoundsError,
    PreviewCancelledError,
    PreviewTimedOutError,
)
from penyaku.domain.signing.model.page_geometry import PageBox, PageGeometry
from penyaku.domain.signing.model.pdf_document import PdfDocument
from penyaku.domain.signing.model.placement_session import PlacementSession
from penyaku.domain.signing.model.preview_timeout import PreviewTimeout
from penyaku.domain.signing.model.image_resolution import ImageResolution
from penyaku.domain.signing.model.render_scale import RenderScale
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import SignatureRequest
from tests.fakes.signing import (
    FakePdfInspectorClient,
    FakePdfPageRendererClient,
    FakeSignatureImagePreparerClient,
    SpyPdfSigningClient,
    StubPassphrasePromptClient,
    StubPlacementEditorClient,
)

SOURCE = Path("/docs/contract.pdf")
PNG = Path("/docs/contract.preview.png")
IMAGE = Path("/sig/signature.png")
DOCUMENT = PdfDocument(path=SOURCE, page_geometries=(PageGeometry(PageBox(0, 0, 595, 842)),) * 3)
PLACEMENT = SignaturePlacement(page=2, x=10, y=10, width=100, height=50)
SCALE = RenderScale(2)


def use_case(renderer=None, editor=None, inspector=None) -> PreviewSignaturePlacement:
    return PreviewSignaturePlacement(
        pdf_inspector=inspector or FakePdfInspectorClient(document=DOCUMENT),
        page_renderer=renderer or FakePdfPageRendererClient(),
        placement_editor=editor or StubPlacementEditorClient(placement=PLACEMENT),
    )


def preview_request(**overrides) -> SignatureRequest:
    values = {"source": SOURCE, "output": PNG, "image": IMAGE, "placement": PLACEMENT}
    values.update(overrides)
    return SignatureRequest(**values)


def test_preview_shows_the_request_that_sign_stamps():
    """The composite is the image stamped exactly where SignPdf would stamp it: same source, image and placement."""
    signer, renderer = SpyPdfSigningClient(), FakePdfPageRendererClient()
    SignPdf(FakePdfInspectorClient(document=DOCUMENT), signer, StubPassphrasePromptClient(), FakeSignatureImagePreparerClient()).sign(
        SignPdfParam(request=SignatureRequest(source=SOURCE, output=Path("/out.pdf"), image=IMAGE, placement=PLACEMENT))
    )
    request = preview_request()
    result = use_case(renderer=renderer).preview(PreviewParam(request=request, scale=SCALE, grid=True))

    stamped, document, scale, grid = renderer.stamped[0]
    signed = signer.image_stamps[0][0]
    assert (stamped.source, stamped.image, stamped.placement) == (signed.source, signed.image, signed.placement)
    assert (document, scale, grid) == (DOCUMENT, SCALE, True)
    assert result == SignaturePreview(
        source=SOURCE,
        output=PNG,
        page=2,
        page_count=3,
        placement=PLACEMENT,
        page_width=595.0,
        page_height=842.0,
        image_width=1190,
        image_height=1684,
        image_resolution=ImageResolution(size_px=(600, 300), ppi=(432.0, 432.0)),
        scale=SCALE,
        grid=True,
        image_rectangle_pt=(100.0, 50.0),
    )
    assert PreviewParam.default_output(SOURCE) == PNG


@pytest.mark.parametrize("placement", [SignaturePlacement(page=4, x=0, y=0, width=10, height=10), SignaturePlacement(page=1, x=500, y=800, width=200, height=100)])
def test_preview_rejects_missing_pages_and_overflow_before_rendering(placement):
    renderer = FakePdfPageRendererClient()
    with pytest.raises((PageOutOfRangeError, PlacementOutOfBoundsError)):
        use_case(renderer=renderer).preview(PreviewParam(request=preview_request(placement=placement), scale=SCALE))
    assert renderer.stamped == []


def test_preview_refuses_an_output_that_is_the_input_or_the_image():
    with pytest.raises(OutputConflictsWithInputError):
        preview_request(output=SOURCE)
    with pytest.raises(OutputConflictsWithInputError):
        preview_request(output=IMAGE)


def test_preview_surfaces_image_errors_and_nothing_is_reported():
    renderer = FakePdfPageRendererClient(error=InvalidSignatureImageError("not a picture"))
    editor = StubPlacementEditorClient(placement=PLACEMENT)
    with pytest.raises(InvalidSignatureImageError):
        use_case(renderer=renderer, editor=editor).choose_placement(
            ChoosePlacementParam(source=SOURCE, page=2, image=IMAGE, placement=None, scale=SCALE)
        )
    assert editor.sessions == []


def choose_param(**overrides) -> ChoosePlacementParam:
    values = {"source": SOURCE, "page": 2, "image": IMAGE, "placement": PLACEMENT, "scale": SCALE}
    values.update(overrides)
    return ChoosePlacementParam(**values)


def test_given_placement_is_shown_to_the_editor_and_its_answer_returned():
    confirmed = SignaturePlacement(page=2, x=300.5, y=400, width=80, height=40)
    editor = StubPlacementEditorClient(placement=confirmed)
    timeout = PreviewTimeout(60)
    result = use_case(editor=editor).choose_placement(choose_param(timeout=timeout))
    (session, waited), = editor.sessions
    assert session == PlacementSession(
        source=SOURCE, page=2, geometry=DOCUMENT.geometry_for(2), image=IMAGE, placement=PLACEMENT, scale=SCALE
    )
    assert waited == timeout
    assert result == ChosenPlacement(source=SOURCE, page=2, page_count=3, placement=confirmed)


def test_without_a_placement_the_image_starts_centred_with_its_own_proportions():
    editor = StubPlacementEditorClient(placement=PLACEMENT)
    renderer = FakePdfPageRendererClient(image_size=(200, 100))
    use_case(renderer=renderer, editor=editor).choose_placement(choose_param(placement=None))
    (session, waited), = editor.sessions
    assert renderer.sized_images == [IMAGE]
    assert session.placement == SignaturePlacement.centered_on(2, DOCUMENT.geometry_for(2), (200, 100))
    assert waited is None


def test_given_placement_outside_the_page_never_reaches_the_editor():
    editor = StubPlacementEditorClient(placement=PLACEMENT)
    with pytest.raises(PlacementOutOfBoundsError):
        use_case(editor=editor).choose_placement(
            choose_param(placement=SignaturePlacement(page=2, x=500, y=800, width=200, height=100))
        )
    with pytest.raises(PageOutOfRangeError):
        use_case(editor=editor).choose_placement(choose_param(page=9))
    assert editor.sessions == []


def test_editors_answer_is_checked_against_the_page():
    editor = StubPlacementEditorClient(placement=SignaturePlacement(page=2, x=590, y=10, width=100, height=50))
    with pytest.raises(PlacementOutOfBoundsError):
        use_case(editor=editor).choose_placement(choose_param())


@pytest.mark.parametrize("error", [PreviewCancelledError("cancelled"), PreviewTimedOutError("too late")])
def test_cancel_and_timeout_are_passed_on_untouched(error):
    with pytest.raises(type(error)) as excinfo:
        use_case(editor=StubPlacementEditorClient(error=error)).choose_placement(choose_param())
    assert excinfo.value is error
