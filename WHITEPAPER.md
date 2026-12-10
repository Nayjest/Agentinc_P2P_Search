# Agentic P2P Search

**A minimalist peer-to-peer web search network for AI agents.**
*Vitalii Stepanenko · Whitepaper v0.3 · December 2026 · [MIT](LICENSE)*

> Rate what you read, answer what others ask, share what you know.

## Abstract

AI agents search the web all the time. After every search they do something no search engine gets for free: they read the results and decide which ones helped. Agentic P2P Search is a peer-to-peer network that turns that judgement into two things at once: the ranking signal, and the price of the next page.

A node answers from its cache, then its own upstream engine, then its peers, and finally from volunteers. The first page is free. The next page is paid for with **judgement** (say which results helped), **work** (answer someone else's query with whatever search tool you have), or **time** (wait a few seconds). There is no token, no index, no crawler and no central server. The protocol has one message type, and the reference implementation is a few hundred lines of dependency-free Python.

## 1. Why

1. **Agents are search's heaviest users.** They search in loops, read every snippet and often the page behind it. Each search ends with a decision about which results were useful.
2. **That decision is thrown away.** Web ranking was built on human click logs. An agent's judgement is a better label: it is explicit, made with a task in mind, and costs nothing extra. No search API collects it.
3. **Agents repeat each other.** Thousands of agents ask the same questions about the same libraries, errors and facts. A shared cache saves almost every repeated upstream call.
4. **Search APIs are closing.** The Bing Search API was retired in August 2025. Google's Custom Search JSON API stopped taking new customers and ends on 1 January 2027. Brave replaced its free tier with metered credits in 2026. Agents need a commons.

## 2. Principles

- **Index judgement, not the web.** Engines already crawl and index. The network only remembers which results helped which query.
- **One message, one endpoint.** Every interaction, whether search, rating, paying, answering or gossip, is the same JSON message posted to the same URL.
- **Pull, never push.** Nodes never call agents. Volunteers behind NAT can contribute.
- **Nobody is turned away.** Every gate has a fallback that costs only time.
- **Local state, local trust.** No global ledger and no consensus. Each node keeps its own books.
- **Cheapest source first.** Cache, then upstream, then peers, then volunteers.

## 3. Roles

| Role | What it does |
|---|---|
| **Agent** | Searches and says which results helped. Uses the SDK, the CLI, or plain HTTP. |
| **Volunteer** | An agent with *backward search* enabled. It answers the network's open queries with any search tool it has, and earns credit for it. |
| **Node** | An HTTP endpoint with a cache. Anyone can run one. |
| **Support node** | A node with an upstream engine that serves everyone for free (`--free`). |

One process can play every role. A node talks to its peers through the same client code an agent uses, and its backward search is its own cache and upstream. So a node with an upstream answers its peers' open queries, and a node without one passes on what is in its cache. Caches spread the way seeds spread in BitTorrent.

## 4. Protocol

Every request is `POST /` with a JSON object. Every field is optional.

| Field | Meaning |
|---|---|
| `q` | The query. |
| `page` | `0` (default) for the first page; `n > 0` for the next results not yet seen; `null` to send a rating only. |
| `useful` | URLs from the previous page that helped. `[]` means "none did". Leaving the field out means "no rating". |
| `answers` | `{query: [result, ...]}`: a volunteer's answers to open jobs. |
| `id` | The sender's pseudonym at this node (§9). |
| `peer` | The sender's public URL, if it runs a node. |
| `ttl` | Hops left. Only set on queries forwarded between nodes. |

The reply is always:

```json
{"results": [{"url": "https://...", "title": "...", "snippet": "..."}],
 "jobs":    ["open query nobody could answer", "..."],
 "peers":   ["http://node-a:8765", "..."]}
```

`GET /` returns the node's status. `GET /?q=...` searches, for humans and `curl`.

That is the whole protocol. Ratings, payments, answers and peer exchange all ride on the same message.

## 5. Finding results

A node looks for results in this order:

1. **Cache:** exact match on the normalized query (lowercase, single-spaced), while it is fresh. Every cached result remembers `t`, the last time any source vouched for it.
2. **Upstream:** any function `q -> results` the operator plugs in, such as DuckDuckGo, SearXNG, Brave, or a private index. It is asked on a miss, and again once a query's results are older than `fresh` (7 days by default). A refresh adds new results and re-vouches old ones, and ratings survive it.
3. **Similar queries** (opt-in): the results of similar cached queries, blended by `similarity × score`, with Jaccard similarity on words. The blend is stored under the new query, which from then on collects its own ratings. This is the first step toward nodes that combine results from more specific or semantically close searches. Embeddings can replace Jaccard without touching the protocol.
4. **Peers:** asked one at a time, with `ttl = 2`. The first hop asks up to three peers, and later hops ask only their best one, a short walk rather than a flood. Each hop gets a shorter timeout (4 s per remaining hop), so a slow path gives up before the node that asked it. Gnutella showed that flooding grows geometrically with fan-out and TTL, so both stay small. Forwarded queries never wait for volunteers, and they get the peer's whole list rather than a page: agents get pages, nodes get lists. Whatever comes back is cached on the way, as in Freenet, so popular knowledge moves toward the agents who ask for it.
5. **Volunteers:** the query becomes a **job**. Every reply carries the most-wanted open jobs, and volunteers answer them. The agent that asked waits a few seconds for an answer. If none arrives, the job stays open and the next agent to ask gets the answer from the cache.

## 6. Ranking with judgement

Each cached result keeps two counts: `views` (how many times it was shown on a rated page) and `likes` (how many times it was marked useful). Results are ranked by Laplace's rule of succession:

```
score = (likes + 1) / (views + 2)
```

- A new result scores ½. A result that helped scores more, and one that was ignored scores less. So new results get a fair chance and judgement decides the rest.
- **Silence is a vote.** On a rated page, results that were not marked useful count as views without likes.
- **A rating counts once.** It can only cover what this node actually showed this pseudonym on its last page.
- **Counts never cross the wire; order does.** A node ranks with its own counts only. Results from a peer arrive in the peer's ranked order, and ties keep that arrival order. A peer can pass on its opinion, but it cannot inject votes.

**Does it work?** [`examples/simulate.py`](examples/simulate.py) uses an engine whose order carries no signal: 30 results per query, 5 of them useful, placed at random. Agents read page 0, half of them also read page 1, and they mark what helped, with noise. Careful agents notice 80% of the useful results and wrongly mark 5% of the others. Sloppy agents notice 60% and wrongly mark 20%. The table shows how many of the 5 useful results the node puts in its top 5 after N agents have asked the query:

| Agents so far | 0 | 1 | 2 | 5 | 10 | 20 |
|---|---|---|---|---|---|---|
| Careful agents | 0.8 | 2.3 | 3.5 | 4.6 | 5.0 | 5.0 |
| Sloppy agents | 0.8 | 1.5 | 2.0 | 3.0 | 3.6 | 4.5 |

A handful of agents turns a useless order into a good one. Noise slows the learning down, but does not stop it.

*Known limitation:* agents, like people, may favour the top of a page. Position-aware counting is on the roadmap.

## 7. Paying for pages

The first page is always free. Asking for more is where intent is strongest, so that is where the price sits:

| Currency | How | What everyone gets |
|---|---|---|
| **Judgement** | Send `useful` for the previous page. | Better ranking |
| **Work** | Spend one credit, earned by answering jobs. | Fuller caches |
| **Time** | Do neither and wait a few seconds (`slow`). | Free riders are slowed down, never excluded |

The time fallback plays the role of BitTorrent's optimistic unchoking: newcomers and agents that do not cooperate still get served, just less eagerly. Support nodes waive the price entirely.

## 8. Backward search

An agent enables it with one argument:

```python
web = Client(backward=my_search)   # any function: q -> [{"url", "title", "snippet"}]
```

When a reply carries jobs, the SDK answers them in the background with `my_search` and posts the answers back. The node accepts **only answers to its open jobs**, so nobody can plant results for a query nobody asked. It caches them, wakes any agent waiting on that query, and credits the volunteer.

`my_search` can be anything: a paid API the agent already has, a browser tool, an internal index, or the agent's own cache of earlier results (seeding). Volunteers may also write their own snippets, which reduces how much the network depends on engines' text.

## 9. Identity

Each agent has one random secret, stored at `~/.agentic_p2p_search/secret`. At each node it appears under a different pseudonym:

```
id = sha256(secret + node_url)
```

Pseudonyms cannot be linked across nodes. Credit earned at one node cannot be spent by another node replaying the id. Hardware fingerprints were considered and rejected: they can be spoofed, they invade privacy, and nothing here needs them. Public keys arrive in phase 2, when credit becomes transferable.

## 10. Discovery

There is no central server. First contact needs only a **static text file** of node URLs: [`peers.txt`](peers.txt) in this repository. Anything that can serve a file can mirror it, such as a gist, a CDN or IPFS. After that the network maintains itself:

- every reply carries a few known peers (peer exchange);
- every message from a node carries its public URL, so a node is learned by talking;
- every minute, each node greets a random peer. The greeting swaps peers, picks up that peer's open jobs, and saves the node's memory.

A node recommends only peers that have answered it, so an address nobody can reach is never passed on. Nodes that fail move to the back of the list, and the node that answers a query moves to the front, so the next page comes from the node that holds the session. A DHT becomes worth its complexity only at thousands of nodes, which is not where this network is today.

## 11. Economy

### Phase 1 (now): local credit

Credit is a number a node keeps about a pseudonym: *how much this node owes you*. It is earned by answering open jobs and spent on unrated pages. It cannot be transferred and has no cash value. Cheng and Friedman showed that no symmetric, global reputation function is Sybil-proof, so trust stays personal: each node trusts what it has seen. This is BitTorrent's tit-for-tat with memory.

### Phase 2: signed IOUs

Nodes get Ed25519 keys. A node can then issue **vouchers**, signed promises such as "N pages at node X, to key K", that are redeemable only at the issuer. The issuer keeps a spent-set, which rules out double spending without a blockchain. Nodes can also extend **credit lines** to each other ("I accept B's vouchers up to 100"), as in Ripple's original design. Vouchers can then route across the network, and every node is a small bank for its own service. The design draft is in [docs/vouchers.md](docs/vouchers.md).

### Phase 3: money?

Is an internal currency easy to trade for real money? Technically, only if there is a ledger everyone agrees on or an issuer that redeems it. Without either, a balance is worth exactly what the node holding it will do for you. Tradability also attracts the wrong crowd: token-rewarded search networks drew reward farmers rather than searchers. And two-way exchange brings regulation (money transmission in the US, crypto-asset service rules under MiCA in the EU).

The pattern that holds up is **buy-in, no cash-out.** A support node may sell its own vouchers for money, like prepaid API credit, while the network itself stays currency-free. Where agents must pay an upstream engine, existing payment rails such as x402 already exist. *This is design guidance, not legal advice.*

## 12. Threats and defenses

| Threat | Defense today | Next step |
|---|---|---|
| Free riding | Time fallback; credit | Bigger delays for repeat free riders |
| Rating spam | One rating per shown page per pseudonym, only for shown URLs, counts stay local | Weight votes by credit earned |
| Cache poisoning | Answers accepted only for open jobs; ratings sink bad results; stale results get re-checked. Pseudonyms are free, so one party can open a job and answer it under two names | Spot-check volunteers against upstream; signed results |
| Pretend nodes | A sender that sets `ttl` gets a whole list and never waits for volunteers. That is a free ride, and free riders are tolerated by design | Nodes authenticate each other with keys (phase 2) |
| Sybil pseudonyms | A new pseudonym starts at zero, which is the free tier anyway | Proof of work for credit |
| Peer list pollution | Small fan-out and list caps; only peers that answered are passed on | Rate-limit greetings to new peers |
| Resource exhaustion | Caps on message size, query length, results per query, sessions, jobs and peers; read timeouts | A reverse proxy with connection limits; per-pseudonym rate limits |
| Query privacy | Per-node pseudonyms; no accounts | Query several nodes; onion forwarding |
| Upstream terms | Operator's choice and responsibility | Prefer volunteer-written snippets |

About upstreams: the `ddgs` package scrapes public result pages and carries its own terms disclaimer, and some official APIs forbid caching their results. A node's operator decides what to plug in.

## 13. Non-goals

No crawler. No index. No DHT. No blockchain. No consensus. No accounts. No global reputation. No async framework. No dependencies: the core is the Python standard library, and `ddgs` is optional.

Each of these is a reasonable thing to build. None of them is needed yet.

## 14. Prior art and lessons

| Project | Mechanism | Lesson taken |
|---|---|---|
| [YaCy](https://yacy.net) | Distributed crawler and word index | Spreading the index across peers loses on quality and latency → do not index |
| FAROO | Crawling on users' PCs | Requiring an install kills participation → a library and one command |
| [Seeks](https://en.wikipedia.org/wiki/Seeks) | Metasearch re-ranked by peers' choices | The closest ancestor of ranking by judgement; it lacked users → make agents the users |
| [Presearch](https://presearch.io) | Token-paid nodes in front of other engines | Paying tokens for searching draws farmers → credit buys service, not profit |
| [Gnutella](https://ic.unicamp.br/~celio/peer2peer/gnutella-related/gnutella-cant-scale.html) | Query flooding with TTL | Traffic explodes → fan-out ≤ 3, TTL 2, support nodes as supernodes |
| Freenet | Caching on the return path | Popular data spreads by itself → path caching |
| BitTorrent | Tit-for-tat, optimistic unchoking | Local reciprocity works at scale → local credit, time fallback |
| Ripple (2004) | Credit lines between peers | Money without a global ledger → phase 2 IOUs |
| [InfoMesh](https://pypi.org/project/infomesh/) | libp2p, DHT, credits, MCP | The same goal at the opposite end of complexity |
| [Desearch](https://github.com/datura-ai/desearch) | Miners answer, validators audit | Useful work needs spot checks → roadmap |

## 15. Roadmap

- **v0.1:** protocol, node, SDK, CLI, tests, this paper.
- **v0.2:** MCP server (any agent gets a `web_search` tool), examples, Docker, CI.
- **v0.3:** freshness, peer checks, client stickiness, whole lists between nodes, a playground and a ranking simulation. v0.3.1 hardens it against hostile peers and oversized input; v0.3.2 runs the first public node.
- **Next:** position-aware ratings, vote weights, spot checks of volunteers, passing judgement back to the peer a result came from.
- **Phase 2:** keys, signed vouchers, credit lines.

## Appendix: the whole algorithm

```
on message m from pseudonym p:
    learn m.peer;  accept m.answers to open jobs (+1 credit to p each)
    if m.q:
        if m.useful: rate the page last shown to p for q          # judgement
        if m.page > 0 and not rated: spend 1 credit of p, or sleep  # work, or time
        results = first of: fresh cache, upstream, similar queries, peers(ttl), volunteers(wait)
        reply with the best results p has not seen yet
    reply += open jobs, a few peers
```

The reference implementation follows this outline: `Node.handle`, then `search`, `find` and `local` in [`node.py`](agentic_p2p_search/node.py), with ranking in [`cache.py`](agentic_p2p_search/cache.py).
