"""Allow ``python -m penyaku``."""

import sys

from penyaku.gateway.cli.main import main

sys.exit(main())
