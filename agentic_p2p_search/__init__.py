"""Agentic P2P Search: a minimalist peer-to-peer web search network for AI agents.

Rate what you read, answer what others ask, share what you know.

    from agentic_p2p_search import Client
    web = Client()
    hits = web.search("how do vector clocks work")

Read the code in this order: cache.py, node.py, client.py, engines.py.
"""

from .cache import Cache
from .client import Client
from .engines import ENGINES
from .node import Node

__version__ = "0.3.1"
__all__ = ["Cache", "Client", "Node", "ENGINES"]
