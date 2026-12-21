#!/bin/sh
# Test double for uvx (npm launcher tests): run the real penyaku from this
# repository's checkout. Drops the launcher's "--from penyaku==<version>" pair
# and the program name, as real uvx would.
while [ "$1" = "--from" ]; do shift 3; done
exec uv run --project "$(dirname "$0")/.." penyaku "$@"
