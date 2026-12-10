"""A tiny research agent: it searches, judges what it read, and pays for more pages with that judgement.

    pip install ai-microcore agentic-p2p-search
    python examples/research_agent.py "What are vector clocks good for?"

ai-microcore reads the LLM settings from .env (LLM_API_KEY, MODEL, ...).
"""

import sys

import microcore as mc

from agentic_p2p_search import Client


def research(question: str, web: Client, pages: int = 3) -> str:
    query = mc.llm(f"Write one web search query for this question, and nothing else.\n{question}").strip('" \n')
    sources, useful = [], None
    for page in range(pages):
        hits = web.search(query, page, useful)  # from page 1 on, `useful` pays for the page
        if not hits:
            break
        listing = "\n".join(f"{i}. {h['title']}: {h['snippet']}" for i, h in enumerate(hits))
        verdict = mc.llm(
            f"Question: {question}\nSearch results:\n{listing}\n\n"
            'Which results help answer the question? Reply with JSON: {"useful": [numbers], "enough": true or false}',
            parse_json=True,
        )
        picked = [hits[i] for i in verdict.get("useful", []) if isinstance(i, int) and 0 <= i < len(hits)]
        useful = [h["url"] for h in picked]
        sources += picked
        if verdict.get("enough"):
            web.rate(query, useful)  # the last page gets rated too: it improves ranking for everyone
            break
    notes = "\n".join(f"- {s['title']} ({s['url']}): {s['snippet']}" for s in sources)
    return mc.llm(f"Answer the question from these sources, citing URLs.\nQuestion: {question}\nSources:\n{notes}")


if __name__ == "__main__":
    print(research(" ".join(sys.argv[1:]) or "What are vector clocks good for?", Client()))
