# Changelog

## 0.10.0

### Changed
- Requires Python 3.12 or newer. Tested on 3.12 through 3.15. Older Pythons can only resolve `soupsieve` versions with known vulnerabilities, since the fixes require Python 3.11.5 or newer.
- Packaging moved to `pyproject.toml` (hatchling); `setup.py`, `setup.cfg`, `MANIFEST.in` and Pipenv are gone.
- Runtime dependencies are now `requests>=2.33`, `beautifulsoup4` and `html5lib`. The unused `mf2py` dependency was removed.

### Fixed
- `confirmRelMe` now requires the link in both directions (the profile must list the resource and the resource must list the profile). It previously checked only the resource's links, so any page could claim any profile. **Behaviour change.**
- `confirmRelMe` returned `True` when the profile and a rel=me link were both unreachable (`None == None`); it now returns `False` if the profile or resource cannot be fetched.
- `normalizeURL` / `getURLChain` returned the last URL that redirected instead of the final destination; the chain now ends at the final URL.
- A malformed `Link` header from a remote server (for example an unbalanced quote) raised `ValueError` out of `discoverEndpoint`; such entries are now skipped.

### Security
- `discoverEndpoint` no longer disables TLS certificate verification.
- Dependency pins refreshed; the old lockfile pinned versions of `urllib3`, `requests`, `certifi` and others with known vulnerabilities.

### Development
- Added a security policy (`SECURITY.md`) with private vulnerability reporting.
- Development uses `uv` and `just`; linting and formatting use `ruff`.
- CI runs on GitHub Actions (all pull requests, including forks); CircleCI remains for branch builds.
- Releases are published to PyPI from GitHub Actions with trusted publishing (no API tokens).
- Tests that need live network access are marked `network` and skipped by default.
