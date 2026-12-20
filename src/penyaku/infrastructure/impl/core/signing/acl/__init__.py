"""PyHanko/pypdf adapters of the signing ports."""

# cryptography (a pyHanko dependency) warns at import time that DSA is going
# away; that is of no concern to a CLI user and would pollute stderr.
import logging
import warnings

warnings.filterwarnings(
    "ignore",
    message="DSA is deprecated",
    category=UserWarning,
    module=r"pyhanko\.sign\.signers\.pdf_cms",
)
# Without a handler, Python's logging "last resort" handler would print any
# library warning or error straight to stderr; the adapters raise instead.
logging.getLogger("pyhanko").addHandler(logging.NullHandler())
