[![Downloads](https://img.shields.io/pypi/v/ronkyuu.svg)](https://pypi.python.org/pypi/ronkyuu/)
[![Circle CI](https://circleci.com/gh/bear/ronkyuu.svg?style=svg)](https://circleci.com/gh/bear/ronkyuu)
[![CodeCov](http://codecov.io/github/bear/ronkyuu/coverage.svg?branch=master)](http://codecov.io/github/bear/ronkyuu)
[![Requirements Status](https://requires.io/github/bear/ronkyuu/requirements.svg?branch=master)](https://requires.io/github/bear/ronkyuu/requirements/?branch=master)

論及 ronkyuu - mention, reference to, touching upon

Python package to help with parsing, handling and other manipulations of the IndieWeb Toolkit items, such as:
* [Webmention](http://indiewebcamp.com/webmention)
 * Discovery of mentions in a publisher's post, the handling of finding what the Webmention callback is for the reference and also handling of incoming Webmention requests are handled.
* [RelMe](http://microformats.org/wiki/rel-me)
 * Take a source URL and a resource URL that is supposed to be a rel=me for the source and verify that it is.

See the examples/ directory for sample command line tools.

Because Ronkyuu uses [BeautifulSoup4](https://pypi.org/project/beautifulsoup4/) for it's amazing HTML wrangling ability, you have the option of enabling faster parsing via the [`lxml`](https://pypi.org/project/lxml/) package instead of the default [`html5lib`](https://pypi.org/project/html5lib/) package.

```
import ronkyuu

ronkyuu.setParser('lxml')
```

Network limits
--------------
Every function that fetches a URL takes a `timeout` (default 30 seconds) and the ones that read a page take `max_bytes` (default 10 MiB, measured after decompression); a larger response raises `ronkyuu.tools.ResponseTooLarge`, or is reported as a failure by `discoverEndpoint` and `sendWebmention`. Pass `None` to turn either limit off. Applications that accept URLs from strangers should also refuse private and loopback addresses; see `SECURITY.md`.

Contributors
============
* bear (Mike Taylor)
* kartikprabhu (Kartik Prabhu)

WebMentions
===========
findMentions(sourceURL, targetURL, ...)
---------------------------------------
Find all `<a />` elements in the html returned for a post.
If any have an `href` attribute that is not from the one of the items in domains, append it to our lists.

findEndpoint(html)
------------------
Search the given `html` content for all `<link />` elements and return any discovered WebMention URL.

discoverEndpoint(sourceURL, ...)
--------------------------------
Discover any WebMention endpoint for a given `sourceURL`.

sendWebmention(sourceURL, targetURL, webmention)
------------------------------------------------
Send to the `targetURL` a WebMention for the `sourceURL`.
The WebMention will be discovered if it is not given in the optional `webmention` parameter.

RelMe
=====
findRelMe(sourceURL)
--------------------
Find all `<a />` elements in the given html for a post.
If any have an href attribute that is `rel="me"` then include it in the result.

confirmRelMe(profileURL, resourceURL, profileRelMes, resourceRelMes)
--------------------------------------------------------------------
Determine if a given `resourceURL` is authoritative for the `profileURL`.
The list of `rel="me"` links will be discovered if not provided in the optional `profileRelMes` parameter or the `resourceRelMes` parameter.

Validators
==========
URLValidator class

TODO: fill in details of how to use

Requires
========
Python 3.12+ -- see `pyproject.toml` for the full list

Development uses [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/):

```
just sync    # create .venv and install dependencies
just check   # lint (ruff) + tests
just cov     # tests with coverage
just audit   # scan locked dependencies for known vulnerabilities
just upgrade # refresh uv.lock
```

Tests that need live network access are marked `network` and skipped by default; run them with `just test-all`.

For testing we use [httmock](https://pypi.python.org/pypi/httmock/) to mock the web calls.
