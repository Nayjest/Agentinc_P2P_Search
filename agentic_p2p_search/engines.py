"""Upstream engines. Any function `q -> [{"url", "title", "snippet"}]` is one: write your own in five lines.

Mind each engine's terms. `ddgs` scrapes public result pages (no key, no guarantees);
official APIs may forbid caching their results, and caching is what nodes do.
"""

import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def ddg(q: str, n: int = 30) -> list[dict]:
    """DuckDuckGo and friends via the `ddgs` metasearch package: no API key needed.

    `ddgs` picks backends at random, and some return links that cannot be followed,
    so we keep absolute links only and try twice."""
    from ddgs import DDGS  # pip install agentic-p2p-search[ddg]

    for _ in range(2):
        try:
            found = DDGS().text(q, max_results=n)
        except Exception as e:  # ddgs raises when nothing is found
            if "no results" not in str(e).lower():
                raise
            found = []
        if results := [result(r["href"], r["title"], r["body"]) for r in found if r["href"].startswith("http")]:
            return results
    return []


def searxng(q: str, n: int = 30) -> list[dict]:
    """A SearXNG instance with JSON output enabled, at $SEARXNG_URL."""
    with urlopen(f"{os.environ['SEARXNG_URL']}/search?{urlencode({'q': q, 'format': 'json'})}", timeout=10) as r:
        return [result(x["url"], x["title"], x.get("content", "")) for x in json.load(r)["results"][:n]]


def brave(q: str, n: int = 20) -> list[dict]:
    """Brave Search API with $BRAVE_API_KEY. Check its terms before caching results."""
    url = f"https://api.search.brave.com/res/v1/web/search?{urlencode({'q': q, 'count': n})}"
    with urlopen(Request(url, headers={"X-Subscription-Token": os.environ["BRAVE_API_KEY"]}), timeout=10) as r:
        return [result(x["url"], x["title"], x.get("description", "")) for x in json.load(r)["web"]["results"]]


def result(url, title, snippet) -> dict:
    return {"url": url, "title": title, "snippet": snippet}


ENGINES = {"ddg": ddg, "searxng": searxng, "brave": brave}
