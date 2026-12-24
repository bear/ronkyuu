[![Downloads](https://img.shields.io/pypi/v/ronkyuu.svg)](https://pypi.python.org/pypi/ronkyuu/)
[![Circle CI](https://circleci.com/gh/bear/ronkyuu.svg?style=svg)](https://circleci.com/gh/bear/ronkyuu)
[![CodeCov](http://codecov.io/github/bear/ronkyuu/coverage.svg?branch=master)](http://codecov.io/github/bear/ronkyuu)

論及 ronkyuu - mention, reference to, touching upon

Python package to help with parsing, handling and other manipulations of the IndieWeb Toolkit items, such as:

* [Webmention](http://indiewebcamp.com/webmention)
  * Discovery of mentions in a publisher's post, finding the Webmention endpoint for a reference, and sending Webmentions.
  * Tools for the receiving side too: verifying that a `source` really links to your `target`. Ronkyuu does not run a web server, so you provide the `/webmention` endpoint yourself (see [Receiving webmentions](#receiving-webmentions)).
* [RelMe](http://microformats.org/wiki/rel-me)
  * Take a source URL and a resource URL that is supposed to be a rel=me for the source and verify that it is.

See the examples/ directory for sample command line tools.

Because Ronkyuu uses [BeautifulSoup4](https://pypi.org/project/beautifulsoup4/) for it's amazing HTML wrangling ability, you have the option of enabling faster parsing via the [`lxml`](https://pypi.org/project/lxml/) package instead of the default [`html5lib`](https://pypi.org/project/html5lib/) package.

```python
import ronkyuu

ronkyuu.setParser("lxml")
```

## Network limits

Every function that fetches a URL takes a `timeout` (default 30 seconds) and the ones that read a page take `max_bytes` (default 10 MiB, measured after decompression). A larger response raises `ronkyuu.tools.ResponseTooLarge`, or is reported as a failure by `discoverEndpoint` and `sendWebmention`.
*Note*: Pass `None` to turn either limit off.

`sendWebmention` refuses to POST to an endpoint, or follow a redirect from it, that is a loopback, link-local or unspecified address. 
*Note*: Pass `allow_internal_endpoints=True` to allow it, if you are POSTing to a test server.

At most 20 redirects are followed for each page fetched (pass `max_redirects` to change it: an integer, `0` follows none; unlike `timeout` it cannot be `None`), and the POST of a webmention follows at most 5.

Requests identify themselves as `ronkyuu/<version> Webmention (+https://github.com/bear/ronkyuu)`. Pass your own `User-Agent` in `headers` to change it.

Applications that accept URLs from strangers should also refuse private and loopback addresses for the pages they fetch; see `SECURITY.md`.

## Contributors

* bear (Mike Taylor)
* kartikprabhu (Kartik Prabhu)

## WebMentions

### findMentions(sourceURL, targetURL, ...)

Find all `<a />` elements in the html returned for a post.
If any have an `href` attribute that is not from the one of the items in domains, append it to our lists.

### Receiving webmentions

Ronkyuu does not listen for requests: your web application provides a `/webmention` endpoint that accepts a `POST` with `source` and `target` form fields (and optionally `vouch`). Ronkyuu helps with the verification step, once you have those two values:

```python
import ronkyuu


def verify_webmention(source, target):
    """Call from your /webmention handler. Returns True if `source` links to `target`."""
    # 1. check that `target` is a page you actually serve (your code)
    # 2. fetch the source and look for a link to the target
    mentions = ronkyuu.findMentions(source, targetURL=target)
    return mentions["status"] == 200 and target in mentions["refs"]
```

Respond with `202 Accepted` and verify in the background if you can, and reject sources you do not want to fetch. The `source` URL comes from a stranger, so see `SECURITY.md` about refusing private and loopback addresses; `findMentions` applies a timeout and a response size limit by default.

### findEndpoint(html)

Search the given `html` content for all `<link />` elements and return any discovered WebMention URL.

### discoverEndpoint(sourceURL, ...)

Discover any WebMention endpoint for a given `sourceURL`.

ronkyuu does not cache anything: every call to `discoverEndpoint`, and every `sendWebmention` without a `webmention` argument, fetches the page again. The Webmention spec (section 5.3) says senders should respect cache headers (`Cache-Control`, `Expires`) when they look for an endpoint, so if you send many mentions to the same target, keep the endpoint yourself for as long as those headers allow and pass it as `webmention`. If you fetch the page yourself, hand the response to `discoverEndpoint(..., request=response)` to avoid a second GET. `discoverEndpoint` returns only the status and the endpoint, not the response headers, so you need your own response to read them.

### sendWebmention(sourceURL, targetURL, webmention)

Send to the `targetURL` a WebMention for the `sourceURL`.
The WebMention will be discovered if it is not given in the optional `webmention` parameter.

## RelMe

### findRelMe(sourceURL)

Find all `<a />` and `<link />` elements in the given html for a post.
If any have an href attribute and `rel="me"` then include it in the result.

### confirmRelMe(profileURL, resourceURL, profileRelMes, resourceRelMes)

Determine if a given `resourceURL` is authoritative for the `profileURL`. Both must link to each other with `rel="me"` (directly or through redirects), and `False` is returned if either cannot be fetched.
The list of `rel="me"` links will be discovered if not provided in the optional `profileRelMes` parameter or the `resourceRelMes` parameter.

## Validators

URLValidator class

TODO: fill in details of how to use

## Requires

Python 3.12+ -- see `pyproject.toml` for the full list

Development uses [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/):

```text
just sync    # create .venv and install dependencies
just check   # lint (ruff) + tests
just cov     # tests with coverage
just audit   # scan locked dependencies for known vulnerabilities
just upgrade # refresh uv.lock
```

Tests that need live network access are marked `network` and skipped by default; run them with `just test-all`.

Tests marked `xfail(strict=True)` in `tests/test_conformance_gaps.py` pin known gaps against the Webmention spec. They are
expected to fail today; the pull request that fixes a gap removes its marker. See `docs/1.0-status.md`.

For testing we use [httmock](https://pypi.python.org/pypi/httmock/) to mock the web calls.
