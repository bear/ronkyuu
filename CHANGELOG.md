# Changelog

## 0.10.0

### Changed
- Requires Python 3.10 or newer (3.9 is end-of-life). Tested on 3.10 through 3.15.
- Packaging moved to `pyproject.toml` (hatchling); `setup.py`, `setup.cfg`, `MANIFEST.in` and Pipenv are gone.
- Runtime dependencies are now `requests>=2.33`, `beautifulsoup4` and `html5lib`. The unused `mf2py` dependency was removed.

### Security
- Dependency pins refreshed; the old lockfile pinned versions of `urllib3`, `requests`, `certifi` and others with known vulnerabilities.

### Development
- Development uses `uv` and `just`; linting and formatting use `ruff`.
- CI runs on GitHub Actions (all pull requests, including forks); CircleCI remains for branch builds.
- Releases are published to PyPI from GitHub Actions with trusted publishing (no API tokens).
- Tests that need live network access are marked `network` and skipped by default.
