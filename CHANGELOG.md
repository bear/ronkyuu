# Changelog

## Unreleased

### Changed
- Fetching follows at most 20 redirects by default (spec 4.2 suggests about 20), where `requests` allowed 30, and the limit is configurable: `findMentions`, `discoverEndpoint`, `sendWebmention`, `findRelMe` and `confirmRelMe` take `max_redirects`, and so do `fetch`, `getURLChain` and `normalizeURL`. Going over it is reported like any failed request (`discoverEndpoint`, `sendWebmention`, `getURLChain`, `confirmRelMe`) or raises `requests.exceptions.TooManyRedirects` (`findMentions`, `findRelMe`, `fetch`). Use `0` to follow none; anything but an integer of 0 or more raises `ValueError` (there is no `None`, unlike `timeout`). The POST of a webmention follows at most 5.
- `confirmRelMe` uses one `requests.Session` for all of its requests (up to two pages and 50 link checks, often on the same few hosts), so connections are reused. `fetch`, `getURLChain` and `normalizeURL` take an optional `session` for this. Nothing else changes for callers.
- Every request ronkyuu makes (GET, HEAD and the POST of a webmention) now sends `User-Agent: ronkyuu/<version> Webmention (+https://github.com/bear/ronkyuu)`, so receivers can tell webmention traffic apart (spec 3.1.2). It used to be `python-requests/<version>`. A `User-Agent` in the `headers` you pass still wins. A few sites block unknown agents; if one blocks this, pass your own.

## 0.11.0

### Changed
- `sendWebmention` refuses to POST a webmention to a loopback, link-local or unspecified address, whether the endpoint was discovered or passed as `webmention=` (spec 4.3 and 4.5). It returns `None`, and with `debug=True` the output says why. Addresses are judged by what the system resolver returns for the host, so `127.1`, `2130706433` and `localhost` are caught; IPv4-mapped IPv6 is unwrapped. Private ranges such as 10.0.0.0/8 are still allowed. Pass `allow_internal_endpoints=True` to send anyway, for example to a test server. The same check runs on every redirect from the endpoint, and at most 5 redirects are followed. This does not stop DNS rebinding or a proxy that resolves the name; see `SECURITY.md`.
- `discoverEndpoint` only looks for `<link>` and `<a>` endpoints in HTML responses (`text/html`, `application/xhtml+xml`, or no `Content-Type` at all), as spec 3.1.2 requires. A `text/plain` or JSON body that happens to contain `<link rel="webmention">` no longer supplies an endpoint. `Link` headers are still read from any response.

### Fixed
- `rel` values are matched case-insensitively, as HTML and RFC 8288 require: `<link rel="WebMention">`, `REL="WebMention"` in a `Link` header, and `rel="ME"` in `findRelMe` are now found. `parse_link_header` returns lower-case rel names.
- `Link` headers are parsed per RFC 8288. Commas and semicolons inside `<...>` or a quoted string no longer split the header, so an endpoint such as `</wm?a=1,2>` is found.
- When several `Link` headers, or several values in one header, advertise `webmention`, the first one wins (spec 3.1.2). The last used to win. `parse_link_header` follows the same rule for any rel.

## 0.10.1

### Fixed
- `findRelMe` now also finds `rel="me"` on `<link>` elements, as used in the `<head>` by Firefish and other servers. It previously only looked at `<a>`.

## 0.10.0

### Changed
- Network calls now have limits by default. `timeout` defaults to 30 seconds (it was `None`, meaning wait forever) and pages are read up to 10 MiB, decompressed. `findMentions`, `discoverEndpoint` and `sendWebmention` take `max_bytes`; `findRelMe`, `confirmRelMe`, `normalizeURL` and `getURLChain` take `timeout`. Pass `None` to disable either. An oversize response raises `ResponseTooLarge` (a `requests` exception); `discoverEndpoint` and `sendWebmention` report it as a failed request.
- `confirmRelMe` resolves at most 25 links per page, so a hostile page cannot trigger thousands of requests.
- `setParser` now applies to rel=me parsing too, and is available as `ronkyuu.setParser`; it previously affected only webmention parsing.
- Requires Python 3.12 or newer. Tested on 3.12 through 3.15. Older Pythons can only resolve `soupsieve` versions with known vulnerabilities, since the fixes require Python 3.11.5 or newer.
- Packaging moved to `pyproject.toml` (hatchling); `setup.py`, `setup.cfg`, `MANIFEST.in` and Pipenv are gone.
- Runtime dependencies are now `requests>=2.33`, `beautifulsoup4` and `html5lib`. The unused `mf2py` dependency was removed.

### Fixed
- `sendWebmention` made its first request without the caller's `headers` or `timeout`.
- Relative webmention endpoints are resolved against the final URL after redirects, not the URL that was requested.
- `discoverConfig` leaked file handles.
- `examples/send_mention.py` passed its domain list as `targetURL` and never reported success.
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
