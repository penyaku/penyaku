# ADR 0005: Dependency licence audit

- Status: adopted, with one exception (certifi, MPL-2.0) that the owner has confirmed (2026-12-20)
- Guarded by: `tests/test_dependency_licenses.py` (reads `uv.lock` + the installed metadata and fails on any non-permissive licence)

## Rule

Direct and all transitive dependencies must be under permissive licences such as MIT / Apache-2.0 / BSD / PSF; no copyleft (AGPL/GPL/MPL, …) and no commercial libraries are brought in. Before a dependency is introduced, the distribution metadata is checked (`License-Expression` / `License` / classifier); dependencies whose licence is not clear are not introduced.

## Audit table (versions pinned by `uv.lock`)

### Runtime (installed with `penyaku`)

| Package | Version | Licence (SPDX) | Permissive |
|---|---|---|---|
| pyhanko | 0.38.2 | MIT | yes |
| pypdf | 6.21.4 | BSD-3-Clause | yes |
| pillow | 12.3.0 | MIT-CMU | yes |
| pypdfium2 | 5.15.2 | Apache-2.0 OR BSD-3-Clause (its metadata carries prose; see ADR 0008) | yes |
| fonttools | 4.69.1 | MIT | yes |
| asn1crypto | 1.5.1 | MIT | yes |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause | yes |
| cffi | 2.1.1 | MIT-0 | yes |
| pycparser | 3.12 | BSD-3-Clause | yes |
| lxml | 6.2.1 | BSD-3-Clause | yes |
| tzlocal | 5.4.5 | MIT | yes |
| tzdata | 2026.6 | Apache-2.0 (installed on Windows/macOS only) | yes |
| pyhanko-certvalidator | 0.33.1 | MIT | yes |
| oscrypto | 1.3.0 | MIT | yes |
| uritools | 7.0.3 | MIT | yes |
| aiohttp | 3.14.5 | Apache-2.0 AND MIT | yes |
| aiohappyeyeballs | 2.7.1 | PSF-2.0 | yes |
| aiosignal | 1.4.0 | Apache-2.0 | yes |
| attrs | 26.1.0 | MIT | yes |
| frozenlist | 1.8.0 | Apache-2.0 | yes |
| multidict | 7.3.0 | Apache-2.0 | yes |
| yarl | 1.25.1 | Apache-2.0 | yes |
| propcache | 0.5.4 | Apache-2.0 | yes |
| idna | 3.22 | BSD-3-Clause | yes |
| typing-extensions | 4.16.0 | PSF-2.0 | yes |
| **certifi** | 2026.11.20 | **MPL-2.0** | **no** |

### Development time (`dependency-groups.dev`, not part of the runtime)

pytest (MIT), iniconfig (MIT), pluggy (MIT), packaging (Apache-2.0 OR BSD-2-Clause), pygments (BSD-2-Clause), colorama (BSD-3-Clause, Windows only), cryptography (Apache-2.0 OR BSD-3-Clause), openpyxl (MIT), et-xmlfile (MIT), python-docx (MIT), python-pptx (MIT), xlsxwriter (BSD-2-Clause).

### Bundled fonts

All SIL OFL 1.1; see ADR 0007 and `THIRD_PARTY_LICENSES.md`.

## Explicitly excluded

| Library | Licence | Reason for exclusion |
|---|---|---|
| PyMuPDF | AGPL-3.0 | copyleft |
| iText | AGPL / commercial | copyleft or commercial |
| pikepdf | MPL-2.0 | copyleft |
| Make Me a Hanzi / Arphic stroke data | Arphic Public License (not permissive) | not used; the font approach is sufficient |

## Conclusion

- 25 of the 26 runtime packages are permissively licensed; all 12 development-time packages are permissive; all 6 bundled fonts are OFL-1.1.
- pypdfium2 (with PDFium) was added on 2026-12-20 for the page rendering of `preview`; it is permissively licensed and needs no exception. Its PyPI metadata names the licences in prose, so the audit maps it to the expression its own licence files state; the reasons, the third-party notices inside the binary and the GCC runtime note for the musl wheels are in ADR 0008.
- **The only exception is `certifi` (MPL-2.0)**: it is a mandatory transitive dependency of `pyhanko-certvalidator` (a hard dependency of PyHanko 0.38) and is loaded at import time, so PyHanko cannot be imported without it (measured: with `certifi` blocked, `import pyhanko.sign.signers.pdf_signer` fails). It is the unmodified Mozilla root certificate bundle + `where()`, file-level weak copyleft that does not extend to this project's code; Penyaku performs no certificate chain validation and executes none of its code paths.
- **How this delivery handles it (2026-12-20, confirmed by the owner)**: PyHanko is kept and certifi (MPL-2.0, a hard dependency of `pyhanko-certvalidator`, unmodified) is registered as the only non-permissive item — `THIRD_PARTY_LICENSES.md` carries the full MPL-2.0 text and the copyright notice, the dependency licence table of the README marks it, and the delivery report flagged the exception to the owner explicitly; `tests/test_dependency_licenses.py` registers it as the only allowed exception. Should it no longer be accepted one day, the only options are replacing the whole signing library (a new spike is needed) or maintaining a `pyhanko-certvalidator` branch without certifi.
- In addition, LibreOffice, the external program that `convert` calls, is itself MPL-2.0, and poppler, which is called during testing, is GPL: both only run as independent processes on the user's or the test machine and are neither distributed nor linked. The owner has confirmed having no objection to calling LibreOffice as a subprocess (2026-12-20).
