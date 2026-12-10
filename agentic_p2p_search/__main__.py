"""agentic-p2p-search node | search

    agentic-p2p-search node --upstream ddg --free         a support node: answers anyone, for free
    agentic-p2p-search node                               a plain node: cache, peers, volunteers
    agentic-p2p-search search "query" [--page 1 --useful URL ...]
"""

import argparse
import json
import logging

from .client import Client
from .engines import ENGINES
from .node import Node


def main(argv=None):
    cli = argparse.ArgumentParser(prog="agentic-p2p-search", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cmd = cli.add_subparsers(dest="cmd", required=True)

    node = cmd.add_parser("node", help="run a node")
    node.add_argument("--port", type=int, default=8765)
    node.add_argument("--upstream", choices=ENGINES, help="engine to ask on a cache miss")
    node.add_argument("--free", action="store_true", help="never charge for pages (support node)")
    node.add_argument("--url", help="public URL to announce to peers")
    node.add_argument("--peers", nargs="*", help="peer URLs (default: $APS_NODES or the public list)")
    node.add_argument("--fuzzy", type=float, default=0, help="serve similar cached queries, e.g. 0.6")
    node.add_argument("--data", default="node.json", help="where the node keeps its memory")

    search = cmd.add_parser("search", help="search the network, print JSON")
    search.add_argument("query")
    search.add_argument("--page", type=int, default=0)
    search.add_argument("--useful", nargs="*", help="URLs of the previous page that helped")
    search.add_argument("--backward", choices=ENGINES, help="answer the network's open queries with this engine")

    args = cli.parse_args(argv)
    if args.cmd == "node":
        logging.basicConfig(format="%(asctime)s %(message)s")
        logging.getLogger("agentic_p2p_search").setLevel(logging.INFO)
        upstream = ENGINES.get(args.upstream)
        Node(upstream, args.peers, args.url, args.free, args.fuzzy, path=args.data).serve(args.port)
    else:
        web = Client(backward=ENGINES.get(args.backward))
        print(json.dumps(web.search(args.query, args.page, args.useful), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
