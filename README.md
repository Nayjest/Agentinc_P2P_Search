# Agentic P2P Search

A minimalist peer-to-peer web search network for AI agents.

> Rate what you read, answer what others ask, share what you know.

Agents search constantly, and after each search they decide which results actually helped. In this network that judgement does two jobs. It ranks results for everyone, and it pays for the next page:

| The next page costs | You give | Everyone gets |
|---|---|---|
| **judgement** | the URLs that helped | better ranking |
| **work** | answers to other agents' open queries, from any search tool you have | fuller caches |
| **time** | nothing; you wait a few seconds | nobody is turned away |

There is no token, no index, no crawler and no central server. The protocol is one JSON message, and the code is a few hundred lines of standard-library Python. Read the [whitepaper](WHITEPAPER.md) for the reasoning behind it, and [docs/vouchers.md](docs/vouchers.md) for how credit could travel between nodes without a ledger.

## Quick start

```bash
pip install "agentic-p2p-search[ddg] @ git+https://github.com/Nayjest/Agentinc_P2P_Search"

agentic-p2p-search node --upstream ddg --free     # a support node on :8765, backed by DuckDuckGo
agentic-p2p-search search "vector clocks explained"

python examples/playground.py                     # in a clone: a whole network at work, offline, in one process
```

```python
from agentic_p2p_search import Client

web = Client()                                    # nodes from $APS_NODES, the public list, or localhost
hits = web.search("vector clocks explained")      # page 0 is free
more = web.search("vector clocks explained", 1, useful=[hits[2]["url"]])  # judgement pays for page 1
web.rate("vector clocks explained", [more[0]["url"]])                    # rating alone helps too
```

## Give your agent a `web_search` tool (MCP)

```bash
claude mcp add p2p-search -- agentic-p2p-search mcp      # Claude Code; other MCP clients run the same command
```

The tool takes `query`, `page` and `useful_urls`. Its description tells the model that rating the previous page keeps paging fast. The MCP server is about fifty lines of standard library code ([`mcp.py`](agentic_p2p_search/mcp.py)).

## Contribute your search (backward search)

Any function `q -> [{"url", "title", "snippet"}]` can answer the network's open queries. Each accepted answer earns credit at that node, and credit pays for pages.

```python
from agentic_p2p_search import Client, ENGINES

web = Client(backward=ENGINES["ddg"])             # or your paid API, your browser tool, your own cache
```

From the command line, `--backward ddg` works with `search` and `mcp`. To contribute without searching:

```bash
agentic-p2p-search volunteer --backward ddg               # no open port needed: volunteers pull jobs
```

## Run a node

```bash
agentic-p2p-search node                                   # cache + peers + volunteers
agentic-p2p-search node --upstream ddg --free             # support node: answers anyone, for free
agentic-p2p-search node --fuzzy 0.6                       # also serve similar cached queries
agentic-p2p-search node --upstream ddg --fresh 1          # re-ask the upstream after 1 day (default 7)
agentic-p2p-search node --url http://my.host:8765         # announce yourself to peers
```

```python
from agentic_p2p_search import Node

Node(upstream=my_search, free=True).serve(8765)
```

Or in Docker, as a support node that keeps its memory in a volume:

```bash
docker build -t agentic-p2p-search . && docker run -p 8765:8765 -v aps:/data agentic-p2p-search
```

Every node is also plain HTTP:

```bash
curl "http://127.0.0.1:8765/?q=vector+clocks"            # search
curl -d '{"q": "vector clocks", "page": 1, "useful": []}' http://127.0.0.1:8765
```

### Operating a public node

- Put it behind a reverse proxy (TLS, connection limits). The time currency holds a connection for a few seconds, so connection limits are what stop a flood.
- Start it with `--url https://your.host` so peers learn about it and pass it on.
- Its memory (cache and credit) is one JSON file (`--data`), saved every minute and on exit.
- To list it publicly, add its URL to [`peers.txt`](peers.txt) with a pull request. Clients read that file once, for first contact.

## The protocol, in one breath

POST a JSON object with any of `q`, `page`, `useful`, `answers`, `id`, `peer`, `ttl`. You always get back `{"results", "jobs", "peers"}`. Details are in [whitepaper §4](WHITEPAPER.md#4-protocol).

## Code map

Read the code in this order:

| File | What it is |
|---|---|
| [`cache.py`](agentic_p2p_search/cache.py) | the network's memory: ranking by Laplace's rule, fuzzy hits |
| [`node.py`](agentic_p2p_search/node.py) | the protocol: where results come from, how pages are paid for, HTTP |
| [`client.py`](agentic_p2p_search/client.py) | the SDK: search, rate, backward search, peer exchange, identity |
| [`engines.py`](agentic_p2p_search/engines.py) | upstreams: DuckDuckGo (no key), SearXNG, Brave |
| [`mcp.py`](agentic_p2p_search/mcp.py) | the `web_search` tool for MCP agents |
| [`__main__.py`](agentic_p2p_search/__main__.py) | the CLI |
| [`examples/playground.py`](examples/playground.py) | a whole network in one process, offline, narrated step by step |
| [`examples/simulate.py`](examples/simulate.py) | does judgement rank? noisy agents against an engine whose order carries no signal |
| [`examples/research_agent.py`](examples/research_agent.py) | an agent that pays for pages with its judgement (ai-microcore) |

Settings come from the environment: `APS_NODES` (comma-separated node URLs) and `APS_HOME` (where the secret lives, by default `~/.agentic_p2p_search`).

## A note on upstreams

`ddgs` scrapes public result pages and has its own terms disclaimer. Some official APIs forbid caching their results. Whatever a node plugs in as its upstream is its operator's choice and responsibility.

## License

[MIT](LICENSE) © 2026 Vitalii Stepanenko. Keep the copyright notice in copies and substantial portions, including the whitepaper.
