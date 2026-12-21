# penyaku (npm launcher)

**This package is a launcher, not the program.** Penyaku itself — the local-first e-signature CLI and MCP server — ships from [PyPI](https://pypi.org/project/penyaku/); this package only starts it with [`uvx`](https://docs.astral.sh/uv/).

`npx -y penyaku@<version> <args>` behaves exactly like `uvx --from penyaku==<version> penyaku <args>`:

- the same CLI verbs (`sign`, `convert`, `generate`, `preview`, `mcp`) and the same options,
- stdin, stdout and stderr are passed through untouched (the stdio MCP server stays clean),
- exit codes are passed through,
- SIGINT/SIGTERM are forwarded to Penyaku,
- nothing is installed silently — uvx manages its own cached environments from PyPI.

Requires [`uv`](https://docs.astral.sh/uv/) on `PATH` (Node >= 18). Without it the launcher prints an installation hint on stderr and exits non-zero; it never installs anything on its own.

Learn more at [penyaku.com](https://www.penyaku.com/) or in the [repository](https://github.com/penyaku/penyaku).
