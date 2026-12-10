"""The cache is the network's memory: query -> results, ranked by what agents found useful.

Ranking is Laplace's rule of succession. A result shown to agents `views` times and
found useful `likes` times scores (likes + 1) / (views + 2). Unrated results score 1/2,
so newcomers get a fair chance, and agents' judgement decides the rest.
Ties keep arrival order: that is how a peer's ranking travels along with its results.

Each result also remembers `t`, the last time any source vouched for it, so a node can tell stale from fresh.
"""

import threading
import time
from collections import OrderedDict

FIELDS = ("url", "title", "snippet")


def norm(q) -> str:
    """One query, one key: lowercase, single-spaced, at most 256 characters."""
    return " ".join(str(q)[:1000].lower().split())[:256]


def clean(results) -> list[dict]:
    """Never trust the wire: keep well-formed web results only, trimmed."""
    if not isinstance(results, list):
        return []
    return [
        {"url": r["url"], "title": str(r.get("title", ""))[:200], "snippet": str(r.get("snippet", ""))[:500]}
        for r in results[:50]
        if isinstance(r, dict) and isinstance(r.get("url"), str) and r["url"].startswith(("https://", "http://"))
        and len(r["url"]) <= 1000
    ]


def score(hit: dict) -> float:
    return (hit["likes"] + 1) / (hit["views"] + 2)


def public(hit: dict) -> dict:
    return {k: hit[k] for k in FIELDS}


class Cache:
    def __init__(self, data=None, size=10_000):
        self.data = OrderedDict(data or {})  # query -> {url: hit}, least recently used first
        self.size = size
        self.lock = threading.Lock()

    def put(self, q: str, results, t=None) -> None:
        """Add results to q. `t` says when a source vouched for them: now, unless told otherwise."""
        if not (results := clean(results)):
            return
        with self.lock:
            hits = self.data.setdefault(q, {})
            for r in results:
                if r["url"] in hits or len(hits) < 100:  # a query keeps at most 100 results
                    hit = hits.setdefault(r["url"], {**r, "likes": 0, "views": 0})  # counts stay local
                    hit["t"] = time.time() if t is None else t
            self.data.move_to_end(q)
            while len(self.data) > self.size:
                self.data.popitem(last=False)

    def get(self, q: str) -> list[dict]:
        """Results for q, best first."""
        with self.lock:
            if q in self.data:
                self.data.move_to_end(q)  # recently used
            return [public(h) for h in sorted(self.data.get(q, {}).values(), key=score, reverse=True)]

    def age(self, q: str) -> float:
        """Seconds since a source last vouched for a result of q; infinite if none ever did."""
        with self.lock:
            return time.time() - max((h.get("t", 0) for h in self.data.get(q, {}).values()), default=-float("inf"))

    def rate(self, q: str, shown, useful) -> None:
        """An agent was shown `shown` and found `useful` useful. Silence is a vote too."""
        with self.lock:
            hits = self.data.get(q, {})
            for url in shown:
                if url in hits:
                    hits[url]["views"] += 1
                    hits[url]["likes"] += url in useful

    def near(self, q: str, min_similarity: float) -> list[dict]:
        """A fuzzy hit: blend the results of similar cached queries, weighted by similarity."""
        words, best = set(q.split()), {}  # url -> (weight, hit)
        with self.lock:
            for key, hits in self.data.items():
                other = set(key.split())
                similarity = len(words & other) / len(words | other)  # Jaccard
                if similarity < min_similarity:
                    continue
                for url, hit in hits.items():
                    if (weight := similarity * score(hit)) > best.get(url, (0,))[0]:
                        best[url] = (weight, hit)
            return [public(hit) for _, hit in sorted(best.values(), key=lambda wh: wh[0], reverse=True)]
