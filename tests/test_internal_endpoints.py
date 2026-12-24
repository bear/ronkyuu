"""Refusing loopback, link-local and unspecified endpoints, and checking redirects (spec 4.3, 4.5; L002, L012, L013).

`sendWebmention` POSTs through a requests Session whose adapter checks the host of every request, redirects
included. These tests replace only the adapter's network call, so requests' own redirect logic, history and
credential handling run for real. GETs (the target page) still go to the loopback test server.
"""

import io
import socket
from unittest import mock

import pytest
import requests
from requests.adapters import HTTPAdapter

from ronkyuu import sendWebmention
from ronkyuu.tools import is_internal_address

REAL_SEND = HTTPAdapter.send


class Transport:
    """Stands in for the network, except for the test server; records what was sent and answers from a queue.

    requests turns a POST into a GET after a 301 or 302, so everything that is not for the test server is
    recorded here, whatever its method.
    """

    def __init__(self, answers, real_base):
        self.answers = list(answers)
        self.real_base = real_base  # the test server: the target page is fetched from it for real
        self.sent = []  # the PreparedRequest of every request that did not go to the test server
        self.timeouts = []

    @property
    def called(self):
        return bool(self.sent)

    @property
    def urls(self):
        return [request.url for request in self.sent]

    def __call__(self, adapter, request, **kwargs):
        if request.url.startswith(self.real_base):
            return REAL_SEND(adapter, request, **kwargs)
        self.sent.append(request)
        self.timeouts.append(kwargs.get("timeout"))
        status, headers = self.answers.pop(0) if self.answers else (202, {})
        response = requests.Response()
        response.status_code = status
        response.headers.update(headers)
        response.url = request.url
        response.request = request
        response._content = b""
        response.raw = io.BytesIO()
        return response


def redirect(status, location):
    return (status, {"Location": location})


def send(target, answers=(), **kwargs):
    """sendWebmention with the POST replaced by a Transport; returns (result, transport)."""
    transport = Transport(answers, real_base="/".join(target.split("/")[:3]) + "/")
    with mock.patch.object(HTTPAdapter, "send", autospec=True, side_effect=transport):
        result = sendWebmention("https://me.example/source", target, test_urls=False, **kwargs)
    return result, transport


def resolving(mapping):
    """A getaddrinfo that sends the given names to the given addresses, and leaves everything else alone."""
    real = socket.getaddrinfo

    def fake(host, *args, **kwargs):
        return real(mapping.get(host, host), *args, **kwargs)

    return mock.patch("socket.getaddrinfo", fake)


# --- the address rule (L012) ---


@pytest.mark.parametrize(
    ("address", "internal"),
    [
        ("127.0.0.1", True),
        ("127.255.255.254", True),
        ("::1", True),
        ("169.254.169.254", True),
        ("fe80::1", True),
        ("fe80::1%eth0", True),
        ("0.0.0.0", True),
        ("::", True),
        ("::ffff:127.0.0.1", True),
        ("::ffff:169.254.169.254", True),
        ("::ffff:0.0.0.0", True),
        ("10.0.0.1", False),  # private ranges stay allowed (L002)
        ("172.16.0.1", False),
        ("192.168.1.1", False),
        ("100.64.0.1", False),
        ("fc00::1", False),
        ("93.184.216.34", False),
        ("2606:2800:220:1::1", False),
        ("::ffff:10.0.0.1", False),
    ],
)
def test_is_internal_address(address, internal):
    assert is_internal_address(address) is internal


# --- discovered and supplied endpoints --------------------------------------


@pytest.mark.parametrize("route", ["/to-loopback", "/to-localhost", "/to-linklocal"])
def test_a_discovered_internal_endpoint_is_refused(server, route):
    result, transport = send(server + route)
    assert result is None
    assert not transport.called


@pytest.mark.parametrize(
    "endpoint_url",
    [
        "http://127.0.0.1:9/wm",
        "http://127.0.0.2/wm",  # all of 127.0.0.0/8 is loopback (spec 4.3)
        "http://localhost/wm",
        "http://[::1]/wm",
        "http://169.254.169.254/latest/meta-data",
        "http://[fe80::1]/wm",
        "http://[::ffff:127.0.0.1]/wm",  # IPv4-mapped loopback
        "http://0.0.0.0/wm",
        "http://[::]/wm",
    ],
)
def test_a_supplied_internal_endpoint_is_refused(server, endpoint_url):
    result, transport = send(server + "/page", webmention=endpoint_url)
    assert result is None
    assert not transport.called


@pytest.mark.parametrize("spelling", ["2130706433", "0x7f.1", "127.1"])
def test_unusual_spellings_are_judged_by_what_the_resolver_returns(server, spelling):
    """The resolver of the machine decides what a spelling means, so the tests patch it."""
    with resolving({spelling: "127.0.0.1"}):
        _, transport = send(server + "/page", webmention=f"http://{spelling}/wm")
    assert not transport.called


def test_an_ipv6_zone_id_is_judged_as_urllib3_will_connect(server):
    """urllib3 decodes %25 to %; a strict resolver rejects the encoded form, so the check must decode it first.

    Interface names differ between systems (lo0, lo, eth0), so the resolver is replaced: it refuses the encoded
    host and answers fe80::1 for the decoded one.
    """
    real = socket.getaddrinfo

    def strict(host, *args, **kwargs):
        if "%25" in host:
            raise socket.gaierror(socket.EAI_NONAME, "no such interface")
        return real(host.split("%")[0], *args, **kwargs)

    with mock.patch("socket.getaddrinfo", strict):
        _, transport = send(server + "/page", webmention="http://[fe80::1%25eth0]/wm")
    assert not transport.called


def test_a_hostname_that_resolves_to_loopback_is_refused(server):
    with resolving({"internal.example": "127.0.0.1"}):
        _, transport = send(server + "/page", webmention="http://internal.example/wm")
    assert not transport.called


def test_one_internal_address_among_several_refuses_the_endpoint(server):
    real = socket.getaddrinfo

    def fake(host, *args, **kwargs):
        if host == "mixed.example":
            return real("93.184.216.34", *args, **kwargs) + real("127.0.0.1", *args, **kwargs)
        return real(host, *args, **kwargs)

    with mock.patch("socket.getaddrinfo", fake):
        _, transport = send(server + "/page", webmention="http://mixed.example/wm")
    assert not transport.called


def test_a_name_that_does_not_resolve_is_not_refused(server):
    _, transport = send(server + "/page", webmention="http://does-not-exist.invalid/wm")
    assert transport.called


def test_a_refused_endpoint_returns_none_and_says_why(server):
    result, debug = None, None
    transport = Transport([], real_base=server + "/")
    with mock.patch.object(HTTPAdapter, "send", autospec=True, side_effect=transport):
        result, debug = sendWebmention("https://me.example/source", server + "/to-loopback", test_urls=False, debug=True)
    assert result is None
    assert not transport.called
    assert any(line.startswith("refused: 127.0.0.1") for line in debug)


@pytest.mark.parametrize("url", ["http://127.0.0.1:9/wm", "http://[::1]/wm", "http://169.254.169.254/x"])
def test_the_opt_in_skips_every_check(server, url):
    result, transport = send(server + "/page", webmention=url, allow_internal_endpoints=True)
    assert result is not None
    assert transport.urls == [url]


def test_the_opt_in_works_for_a_discovered_endpoint(server):
    _, transport = send(server + "/to-loopback", allow_internal_endpoints=True)
    assert transport.urls == ["http://127.0.0.1:9/wm"]


def test_private_ranges_are_not_refused_by_default(server):
    """Decision L002: RFC 1918 ranges stay allowed."""
    _, transport = send(server + "/to-private")
    assert transport.urls == ["http://10.0.0.5/wm"]


def test_the_post_has_the_timeout(server):
    _, transport = send(server + "/to-private", timeout=7)
    assert transport.timeouts == [7]


# --- redirects from the endpoint --------------------------------------------


def send_to_public(server, answers, **kwargs):
    return send(server + "/page", answers, webmention="https://public.example/wm", **kwargs)


def test_a_redirect_is_followed_by_requests(server):
    result, transport = send_to_public(server, [redirect(307, "/moved")])
    assert result.status_code == 202
    assert transport.urls == ["https://public.example/wm", "https://public.example/moved"]
    assert [r.status_code for r in result.history] == [307]


def test_a_redirect_to_an_internal_address_is_refused_on_every_hop(server):
    result, transport = send_to_public(server, [redirect(301, "https://other.example/wm"), redirect(302, "http://169.254.169.254/latest")])
    assert result is None
    assert transport.urls == ["https://public.example/wm", "https://other.example/wm"]


def test_a_redirect_to_an_internal_address_is_followed_with_the_opt_in(server):
    result, transport = send_to_public(server, [redirect(307, "http://127.0.0.1:9/wm")], allow_internal_endpoints=True)
    assert result.status_code == 202
    assert transport.urls == ["https://public.example/wm", "http://127.0.0.1:9/wm"]


def test_the_retry_after_a_405_goes_through_the_check(server):
    """requests turns the POST into a GET after a 301; a 405 to that GET makes us POST to the Location again."""
    answers = [redirect(301, "https://other.example/wm"), (405, {})]
    result, transport = send_to_public(server, answers)
    assert result.status_code == 202  # the retry was answered
    assert [(r.method, r.url) for r in transport.sent] == [
        ("POST", "https://public.example/wm"),
        ("GET", "https://other.example/wm"),
        ("POST", "https://other.example/wm"),
    ]

    with resolving({"other.example": "127.0.0.1"}):
        result, transport = send_to_public(server, [redirect(301, "https://other.example/wm")])
    assert result is None
    assert transport.urls == ["https://public.example/wm"]


def test_redirects_are_limited(server):
    result, transport = send_to_public(server, [redirect(301, f"/hop{i}") for i in range(10)])
    assert result is None  # TooManyRedirects is reported like any failed request
    assert len(transport.sent) == 6  # the endpoint and 5 redirects


def test_credentials_are_not_sent_to_another_host_after_a_redirect(server):
    headers = {"Authorization": "Bearer secret", "Cookie": "a=b", "X-Other": "kept"}
    answers = [redirect(307, "/same-host"), redirect(307, "https://other.example/wm")]
    _, transport = send_to_public(server, answers, headers=headers)
    sent = [dict(request.headers) for request in transport.sent]
    assert sent[0]["Authorization"] == sent[1]["Authorization"] == "Bearer secret"  # same host
    assert "Authorization" not in sent[2]  # other host: requests drops it
    assert "Cookie" not in sent[2]
    assert sent[2]["X-Other"] == "kept"
