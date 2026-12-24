"""
Regression tests for bugs found in a security review:

* discoverEndpoint disabled TLS verification
* a malformed Link header raised ValueError out of the parser
* normalizeURL returned the next-to-last URL of a redirect chain
* confirmRelMe returned True for unreachable URLs and checked only one direction
"""

from unittest import mock

import pytest
from httmock import HTTMock, all_requests, response

from ronkyuu import confirmRelMe, discoverEndpoint
from ronkyuu.tools import getURLChain, normalizeURL, parse_link_header


@all_requests
def _ok(url, request):  # pylint: disable=unused-argument
    return response(200)


@all_requests
def _down(url, request):  # pylint: disable=unused-argument
    return response(500)


# --- TLS verification -------------------------------------------------------


def test_discover_endpoint_verifies_tls():
    fake = mock.Mock(status_code=404, headers={}, text="", url="https://example.com/post", history=[])
    fake.iter_content.return_value = iter([])
    with mock.patch("ronkyuu.tools.requests.Session.get", return_value=fake) as get:
        discoverEndpoint("https://example.com/post")
    assert get.call_args.kwargs["verify"] is True


# --- Link header parsing ----------------------------------------------------


@pytest.mark.parametrize("header", ['<http://x/wm>; rel="webmention', "<http://x/wm>; rel='webmention", '<http://x/wm>; rel="a b'])
def test_malformed_link_header_does_not_raise(header):
    assert parse_link_header(header) == {}


def test_malformed_entry_does_not_hide_good_one():
    header = '<http://x/bad>; rel="oops, <http://x/wm>; rel=webmention'
    # whatever happens to the broken entry, parsing must not raise
    assert isinstance(parse_link_header(header), dict)
    assert parse_link_header('<http://x/wm>; rel="webmention"') == {"webmention": "http://x/wm"}


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ('</a>; rel="webmention", </b>; rel="webmention"', {"webmention": "/a"}),  # first wins
        ("</wm?a=1,2>; rel=webmention", {"webmention": "/wm?a=1,2"}),  # comma inside <...>
        ('</wm>; title="a, b; c"; rel="webmention"', {"webmention": "/wm"}),  # separators inside a quoted string
        ('</wm>; rel="webmention other"', {"webmention": "/wm", "other": "/wm"}),
        ('</wm>; rel="other"; rel="webmention"', {"other": "/wm"}),  # only the first rel parameter counts
        ('</x>; rel="a", </y>; rel="b"', {"a": "/x", "b": "/y"}),
        ("</wm> ; REL = webmention", {"webmention": "/wm"}),  # parameter names are case-insensitive, spaces allowed
        (r'</wm>; title="say \"hi\", ok"; rel="webmention"', {"webmention": "/wm"}),  # escaped quote
        ('</wm>; rel="WebMention Other"', {"webmention": "/wm", "other": "/wm"}),  # rel names are case-insensitive
        ("</wm>", {}),
        ("not a link", {}),
        ("<>; rel=webmention", {}),
    ],
)
def test_parse_link_header_follows_rfc_8288(header, expected):
    assert parse_link_header(header) == expected


# --- redirect chains --------------------------------------------------------


def test_chain_ends_at_the_final_url(server):
    ok, chain = getURLChain(server + "/a")
    assert ok
    assert chain == [server + "/a", server + "/b", server + "/c"]


def test_normalize_returns_the_final_url(server):
    assert normalizeURL(server + "/a") == server + "/c"
    assert normalizeURL(server + "/b") == server + "/c"


def test_normalize_without_redirect_returns_the_url_unchanged(server):
    assert normalizeURL(server + "/c") == server + "/c"


def test_normalize_unreachable_is_none():
    with HTTMock(_down):
        assert normalizeURL("https://down.example/") is None


# --- confirmRelMe -----------------------------------------------------------


def test_confirm_requires_both_directions():
    with HTTMock(_ok):
        assert confirmRelMe("https://me.example", "https://elsewhere.example", ["https://elsewhere.example"], ["https://me.example"])


def test_confirm_rejects_resource_that_profile_does_not_list():
    """Anyone can claim a profile by linking to it; the profile has to link back."""
    with HTTMock(_ok):
        assert not confirmRelMe("https://me.example", "https://evil.example", [], ["https://me.example"])
        assert not confirmRelMe("https://me.example", "https://evil.example", ["https://other.example"], ["https://me.example"])


def test_confirm_rejects_resource_that_does_not_link_back():
    with HTTMock(_ok):
        assert not confirmRelMe("https://me.example", "https://elsewhere.example", ["https://elsewhere.example"], [])


def test_confirm_is_false_when_everything_is_unreachable():
    """None == None used to make this True."""
    with HTTMock(_down):
        assert not confirmRelMe("https://me.example", "https://evil.example", ["https://evil.example"], ["https://anything.example/x"])


def test_confirm_is_false_when_the_profile_is_unreachable():
    with HTTMock(_down):
        assert not confirmRelMe("https://me.example", "https://evil.example", [], [])


def test_confirm_follows_redirects_in_links(server):
    """The resource links to the profile through a shortener that redirects to it."""
    profile, resource = server + "/me", server + "/c"
    assert confirmRelMe(profile, resource, [resource], [server + "/short"])
