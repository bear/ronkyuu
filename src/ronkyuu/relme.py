"""
:copyright: (c) 2013-2021 by Mike Taylor and Kartik Prabhu
:license: MIT, see LICENSE for more details.

IndieWeb Rel=Me Tools
"""

from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .tools import (
    DEFAULT_MAX_BYTES,
    DEFAULT_MAX_REDIRECTS,
    DEFAULT_TIMEOUT,
    check_max_redirects,
    cleanURL,
    fetch,
    getParser,
    has_rel,
    normalizeURL,
)

# most rel="me" links that will be checked (one HEAD request each) per page
MAX_RELME_LINKS = 25


# see http://microformats.org/wiki/rel-me for the spec
#
# With a profile URL http://bear.im and a resource URL http://twitter.com/bear
# is the resource an authoritative relme of the profile?
#
#   within the profile URL the following rel="me" links appear
#     <a href="http://twitter.com/bear" rel="me">@bear</a>
#     <a href="https://github.com/bear" rel="me" class="u-url">GitHub</a>
#
#   within the resource URL the following rel="me" links appear
#     <a target="_blank" rel="me nofollow" href="https://t.co/ZK4BFjSq66" class="js-tooltip" title="https://bear.im">bear.im</a>
#   and redirects
#     https://t.co/ZK4BFjSq66 -> [301] -> https://bear.im
#
#   The answer would be yes because the normalized resource relme link matches our profile URL
#
# With a profile URL http://dreev.es and a resource URL https://twitter.com/dreev
# is the resource an authoritative relme of the profile?
#
#   The profile URL itself redirects:
#       http://dreev.es -> [301] -> http://ai.eecs.umich.edu/people/dreeves/
#     and contains the following rel="me" links:
#       <a href="https://twitter.com/dreev" rel="me"/>
#
#   The resource URL has the following rel="me" links
#       <a target="_blank" rel="me nofollow" href="https://t.co/PlBCqLVndT" class="js-tooltip" title="http://dreev.es</a>
#     and redirects
#       http://t.co/PlBCqLVndT -> [301] -> http://dreev.es -> [301] -> http://ai.eecs.umich.edu/people/dreeves/
#
#   The answer would be yes because the normalized profile URL matches the normalized resource relme link
#
#   Other questions:
#     would it also be yes because the given profile URL matches one of the resource relme link's redirect chain urls?
#     do we then consider it as authorative if the chain segments match for the redirect?
#     i.e.
#                                                                              http://dreev.es -> [301] -> http://ai.eecs.umich.edu/people/dreeves/
#  https://twitter.com/dreev -> [rel-me] -> http://t.co/PlBCqLVndT -> [301] -> http://dreev.es -> [301] -> http://ai.eecs.umich.edu/people/dreeves/
#


def findRelMe(sourceURL, timeout=DEFAULT_TIMEOUT, headers=None, max_bytes=DEFAULT_MAX_BYTES, max_redirects=DEFAULT_MAX_REDIRECTS):
    """Find all <a /> and <link /> elements in the given html for a post.

    If any have an href attribute and rel="me" then include
    it in the result. (Some servers, such as Firefish, put their rel="me"
    links in <link /> elements in the page head.)

    :param sourceURL: the URL for the post we are scanning
    :param timeout: timeout in seconds for the web request
    :param headers: optional headers to send
    :param max_bytes: largest response body to read; None for no limit
    :param max_redirects: most redirects to follow (default 20)
    :rtype: dictionary of RelMe references
    """
    return _find_relme(sourceURL, timeout, headers, max_bytes, max_redirects=max_redirects)


def _find_relme(sourceURL, timeout, headers, max_bytes, session=None, max_redirects=DEFAULT_MAX_REDIRECTS):
    """findRelMe, optionally reusing the connections of a requests Session"""
    r = fetch(sourceURL, headers=headers, timeout=timeout, max_bytes=max_bytes, session=session, max_redirects=max_redirects)
    result = {"status": r.status_code, "headers": r.headers, "history": r.history, "content": r.text, "relme": [], "url": sourceURL}
    if r.status_code == requests.codes.ok:  # pylint: disable=no-member
        dom = BeautifulSoup(r.text, getParser())
        for link in dom.find_all(["a", "link"]):
            href = link.get("href")
            if href is not None and has_rel(link, "me"):
                url = urlparse(href)
                if url is not None and url.scheme in ("http", "https"):
                    result["relme"].append(cleanURL(href))
    return result


def _links_to(links, target, targetNormalized, timeout=DEFAULT_TIMEOUT, session=None):
    """True if any of :links: is, or redirects to, the normalized :target:

    Exact matches are free. Resolving a link costs a request, so at most
    MAX_RELME_LINKS of them are resolved: a hostile page cannot make us fetch
    thousands of URLs.
    """
    if any(url in (target, targetNormalized) for url in links):
        return True
    return any(normalizeURL(url, timeout=timeout, session=session) == targetNormalized for url in links[:MAX_RELME_LINKS])


def confirmRelMe(
    profileURL, resourceURL, profileRelMes=None, resourceRelMes=None, timeout=DEFAULT_TIMEOUT, max_redirects=DEFAULT_MAX_REDIRECTS
):
    """Determine if a given :resourceURL: is authoritative for the :profileURL:

    Both directions must hold: the profile must list the resource as a
    rel="me" link, and the resource must list the profile. If either URL
    cannot be fetched the answer is False.

    TODO add https/http filtering for those who wish to limit/restrict urls to match fully
    TODO add code to ensure that each item in the redirect chain is authoritative

    :param profileURL: URL of the user
    :param resourceURL: URL of the resource to validate
    :param profileRelMes: optional list of rel="me" links within the profile URL
    :param resourceRelMes: optional list of rel="me" links found within resource URL
    :param timeout: timeout in seconds for each web request
    :param max_redirects: most redirects to follow for each request (default 20)
    :rtype: True if confirmed
    """
    # one Session for all the requests of this call: up to 2 pages and 50 links, often on the same few hosts
    with requests.Session() as session:
        session.max_redirects = check_max_redirects(max_redirects)
        profile = normalizeURL(profileURL, timeout=timeout, session=session)
        resource = normalizeURL(resourceURL, timeout=timeout, session=session)
        if profile is None or resource is None:
            return False

        if profileRelMes is None:
            profileRelMes = _find_relme(profileURL, timeout, None, DEFAULT_MAX_BYTES, session)["relme"]
        if resourceRelMes is None:
            resourceRelMes = _find_relme(resourceURL, timeout, None, DEFAULT_MAX_BYTES, session)["relme"]

        return _links_to(profileRelMes, resourceURL, resource, timeout, session) and _links_to(
            resourceRelMes, profileURL, profile, timeout, session
        )
