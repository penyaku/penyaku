"""``penyaku sign``: command line arguments in, a signed PDF out."""

from __future__ import annotations

import argparse
from pathlib import Path

from penyaku.composition import build_sign_pdf
from penyaku.domain.signing.application.param.sign_pdf_param import (
    SignedPdf,
    SignPdfParam,
)
from penyaku.domain.signing.model.credentials import CertificateCredentials, SecretPassphrase
from penyaku.domain.signing.model.image_resolution import MaxPpi
from penyaku.domain.signing.model.signature_placement import SignaturePlacement
from penyaku.domain.signing.model.signature_request import (
    SignatureMetadata,
    SignatureProfile,
    SignatureRequest,
)
from penyaku.gateway.cli.parser import CliUsageError
from penyaku.gateway.cli.passphrase import resolve_passphrase

PLACEMENT_OPTIONS = ("page", "x", "y", "width", "height")


def prepare_sign(args: argparse.Namespace) -> tuple[SignatureRequest, SecretPassphrase | None]:
    """Translate the parsed arguments into the signature request and its passphrase, without signing.

    ``run_sign`` and the MCP server both go through this: the request is fully built (every
    usage rule applied) before anything is signed, so a caller can inspect it in between.
    """
    source = _absolute(args.input)
    image = None if args.image is None else _absolute(args.image)
    placement = _placement(args)
    if args.invisible and (image is not None or placement is not None):
        raise CliUsageError(
            "--invisible cannot be combined with --image or with the placement options"
        )
    request = SignatureRequest(
        source=source,
        output=SignatureRequest.default_output(source) if args.output is None else _absolute(args.output),
        credentials=_credentials(args),
        image=image,
        placement=placement,
        max_ppi=MaxPpi(args.max_ppi),
        metadata=SignatureMetadata(
            name=args.name,
            location=args.location,
            reason=args.reason,
            contact_info=args.contact_info,
        ),
        profile=SignatureProfile.PADES if args.pades else SignatureProfile.PKCS7_DETACHED,
    )
    return request, resolve_passphrase(args.password_file, args.password_env)


def run_sign(args: argparse.Namespace) -> SignedPdf:
    """Translate the parsed arguments into a signature request and run the ``SignPdf`` use case."""
    request, passphrase = prepare_sign(args)
    return build_sign_pdf().sign(SignPdfParam(request=request, passphrase=passphrase))


def _placement(args: argparse.Namespace) -> SignaturePlacement | None:
    values = [getattr(args, option) for option in PLACEMENT_OPTIONS]
    if all(value is None for value in values):
        return None
    if any(value is None for value in values):
        raise CliUsageError(
            "--page, --x, --y, --width and --height must be given together"
        )
    return SignaturePlacement(args.page, args.x, args.y, args.width, args.height)


def _credentials(args: argparse.Namespace) -> CertificateCredentials | None:
    if args.pkcs12 is None and args.cert is None and args.key is None:
        return None
    return CertificateCredentials(
        pkcs12_path=None if args.pkcs12 is None else _absolute(args.pkcs12),
        certificate_path=None if args.cert is None else _absolute(args.cert),
        private_key_path=None if args.key is None else _absolute(args.key),
    )


def _absolute(path: str | Path) -> Path:
    return Path(path).expanduser().resolve()
