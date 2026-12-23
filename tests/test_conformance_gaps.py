"""
Known gaps against the W3C Webmention Recommendation (https://www.w3.org/TR/webmention/).

Each test states what the spec requires. While the gap exists the test is an expected failure
(`xfail(strict=True)`); when a fix makes it pass, strict mode fails the run until the marker is removed, so
the fix PR has to delete the marker. Gaps and their phase are listed in docs/1.0-status.md section 4, and the
plan is in the tracking issue (#59).

`raises=AssertionError` means a test only counts as an expected failure if it fails on its assertion. A typo
or a broken fixture shows up as a real failure instead.
"""

from unittest import mock

import pytest

from ronkyuu import discoverEndpoint, findRelMe, sendWebmention

TRACKER = "gap against the W3C spec, tracked in #59: "


def gap(what, raises=AssertionError):
    return pytest.mark.xfail(strict=True, raises=raises, reason=TRACKER + what)


def endpoint(base, name):
    return discoverEndpoint(base + name, test_urls=False)[1]


# --- Phase 1: sender discovery ----------------------------------------------


@gap("a later Link header replaces the first")
def test_first_link_header_wins(server):
    # spec 3.1.2: the first HTTP Link header takes precedence
    assert endpoint(server, "/two-link-headers") == server + "/first"


@gap("a later value in the same Link header replaces the first")
def test_first_value_in_one_link_header_wins(server):
    assert endpoint(server, "/one-header-two-values") == server + "/a"


@gap("a comma inside <...> splits the Link value")
def test_link_header_commas_inside_the_url(server):
    # RFC 8288: commas are legal inside the angle brackets
    assert endpoint(server, "/comma-in-url") == server + "/wm?a=1,2"


@gap("rel is matched case-sensitively in HTML")
def test_rel_is_case_insensitive_in_html(server):
    assert endpoint(server, "/upper-rel-html") == server + "/up"


@gap("rel is matched case-sensitively in a Link header")
def test_rel_is_case_insensitive_in_a_link_header(server):
    assert endpoint(server, "/upper-rel-header") == server + "/hdr"


@gap("non-HTML bodies are scanned for endpoints")
def test_text_plain_body_is_not_searched_for_an_endpoint(server):
    # spec 3.1.2: look for <link>/<a> only "if the content type of the document is HTML"
    assert endpoint(server, "/text-body") is None


@gap("non-HTML bodies are scanned for endpoints")
def test_json_body_is_not_searched_for_an_endpoint(server):
    assert endpoint(server, "/json-body") is None


@gap("rel=me is matched case-sensitively")
def test_relme_is_case_insensitive(server):
    assert findRelMe(server + "/relme-upper")["relme"] == ["https://social.example/@bear"]


# --- Phase 1: refuse internal endpoints by default (L002) -------------------
# Refuse loopback and link-local endpoints unless allow_internal_endpoints=True.
# The endpoint is where the webmention is POSTed to; fetching the target page is unaffected.


def send(target, **kwargs):
    """sendWebmention with the POST replaced by a mock; returns (result, the mock)."""
    with mock.patch("ronkyuu.webmention.requests.post") as post:
        post.return_value = mock.Mock(status_code=202, history=[])
        result = sendWebmention("https://me.example/source", target, test_urls=False, **kwargs)
    return result, post


@gap("a discovered loopback endpoint is POSTed to")
def test_discovered_loopback_endpoint_is_refused(server):
    _, post = send(server + "/to-loopback")
    assert not post.called


@gap("a discovered 'localhost' endpoint is POSTed to")
def test_discovered_localhost_endpoint_is_refused(server):
    _, post = send(server + "/to-localhost")
    assert not post.called


@gap("a discovered link-local endpoint is POSTed to")
def test_discovered_link_local_endpoint_is_refused(server):
    _, post = send(server + "/to-linklocal")
    assert not post.called


@gap("an explicitly supplied loopback endpoint is POSTed to")
def test_supplied_loopback_endpoint_is_refused(server):
    _, post = send(server + "/page", webmention="http://127.0.0.1:9/wm")
    assert not post.called


@gap("an explicitly supplied link-local endpoint is POSTed to")
def test_supplied_link_local_endpoint_is_refused(server):
    _, post = send(server + "/page", webmention="http://169.254.169.254/latest/meta-data")
    assert not post.called


@gap("allow_internal_endpoints does not exist yet", raises=TypeError)
def test_opt_in_allows_a_loopback_endpoint(server):
    _, post = send(server + "/to-loopback", allow_internal_endpoints=True)
    assert post.called


def test_private_ranges_are_not_refused_by_default(server):
    """Decision L002: RFC 1918 ranges stay allowed. This passes today and must keep passing."""
    _, post = send(server + "/to-private")
    assert post.call_args.args[0] == "http://10.0.0.5/wm"


# --- Phase 2: sender polish -------------------------------------------------


@gap("the User-Agent does not mention Webmention (spec 3.1.2, MAY)")
def test_discovery_user_agent_mentions_webmention(server, requests_seen):
    discoverEndpoint(server + "/page", test_urls=False)
    agents = [headers.get("User-Agent", "") for _, headers in requests_seen]
    assert agents and all("Webmention" in agent for agent in agents)
