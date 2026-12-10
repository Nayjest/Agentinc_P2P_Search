"""The SDK: search the network, say what helped, and (optionally) answer what others ask.

    web = Client()                                   # nodes from $APS_NODES or the public list
    hits = web.search("rust async runtime")          # page 0 is free
    more = web.search("rust async runtime", 1, useful=[hits[2]["url"]])  # judgement pays for page 1

    Client(backward=ddg)  # backward search: answer the network's open queries with any engine
                          # you like; it earns credit, and credit also pays for pages.
"""

import hashlib
import json
import os
import secrets
import threading
from pathlib import Path
from urllib.request import Request, urlopen

from .cache import clean

BOOTSTRAP = "https://raw.githubusercontent.com/Nayjest/Agentinc_P2P_Search/main/peers.txt"
LOCAL = "http://127.0.0.1:8765"


class Client:
    def __init__(self, nodes=None, backward=None, me=None, secret=None, timeout=60.0):
        self.nodes = list((known_nodes() or [LOCAL]) if nodes is None else nodes)  # best first
        self.backward = backward  # q -> results; how we answer jobs
        self.me = me  # our public URL, if we are a node ourselves
        self.secret = secret or identity()
        self.timeout = timeout
        self.alive = set()  # nodes that have answered us
        self.lock = threading.Lock()

    def search(self, q: str, page: int = 0, useful=None) -> list[dict]:
        """Results for q. For page > 0, pass `useful`: URLs of the previous page that helped ([] if none)."""
        msg = {"q": q, "page": page} | ({"useful": list(useful)} if useful is not None else {})
        if (reply := self.ask(msg)) is None:
            raise ConnectionError("no node answered: run one, or set APS_NODES")
        return clean(reply.get("results"))

    def rate(self, q: str, useful) -> None:
        """Rate the last page without asking for more. Costs nothing, helps everyone."""
        self.ask({"q": q, "page": None, "useful": list(useful)})

    def ask(self, msg: dict, tries=3, timeout=None) -> dict | None:
        """Send msg to the best known node; try the next one on failure or an empty first page."""
        reply = None
        for node in self.nodes[:tries]:
            if (answer := self.post(node, msg, timeout)) is not None:
                reply = answer
                if answer.get("results") or msg.get("page", 0) != 0:
                    self.rank(node, first=True)  # the next page must come from the same node
                    break
        return reply

    def post(self, node: str, msg: dict, timeout=None) -> dict | None:
        body = {**msg, "id": self.id(node)} | ({"peer": self.me} if self.me else {})
        try:
            request = Request(node, json.dumps(body).encode(), {"Content-Type": "application/json"})
            with urlopen(request, timeout=timeout or self.timeout) as response:
                reply = json.load(response)
            if not isinstance(reply, dict):
                raise ValueError("not a message")
        except Exception:  # whatever went wrong, that node failed us
            self.alive.discard(node)
            self.rank(node, first=False)
            return None
        self.alive.add(node)
        self.learn(reply.get("peers"))
        jobs = reply.get("jobs")
        if self.backward and isinstance(jobs, list) and jobs and "answers" not in msg:  # answers beget no answers
            threading.Thread(target=self.work, args=(node, jobs), daemon=True).start()
        return reply

    def work(self, node: str, jobs: list) -> None:
        """Backward search: answer open queries with our own engine. The node pays in credit."""
        answers = {}
        for q in jobs[:3]:
            try:
                if results := self.backward(q):
                    answers[q] = results
            except Exception:  # a volunteer's engine failing is nobody's emergency
                pass
        if answers:
            self.post(node, {"answers": answers})

    def rank(self, node: str, first: bool) -> None:
        """Whoever answers goes first, whoever fails goes last."""
        with self.lock:
            if node in self.nodes:
                self.nodes.remove(node)
                self.nodes.insert(0 if first else len(self.nodes), node)

    def known(self, n: int = 5) -> list[str]:
        """Peers worth recommending: only those that have answered us."""
        return [node for node in self.nodes if node in self.alive][:n]

    def learn(self, peers) -> None:
        """Peer exchange: remember the nodes we hear about. Newcomers start at the back."""
        if not isinstance(peers, list):
            return
        with self.lock:
            for peer in peers:
                url = isinstance(peer, str) and peer.startswith("http") and len(peer) < 200
                if url and peer != self.me and peer not in self.nodes:
                    if len(self.nodes) >= 100:
                        self.nodes.pop()
                    self.nodes.append(peer)

    def id(self, node: str) -> str:
        """We show each node a different id, so no node can spend our credit at another."""
        return hashlib.sha256(f"{self.secret} {node}".encode()).hexdigest()[:32]


def known_nodes() -> list[str]:
    """$APS_NODES (comma-separated), else the public list."""
    if env := os.environ.get("APS_NODES"):
        return env.split(",")
    try:
        with urlopen(BOOTSTRAP, timeout=5) as response:
            lines = response.read().decode().splitlines()
        return [s for line in lines if (s := line.split("#")[0].strip())]
    except (OSError, ValueError):
        return []


def identity() -> str:
    """A long-lived random secret. Credit earned at nodes follows it."""
    path = Path(os.environ.get("APS_HOME", Path.home() / ".agentic_p2p_search")) / "secret"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(16))
    return path.read_text().strip()
