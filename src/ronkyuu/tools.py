"""
:copyright: (c) 2013-2021 by Mike Taylor and Kartik Prabhu
:license: MIT, see LICENSE for more details.

IndieWeb Webmention Tools
"""

import ipaddress
import json
import os
import re
import shlex
import socket
from urllib.parse import urlsplit, urlunsplit

import requests

# Network defaults. Pass timeout=None / max_bytes=None to a function to disable.
DEFAULT_TIMEOUT = 30  # seconds
DEFAULT_MAX_BYTES = 10 * 1024 * 1024  # largest response body that will be read
DEFAULT_MAX_REDIRECTS = 20  # most redirects followed per request; spec 4.2 suggests about 20

_html_parser = "html5lib"  # 'html.parser', 'lxml', 'lxml-xml'


def setParser(htmlParser="html5lib"):
    """Allow consumers of Ronkyuu to change the default
    HTML parser BeautifulSoup will use to parse the returned HTML
    """
    global _html_parser  # pylint: disable=global-statement
    _html_parser = htmlParser


def getParser():
    """Return the name of the HTML parser BeautifulSoup is told to use"""
    return _html_parser


class ResponseTooLarge(requests.exceptions.RequestException):
    """A response body was larger than the allowed maximum"""


def check_max_redirects(max_redirects):
    """Raise ValueError unless :max_redirects: is an integer, 0 or more

    Unlike timeout and max_bytes there is no None to switch the limit off: an unbounded chain of redirects is
    never what a caller wants, and requests fails with an obscure TypeError on None.
    """
    if isinstance(max_redirects, bool) or not isinstance(max_redirects, int) or max_redirects < 0:
        raise ValueError(f"max_redirects must be an integer, 0 or more, not {max_redirects!r}")
    return max_redirects


def _limited_session(max_redirects):
    """A requests Session that follows at most :max_redirects: redirects"""
    session = requests.Session()
    session.max_redirects = check_max_redirects(max_redirects)
    return session


def default_user_agent():
    """The User-Agent ronkyuu sends unless the caller gives one; it names Webmention (spec 3.1.2, MAY)"""
    from . import __url__, __version__  # imported late: the package imports this module first

    return f"ronkyuu/{__version__} Webmention (+{__url__})"


def with_user_agent(headers):
    """A copy of :headers: with the default User-Agent added, unless the caller set one (in any case)"""
    headers = dict(headers or {})
    if not any(name.lower() == "user-agent" for name in headers):
        headers["User-Agent"] = default_user_agent()
    return headers


def fetch(
    url, headers=None, timeout=DEFAULT_TIMEOUT, max_bytes=DEFAULT_MAX_BYTES, verify=True, session=None, max_redirects=DEFAULT_MAX_REDIRECTS
):
    """GET :url: and read at most :max_bytes: of the (decoded) body.

    Raises ResponseTooLarge, a requests RequestException, if the body is bigger.
    The returned response has its content loaded, so .text and .content work.
    Pass a requests Session as :session: to reuse its connections across several calls; its own
    max_redirects then applies. Otherwise a Session limited to :max_redirects: redirects is used for this call,
    and exceeding it raises requests.exceptions.TooManyRedirects.
    """
    if session is None:
        with _limited_session(max_redirects) as own:
            return fetch(url, headers, timeout, max_bytes, verify, own)
    r = session.get(url, headers=with_user_agent(headers), timeout=timeout, verify=verify, stream=True)
    try:
        if max_bytes is None:
            r.content  # noqa: B018 - reads and caches the body
            return r
        declared = r.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > max_bytes:
            raise ResponseTooLarge(f"response is {declared} bytes, limit is {max_bytes}")
        chunks, size = [], 0
        for chunk in r.iter_content(chunk_size=65536):
            size += len(chunk)
            if size > max_bytes:
                raise ResponseTooLarge(f"response is larger than the {max_bytes} byte limit")
            chunks.append(chunk)
        r._content = b"".join(chunks)
        r._content_consumed = True
        return r
    except BaseException:
        r.close()
        raise


cfgFilenames = ("ronkyuu.cfg", ".ronkyuu.cfg")
cfgFilepaths = (os.getcwd(), "~/", "~/.ronkyuu/")

possibleConfigFiles = []

for p in cfgFilepaths:
    for f in cfgFilenames:
        possibleConfigFiles.append(os.path.join(p, f))


def _load_json(path):
    with open(path) as f:
        return json.load(f)


def discoverConfig(cfgFilename=None):
    """Discover if the given or located configuration file is valie"""
    result = {}

    if cfgFilename is None:
        for possibleFile in possibleConfigFiles:
            possibleFile = os.path.expanduser(possibleFile)
            if os.path.exists(possibleFile):
                result = _load_json(possibleFile)
                break
    else:
        possibleFile = os.path.expanduser(cfgFilename)
        if os.path.exists(possibleFile):
            result = _load_json(possibleFile)

    return result


def getURLChain(targetURL, timeout=DEFAULT_TIMEOUT, session=None, max_redirects=DEFAULT_MAX_REDIRECTS):
    """For the given URL, return (ok, chain): the chain of URLs followed through
    any redirects, ending with the final URL. The chain is empty if there were
    no redirects. Pass a requests Session as :session: to reuse its connections (its own max_redirects then
    applies); otherwise at most :max_redirects: redirects are followed. Too many means not ok."""
    if session is None:
        with _limited_session(max_redirects) as own:
            return getURLChain(targetURL, timeout, own)
    head = session.head
    ok = False
    chain = []
    try:
        r = head(targetURL, headers=with_user_agent(None), allow_redirects=True, timeout=timeout)
        ok = r.status_code == requests.codes.ok  # pylint: disable=no-member
        if ok and r.history:
            # r.history holds the responses that redirected; the final URL is r.url
            chain = [resp.url for resp in r.history] + [r.url]
    except (
        requests.exceptions.RequestException,
        requests.exceptions.ConnectionError,
        requests.exceptions.HTTPError,
        requests.exceptions.URLRequired,
        requests.exceptions.TooManyRedirects,
        requests.exceptions.Timeout,
    ):
        ok = False
    return (ok, chain)


def cleanURL(targetURL):
    """Return from the given URL a "clean" URL that follows the RFC guidelines"""
    scheme, netloc, path, query, fragment = urlsplit(targetURL)
    if len(path) == 0:
        path = "/"
    return urlunsplit((scheme, netloc, path, query, fragment))


def normalizeURL(targetURL, timeout=DEFAULT_TIMEOUT, session=None, max_redirects=DEFAULT_MAX_REDIRECTS):
    """Return the last URL (of any redirections) of a valid URL; see getURLChain for :session:"""
    result = None
    ok, chain = getURLChain(targetURL, timeout=timeout, session=session, max_redirects=max_redirects)
    if ok:
        if len(chain) > 0:
            result = chain[-1]
        else:
            result = targetURL
    return result


def quoted_split(text, boundary):
    """Return a list of items split using the given boundary character
    forcing each item to be quoted
    """
    o = shlex.shlex(text)
    o.whitespace = boundary
    o.whitespace_split = True
    return list(o)


def _split_outside(text, separator):
    """Split text on a separator that is outside "quoted strings" and <angle brackets> (RFC 8288).

    Raises ValueError if a quote or an angle bracket is left open.
    """
    parts, current = [], []
    quoted = angled = escaped = False
    for char in text:
        if quoted:
            escaped = char == "\\" and not escaped
            if char == '"' and not escaped:
                quoted = False
        elif angled:
            angled = char != ">"
        elif char == '"':
            quoted = True
        elif char == "<":
            angled = True
        elif char == separator:
            parts.append("".join(current))
            current = []
            continue
        current.append(char)
    if quoted or angled:
        raise ValueError("unterminated quote or angle bracket")
    parts.append("".join(current))
    return parts


def _rel_value(raw):
    """The text of a rel parameter value: a token or a quoted string, else ValueError."""
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        return re.sub(r"\\(.)", r"\1", raw[1:-1])
    if '"' in raw or "'" in raw:
        raise ValueError("stray quote")
    return raw


def is_internal_address(address):
    """True for a loopback, link-local or unspecified address (decision L012); private ranges are allowed

    :param address: an IPv4 or IPv6 address as a string; IPv4-mapped IPv6 is unwrapped first
    """
    ip = ipaddress.ip_address(address)
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_loopback or ip.is_link_local or ip.is_unspecified


def is_internal_host(host):
    """True if any address the system resolver returns for :host: is internal (see is_internal_address)

    The check uses the resolver that the connection will use, so unusual spellings such as 2130706433 or
    0x7f.1 are judged by the address they really mean. A name that does not resolve is not internal: the
    connection fails by itself. The answer can change between this check and the connection (DNS rebinding).
    """
    # an IPv6 zone id arrives percent-encoded in a URL (fe80::1%25eth0); urllib3 connects to fe80::1%eth0
    host = host.replace("%25", "%", 1)
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        return False
    return any(is_internal_address(info[4][0]) for info in infos)


HTML_TYPES = ("text/html", "application/xhtml+xml")


def is_html(response):
    """True if the response may be searched for HTML links: its media type is HTML or XHTML, or it has none

    Spec 3.1.2 only looks in the body "if the content type of the document is HTML". A response that sends no
    Content-Type header at all is searched, as it was before; one that names another type (text/plain, JSON)
    is not.
    """
    content_type = response.headers.get("content-type")
    if content_type is None:
        return True
    return content_type.split(";")[0].strip().lower() in HTML_TYPES


def has_rel(tag, *wanted):
    """True if the element's rel attribute has one of the :wanted: tokens, ignoring case (HTML, RFC 8288)

    :param tag: a BeautifulSoup element
    :param wanted: lower-case rel tokens
    """
    rel = tag.get("rel")
    if rel is None:
        return False
    tokens = rel.split() if isinstance(rel, str) else rel
    return any(token.lower() in wanted for token in tokens)


def parse_link_header(link):
    """takes the link header as a string and returns a dictionary with rel values as keys and urls as values

    Follows RFC 8288: commas and semicolons inside <...> or "..." do not split anything, and when a rel
    appears more than once the first one wins. Rel names are lower-cased, because they are case-insensitive.
    An entry that cannot be parsed is skipped.

    :param link: link header as a string
    :rtype: dictionary {rel_name: rel_value}
    """
    rel_dict = {}
    try:
        entries = _split_outside(link, ",")
    except ValueError:
        return rel_dict
    for entry in entries:
        try:
            target, *params = _split_outside(entry.strip(), ";")
            target = target.strip()
            if not (target.startswith("<") and target.endswith(">")) or len(target) < 3:
                continue
            for param in params:
                name, _, value = param.partition("=")
                if name.strip().lower() == "rel":
                    for rel_name in _rel_value(value).split():
                        rel_dict.setdefault(rel_name.lower(), target[1:-1])
                    break  # only the first rel parameter counts
        except ValueError:
            # malformed entry (for example an unbalanced quote): skip it
            continue

    return rel_dict
