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
  (server-side request forgery). `sendWebmention()` already refuses to POST to
  an endpoint, or follow a redirect to one, that resolves to a loopback,
  link-local or unspecified address; private ranges such as 10.0.0.0/8 are
  still allowed, and so are all the URLs the other functions fetch,
- pass a `timeout` where the function accepts one (for example `findMentions()`
  and `discoverEndpoint()`) so a slow server cannot hold a worker
  indefinitely, and
- bound the size of the responses they are willing to process.

Those are the application's responsibility. The endpoint check in
`sendWebmention()` is a guard, not a sandbox: it looks at the addresses the
system resolver returns just before connecting, so a DNS answer that changes
between the check and the connection (DNS rebinding) is not caught, and when
`HTTP_PROXY` or `HTTPS_PROXY` is set the proxy resolves the name and connects,
so the check says nothing about where the request goes. The address lookup is not
covered by `timeout`, and IPv6 forms that embed an IPv4 address other than
IPv4-mapped ones (6to4, NAT64) are not unwrapped. Pass
`allow_internal_endpoints=True` to turn the check off, for example to send to a
test server on your own machine.
Vulnerabilities in ronkyuu's own parsing and URL handling are in scope.
