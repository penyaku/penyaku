"""Stamp images and sign PDFs with PyHanko, always as an incremental update written to a new file."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from pyhanko.pdf_utils import generic
from pyhanko.pdf_utils.generic import pdf_name
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.pdf_utils.misc import FormFillingError, PdfReadError
from pyhanko.sign.fields import SigFieldSpec, SigSeedSubFilter
from pyhanko.sign.signers.pdf_signer import PdfSignatureMetadata, PdfSigner

from penyaku.domain.common.io_errors import (
    translated_read_errors,
)
from penyaku.domain.signing.errors import InvalidPdfError, PdfSigningFailedError
from penyaku.domain.signing.model.credentials import SecretPassphrase
from penyaku.domain.signing.model.pdf_document import PdfDocument
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import (
    SignatureProfile,
    SignatureRequest,
)
from penyaku.infrastructure.impl.core.common.atomic_output import write_atomically
from penyaku.infrastructure.impl.core.signing.acl.certificate_loader import (
    CertificateLoader,
)
from penyaku.infrastructure.impl.core.signing.acl.pyhanko_xref_compat import install
from penyaku.infrastructure.impl.core.signing.acl.signature_appearance import (
    SignatureImageStamp,
    SignatureImageStampStyle,
    load_signature_image,
    prepare_signature_image,
)

_SUBFILTERS = {
    SignatureProfile.PKCS7_DETACHED: SigSeedSubFilter.ADOBE_PKCS7_DETACHED,
    SignatureProfile.PADES: SigSeedSubFilter.PADES,
}

# Annotation flag: print the stamp with the page.
_PRINT_FLAG = 4

# Tolerate the PDF-standard free-list head entry (object 0, generation 65536)
# that Pillow and the standard's own examples write; see pyhanko_xref_compat.
install()


class PyHankoPdfSigningClient:
    """``PdfSigningClient`` backed by PyHanko.

    Every output is the input followed by one incremental update, so earlier
    signatures stay valid and the input file is never modified.
    """

    def __init__(self, certificate_loader: CertificateLoader | None = None) -> None:
        self._certificate_loader = certificate_loader or CertificateLoader()

    def stamp_image(self, request: SignatureRequest, document: PdfDocument) -> None:
        placement = request.placement
        geometry = document.geometry_for(placement.page)
        prepared = prepare_signature_image(
            load_signature_image(request.image), _rectangle_pt(placement, geometry), request.max_ppi
        )
        with self._open_source(request) as writer:
            stamp = SignatureImageStamp(writer, prepared.image, geometry, placement)
            annotation = _stamp_annotation(stamp)
            page_ref = writer.find_page_for_modification(placement.page - 1)[0]
            writer.register_annotation(page_ref, writer.add_object(annotation))
            write_atomically(request.output, writer.write)

    def sign_with_certificate(
        self,
        request: SignatureRequest,
        document: PdfDocument,
        passphrase: SecretPassphrase | None,
    ) -> None:
        signer = self._certificate_loader.load(request.credentials, passphrase)
        with self._open_source(request) as writer:
            field_name = _next_signature_field_name(writer)
            field_spec = None
            stamp_style = None
            placement = request.placement
            if placement is not None:
                geometry = document.geometry_for(placement.page)
                prepared = prepare_signature_image(
                    load_signature_image(request.image), _rectangle_pt(placement, geometry), request.max_ppi
                )
                stamp_style = SignatureImageStampStyle(prepared.image, geometry, placement)
                rect = geometry.visual_bounds(
                    placement.x, placement.y, placement.width, placement.height
                )
                field_spec = SigFieldSpec(
                    sig_field_name=field_name,
                    on_page=placement.page - 1,
                    box=(rect.left, rect.bottom, rect.right, rect.top),
                )
            metadata = request.metadata
            pdf_signer = PdfSigner(
                PdfSignatureMetadata(
                    field_name=field_name,
                    name=metadata.name,
                    location=metadata.location,
                    reason=metadata.reason,
                    contact_info=metadata.contact_info,
                    subfilter=_SUBFILTERS[request.profile],
                ),
                signer,
                stamp_style=stamp_style,
                new_field_spec=field_spec,
            )
            try:
                signed = pdf_signer.sign_pdf(writer)
            except FormFillingError as error:
                raise PdfSigningFailedError(f"signing failed: {error}") from None
            write_atomically(request.output, lambda stream: stream.write(signed.getvalue()))

    @staticmethod
    @contextmanager
    def _open_source(request: SignatureRequest) -> Iterator[IncrementalPdfFileWriter]:
        """Open the source as an incremental writer; PyHanko's parse failures become ``InvalidPdfError``."""
        with translated_read_errors(request.source, "input PDF"):
            with open(request.source, "rb") as stream:
                try:
                    yield IncrementalPdfFileWriter(stream)
                except PdfReadError as error:
                    raise InvalidPdfError(
                        f"input PDF could not be processed: {request.source} ({error})"
                    ) from None


def _rectangle_pt(placement: SignaturePlacement, geometry: PageGeometry) -> tuple[float, float]:
    """The signature rectangle's width and height in points."""
    return placement.width, placement.height


def _stamp_annotation(stamp: SignatureImageStamp) -> generic.DictionaryObject:
    rect = stamp.user_rect
    return generic.DictionaryObject(
        {
            pdf_name("/Type"): pdf_name("/Annot"),
            pdf_name("/Subtype"): pdf_name("/Stamp"),
            pdf_name("/Rect"): generic.ArrayObject(
                generic.FloatObject(value)
                for value in (rect.left, rect.bottom, rect.right, rect.top)
            ),
            pdf_name("/F"): generic.NumberObject(_PRINT_FLAG),
            pdf_name("/AP"): stamp.as_appearances().as_pdf_object(),
        }
    )


def _next_signature_field_name(writer: IncrementalPdfFileWriter) -> str:
    """The first free ``Signature<N>`` name, so a document can be signed repeatedly."""
    try:
        fields = writer.root["/AcroForm"]["/Fields"]
    except KeyError:
        fields = ()
    taken = {str(field.get_object().get("/T")) for field in fields}
    number = 1
    while f"Signature{number}" in taken:
        number += 1
    return f"Signature{number}"
