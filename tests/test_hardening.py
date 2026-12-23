"""Timeouts, response size limits, redirect handling and parser configuration."""

from unittest import mock

import pytest
from bs4 import BeautifulSoup
from httmock import HTTMock, all_requests, response

import ronkyuu
from ronkyuu import discoverEndpoint, findMentions, sendWebmention
from ronkyuu import relme as relme_module
from ronkyuu.relme import MAX_RELME_LINKS, confirmRelMe, findRelMe
from ronkyuu.tools import DEFAULT_MAX_BYTES, DEFAULT_TIMEOUT, ResponseTooLarge, fetch, getParser, getURLChain, setParser


def _fake_response(url="https://example.com/"):
    r = mock.Mock(status_code=404, headers={}, text="", url=url, history=[])
    r.iter_content.return_value = iter([])
    return r


# --- timeouts ---------------------------------------------------------------


def test_defaults_are_finite():
    assert DEFAULT_TIMEOUT is not None and DEFAULT_TIMEOUT > 0
    assert DEFAULT_MAX_BYTES is not None and DEFAULT_MAX_BYTES > 0


@pytest.mark.parametrize(
    "call",
    [
        lambda: findMentions("https://example.com/post"),
        lambda: discoverEndpoint("https://example.com/post"),
        lambda: findRelMe("https://example.com/me"),
        lambda: sendWebmention("https://a.example/s", "https://b.example/t"),
    ],
)
def test_every_get_has_a_timeout(call):
    with mock.patch("ronkyuu.tools.requests.get", return_value=_fake_response()) as get:
        call()
    assert get.call_args.kwargs["timeout"] == DEFAULT_TIMEOUT


def test_head_has_a_timeout():
    with mock.patch("ronkyuu.tools.requests.head") as head:
        head.return_value = mock.Mock(status_code=200, history=[])
        getURLChain("https://example.com/")
    assert head.call_args.kwargs["timeout"] == DEFAULT_TIMEOUT


def test_send_webmention_honours_timeout_and_headers_on_the_first_request():
    with mock.patch("ronkyuu.tools.requests.get", return_value=_fake_response()) as get:
        sendWebmention("https://a.example/s", "https://b.example/t", timeout=3, headers={"User-Agent": "x"})
    assert get.call_args.kwargs["timeout"] == 3
    assert get.call_args.kwargs["headers"] == {"User-Agent": "x"}


def test_explicit_none_disables_the_timeout():
    with mock.patch("ronkyuu.tools.requests.get", return_value=_fake_response()) as get:
        discoverEndpoint("https://example.com/post", timeout=None)
    assert get.call_args.kwargs["timeout"] is None


# --- response size ----------------------------------------------------------


def test_fetch_reads_a_normal_page(server):
    assert fetch(server + "/page").content.startswith(b"<html>")


def test_fetch_rejects_a_declared_oversize_body(server):
    with pytest.raises(ResponseTooLarge):
        fetch(server + "/big", max_bytes=1000)


def test_fetch_rejects_an_oversize_body_without_content_length(server):
    with pytest.raises(ResponseTooLarge):
        fetch(server + "/big-no-length", max_bytes=1000)


def test_fetch_can_be_unlimited(server):
    assert len(fetch(server + "/big", max_bytes=None).content) > 1000


def test_oversize_bodies_do_not_crash_discovery(server):
    status, endpoint = discoverEndpoint(server + "/big", max_bytes=1000)
    assert status == 500 and endpoint is None


def test_oversize_source_raises_for_find_mentions(server):
    with pytest.raises(ResponseTooLarge):
        findMentions(server + "/big", max_bytes=1000)


def test_oversize_target_does_not_crash_send_webmention(server):
    assert sendWebmention(server + "/page", server + "/big", max_bytes=1000) is None


# --- redirects --------------------------------------------------------------


def test_relative_endpoint_resolves_against_the_final_url(server):
    """/old redirects to /dir/new, whose <link href="wm"> means /dir/wm."""
    status, endpoint = discoverEndpoint(server + "/old")
    assert status == 200
    assert endpoint == server + "/dir/wm"


# --- parser configuration ---------------------------------------------------


@pytest.fixture
def restore_parser():
    previous = getParser()
    yield
    setParser(previous)


def test_set_parser_is_exported_and_shared(restore_parser):
    ronkyuu.setParser("html.parser")
    assert ronkyuu.webmention.getParser() == "html.parser"
    assert getParser() == "html.parser"


def test_set_parser_affects_relme(restore_parser, server):
    setParser("html.parser")
    with mock.patch.object(relme_module, "BeautifulSoup", wraps=BeautifulSoup) as soup:
        findRelMe(server + "/page")
    assert soup.call_args.args[1] == "html.parser"


# --- rel=me amplification ---------------------------------------------------


@all_requests
def _ok(url, request):  # pylint: disable=unused-argument
    return response(200)


def test_confirm_resolves_a_bounded_number_of_links():
    links = [f"https://spam{n}.example/" for n in range(MAX_RELME_LINKS * 4)]
    with HTTMock(_ok), mock.patch.object(relme_module, "normalizeURL", wraps=relme_module.normalizeURL) as norm:
        assert not confirmRelMe("https://me.example/", "https://other.example/", ["https://other.example/"], links)
    # 2 for the two URLs being confirmed, and no more than the cap for the links
    assert norm.call_count <= 2 + MAX_RELME_LINKS
