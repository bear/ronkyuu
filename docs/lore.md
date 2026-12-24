# ronkyuu lore

A log of decisions about how ronkyuu is built and released: what was decided, why, and what it commits us to.
The status of the 1.0 work lives in [1.0-status.md](1.0-status.md); this file holds the reasons behind it, so that
a later reader (or a later maintainer) can tell a deliberate choice from an accident.

## How to use this file

- Add an entry when a decision shapes the code, the API, the release process or the project's scope. Small
  fixes do not need one.
- Entries are numbered in order (`L001`, `L002`, ...) and are not renumbered. To change a decision, add a new entry
  and mark the old one **Superseded by Lxxx**; do not rewrite history.
- Keep an entry short: context, decision, consequences, links. Link PRs and issues rather than repeating them.
- Status is one of **Proposed**, **Accepted** or **Superseded**.
- Dates are the day the decision was made. Where a date is only known to the month it says so.

## Index

| ID | Decision | Status |
|---|---|---|
| [L001](#l001) | 1.0 scope: sender, discovery and rel=me; receiver verification is out | Accepted |
| [L002](#l002) | Refuse loopback and link-local endpoints by default, with an opt-in | Accepted |
| [L003](#l003) | Release strategy: 0.11.x for non-breaking fixes, breaking changes together in 1.0.0 | Accepted |
| [L004](#l004) | Python 3.12 is the minimum version | Accepted |
| [L005](#l005) | Network calls have a default timeout and a response size cap | Accepted |
| [L006](#l006) | `confirmRelMe` requires both directions and fails closed | Accepted |
| [L007](#l007) | CI, branch protection and PyPI publishing arrangement | Accepted |
| [L008](#l008) | Audit dependencies with `uv audit`, not `pip-audit` | Accepted |
| [L009](#l009) | File issues for a phase when the phase starts | Accepted |
| [L010](#l010) | Known gaps are pinned as strict xfail tests, with guard tests beside them | Accepted |
| [L011](#l011) | A phase is not done until the gap review and the security review are clean | Accepted |
| [L012](#l012) | How internal endpoint addresses are recognised and refused | Accepted (decision 5 superseded by L013) |
| [L013](#l013) | Check endpoint addresses in a Session adapter; requests follows the redirects | Accepted |

---

<a id="l001"></a>
## L001: 1.0 scope is sender, discovery and rel=me

- **Status:** Accepted, 2026-12-23
- **Context:** A review of the W3C Webmention Recommendation against the code found that the sender side is nearly
  complete, while the receiver side (verifying that a received `source` links to a `target`) is mostly missing.
  The only tool for it, `findMentions`, was written to find outbound links in a post and is being used for
  something else. Closing the receiver gaps is the largest piece of work in the review.
- **Decision:** 1.0 covers sending, endpoint discovery and rel=me. Receiver verification is **not** part of 1.0.
  Whether it becomes a separate library or a separate module in this package is **undecided**: the maintainer wants
  to consider whether enough tooling can be split out without changing ronkyuu's character.
- **Consequences:** The receiver gaps are recorded in [1.0-status.md](1.0-status.md) section 4.2 but not scheduled.
  Nothing in 1.0 should block either outcome, so 1.0 should not add API that assumes a receiver exists. The README
  must keep saying that ronkyuu does not run an endpoint, and that `findMentions` is for outbound links.
- **Links:** tracking issue [#59](https://github.com/bear/ronkyuu/issues/59); README change in
  [#57](https://github.com/bear/ronkyuu/pull/57); issue [#34](https://github.com/bear/ronkyuu/issues/34).

<a id="l002"></a>
## L002: Refuse loopback and link-local endpoints by default

- **Status:** Accepted, 2026-12-23
- **Context:** W3C Webmention 4.3 says a sender SHOULD NOT send a webmention to a discovered endpoint that is
  localhost or a loopback address (127.0.0.0/8). Section 4.5 says a sender behind a firewall can be made to POST to
  internal servers by an attacker who advertises such an endpoint. ronkyuu accepted both: `URLValidator` explicitly
  allows `localhost`, private IPv4 and IPv6, and `sendWebmention` only checks the syntax of a discovered endpoint
  (verified). SECURITY.md had been telling applications to handle this themselves.
- **Decision:**
  - Refuse loopback and link-local endpoints by default. Link-local goes a little beyond the text of 4.3; it is
    included because of the intent of 4.5 (the `169.254.169.254` cloud metadata address is the classic target).
  - Opt in with a single parameter, `allow_internal_endpoints=False`.
  - Check literal IPs, `localhost` names and resolved addresses.
  - Apply it to the endpoint a webmention is **sent to**, not to fetching the target page, because that is what
    the spec restricts.
  - Do **not** refuse private (RFC 1918) ranges by default.
- **Consequences:** A behaviour change, so it is called out in the release notes. Test fixtures that use a
  loopback server need the opt-in. Checking after resolving a name cannot rule out DNS rebinding between the check
  and the connection; the documentation will say so instead of claiming more protection than it gives.
- **Links:** [1.0-status.md](1.0-status.md) section 4.1; [SECURITY.md](../SECURITY.md).

<a id="l003"></a>
## L003: Non-breaking fixes ship as 0.11.x, breaking changes land together in 1.0.0

- **Status:** Accepted, 2026-12-23
- **Context:** 1.0 includes both conformance fixes that are safe to release at once and API changes (names, result
  types, exceptions) that will break callers. Releasing the breaking changes piecemeal would make every minor
  release a migration.
- **Decision:** Ship non-breaking fixes as 0.11.x as they are ready. Land every breaking API change together in
  one release, after a 1.0.0rc1 published to TestPyPI.
- **Consequences:** Phases 1 and 2 are independent of Phase 3. Behaviour changes inside 0.11.x (for example
  [L002](#l002)) are listed in the changelog. The camelCase names stay as deprecated aliases through 1.x; the
  compatibility policy is a Phase 3 item.
- **Links:** [#59](https://github.com/bear/ronkyuu/issues/59).

<a id="l004"></a>
## L004: Python 3.12 is the minimum version

- **Status:** Accepted, 2026-12-23. Shipped in 0.10.0; the floor before that was 3.9.
- **Context:** Dependabot reported vulnerabilities against `soupsieve` for every version that runs on Python
  3.10 to 3.11.4; the patched releases require Python 3.11.5 or newer. Supporting the older Pythons therefore meant
  locking vulnerable versions. Python 3.10 was already end-of-life.
- **Decision:** Require Python 3.12 or newer. 3.11.5 would have worked technically but is an odd floor, and 3.12
  is cleaner.
- **Consequences:** On older Pythons `pip install ronkyuu` quietly falls back to 0.9, which has the old
  vulnerabilities; the release notes should say so when relevant. The CI matrix is 3.12 to 3.15.
- **Links:** [#52](https://github.com/bear/ronkyuu/pull/52).

<a id="l005"></a>
## L005: Network calls have a default timeout and a response size cap

- **Status:** Accepted, shipped in 0.10.0
- **Context:** Requests had no timeout by default (so a slow or hostile server could hold a worker forever), the
  first request in `sendWebmention` ignored the caller's `headers` and `timeout`, and nothing limited how much of
  a response was read into memory. The spec asks receivers to limit time and size (4.2).
- **Decision:** A 30 second timeout and a 10 MiB cap on decoded bodies by default, through one shared `fetch()`
  helper. Passing `None` turns either off. `confirmRelMe` resolves at most 25 links per page.
- **Consequences:** Callers that fetch very large pages, or relied on waiting indefinitely, must opt out. An
  oversize response raises `ResponseTooLarge`, a `requests` exception, so existing `except` clauses catch it.
- **Links:** [#55](https://github.com/bear/ronkyuu/pull/55).

<a id="l006"></a>
## L006: `confirmRelMe` requires both directions and fails closed

- **Status:** Accepted, shipped in 0.10.0
- **Context:** `confirmRelMe` only checked that the resource linked to the profile; the profile's own links were
  fetched and never consulted, so any page could claim any profile. If both URLs were unreachable, both
  normalized to `None` and `None == None` made the result `True`.
- **Decision:** The profile must list the resource **and** the resource must list the profile (directly or through
  redirects), as the rel=me convention describes. If either URL cannot be fetched, the answer is `False`.
- **Consequences:** A deliberate behaviour change for callers that relied on one-way matching, recorded in the
  changelog.
- **Links:** [#54](https://github.com/bear/ronkyuu/pull/54).

<a id="l007"></a>
## L007: CI, branch protection and PyPI publishing

- **Status:** Accepted, December 2026
- **Context:** The project moved from Pipenv and Makefile to uv and just. CircleCI cannot report on pull requests
  from forks, which matters for outside contributors. PyPI trusted publishing does not support CircleCI.
- **Decision:**
  - GitHub Actions runs the checks on every pull request, including forks (read-only token, `pull_request`, never
    `pull_request_target`), and a `tests-passed` job is the single required check, so the matrix can change
    without touching branch protection. CircleCI remains for branch builds.
  - `main` requires a pull request and `tests-passed`; force pushes and deletions are blocked.
  - Releases are published by a manually triggered workflow that uses PyPI trusted publishing (no stored token),
    runs only from `main`, and pauses for the maintainer's approval in the `pypi` environment.
  - `v*` tags are immutable. Actions are pinned to commit SHAs, and the default workflow token is read-only.
  - These settings mirror parsedatetime's so the two projects behave the same.
- **Consequences:** A bad tag cannot be moved without the admin bypass, so tag only when the release commit is
  final. A new workflow must pin its actions or it will be rejected.
- **Links:** [#49](https://github.com/bear/ronkyuu/pull/49), `.github/workflows/`.

<a id="l008"></a>
## L008: Audit dependencies with `uv audit`

- **Status:** Accepted, 2026-12-23
- **Context:** `pip-audit` evaluated environment markers for the interpreter it ran on, so CI (Python 3.13)
  never looked at the versions locked for older Pythons. It reported "no known vulnerabilities" while
  vulnerable versions sat in `uv.lock` for other Python versions.
- **Decision:** `just audit` runs `uv audit --locked`, which reads `uv.lock` directly and covers every resolution
  fork, and exits non-zero on findings. `pip-audit` is removed.
- **Consequences:** `uv audit` is experimental in the pinned uv, so CI pins the uv version and the output needs a
  look after any uv upgrade.
- **Links:** [#52](https://github.com/bear/ronkyuu/pull/52).

<a id="l009"></a>
## L009: File issues for a phase when the phase starts

- **Status:** Accepted, 2026-12-23
- **Context:** The 1.0 plan has five phases. What is learned while implementing one phase (a spec reading that
  turns out wrong, a fix that is bigger than expected) can change the next, and a long list of issues filed up
  front would go stale.
- **Decision:** The tracking issue holds the checklist for the whole plan. Issues for the work items of a phase
  are filed when that phase starts, and linked back from the tracker and from [1.0-status.md](1.0-status.md).
- **Consequences:** Until a phase starts, its items are checklist lines, not issues. Anyone wanting to pick one up
  should ask on the tracking issue first.
- **Links:** [#59](https://github.com/bear/ronkyuu/issues/59).

<a id="l010"></a>
## L010: Known gaps are pinned as strict xfail tests, with guard tests beside them

- **Status:** Accepted, 2026-12-23
- **Context:** The review behind 1.0 found gaps by probing a loopback server. A probe that is not kept is lost,
  and a fix with no test that failed first has no proof it fixed anything.
- **Decision:** Each known gap gets an offline test in `tests/test_conformance_gaps.py`, stating what the spec
  requires and marked `xfail(strict=True, raises=...)`. The fix removes the marker in its own PR, and strict mode
  fails the run if it is forgotten. Next to them sit ordinary passing tests for behaviour a fix must not break.
  Tests use the real loopback server in `tests/conftest.py` for anything `httmock` cannot do (redirects, repeated
  headers, content types) and mock `requests.post` to assert whether a POST happens.
- **Consequences:** The gap tests name the tracking issue until per-gap issues exist ([L009](#l009)). Anyone fixing
  a gap deletes its marker; a contributor who sees an `XFAIL` should read the reason, not skip it.
- **Links:** [#61](https://github.com/bear/ronkyuu/issues/61), [#62](https://github.com/bear/ronkyuu/pull/62).

<a id="l011"></a>
## L011: A phase is not done until the gap review and the security review are clean

- **Status:** Accepted, 2026-12-23
- **Context:** Reviewing Phase 0 after it merged found real gaps in it: a redirect route around the planned
  internal-address check, address spellings no test covered, and no guard tests for behaviour that must not
  change. Finding those at the end of the next phase would have been more expensive.
- **Decision:** Every phase ends with an exit gate with two parts, a gap review and a security review (what they
  cover is in [1.0-status.md](1.0-status.md), "Phase exit gate"). A phase is not done, and the next phase does not
  start, until both are clean. Findings are fixed, recorded as a decision here, or moved to a named later phase.
- **Consequences:** Each phase carries a little review time. Gate results are recorded in the PR or the tracking
  issue, so the next maintainer can see what was checked.
- **Links:** [#59](https://github.com/bear/ronkyuu/issues/59).

<a id="l012"></a>
## L012: How internal endpoint addresses are recognised and refused

- **Status:** Accepted, 2026-12-23. Settles the open points of [L002](#l002), which decided *that* loopback and
  link-local endpoints are refused; this entry decides *how*. Decision 5 and the redirect consequence are
  **superseded by [L013](#l013)**; the rest stands.
- **Context:** The resolver on the machine that sends the webmention accepts spellings the `ipaddress` module
  rejects (`2130706433`, `0x7f.1` and `127.1` all resolve to `127.0.0.1`; `0177.0.0.1` is read as decimal), and
  `requests` connects through that same resolver. A hand-written parser of the hostname would disagree with the
  connector somewhere, and that gap is how such checks get bypassed. `requests` has no SSRF or CIDR facility of its
  own. `ipaddress.is_private` includes loopback, link-local and other ranges and has changed between Python
  releases, so it cannot express "refuse loopback and link-local, allow RFC 1918".
- **Decision:**
  1. Resolve the endpoint's host with `socket.getaddrinfo` and parse every address it returns with `ipaddress`.
     The endpoint is refused if **any** returned address is internal, so a name with one public and one internal
     address is refused.
  2. Unwrap IPv4-mapped IPv6 addresses (`addr.ipv4_mapped or addr`) before testing.
  3. An address is internal if it `is_loopback`, `is_link_local` or `is_unspecified` (`0.0.0.0` and `::` reach the
     local host on some systems). Private ranges (RFC 1918, `100.64.0.0/10`, `fc00::/7`) stay allowed, as in L002.
     The check uses these properties, or an explicit list of `ip_network` blocks, never `is_private` or `is_global`.
  4. A name that does not resolve is **not** refused: the POST fails with a connection error on its own.
  5. The POST is sent with `allow_redirects=False`. `301`, `302`, `307` and `308` responses are followed by
     re-POSTing the same body to `Location`, at most 5 hops, and the check runs on every hop. This replaces the
     existing retry after a 405, which re-POSTed to whatever `Location` said. Any other response is returned as is.
  6. When an endpoint is refused, `sendWebmention` returns `None` and adds a line to the debug output. Raising an
     exception is cleaner but belongs to the exception hierarchy of Phase 3.
  7. `allow_internal_endpoints=False` is a parameter of `sendWebmention` only, since `discoverEndpoint` never
     POSTs. When it is true, no address check runs.
- **Consequences:**
  - A server that redirects a POST with `301` or `302` now receives the POST again with the same body, where
    `requests` used to turn it into a GET and the server answered 405. This is a visible change and goes in the
    release notes.
  - The check is made before the connection, so DNS rebinding between the two cannot be ruled out. Pinning the
    vetted address in a custom adapter is possible and is left for later hardening. The documentation says so
    instead of claiming more than the check gives.
  - If `HTTP_PROXY` or `HTTPS_PROXY` is set, the proxy resolves the name and connects, so a local check says
    nothing about where the request goes. Behind a proxy the proxy is the control, and the documentation says so.
  - The tests for the other spellings (`2130706433`, `0x7f.1`) depend on the machine's resolver, so they patch
    `getaddrinfo` instead of trusting it.
- **Links:** [#69](https://github.com/bear/ronkyuu/issues/69), [#70](https://github.com/bear/ronkyuu/issues/70),
  [L002](#l002).

<a id="l013"></a>
## L013: Check endpoint addresses in a Session adapter; requests follows the redirects

- **Status:** Accepted, 2026-12-23. Supersedes decision 5 of [L012](#l012) and the consequence about re-POSTed
  redirects.
- **Context:** L012 decided to send the POST with `allow_redirects=False` and follow `301`, `302`, `307` and `308`
  ourselves, so that every hop could be checked. That worked, but it re-implemented what `requests` already does
  (the redirect limit, `TooManyRedirects`, `response.history`, dropping `Authorization` and `Cookie` when a
  redirect leaves the host), and it changed behaviour nobody had asked to change: a `301` or `302` re-POSTed the body
  where `requests` turns the request into a GET. A review of that draft found it would have resent the caller's
  credentials to another host. `requests` offers a place to hook every hop: a `Session` calls the mounted
  adapter's `send()` for the first request and again for every redirect.
- **Decision:**
  1. `sendWebmention` POSTs through a `requests.Session` with a small `HTTPAdapter` subclass mounted for `http://`
     and `https://`. Its `send()` resolves the request's host with `getaddrinfo` and refuses internal addresses as
     L012 decided (decisions 1 to 4 and 6 to 7 of L012 are unchanged).
  2. `requests` follows the redirects, with `session.max_redirects = 5`. Its handling of methods, history and
     credentials is kept. The existing retry after a `405` that follows a `301` stays, and goes through the same
     check because it uses the same session.
  3. With `allow_internal_endpoints=True` the adapter is not mounted.
- **Consequences:**
  - There is no change in how redirected POSTs are sent, so nothing about redirects goes in the release notes
    except that every hop is now checked. The 5-hop limit is lower than the `requests` default of 30.
  - The code is shorter and relies on `requests` for the hard parts. It does depend on `Session.send` calling the
    adapter for every hop, which `requests` documents and its tests cover.
  - The tests replace `HTTPAdapter.send` on the network side, so the real redirect logic runs in them.
  - A `Session` is now created per call, a first step towards the Phase 2 item "reuse a Session".
  - The limits in L012 stand: DNS rebinding between check and connection, and a configured proxy that resolves the
    name itself.
- **Links:** [#69](https://github.com/bear/ronkyuu/issues/69), [L012](#l012).
