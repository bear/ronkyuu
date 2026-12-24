"""
Known gaps against the W3C Webmention Recommendation (https://www.w3.org/TR/webmention/).

Each test states what the spec requires. While the gap exists the test is an expected failure
(`xfail(strict=True)`); when a fix makes it pass, strict mode fails the run until the marker is removed, so
the fix PR has to delete the marker. Gaps and their phase are listed in docs/1.0-status.md section 4, and the
plan is in the tracking issue (#59).

`raises=AssertionError` means a test only counts as an expected failure if it fails on its assertion. A typo
or a broken fixture shows up as a real failure instead.
"""

import socket
from unittest import mock

import pytest

from ronkyuu import discoverEndpoint, findRelMe, sendWebmention
from ronkyuu.tools import is_html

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


# --- Phase 1: refuse internal endpoints by default (L002, L012) -------------
# Refuse loopback and link-local endpoints unless allow_internal_endpoints=True.
# The endpoint is where the webmention is POSTed to; fetching the target page is unaffected.


def send(target, **kwargs):
    """sendWebmention with the POST replaced by a mock; returns (result, the mock)."""
    with mock.patch("ronkyuu.webmention.requests.post") as post:
        post.return_value = mock.Mock(status_code=202, history=[])
        result = sendWebmention("https://me.example/source", target, test_urls=False, **kwargs)
    return result, post


def test_discovered_loopback_endpoint_is_refused(server):
    _, post = send(server + "/to-loopback")
    assert not post.called


def test_discovered_localhost_endpoint_is_refused(server):
    _, post = send(server + "/to-localhost")
    assert not post.called


def test_discovered_link_local_endpoint_is_refused(server):
    _, post = send(server + "/to-linklocal")
    assert not post.called


def test_supplied_loopback_endpoint_is_refused(server):
    _, post = send(server + "/page", webmention="http://127.0.0.1:9/wm")
    assert not post.called


@pytest.mark.parametrize(
    "endpoint_url",
    [
        "http://127.0.0.2/wm",  # all of 127.0.0.0/8 is loopback (spec 4.3)
        "http://[::1]/wm",
        "http://[fe80::1]/wm",
        "http://[::ffff:127.0.0.1]/wm",  # IPv4-mapped loopback
    ],
)
def test_other_loopback_and_link_local_spellings_are_refused(server, endpoint_url):
    _, post = send(server + "/page", webmention=endpoint_url)
    assert not post.called


def test_hostname_resolving_to_loopback_is_refused(server):
    real = socket.getaddrinfo

    def fake(host, *args, **kwargs):
        return real("127.0.0.1" if host == "internal.example" else host, *args, **kwargs)

    with mock.patch("socket.getaddrinfo", fake):
        _, post = send(server + "/page", webmention="http://internal.example/wm")
    assert not post.called


def test_retry_after_405_does_not_reach_an_internal_address(server):
    # The endpoint is public; it answers 405 after a 301 pointing at loopback.
    # sendWebmention re-POSTs to that Location, so the check on the endpoint is not enough.
    redirect = mock.Mock(status_code=301, headers={"Location": "http://127.0.0.1:9/wm"})
    with mock.patch("ronkyuu.webmention.requests.post") as post:
        post.return_value = mock.Mock(status_code=405, history=[redirect])
        sendWebmention("https://me.example/source", server + "/page", webmention="https://public.example/wm", test_urls=False)
    assert [call.args[0] for call in post.call_args_list] == ["https://public.example/wm"]


def test_supplied_link_local_endpoint_is_refused(server):
    _, post = send(server + "/page", webmention="http://169.254.169.254/latest/meta-data")
    assert not post.called


def test_opt_in_allows_a_loopback_endpoint(server):
    _, post = send(server + "/to-loopback", allow_internal_endpoints=True)
    assert post.called


@pytest.mark.parametrize("endpoint_url", ["http://0.0.0.0/wm", "http://[::]/wm"])
def test_unspecified_addresses_are_refused(server, endpoint_url):
    _, post = send(server + "/page", webmention=endpoint_url)
    assert not post.called


@pytest.mark.parametrize("spelling", ["2130706433", "0x7f.1", "127.1"])
def test_unusual_spellings_are_judged_by_what_the_resolver_returns(server, spelling):
    """The resolver of the machine decides what a spelling means, so the tests patch it."""
    real = socket.getaddrinfo

    def fake(host, *args, **kwargs):
        return real("127.0.0.1" if host == spelling else host, *args, **kwargs)

    with mock.patch("socket.getaddrinfo", fake):
        _, post = send(server + "/page", webmention=f"http://{spelling}/wm")
    assert not post.called


def test_one_internal_address_among_several_refuses_the_endpoint(server):
    real = socket.getaddrinfo

    def fake(host, *args, **kwargs):
        if host == "mixed.example":
            return real("93.184.216.34", *args, **kwargs) + real("127.0.0.1", *args, **kwargs)
        return real(host, *args, **kwargs)

    with mock.patch("socket.getaddrinfo", fake):
        _, post = send(server + "/page", webmention="http://mixed.example/wm")
    assert not post.called


def test_a_name_that_does_not_resolve_is_not_refused(server):
    _, post = send(server + "/page", webmention="http://does-not-exist.invalid/wm")
    assert post.called


def test_a_refused_endpoint_returns_none_and_says_why(server):
    with mock.patch("ronkyuu.webmention.requests.post") as post:
        result, debug = sendWebmention("https://me.example/source", server + "/to-loopback", test_urls=False, debug=True)
    assert result is None
    assert not post.called
    assert any(line.startswith("refused: 127.0.0.1") for line in debug)


def test_the_opt_in_skips_every_check(server):
    for url in ("http://[::1]/wm", "http://169.254.169.254/x"):
        _, post = send(server + "/page", webmention=url, allow_internal_endpoints=True)
        assert post.called


# --- redirects from the endpoint (L012) ---


def _redirect(status, location):
    return mock.Mock(status_code=status, headers={"Location": location})


def send_with_responses(server, responses, **kwargs):
    with mock.patch("ronkyuu.webmention.requests.post", side_effect=responses) as post:
        result = sendWebmention(
            "https://me.example/source", server + "/page", webmention="https://public.example/wm", test_urls=False, **kwargs
        )
    return result, post


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_a_redirect_is_followed_with_the_same_body(server, status):
    ok = mock.Mock(status_code=202, headers={})
    result, post = send_with_responses(server, [_redirect(status, "/moved"), ok])
    assert result is ok
    assert [call.args[0] for call in post.call_args_list] == ["https://public.example/wm", "https://public.example/moved"]
    assert post.call_args_list[0].kwargs["data"] == post.call_args_list[1].kwargs["data"]
    assert all(call.kwargs["allow_redirects"] is False for call in post.call_args_list)


def test_a_redirect_to_an_internal_address_is_refused_on_every_hop(server):
    result, post = send_with_responses(
        server, [_redirect(301, "https://other.example/wm"), _redirect(302, "http://169.254.169.254/latest")]
    )
    assert result is None
    assert [call.args[0] for call in post.call_args_list] == ["https://public.example/wm", "https://other.example/wm"]


def test_a_redirect_to_an_internal_address_is_followed_with_the_opt_in(server):
    ok = mock.Mock(status_code=202, headers={})
    result, post = send_with_responses(server, [_redirect(307, "http://127.0.0.1:9/wm"), ok], allow_internal_endpoints=True)
    assert result is ok
    assert post.call_count == 2


def test_credentials_are_not_sent_to_another_host_after_a_redirect(server):
    ok = mock.Mock(status_code=202, headers={})
    headers = {"Authorization": "Bearer secret", "Cookie": "a=b", "X-Other": "kept"}
    _, post = send_with_responses(server, [_redirect(301, "/same-host"), _redirect(301, "https://other.example/wm"), ok], headers=headers)
    sent = [call.kwargs["headers"] for call in post.call_args_list]
    assert sent[0] == sent[1] == headers  # same host: everything is sent again
    assert sent[2] == {"X-Other": "kept"}  # other host: credentials are dropped


def test_303_and_other_statuses_are_the_answer(server):
    see_other = _redirect(303, "/elsewhere")
    result, post = send_with_responses(server, [see_other])
    assert result is see_other
    assert post.call_count == 1


def test_redirects_are_limited(server):
    loop = [_redirect(301, f"/hop{i}") for i in range(10)]
    result, post = send_with_responses(server, loop)
    assert result is None
    assert post.call_count == 6  # the endpoint and 5 redirects


def test_private_ranges_are_not_refused_by_default(server):
    """Decision L002: RFC 1918 ranges stay allowed. This passes today and must keep passing."""
    _, post = send(server + "/to-private")
    assert post.called
    assert post.call_args.args[0] == "http://10.0.0.5/wm"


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


@gap("the User-Agent does not mention Webmention (spec 3.1.2, MAY)")
def test_discovery_user_agent_mentions_webmention(server, requests_seen):
    discoverEndpoint(server + "/page", test_urls=False)
    agents = [headers.get("User-Agent", "") for _, headers in requests_seen]
    assert agents and all("Webmention" in agent for agent in agents)


@gap("the POST's User-Agent does not mention Webmention (spec 3.1.2, MAY)")
def test_post_user_agent_mentions_webmention(server):
    _, post = send(server + "/to-private")
    assert "Webmention" in (post.call_args.kwargs.get("headers") or {}).get("User-Agent", "")
