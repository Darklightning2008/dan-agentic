"""Evidence excerpts from fetched pages, with their original source URLs."""
import re
from urllib.parse import urlsplit


def research_sources(topic, search, extract):
    topic = topic.strip()
    if not topic or len(topic) > 400:
        raise ValueError("Enter a research question of up to 400 characters.")
    hits = {}
    for row in search(topic).get("results", []):
        url = row.get("url", "")
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.hostname and not parts.username and not parts.password:
            hits[url] = row.get("title") or parts.hostname
        if len(hits) == 5:
            break
    if not hits:
        return [], 0
    words = {word.casefold() for word in re.findall(r"[^\W_]+", topic) if len(word) > 3}
    evidence = []
    seen = set()
    for row in extract(list(hits), topic).get("results", []):
        url = row.get("url")
        raw = row.get("raw_content")
        if url not in hits or url in seen or not isinstance(raw, str):
            continue
        seen.add(url)
        content = re.sub(r"<chunk \d+>", "\n", raw[:12_000])
        passages = re.split(r"\n+|(?<=[.!?])\s+", content)
        candidates = [text.strip() for text in passages if len(text.strip()) >= 30]
        if not candidates:
            continue
        def score(text):
            tokens = set(re.findall(r"[^\W_]+", text.casefold()))
            return len(tokens & words)

        excerpt = max(candidates, key=score)
        if score(excerpt):
            excerpt_words = excerpt.split()
            evidence.append((hits[url], url, " ".join(excerpt_words[:24]) +
                             (" …" if len(excerpt_words) > 24 else "")))
    return evidence, len(hits)


def run_research(topic):
    from dan_ai import _post, llm_cfg, tavily_search

    key = llm_cfg().get("tavily_key")
    if not key:
        raise RuntimeError("Add a Tavily key under Dashboard → Tools → API keys.")
    return research_sources(
        topic, lambda query: tavily_search(key, query),
        lambda urls, query: _post(
            "https://api.tavily.com/extract", {"Authorization": "Bearer " + key},
            {"urls": urls, "query": query, "chunks_per_source": 2, "format": "text"},
            timeout=25),
    )
