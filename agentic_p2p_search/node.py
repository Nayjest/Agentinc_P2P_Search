"""A node answers searches and remembers what agents found useful.

Where results come from, in order:
    1. the cache      what this node already knows, while it is fresh
    2. the upstream   any search function its operator plugs in (optional)
    3. similar        results of similar cached queries (optional, `fuzzy`)
    4. the peers      other nodes, at most two hops away
    5. volunteers     the query becomes a job; agents with backward search answer it

How a next page is paid for (the first page is always free):
    judgement   say which results of the previous page were useful: it ranks results for everyone
    work        spend credit earned by answering jobs: it fills caches for everyone
    time        or simply wait a little: nobody is turned away
"""

import json
import logging
import os
import random
import signal
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .cache import Cache, clean, norm
from .client import Client, known_nodes

PAGE = 10  # results per page for agents; nodes get whole lists
TTL = 2  # hops a query may travel
log = logging.getLogger("agentic_p2p_search")


class Node:
    def __init__(
        self, upstream=None, peers=None, url=None, free=False, fuzzy=0.0, fresh=7.0, slow=3.0, wait=5.0, path=None
    ):
        self.upstream = upstream  # q -> results, e.g. engines.ddg
        self.free = free  # a support node never charges
        self.fuzzy = fuzzy  # serve similar cached queries, if > 0 (Jaccard similarity threshold)
        self.fresh = fresh * 86400  # after this many days, ask the upstream again
        self.slow = slow  # seconds an unpaid page waits
        self.wait = wait  # seconds a miss may wait for volunteers
        self.path = path  # JSON file for the node's memory
        state = load(path)
        self.cache = Cache(state.get("cache"))
        self.credit = state.get("credit", {})  # who -> credit earned here
        self.sessions = OrderedDict()  # (who, q) -> what we showed them
        self.wanted = {}  # q -> how many asked; offered to volunteers as jobs
        self.lock = threading.Condition()
        peers = known_nodes() if peers is None else peers
        self.peers = Client(peers, backward=self.local, me=url, timeout=10)  # to peers, we are a client

    def handle(self, msg: dict) -> dict:
        """The whole protocol: one message in, one message out."""
        who = str(msg.get("id", ""))[:64]
        self.peers.learn([msg.get("peer")])
        self.take(who, msg.get("answers"))
        results = []
        if q := norm(msg.get("q", "")):
            node = "ttl" in msg  # a forwarding node: it gets everything we know and doesn't wait for volunteers
            ttl = min(int(msg.get("ttl", TTL)), TTL)
            page, useful = msg.get("page", 0), msg.get("useful")
            results = self.search(who, q, page, useful, ttl, 0 if node else self.wait, 50 if node else PAGE)
        return {"results": results, "jobs": self.jobs(), "peers": self.peers.known()}

    def search(self, who, q, page=0, useful=None, ttl=TTL, wait=0.0, size=PAGE) -> list[dict]:
        s = self.session(who, q)
        if isinstance(useful, list):  # judgement: rate what they were shown last, once
            with self.lock:
                shown, s["last"], s["paid"] = s["last"], [], True
            self.cache.rate(q, shown, set(map(str, useful)))
        if page is None:  # rating only
            return []
        if page == 0:
            s["seen"] = set()
        elif not (s.pop("paid", False) or self.free):
            self.charge(who)
        hits = [r for r in self.find(q, ttl, wait) if r["url"] not in s["seen"]][:size]
        s["last"] = [r["url"] for r in hits]
        s["seen"].update(s["last"])
        return hits

    def charge(self, who) -> None:
        """No judgement given: pay with work if you have credit, else with time."""
        with self.lock:
            if self.credit.get(who, 0) >= 1:
                self.credit[who] -= 1
                return
        time.sleep(self.slow)

    def find(self, q, ttl, wait) -> list[dict]:
        if hits := self.local(q):
            return hits
        tries, timeout = (3 if ttl == TTL else 1), 4 * ttl  # the first hop asks a few peers, later hops one
        if ttl > 0 and (reply := self.peers.ask({"q": q, "ttl": ttl - 1}, tries, timeout)) and reply.get("results"):
            self.cache.put(q, reply["results"])  # caching on the way back is how knowledge spreads
            return self.cache.get(q)
        with self.lock:  # nobody knows yet: it becomes a job for volunteers
            self.wanted[q] = self.wanted.get(q, 0) + 1
            trim(self.wanted, 1000)
            self.lock.wait_for(lambda: q not in self.wanted, timeout=wait)
        return self.cache.get(q)

    def local(self, q) -> list[dict]:
        """What this node can answer alone. It is also how it answers other nodes' jobs."""
        q = norm(q)
        if self.upstream and self.cache.age(q) > self.fresh:  # missing or stale
            try:
                self.cache.put(q, self.upstream(q))  # known results keep their ratings
            except Exception as e:
                log.warning("upstream failed for %r: %s", q, e)
        if self.fuzzy and not self.cache.get(q):  # stored as never vouched for: the upstream gets asked next time
            self.cache.put(q, self.cache.near(q, self.fuzzy), t=0)  # from now on q earns its own ratings
        return self.cache.get(q)

    def take(self, who, answers) -> None:
        """Volunteers' answers to open jobs: cached, and paid for in credit. Only what was asked counts."""
        if not isinstance(answers, dict):
            return
        for q, results in list(answers.items())[:10]:
            q = norm(q)
            with self.lock:
                if q in self.wanted and clean(results):
                    self.cache.put(q, results)
                    self.credit[who] = self.credit.get(who, 0) + 1
                    del self.wanted[q]
                    self.lock.notify_all()

    def jobs(self) -> list[str]:
        with self.lock:
            return sorted(self.wanted, key=self.wanted.get, reverse=True)[:3]

    def session(self, who, q) -> dict:
        with self.lock:
            s = self.sessions.pop((who, q), None) or {"seen": set(), "last": []}
            self.sessions[(who, q)] = s
            trim(self.sessions, 10_000)
            return s

    def status(self) -> dict:
        from . import __version__

        return {
            "node": "agentic-p2p-search",
            "version": __version__,
            "free": self.free,
            "upstream": bool(self.upstream),
            "queries": len(self.cache.data),
            "jobs": len(self.wanted),
            "peers": self.peers.known(),
        }

    def gossip(self, every=60.0) -> None:
        """Heartbeat: greet a random peer (it learns us, we learn its peers, we answer its jobs); save."""
        while True:
            time.sleep(every)
            try:
                if self.peers.nodes:
                    self.peers.post(random.choice(self.peers.nodes), {})
                self.save()
            except Exception as e:  # e.g. the data file is locked: try again next beat
                log.warning("heartbeat failed: %s", e)

    def save(self) -> None:
        if self.path:
            with self.lock, self.cache.lock:
                blob = json.dumps({"cache": self.cache.data, "credit": self.credit})
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                f.write(blob)
            os.replace(self.path + ".tmp", self.path)

    def serve(self, port=8765, host="0.0.0.0", block=True) -> str:
        """Run the HTTP endpoint. POST / with a JSON message; GET / for status; GET /?q=... to search."""
        node = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 10  # seconds a client may take to send its request

            def do_POST(self):
                try:
                    size = int(self.headers.get("Content-Length") or 0)
                    if not 0 <= size <= 1 << 20:
                        raise ValueError("a message is at most 1 MiB")
                    self.reply(200, node.handle(json.loads(self.rfile.read(size))))
                except Exception as e:  # a bad message gets a 400, never a dead connection
                    self.reply(400, {"error": str(e)[:200]})

            def do_GET(self):
                q = parse_qs(urlparse(self.path).query).get("q")
                self.reply(200, node.handle({"q": q[0]}) if q else node.status())

            def reply(self, code, body):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer((host, port), Handler)
        threading.Thread(target=self.gossip, daemon=True).start()
        url = f"http://{host.replace('0.0.0.0', '127.0.0.1')}:{server.server_port}"
        for own in {url, self.peers.me}:  # never be your own peer, by local or public address
            if own in self.peers.nodes:
                self.peers.nodes.remove(own)
        if not block:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            return url
        log.info("node listening on %s", url)
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, signal.default_int_handler)  # `docker stop` saves like Ctrl+C
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            self.save()
        return url


def trim(d: dict, size: int) -> None:
    """Forget the oldest entries."""
    while len(d) > size:
        del d[next(iter(d))]


def load(path) -> dict:
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}
