"""Upstream engines. Any function `q -> [{"url", "title", "snippet"}]` is one: write your own in five lines.

Mind each engine's terms. `ddgs` scrapes public result pages (no key, no guarantees);
official APIs may forbid caching their results, and caching is what nodes do.
"""

import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def ddg(q: str, n: int = 30) -> list[dict]:
    """DuckDuckGo and friends via the `ddgs` metasearch package: no API key needed."""
    from ddgs import DDGS  # pip install agentic-p2p-search[ddg]

    try:
        return [{"url": r["href"], "title": r["title"], "snippet": r["body"]} for r in DDGS().text(q, max_results=n)]
    except Exception as e:  # ddgs raises when nothing is found
        if "no results" in str(e).lower():
            return []
        raise


def searxng(q: str, n: int = 30) -> list[dict]:
    """A SearXNG instance with JSON output enabled, at $SEARXNG_URL."""
    with urlopen(f"{os.environ['SEARXNG_URL']}/search?{urlencode({'q': q, 'format': 'json'})}", timeout=10) as r:
        return [{"url": x["url"], "title": x["title"], "snippet": x.get("content", "")} for x in json.load(r)["results"][:n]]


def brave(q: str, n: int = 20) -> list[dict]:
    """Brave Search API with $BRAVE_API_KEY. Check its terms before caching results."""
    url = f"https://api.search.brave.com/res/v1/web/search?{urlencode({'q': q, 'count': n})}"
    with urlopen(Request(url, headers={"X-Subscription-Token": os.environ["BRAVE_API_KEY"]}), timeout=10) as r:
        return [{"url": x["url"], "title": x["title"], "snippet": x.get("description", "")} for x in json.load(r)["web"]["results"]]


ENGINES = {"ddg": ddg, "searxng": searxng, "brave": brave}
