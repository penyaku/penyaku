# ADR 0004: Coordinate system contract and rotation/CropBox mapping

- Status: adopted (2026-12-20)

## Decision

Every tool (CLI, GUI, documentation) uses a single way of expressing coordinates:

- Page numbers are **1-based**; the origin is the **top-left corner of the page as the user sees it** (the `/CropBox` is applied first, then the `/Rotate`); the unit is **pt**; X points right, Y down; `(x, y)` is the top-left corner of the rectangle and `width/height` extend right/down; the rectangle must lie entirely inside the visible page (touching the edge is allowed, tolerance 1e-6).
- The picture is **stretched to fill** the rectangle; the aspect ratio is not kept; the GUI computes the ratio.

## Why

- What the user sees and clicks in the GUI is the displayed page, so displayed coordinates are the least error-prone; PDF user space (origin bottom-left, y up, unrotated) is counter-intuitive for users.
- "Stretched to fill" makes the behaviour of `sign` fully predictable (the GUI simply works the aspect ratio of the generated picture into the rectangle); if the CLI kept the ratio itself, the rectangle given by the user and the actual placement would diverge.

## Mathematics

The visible box `visible = MediaBox ∩ CropBox = [cx0, cy0, cx1, cy1]`, `W = cx1-cx0`, `H = cy1-cy0`, and the page rotated clockwise by `R`. Visual `(vx, vy)` → unrotated crop box coordinates:

| R | fx | fy |
|---|---|---|
| 0 | `vx` | `H - vy` |
| 90 | `vy` | `vx` |
| 180 | `W - vx` | `vy` |
| 270 | `W - vy` | `H - vx` |

User space = `(cx0 + fx, cy0 + fy)`. Key point of the derivation: `/Rotate 90` means the page is displayed turned 90° **clockwise**, so the original bottom-left corner `(0,0)` moves to the top-left corner of the displayed page and the displayed width and height swap. The implementation is in `domain/signing/model/page_geometry.py` and does not depend on pypdf; the inheritance of `/MediaBox`, `/CropBox` and `/Rotate` is resolved by pypdf's `get_inherited` in the adapter.

## Appearance orientation

PDF annotation appearances are drawn in the page's **unrotated** user space and turn along with the page. To keep the signature picture upright on a rotated page, the appearance form is drawn in a form space where "the picture is upright, the bottom-left corner is the origin", and `/Matrix` (the affine transformation solved from the correspondence of the TL/TR/BL points) maps it to the user-space corners of the visual rectangle. Verification: `pdftoppm -r 72` renders R=0/90/180/270 and pages with a CropBox offset, and the test picture with a blue top half and a green bottom half lands exactly in the given rectangle without being turned upside down (`tests/e2e/test_sign_e2e.py`).

## Consequences

- `pdftoppm` renders by the MediaBox by default; when verifying positions on pages with a CropBox, add `-cropbox` (the viewer displays the CropBox).
- Out-of-bounds placements and non-existent pages are rejected inside the domain objects, which report the visible size and the offending value; the CLI maps them to exit code 2.
