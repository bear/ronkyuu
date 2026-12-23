"""
:copyright: (c) 2013-2021 by Mike Taylor and Kartik Prabhu
:license: MIT, see LICENSE for more details.

IndieWeb Webmention Tools
"""

import json
import os
import re
import shlex
from urllib.parse import urlsplit, urlunsplit

import requests

cfgFilenames = ("ronkyuu.cfg", ".ronkyuu.cfg")
cfgFilepaths = (os.getcwd(), "~/", "~/.ronkyuu/")

possibleConfigFiles = []

for p in cfgFilepaths:
    for f in cfgFilenames:
        possibleConfigFiles.append(os.path.join(p, f))


def discoverConfig(cfgFilename=None):
    """Discover if the given or located configuration file is valie"""
    result = {}

    if cfgFilename is None:
        for possibleFile in possibleConfigFiles:
            possibleFile = os.path.expanduser(possibleFile)
            if os.path.exists(possibleFile):
                result = json.load(open(possibleFile))
                break
    else:
        possibleFile = os.path.expanduser(cfgFilename)
        if os.path.exists(possibleFile):
            result = json.load(open(possibleFile))

    return result


def getURLChain(targetURL):
    """For the given URL, return (ok, chain): the chain of URLs followed through
    any redirects, ending with the final URL. The chain is empty if there were
    no redirects."""
    ok = False
    chain = []
    try:
        r = requests.head(targetURL, allow_redirects=True)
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


def normalizeURL(targetURL):
    """Return the last URL (of any redirections) of a valid URL"""
    result = None
    ok, chain = getURLChain(targetURL)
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


def parse_link_header(link):
    """takes the link header as a string and returns a dictionary with rel values as keys and urls as values
    :param link: link header as a string
    :rtype: dictionary {rel_name: rel_value}
    """
    rel_dict = {}
    for rels in link.split(","):
        try:
            rel_break = quoted_split(rels, ";")
            rel_url = re.search("<(.+?)>", rel_break[0]).group(1)
            rel_names = quoted_split(rel_break[1], "=")[-1]
            if rel_names.startswith('"') and rel_names.endswith('"'):
                rel_names = rel_names[1:-1]
            for name in rel_names.split():
                rel_dict[name] = rel_url
        except (AttributeError, IndexError, ValueError):
            # malformed entry (for example an unbalanced quote): skip it
            pass

    return rel_dict
