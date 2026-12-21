# Releasing Penyaku

Runbooks for the two registries. Everything here is the maintainer's side; the commit/tag discipline itself is:

1. merge to `main` and make sure `make verify` is green,
2. release (below),
3. tag `v<version>` (the tag triggers the PyPI publish),
4. check the Actions run, then the published page.

## PyPI (trusted publishing, no tokens)

One-time setup (owner self-service, https://pypi.org/manage/account/publishing/):

- pending publisher: owner `penyaku`, repository `penyaku`, workflow `release.yml`, environment `pypi`.

Per release:

1. Confirm `pyproject.toml` `version` is the version to publish and `npm/package.json` matches it (`tests/test_npm_launcher.py` enforces the pair).
2. Dry run: start `.github/workflows/release.yml` with *Run workflow* and leave `skip-publish` on `true` — it builds the sdist/wheel, runs `twine check`, uploads the artifacts; download and smoke-test them (fresh venv, `pip install dist/*.whl`, `penyaku --version`).
3. Publish: tag `v<version>` and push the tag (e.g. `git tag v0.2.0 && git push origin v0.2.0`), or run the workflow with `skip-publish: false`. The `publish` job runs in the GitHub environment `pypi` and authenticates via OIDC (`id-token: write`); no API token exists or is needed.
4. Verify: https://pypi.org/project/penyaku/ shows the version; `pip install penyaku==<version>` in a fresh venv, then `penyaku --version`, `penyaku --help` and one `penyaku sign … --json` smoke test.
5. Only after the PyPI release succeeds, publish npm (below) — the launcher resolves `penyaku==<version>` from PyPI and is useless before it.

## npm (org `penyaku`)

The launcher package lives at `software/mcp-server/npm/`. One-time setup:

- create the free npm organization `penyaku` (https://www.npmjs.com/org/create) with the owner account; the unscoped package `penyaku` must be published by an account/org member. From January 2027 npm requires 2FA or trusted publishing for publishing — use trusted publishing (below) or granular tokens with 2FA; do not create a classic bypass token.

Per release (after the PyPI release of the same version):

1. `cd software/mcp-server/npm`; confirm `package.json` `version` equals the released PyPI version.
2. `npm pack` and smoke-test the tarball: `npx -y ./penyaku-<version>.tgz --version` (needs PyPI to have the version, or point `UVX_PATH` at `scripts/fake-uvx-penyaku.sh` for a local run) and `UVX_PATH=/nonexistent npx -y ./penyaku-<version>.tgz --version` (must print the install hint, exit non-zero).
3. Publish: `npm publish --access public --provenance` (logged-in maintainer of org `penyaku`; 2FA via OTP or, once the repository is public, the connected-GitHub provenance flow). The package is unscoped; `@penyaku/*` scope packages may follow later under the same org.
4. Verify: `npx -y penyaku@<version> --version` in a clean shell; the package page https://www.npmjs.com/package/penyaku shows the provenance badge.

## What ships where

| Artifact | Source of truth | Contains |
|---|---|---|
| PyPI sdist/wheel | `pyproject.toml` (`uv build`) | the real program (`src/penyaku`, fonts); no tests, docs or fixtures |
| npm `penyaku` | `npm/package.json` (`npm pack`) | only `bin.js` + `README.md`: it starts PyPI's penyaku via `uvx`, ships no code |
