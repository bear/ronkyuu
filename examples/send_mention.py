#!/usr/bin/env python

"""
:copyright: (c) 2013-2020 by Mike Taylor
:license: MIT, see LICENSE for more details.

IndieWeb Webmention Tools
"""

import argparse

import ronkyuu

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sourceURL")
    parser.add_argument("--vouch", default=None)
    parser.add_argument("--eventConfigFile", default=None)

    args = parser.parse_args()
    cfg = ronkyuu.discoverConfig(args.eventConfigFile)

    domains = []  # cfg.get('domains', [])
    sourceURL = args.sourceURL
    vouchDomain = args.vouch

    print(f"Scanning {sourceURL} for mentions")
    if vouchDomain is not None:
        print("vouch domain present and will be sent")

    mentions = ronkyuu.findMentions(sourceURL, exclude_domains=domains)

    print(mentions["refs"])

    for href in mentions["refs"]:
        if sourceURL != href:
            print(href)
            wmStatus, wmUrl = ronkyuu.discoverEndpoint(href, test_urls=False)
            if wmUrl is not None and wmStatus == 200:
                print(f"\tfound webmention endpoint {wmUrl} for {href}")
                resp = ronkyuu.sendWebmention(sourceURL, href, wmUrl, vouchDomain=vouchDomain)

                if resp is None:
                    print("\twebmention could not be sent")
                elif resp.ok:
                    print("\twebmention sent successfully")
                else:
                    print(f"\twebmention send returned a status code of {resp.status_code}")
