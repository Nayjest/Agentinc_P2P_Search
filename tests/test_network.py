"""The protocol, end to end: real nodes on local ports, a fake engine, no internet."""

import threading
import time

import pytest

from agentic_p2p_search import Cache, Client, Node
from agentic_p2p_search.cache import clean


class Engine:
    """A fake upstream that counts its calls."""

    def __init__(self, n=25):
        self.n, self.calls = n, []

    def __call__(self, q):
        self.calls.append(q)
        slug = q.replace(" ", "-")
        return [{"url": f"https://example.com/{slug}/{i}", "title": f"{q} #{i}", "snippet": ""} for i in range(self.n)]


def start(**kw) -> tuple[Node, str]:
    node = Node(**{"peers": [], "slow": 0.5, "wait": 0.2} | kw)
    return node, node.serve(0, host="127.0.0.1", block=False)


def client(url, name="agent", **kw) -> Client:
    return Client([url], secret=name, **kw)


def urls(results):
    return [r["url"] for r in results]


def test_first_page_comes_from_upstream_then_from_cache():
    engine = Engine()
    _, url = start(upstream=engine)
    web = client(url)
    assert len(web.search("Vector  Clocks")) == 10
    assert len(web.search("vector clocks")) == 10
    assert engine.calls == ["vector clocks"]


def test_pages_never_repeat_results():
    _, url = start(upstream=Engine())
    web = client(url)
    p0 = web.search("q")
    p1 = web.search("q", 1, useful=[])
    p2 = web.search("q", 2, useful=[])
    assert len(p0) == len(p1) == 10 and len(p2) == 5
    assert len(set(urls(p0 + p1 + p2))) == 25


def test_judgement_ranks_results_for_everyone():
    _, url = start(upstream=Engine())
    alice, bob = client(url, "alice"), client(url, "bob")
    page = alice.search("q")
    alice.rate("q", [page[5]["url"]])  # 6th result helped; the other 9 shown did not
    best = bob.search("q")
    assert best[0]["url"] == page[5]["url"]  # liked: 2/3
    assert best[1]["url"].endswith("/10")  # unseen: 1/2, beats the 9 ignored ones (1/3)


def test_a_rating_counts_once():
    node, url = start(upstream=Engine())
    web = client(url)
    page = web.search("q")
    web.rate("q", [page[0]["url"]])
    web.rate("q", [page[0]["url"]])
    assert node.cache.data["q"][page[0]["url"]]["views"] == 1


def test_next_page_costs_judgement_work_or_time():
    _, url = start(upstream=Engine(), slow=0.5)
    web = client(url)
    web.search("q")
    t = time.time()
    web.search("q", 1, useful=[])  # judgement: fast
    assert time.time() - t < 0.4
    t = time.time()
    web.search("q", 2)  # nothing: slow
    assert time.time() - t >= 0.5


def test_support_node_is_free():
    _, url = start(upstream=Engine(), free=True, slow=0.5)
    web = client(url)
    web.search("q")
    t = time.time()
    web.search("q", 1)
    assert time.time() - t < 0.4


def test_volunteers_answer_jobs_earn_credit_and_unblock_waiting_agents():
    node, url = start(wait=5)  # no upstream, no peers: only volunteers can help
    asker, volunteer = client(url, "asker"), client(url, "volunteer", backward=Engine())
    found = []
    waiting = threading.Thread(target=lambda: found.extend(asker.search("rare thing")))
    waiting.start()
    while not node.jobs():
        time.sleep(0.01)
    volunteer.post(url, {})  # any contact shows the open jobs; the volunteer answers in the background
    waiting.join(5)
    assert len(found) == 10
    assert node.credit[volunteer.id(url)] == 1
    # credit pays for an unrated page
    volunteer.search("rare thing")
    t = time.time()
    volunteer.search("rare thing", 1)
    assert time.time() - t < 0.4 and node.credit[volunteer.id(url)] == 0


def test_answers_nobody_asked_for_are_ignored():
    node, url = start()
    client(url).post(url, {"answers": {"spam": [{"url": "https://spam.example"}]}})
    assert "spam" not in node.cache.data and not node.credit


def test_misses_travel_to_peers_and_results_are_cached_on_the_way_back():
    engine = Engine()
    _, far = start(upstream=engine)
    near, url = start(peers=[far])
    web = client(url)
    assert len(web.search("q")) == 10
    assert "q" in near.cache.data
    web.search("q")
    assert engine.calls == ["q"]


def test_nodes_learn_peers_from_whoever_talks_to_them():
    node, url = start()
    Client([url], secret="x", me="http://peer.example:8765").post(url, {})
    assert "http://peer.example:8765" in node.peers.nodes


def test_fuzzy_node_serves_similar_queries():
    node, url = start(fuzzy=0.6)
    node.cache.put("python asyncio tutorial", Engine(3)("python asyncio tutorial"))
    assert len(client(url).search("Tutorial asyncio python guide")) == 3


def test_node_remembers_across_restarts(tmp_path):
    path = str(tmp_path / "node.json")
    node = Node(peers=[], path=path)
    node.cache.put("q", Engine(2)("q"))
    node.credit["someone"] = 3
    node.save()
    again = Node(peers=[], path=path)
    assert len(again.cache.get("q")) == 2 and again.credit["someone"] == 3


def test_wire_input_is_cleaned():
    junk = [{"url": "javascript:alert(1)"}, {"url": 42}, "x", {"url": "https://ok.example", "title": "t" * 999}]
    assert clean(junk) == [{"url": "https://ok.example", "title": "t" * 200, "snippet": ""}]
    assert clean("not a list") == []


def test_each_node_sees_a_different_id():
    web = Client([], secret="s")
    assert web.id("http://a") != web.id("http://b")


def test_unknown_network_raises():
    with pytest.raises(ConnectionError):
        Client(["http://127.0.0.1:9"], secret="s", timeout=1).search("q")


def test_cache_eviction():
    cache = Cache(size=2)
    for q in "abc":
        cache.put(q, Engine(1)(q))
    assert list(cache.data) == ["b", "c"]


def test_mcp_server_speaks_json_rpc_over_stdio(tmp_path):
    import json
    import os
    import subprocess
    import sys

    _, url = start(upstream=Engine())
    env = os.environ | {"APS_NODES": url, "APS_HOME": str(tmp_path)}
    search = {"name": "web_search", "arguments": {"query": "q"}}
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": search},
        {"jsonrpc": "2.0", "id": 4, "method": "nope"},
    ]
    stdin = "\n5\n" + "".join(json.dumps(m) + "\n" for m in lines)  # a blank line and nonsense come first
    command = [sys.executable, "-m", "agentic_p2p_search", "mcp"]
    out = subprocess.run(command, input=stdin, capture_output=True, text=True, env=env, timeout=30)
    nonsense, init, tools, call, error = map(json.loads, out.stdout.splitlines())
    assert nonsense["error"]["code"] == -32600
    assert init["result"]["protocolVersion"] == "2025-06-18"
    assert tools["result"]["tools"][0]["name"] == "web_search"
    assert len(json.loads(call["result"]["content"][0]["text"])) == 10
    assert error["error"]["code"] == -32601


def test_stale_results_are_refreshed_and_keep_their_ratings():
    engine = Engine()
    node, url = start(upstream=engine, fresh=1)
    web = client(url)
    page = web.search("q")
    web.rate("q", [page[0]["url"]])
    for hit in node.cache.data["q"].values():
        hit["t"] -= 2 * 86400  # two days pass
    assert web.search("q")[0] == page[0]
    assert engine.calls == ["q", "q"]
    assert node.cache.data["q"][page[0]["url"]]["likes"] == 1


def test_the_node_that_answered_serves_the_next_page():
    _, a = start()
    _, b = start(upstream=Engine())
    web = Client([a, b], secret="x")
    first = web.search("q")
    second = web.search("q", 1, useful=[])
    assert web.nodes[0] == b and len(second) == 10 and not set(urls(first)) & set(urls(second))


def test_only_peers_that_answered_are_recommended():
    node, url = start()
    reply = node.handle({"peer": "http://ghost.example:1"})
    assert "http://ghost.example:1" in node.peers.nodes and reply["peers"] == []


def test_nodes_share_whole_lists_with_nodes_and_pages_with_agents():
    _, far = start(upstream=Engine(25))
    near, url = start(peers=[far])
    web = client(url)
    web.search("q")
    assert len(near.cache.get("q")) == 25
    assert len(web.search("q", 1, useful=[])) == 10


def test_rejected_answers_do_not_loop():
    calls = []

    def bad_engine(q):
        calls.append(q)
        return [{"url": "/relative/link"}]

    node, url = start()
    node.wanted["q"] = 1
    client(url, backward=bad_engine).post(url, {})
    time.sleep(0.3)
    assert calls == ["q"] and node.jobs() == ["q"]


def test_examples_run(capsys):
    import runpy
    from pathlib import Path

    examples = Path(__file__).parent.parent / "examples"
    runpy.run_path(str(examples / "playground.py"), run_name="__main__")
    assert "credit left: 0" in capsys.readouterr().out
    simulate = runpy.run_path(str(examples / "simulate.py"))["simulate"]
    assert simulate(0.8, 0.05, checkpoints=(0, 10))[10] > 4


def raw_post(url, body: bytes, length=None):
    import http.client
    from urllib.parse import urlparse

    u = urlparse(url)
    conn = http.client.HTTPConnection(u.hostname, u.port, timeout=5)
    conn.putrequest("POST", "/")
    conn.putheader("Content-Length", str(len(body) if length is None else length))
    conn.endheaders()
    conn.send(body)
    return conn.getresponse().status


def test_bad_messages_get_400_not_silence():
    _, url = start()
    assert raw_post(url, b'{"q": "x", "ttl": 1e400}') == 400
    assert raw_post(url, b"[]") == 400
    assert raw_post(url, b"{}", length=-1) == 400


def test_a_peer_speaking_nonsense_is_just_a_failed_peer():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Nonsense(BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"results": 5, "peers": 5, "jobs": 5}' if "x" in self.path else b"[]")

        def log_message(self, *args):
            pass

    evil = ThreadingHTTPServer(("127.0.0.1", 0), Nonsense)
    threading.Thread(target=evil.serve_forever, daemon=True).start()
    evil_url = f"http://127.0.0.1:{evil.server_port}"
    node, url = start(peers=[evil_url, evil_url + "/x"])
    assert client(url).search("q") == []
    assert Client([evil_url + "/x", url], secret="s").search("q") == []
    assert evil_url not in node.peers.alive


def test_queries_are_capped():
    node, url = start()
    client(url).search("x" * 10_000)
    assert len(node.jobs()[0]) == 256


def test_a_fuzzy_stopgap_does_not_hide_the_upstream():
    broken = True

    def flaky(q):
        if broken:
            raise OSError("down")
        return Engine(3)(q)

    node, url = start(upstream=flaky, fuzzy=0.5)
    node.cache.put("python asyncio tutorial", Engine(2)("python asyncio tutorial"))
    web = client(url)
    assert len(web.search("python asyncio guide tutorial")) == 2  # upstream down: similar queries help
    broken = False
    assert len(web.search("python asyncio guide tutorial")) == 5  # upstream back: asked at once


def test_a_node_is_never_its_own_peer():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    me, public = f"http://127.0.0.1:{port}", "https://search.example.org"
    node = Node(peers=[me, public, "http://other:8765"], url=public)  # a bootstrap list that names us
    node.serve(port, host="127.0.0.1", block=False)
    assert node.peers.nodes == ["http://other:8765"]


def test_recently_used_queries_survive_eviction():
    cache = Cache(size=2)
    cache.put("a", Engine(1)("a"))
    cache.put("b", Engine(1)("b"))
    cache.get("a")
    cache.put("c", Engine(1)("c"))
    assert list(cache.data) == ["a", "c"]


@pytest.mark.skipif(__import__("sys").platform == "win32", reason="Windows has no catchable SIGTERM")
def test_sigterm_saves_the_node(tmp_path):
    import os
    import signal
    import subprocess
    import sys

    data = tmp_path / "node.json"
    env = os.environ | {"APS_HOME": str(tmp_path)}
    command = [sys.executable, "-m", "agentic_p2p_search", "node", "--port", "0", "--peers", "--data", str(data)]
    node = subprocess.Popen(command, env=env, stderr=subprocess.PIPE, text=True)
    assert "listening" in node.stderr.readline()
    node.send_signal(signal.SIGTERM)
    node.wait(10)
    assert data.exists()
