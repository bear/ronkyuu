# Security Policy

## Supported versions

Only the latest release of ronkyuu receives security fixes. If a
vulnerability affects an older release and a fix is practical, it may be
backported on a best-effort basis.

## Reporting a vulnerability

Please do not open a public issue or pull request for a security problem.

Report it privately through GitHub:
[Report a vulnerability](https://github.com/bear/ronkyuu/security/advisories/new)
(the **Security** tab, then **Report a vulnerability**).

Helpful details: the affected version(s), a minimal input or script that
reproduces the problem, and the impact you observed.

ronkyuu is maintained by volunteers, so responses are best-effort. We will
acknowledge a report, work on a fix, and publish a GitHub security advisory
once a fixed release is available. Reporters are credited in the advisory
unless they ask not to be.

## Scope notes

ronkyuu fetches and parses content from URLs supplied by the caller, for
example `findMentions()`, `discoverEndpoint()`, `sendWebmention()` and
`findRelMe()`. Applications that pass untrusted URLs or HTML to it, such as a
webmention receiver handling a `source` URL submitted by a stranger, should:

- refuse URLs that resolve to private, loopback or link-local addresses
  (server-side request forgery),
- pass a `timeout` where the function accepts one (for example `findMentions()`
  and `discoverEndpoint()`) so a slow server cannot hold a worker
  indefinitely, and
- bound the size of the responses they are willing to process.

These are the application's responsibility, not something the library enforces.
Vulnerabilities in ronkyuu's own parsing and URL handling are in scope.
