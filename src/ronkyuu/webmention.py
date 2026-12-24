"""
:copyright: (c) 2013-2021 by Mike Taylor and Kartik Prabhu
:license: MIT, see LICENSE for more details.

IndieWeb Webmention Tools
"""

from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter

from .tools import (  # noqa: F401 - setParser is re-exported
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_REDIRECTS,
    DEFAULT_TIMEOUT,
    fetch,
    getParser,
    has_rel,
    is_html,
    is_internal_host,
    parse_link_header,
    setParser,
    with_user_agent,
)
from .validators import URLValidator

# User Aaron posts a blog post on his blog
# User Barnaby writes post on his blog that links to Aaron's post.
# After publishing the post (i.e. it has a URL), Barnaby's server notices this link as part of the publishing process
# Barnaby's server does webmention discovery on Aaron's post to find its webmention endpoint (if not found, process stops)
# Barnaby's server sends a webmention to Aaron's post's webmention endpoint with
#     source set to Barnaby's post's permalink
#     target set to Aaron's post's permalink.
# Aaron's server receives the webmention
# Aaron's server verifies that target (after following redirects) in the webmention is a valid permalink on Aaron's blog (if not, processing stops)
# Aaron's server verifies that the source (when retrieved, after following
# redirects) in the webmention contains a hyperlink to the target (if not,
# processing stops)


def findMentions(
    sourceURL,
    targetURL=None,
    exclude_domains=None,
    content=None,
    test_urls=True,
    headers=None,
    timeout=DEFAULT_TIMEOUT,
    max_bytes=DEFAULT_MAX_BYTES,
    max_redirects=DEFAULT_MAX_REDIRECTS,
):
    """Find all <a /> elements in the given html for a post. Only scan html element matching all criteria in look_in.

    optionally the content to be scanned can be given as an argument.

    If any have an href attribute that is not from the
    one of the items in exclude_domains, append it to our lists.

    :param sourceURL: the URL for the post we are scanning
    :param exclude_domains: a list of domains to exclude from the search
    :type exclude_domains: list
    :param content: the content to be scanned for mentions
    :param look_in: dictionary with name, id and class_. only element matching all of these will be scanned
    :param test_urls: optional flag to test URLs for validation
    :param headers: optional headers to send with any web requests
    :type headers: dict
    :param timeout: optional timeout for web requests
    :type timeout: float
    :param max_bytes: largest response body to read; None for no limit
    :type max_bytes: int
    :param max_redirects: most redirects to follow when fetching a page (default 20)
    :type max_redirects: int
    :rtype: dictionary of Mentions
    """
    __doc__ = None  # pylint: disable=redefined-builtin

    if exclude_domains is None:
        exclude_domains = []
    if headers is None:
        headers = {}
    if test_urls:
        URLValidator(message="invalid source URL")(sourceURL)

    if content:
        result = {
            "status": requests.codes.ok,  # pylint: disable=no-member
            "headers": None,
        }
    else:
        r = fetch(sourceURL, headers=headers, timeout=timeout, max_bytes=max_bytes, max_redirects=max_redirects)
        result = {"status": r.status_code, "headers": r.headers}
        # Check for character encodings and use 'correct' data
        if "charset" in r.headers.get("content-type", ""):
            content = r.text
        else:
            content = r.content

    result.update({"refs": set(), "post-url": sourceURL})

    if result["status"] == requests.codes.ok:  # pylint: disable=no-member
        # Allow passing BS doc as content
        if isinstance(content, BeautifulSoup):
            __doc__ = content
            # result.update({'content': unicode(__doc__)})
            result.update({"content": str(__doc__)})
        else:
            __doc__ = BeautifulSoup(content, getParser())
            result.update({"content": content})

        # try to find first h-entry else use full document
        entry = __doc__.find(class_="h-entry") or __doc__

        # Allow finding particular URL
        if targetURL:
            # find only targetURL
            all_links = entry.find_all("a", href=targetURL)
        else:
            # find all links with a href
            all_links = entry.find_all("a", href=True)
        for link in all_links:
            href = link.get("href", None)
            if href:
                url = urlparse(href)

                if url.scheme in ("http", "https"):
                    if url.hostname and url.hostname not in exclude_domains:
                        result["refs"].add(href)
    return result


def findEndpoint(html):
    """Search the given html content for all <link /> elements
    and return any discovered WebMention URL.

    :param html: html content
    :rtype: WebMention URL
    """
    poss_rels = ["webmention", "http://webmention.org", "http://webmention.org/", "https://webmention.org", "https://webmention.org/"]

    # find elements with correct rels and a href value
    all_links = BeautifulSoup(html, getParser()).find_all(href=True)
    for link in all_links:
        if not has_rel(link, *poss_rels):
            continue
        s = link.get("href", None)
        if s is not None:
            return s

    return None


def discoverEndpoint(
    sourceURL,
    test_urls=True,
    headers=None,
    timeout=DEFAULT_TIMEOUT,
    request=None,
    debug=False,
    max_bytes=DEFAULT_MAX_BYTES,
    max_redirects=DEFAULT_MAX_REDIRECTS,
):
    """Discover any WebMention endpoint for a given URL.

    :param link: URL to discover WebMention endpoint
    :param test_urls: optional flag to test URLs for validation
    :param headers: optional headers to send with any web requests
    :type headers dict
    :param timeout: optional timeout for web requests
    :type timeout: float
    :param max_bytes: largest response body to read; None for no limit
    :type max_bytes: int
    :param max_redirects: most redirects to follow when fetching a page (default 20)
    :type max_redirects: int
    :param request: optional Requests request object to avoid another GET
    :rtype: tuple (status_code, URL, [debug])

    Nothing is cached: every call fetches the page. Spec section 5.3 says senders should respect cache headers
    (Cache-Control, Expires) when discovering an endpoint, so a caller that sends many mentions to one target
    should keep the endpoint for as long as those headers allow. The response headers are not returned; fetch the
    page yourself, read them, and pass the response as :request:.
    """
    if headers is None:
        headers = {}
    if test_urls:
        URLValidator(message="invalid URL")(sourceURL)

    # status, webmention
    endpointURL = None
    debugOutput = []
    try:
        if request is not None:
            targetRequest = request
        else:
            targetRequest = fetch(sourceURL, headers=headers, timeout=timeout, max_bytes=max_bytes, max_redirects=max_redirects)
        returnCode = targetRequest.status_code
        debugOutput.append(f"{returnCode} {sourceURL}")
        if returnCode == requests.codes.ok:  # pylint: disable=no-member
            try:
                linkHeader = parse_link_header(targetRequest.headers["link"])
                endpointURL = (
                    linkHeader.get("webmention", "")
                    or linkHeader.get("http://webmention.org", "")
                    or linkHeader.get("http://webmention.org/", "")
                    or linkHeader.get("https://webmention.org", "")
                    or linkHeader.get("https://webmention.org/", "")
                )
                # force searching in the HTML if not found
                if not endpointURL:
                    raise AttributeError
                debugOutput.append("found in link headers")
            except (KeyError, AttributeError):
                if is_html(targetRequest):
                    endpointURL = findEndpoint(targetRequest.text)
                    if endpointURL:
                        debugOutput.append("found in body")
                else:
                    debugOutput.append(f"body not searched: not HTML ({targetRequest.headers.get('content-type')})")
            if endpointURL is not None:
                # a relative endpoint is relative to the page it was found on, after redirects
                endpointURL = urljoin(targetRequest.url or sourceURL, endpointURL)
    except (
        requests.exceptions.RequestException,
        requests.exceptions.ConnectionError,
        requests.exceptions.HTTPError,
        requests.exceptions.URLRequired,
        requests.exceptions.TooManyRedirects,
        requests.exceptions.Timeout,
    ) as error:
        debugOutput.append(f"exception during GET request: {error.__class__.__name__} {error}")
        returnCode = 500
    debugOutput.append(f"returnCode: {returnCode} - endpointURL: {endpointURL}")
    if debug:
        return (returnCode, endpointURL, debugOutput)
    return (returnCode, endpointURL)


# redirects from the endpoint that are followed before giving up
MAX_POST_REDIRECTS = 5


class _InternalEndpoint(Exception):
    """The endpoint, or a redirect from it, is a loopback, link-local or unspecified address"""


class _GuardedAdapter(HTTPAdapter):
    """Refuses to connect to an internal address (decision L012, L013)

    A Session calls send() for the first request and again for every redirect, so one check here covers every hop
    while requests follows the redirects itself.
    """

    def send(self, request, *args, **kwargs):  # pylint: disable=arguments-differ
        host = urlparse(request.url).hostname
        if host and is_internal_host(host):
            raise _InternalEndpoint(host)
        return super().send(request, *args, **kwargs)


def _session(allow_internal):
    session = requests.Session()
    session.max_redirects = MAX_POST_REDIRECTS
    if not allow_internal:
        adapter = _GuardedAdapter()
        session.mount("http://", adapter)
        session.mount("https://", adapter)
    return session


def sendWebmention(
    sourceURL,
    targetURL,
    webmention=None,
    test_urls=True,
    vouchDomain=None,
    headers=None,
    timeout=DEFAULT_TIMEOUT,
    debug=False,
    max_bytes=DEFAULT_MAX_BYTES,
    allow_internal_endpoints=False,
    max_redirects=DEFAULT_MAX_REDIRECTS,
):
    """Send to the :targetURL: a WebMention for the :sourceURL:

    The WebMention will be discovered if not given in the :webmention:
    parameter.

    :param sourceURL: URL that is referencing :targetURL:
    :param targetURL: URL of mentioned post
    :param webmention: optional WebMention endpoint
    :param test_urls: optional flag to test URLs for validation
    :param headers: optional headers to send with any web requests
    :type headers dict
    :param timeout: optional timeout for web requests
    :type timeout: float
    :param max_bytes: largest response body to read; None for no limit
    :type max_bytes: int
    :param max_redirects: most redirects to follow when fetching a page (default 20); the POST of the webmention itself follows at most 5
    :type max_redirects: int
    :param allow_internal_endpoints: send even if the endpoint, or a redirect from it, is a loopback, link-local
        or unspecified address. By default such an endpoint is refused (spec 4.3 and 4.5) and None is returned.
    :type allow_internal_endpoints: bool

    :rtype: HTTPrequest object if WebMention endpoint was valid
    """
    if headers is None:
        headers = {}
    if test_urls:
        v = URLValidator()
        v(sourceURL)
        v(targetURL)

    debugOutput = []
    originalURL = targetURL
    result = None
    try:
        targetRequest = fetch(targetURL, headers=headers, timeout=timeout, max_bytes=max_bytes, max_redirects=max_redirects)

        if targetRequest.status_code == requests.codes.ok:  # pylint: disable=no-member
            if targetRequest.history and targetRequest.url:
                targetURL = targetRequest.url
                debugOutput.append(f"targetURL redirected: {targetURL}")
        if webmention is None:
            wResult = discoverEndpoint(targetURL, headers=headers, timeout=timeout, request=targetRequest, debug=debug)
            if debug:
                wStatus, wUrl, wDebug = wResult
                debugOutput.append("[endpointDiscovery: {}]".format(" - ".join(wDebug)))
            else:
                wStatus, wUrl = wResult
        else:
            wStatus = 200
            wUrl = webmention
        debugOutput.append(f"endpointURL: {wUrl} (status: {wStatus})")
        if wStatus == requests.codes.ok and wUrl is not None:  # pylint: disable=no-member
            if test_urls:
                v(wUrl)
            payload = {"source": sourceURL, "target": originalURL}
            if vouchDomain is not None:
                payload["vouch"] = vouchDomain
            post_headers = with_user_agent(headers)
            with _session(allow_internal_endpoints) as session:
                result = session.post(wUrl, data=payload, headers=post_headers, timeout=timeout)
                debugOutput.append(f"POST {wUrl} -- {result.status_code}")
                if result.status_code == 405 and len(result.history) > 0:
                    redirect = result.history[-1]
                    if redirect.status_code == 301 and "Location" in redirect.headers:
                        result = session.post(redirect.headers["Location"], data=payload, headers=post_headers, timeout=timeout)
                        debugOutput.append("redirected POST {} -- {}".format(redirect.headers["Location"], result.status_code))
    except _InternalEndpoint as error:
        result = None
        debugOutput.append(f"refused: {error} is an internal address (pass allow_internal_endpoints=True to send anyway)")
    except (
        requests.exceptions.RequestException,
        requests.exceptions.ConnectionError,
        requests.exceptions.HTTPError,
        requests.exceptions.URLRequired,
        requests.exceptions.TooManyRedirects,
        requests.exceptions.Timeout,
    ) as error:
        debugOutput.append(f"exception during POST request: {error.__class__.__name__} {error}")

    if debug:
        return result, debugOutput
    return result
