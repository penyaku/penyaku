"""Technical path helpers shared by both bounded contexts."""

from __future__ import annotations

import os
from pathlib import Path


def reference_same_file(first: Path, second: Path) -> bool:
    """Whether two paths denote the same file once symlinks and relative parts are resolved."""
    if first.resolve() == second.resolve():
        return True
    return first.exists() and second.exists() and os.path.samefile(first, second)
