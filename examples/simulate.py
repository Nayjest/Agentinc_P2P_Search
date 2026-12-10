"""Does judgement rank? A simulation: imperfect agents, an engine with a useless order, one node.

    python examples/simulate.py

Each query has 30 results, 5 of them useful, placed at random: the engine's order carries no signal.
Each agent reads page 0, sometimes page 1 (paying with judgement), and rates what it read last.
Agents are noisy: they miss some useful results and mark some useless ones.
We measure what the next agent sees: how many of the 5 useful results are in the node's top 5.
"""

import random

from agentic_p2p_search import Node

QUERIES, RESULTS, USEFUL, MORE = 200, 30, 5, 0.5  # half the agents want page 1
AGENTS = {"careful": (0.8, 0.05), "sloppy": (0.6, 0.2)}  # (chance to notice a useful result, to mark a useless one)


def simulate(notice, mistake, checkpoints=(0, 1, 2, 5, 10, 20), seed=1) -> dict:
    rng = random.Random(seed)
    node = Node(upstream=lambda q: [{"url": f"https://x/{q}/{i}"} for i in range(RESULTS)], peers=[])
    truth = {q: {f"https://x/{q}/{i}" for i in rng.sample(range(RESULTS), USEFUL)} for q in map(str, range(QUERIES))}

    def judge(page, q):
        return [r["url"] for r in page if rng.random() < (notice if r["url"] in truth[q] else mistake)]

    top5 = {}
    for agent in range(max(checkpoints) + 1):
        if agent in checkpoints:
            top5[agent] = sum(len({r["url"] for r in node.local(q)[:5]} & truth[q]) for q in truth) / QUERIES
        for q in truth:
            page = node.search(agent, q)
            if rng.random() < MORE:
                page = node.search(agent, q, 1, judge(page, q))
            node.search(agent, q, None, judge(page, q))  # rate the last page too
    return top5


if __name__ == "__main__":
    runs = {name: simulate(*params) for name, params in AGENTS.items()}
    print("Useful results in the node's top 5 (out of 5), after N agents:")
    print("     N" + "".join(f"{name:>9}" for name in runs))
    for n in runs["careful"]:
        print(f"{n:>6}" + "".join(f"{run[n]:>9.1f}" for run in runs.values()))
