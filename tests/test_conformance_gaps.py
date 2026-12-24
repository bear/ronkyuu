"""
Known gaps against the W3C Webmention Recommendation (https://www.w3.org/TR/webmention/).

Each test states what the spec requires. While the gap exists the test is an expected failure
(`xfail(strict=True)`); when a fix makes it pass, strict mode fails the run until the marker is removed, so
the fix PR has to delete the marker. Gaps and their phase are listed in docs/1.0-status.md section 4, and the
plan is in the tracking issue (#59).

No gap is open at the moment, so no test below is an xfail. Add a new one with `gap()` when a review finds the
next gap.

`raises=AssertionError` means a test only counts as an expected failure if it fails on its assertion. A typo
or a broken fixture shows up as a real failure instead.
"""

from unittest import mock

import pytest

from ronkyuu import discoverEndpoint, findRelMe
from ronkyuu.tools import is_html

from .test_internal_endpoints import send

TRACKER = "gap against the W3C spec, tracked in #59: "


def gap(what, raises=AssertionError):
    return pytest.mark.xfail(strict=True, raises=raises, reason=TRACKER + what)


def endpoint(base, name):
    return discoverEndpoint(base + name, test_urls=False)[1]


# --- Phase 1: sender discovery ----------------------------------------------


def test_first_link_header_wins(server):
    # spec 3.1.2: the first HTTP Link header takes precedence
    assert endpoint(server, "/two-link-headers") == server + "/first"


def test_first_value_in_one_link_header_wins(server):
    assert endpoint(server, "/one-header-two-values") == server + "/a"


def test_link_header_commas_inside_the_url(server):
    # RFC 8288: commas are legal inside the angle brackets
    assert endpoint(server, "/comma-in-url") == server + "/wm?a=1,2"


def test_rel_is_case_insensitive_in_html(server):
    assert endpoint(server, "/upper-rel-html") == server + "/up"


def test_rel_is_case_insensitive_in_a_link_header(server):
    assert endpoint(server, "/upper-rel-header") == server + "/hdr"


def test_text_plain_body_is_not_searched_for_an_endpoint(server):
    # spec 3.1.2: look for <link>/<a> only "if the content type of the document is HTML"
    assert endpoint(server, "/text-body") is None


def test_json_body_is_not_searched_for_an_endpoint(server):
    assert endpoint(server, "/json-body") is None


@pytest.mark.parametrize("route", ["/relme-upper", "/relme-link-upper", "/relme-token-case"])
def test_relme_is_case_insensitive(server, route):
    assert findRelMe(server + route)["relme"] == ["https://social.example/@bear"]


# --- Rules that must not change while the gaps above are fixed (these pass today) ---


@pytest.mark.parametrize(("route", "expected"), [("/rel-multi-a", "/m1"), ("/rel-multi-b", "/m2")])
def test_webmention_among_several_rel_tokens_is_found(server, route, expected):
    assert endpoint(server, route) == server + expected


def test_link_header_beats_html(server):
    assert endpoint(server, "/header-and-html") == server + "/from-header"


def test_first_html_element_wins(server):
    assert endpoint(server, "/two-links") == server + "/l1"


@pytest.mark.parametrize(("route", "expected"), [("/xhtml", "/x"), ("/html-charset", "/c")])
def test_html_content_types_are_still_searched(server, route, expected):
    """Keep every HTML content type working when non-HTML bodies stop being searched."""
    assert endpoint(server, route) == server + expected


@pytest.mark.parametrize(
    ("content_type", "searched"),
    [
        ("text/html", True),
        ("TEXT/HTML; charset=utf-8", True),
        ("application/xhtml+xml", True),
        (None, True),  # no Content-Type at all: searched, as before
        ("text/plain", False),
        ("application/json", False),
        ("application/xml", False),
        ("text/htmlx", False),
    ],
)
def test_is_html(content_type, searched):
    response = mock.Mock(headers={} if content_type is None else {"content-type": content_type})
    assert is_html(response) is searched


def test_link_header_is_still_used_when_the_body_is_not_html():
    response = mock.Mock(status_code=200, url="https://x.example/", text="<link rel=webmention href=/body>")
    response.headers = {"content-type": "application/json", "link": '</hdr>; rel="webmention"'}
    assert discoverEndpoint("https://x.example/", test_urls=False, request=response)[1] == "https://x.example/hdr"


def test_relme_finds_a_multi_token_rel(server):
    assert findRelMe(server + "/relme-multi")["relme"] == ["https://social.example/@bear"]


# --- Phase 2: sender polish -------------------------------------------------


def test_discovery_user_agent_mentions_webmention(server, requests_seen):
    discoverEndpoint(server + "/page", test_urls=False)
    agents = [headers.get("User-Agent", "") for _, headers in requests_seen]
    assert agents and all("Webmention" in agent for agent in agents)


def test_post_user_agent_mentions_webmention(server):
    _, transport = send(server + "/to-private")
    assert "Webmention" in transport.sent[0].headers["User-Agent"]


def test_every_request_has_the_default_user_agent(server, requests_seen):
    """GET, HEAD and POST all identify as ronkyuu and Webmention (spec 3.1.2)."""
    from ronkyuu import __version__
    from ronkyuu.tools import getURLChain

    discoverEndpoint(server + "/page", test_urls=False)
    getURLChain(server + "/page")
    _, transport = send(server + "/to-private")
    agents = [headers.get("User-Agent") for _, headers in requests_seen] + [transport.sent[0].headers["User-Agent"]]
    assert len(agents) >= 3
    assert all(agent.startswith(f"ronkyuu/{__version__} Webmention ") for agent in agents)


@pytest.mark.parametrize("name", ["User-Agent", "user-agent", "USER-AGENT"])
def test_a_callers_user_agent_wins(server, requests_seen, name):
    discoverEndpoint(server + "/page", test_urls=False, headers={name: "mine/1"})
    assert [{k.lower(): v for k, v in headers.items()}.get("user-agent") for _, headers in requests_seen] == ["mine/1"]
    _, transport = send(server + "/to-private", headers={name: "mine/1"})
    assert transport.sent[0].headers["User-Agent"] == "mine/1"  # requests headers are case-insensitive


def test_the_callers_headers_are_not_changed(server):
    headers = {"Accept": "text/html"}
    discoverEndpoint(server + "/page", test_urls=False, headers=headers)
    assert headers == {"Accept": "text/html"}
