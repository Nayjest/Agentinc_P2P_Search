"""A whole network in one process, offline: watch knowledge spread, judgement rank, and volunteers earn.

    python examples/playground.py
"""

import time

from agentic_p2p_search import Client, Node


def engine(q):
    """A pretend search engine, so the playground needs no internet. It has never heard of tardigrades."""
    if "tardigrade" in q:
        return []
    return [{"url": f"https://example.com/{q.replace(' ', '-')}/{i}", "title": q, "snippet": ""} for i in range(20)]


def volunteer_engine(q):
    """Carol's own search tool: it knows about tardigrades."""
    return [{"url": f"https://carol.example/{q.replace(' ', '-')}/{i}", "title": q, "snippet": ""} for i in range(10)]


def show(results, n=4):
    return ", ".join("#" + r["url"].rsplit("/", 1)[1] for r in results[:n]) + (" ..." if len(results) > n else "")


def step(text):
    print(f"\n{text}")


support = Node(upstream=engine, free=True, peers=[], wait=1)  # has an engine, serves anyone for free
support_url = support.serve(0, host="127.0.0.1", block=False)
edge = Node(peers=[support_url], slow=1, wait=1)  # no engine: relies on peers and volunteers
edge_url = edge.serve(0, host="127.0.0.1", block=False)
alice, bob = Client([edge_url], secret="alice"), Client([edge_url], secret="bob")

step("1. Alice asks the edge node. It has no engine, so it asks its peer and caches the answer on the way back.")
hits = alice.search("vector clocks")
print(f"   Alice gets {show(hits)}; the edge now knows {len(edge.cache.data)} query")

step("2. Only result #7 helped Alice, and she says so.")
alice.rate("vector clocks", [hits[7]["url"]])

step("3. Bob asks the same question and gets the edge's cache, with #7 moved up. Unseen results (#10-#19) come next.")
print(f"   Bob gets {show(bob.search('vector clocks'))}")

step("4. Bob wants page 1 without rating page 0, so he pays with time.")
t = time.time()
bob.search("vector clocks", 1)
print(f"   waited {time.time() - t:.1f}s")

step("5. Alice pays for page 1 with judgement: no wait.")
t = time.time()
alice.search("vector clocks", 1, useful=[])
print(f"   waited {time.time() - t:.1f}s")

step("6. Nobody knows 'tardigrade diet', not even the support node's engine. The query becomes a job.")
t = time.time()
print(f"   Bob gets {bob.search('tardigrade diet')} after {time.time() - t:.1f}s; the edge's open jobs: {edge.jobs()}")

step("7. Carol is a volunteer with her own engine. Any contact shows her the jobs; she answers and earns credit.")
carol = Client([edge_url], secret="carol", backward=volunteer_engine)
carol.post(edge_url, {})
time.sleep(0.5)
print(f"   Carol's credit at the edge: {edge.credit.get(carol.id(edge_url))}")
print(f"   Bob asks again and gets {show(bob.search('tardigrade diet'))}")

step("8. Carol spends her credit on an unrated page: no wait, no rating.")
carol.search("tardigrade diet")
t = time.time()
carol.search("tardigrade diet", 1)
print(f"   waited {time.time() - t:.1f}s; credit left: {edge.credit.get(carol.id(edge_url))}")
