"""
:copyright: (c) 2013-2020 by Mike Taylor and Kartik Prabhu
:license: MIT, see LICENSE for more details.
"""

import unittest
from pathlib import Path
from unittest import mock

import requests
from httmock import HTTMock, all_requests

from ronkyuu import confirmRelMe, findRelMe
from ronkyuu import relme as relme_module
from ronkyuu.tools import cleanURL, fetch, getURLChain

profile_url = cleanURL("https://bear.im")
redirect_url = cleanURL("http://code-bear.com")
twitter_url = cleanURL("https://twitter.com/bear")
t_co_url = cleanURL("https://t.co/ZK4BFjSq66")
other_url = cleanURL("https://tantek.com")

profile_html = Path("./tests/data/relme_bear.html").read_text()
twitter_html = Path("./tests/data/relme_twitter_bear.html").read_text()
other_html = Path("./tests/data/relme_tantek.html").read_text()


@all_requests
def _mock(url, request):  # pylint: disable=unused-argument
    if url.netloc == "code-bear.com":
        return profile_html
    if url.netloc == "bear.im":
        return profile_html
    if url.netloc == "twitter.com":
        return twitter_html
    return other_html


class TestProfileURLParsing(unittest.TestCase):
    def runTest(self):
        with HTTMock(_mock):
            relme = findRelMe(profile_url)
            assert len(relme["relme"]) > 0
            assert profile_url in relme["relme"]


class TestTargetURLParsing(unittest.TestCase):
    def runTest(self):
        with HTTMock(_mock):
            relme = findRelMe(twitter_url)
            assert len(relme["relme"]) > 0
            assert t_co_url in relme["relme"]


class TestInvalidRelMeSimple(unittest.TestCase):
    def runTest(self):
        with HTTMock(_mock):
            relmeProfile = findRelMe(profile_url)
            relmeOtherProfile = findRelMe(other_url)
            assert not confirmRelMe(profile_url, other_url, relmeProfile["relme"], relmeOtherProfile["relme"])


# class TestConfirmRelMeSimple(unittest.TestCase):
#     """Test a relme case where the resource URL directly maps
#     to the profile URL's relme list
#     """
#     def runTest(self):
#         with HTTMock(_mock):
#             relmeProfile = findRelMe(profile_url)
#             relmeTarget  = findRelMe(twitter_url)

#             assert confirmRelMe(profile_url, twitter_url, relmeProfile['relme'], relmeTarget['relme'])

# class TestConfirmRelMeRedirect(unittest.TestCase):
#     """Test a relme case where the resource URL in-directly maps
#     to the profile URL's relme list because the profile URL itself
#     is a redirect.
#     """
#     def runTest(self):
#         with HTTMock(_mock):
#             relmeProfile = findRelMe(redirect_url)
#             relmeTarget  = findRelMe(twitter_url)

#             assert confirmRelMe(profile_url, twitter_url, relmeProfile['relme'], relmeTarget['relme'])


class TestRelMeInLinkElement(unittest.TestCase):
    """rel="me" can be on <link> in the head as well as on <a>"""

    html = (
        "<html><head>"
        '<link rel="me" href="https://social.example/@bear">'
        '<link rel="me authn" href="https://other.example/bear">'
        '<link rel="stylesheet" href="https://cdn.example/style.css">'
        '<link rel="me">'
        "</head><body>"
        '<a rel="me nofollow" href="https://github.example/bear">GitHub</a>'
        '<a href="https://unrelated.example/">no rel</a>'
        "</body></html>"
    )

    def runTest(self):
        @all_requests
        def page(url, request):  # pylint: disable=unused-argument
            return self.html

        with HTTMock(page):
            found = findRelMe("https://bear.example/")["relme"]
        assert sorted(found) == [
            "https://github.example/bear",
            "https://other.example/bear",
            "https://social.example/@bear",
        ]


# --- one Session per confirmRelMe call (connection reuse) ---------------------


def test_confirm_uses_one_session_for_every_request(server):
    """Two redirecting links per side are resolved with HEAD; all of it goes through the same Session."""

    seen = []
    real = requests.Session.request

    def spy(self, *args, **kwargs):
        seen.append(id(self))
        return real(self, *args, **kwargs)

    with mock.patch.object(requests.Session, "request", spy):
        result = confirmRelMe(
            server + "/page",
            server + "/dir/new",
            profileRelMes=[server + "/a", server + "/old"],
            resourceRelMes=[server + "/short", server + "/b"],
        )
    assert result is False
    assert len(seen) >= 6  # 2 normalizations of the pages and 4 of the links
    assert len(set(seen)) == 1


def test_confirm_passes_its_session_to_the_page_fetches():
    sessions = []

    def fake_fetch(url, headers=None, timeout=None, max_bytes=None, session=None, **kwargs):
        sessions.append(session)
        return mock.Mock(status_code=200, headers={}, history=[], text="")

    def fake_normalize(url, timeout=None, session=None, **kwargs):
        sessions.append(session)
        return url

    with mock.patch.object(relme_module, "fetch", fake_fetch), mock.patch.object(relme_module, "normalizeURL", fake_normalize):
        relme_module.confirmRelMe("https://a.example/", "https://b.example/")
    assert len(sessions) == 4  # 2 normalizations, 2 page fetches
    assert all(isinstance(s, requests.Session) for s in sessions)
    assert len({id(s) for s in sessions}) == 1


def test_fetch_and_the_url_helpers_use_a_given_session():
    session = mock.Mock()
    session.get.return_value = mock.Mock(status_code=200, headers={}, iter_content=lambda chunk_size: iter([b"x"]))
    session.head.return_value = mock.Mock(status_code=200, history=[])
    fetch("https://a.example/", session=session)
    getURLChain("https://a.example/", session=session)
    assert session.get.called
    assert session.head.called
