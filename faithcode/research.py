"""Research mode: sub-questions -> fetch sources -> cited synthesis.

Honesty rule: only URLs actually fetched are cited. Offline / no sources
degrades to a clearly-labelled model-knowledge answer with NO citations.
Search uses DuckDuckGo's no-key HTML endpoint when reachable; user-given
URLs in the topic are always fetched directly.
"""
import html
import re
import urllib.parse
import urllib.request

from .tools import ToolContext, execute_tool

URL_RE = re.compile(r"https?://[^\s)\"']+")


def search_web(query, limit=5):
    """No-key search via DuckDuckGo lite HTML. Returns [url, ...] or []."""
    url = "https://lite.duckduckgo.com/lite/?q=" + urllib.parse.quote(query)
    req = urllib.request.Request(url, headers={"User-Agent": "FaithCode/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            page = resp.read(300000).decode("utf-8", "replace")
    except Exception:
        return []
    links = []
    for href in re.findall(r'href="([^"]+)"', page):
        href = html.unescape(href)
        if "uddg=" in href:  # DDG redirect wrapper
            href = urllib.parse.unquote(href.split("uddg=", 1)[1].split("&")[0])
        if href.startswith("http") and "duckduckgo.com" not in href:
            if href not in links:
                links.append(href)
        if len(links) >= limit:
            break
    return links


def research(topic, provider, root, fetch=execute_tool, search=search_web,
             max_sources=5):
    """Run research; returns markdown report text."""
    ctx = ToolContext(root)
    given_urls = URL_RE.findall(topic)
    sub_questions = [
        f"What is {topic} and why does it matter?",
        f"What are the key facts, numbers, and recent developments on {topic}?",
        f"What are the main viewpoints, risks, or open questions on {topic}?",
    ]
    urls = list(given_urls)
    if len(urls) < max_sources:
        for question in sub_questions:
            for url in search(question, limit=3):
                if url not in urls:
                    urls.append(url)
            if len(urls) >= max_sources:
                break
    sources = []
    for url in urls[:max_sources]:
        text = fetch(ctx, "fetch_url", {"url": url})
        if text and not text.startswith("Error:"):
            sources.append({"url": url, "text": text[:6000]})
    if sources:
        source_block = "\n\n".join(
            f"[{i + 1}] {s['url']}\n{s['text']}" for i, s in enumerate(sources))
        prompt = (
            f"Research topic: {topic}\nSub-questions:\n"
            + "\n".join(f"- {q}" for q in sub_questions)
            + "\n\nSources fetched (cite ONLY these, as [n] with the URL):\n"
            + source_block
            + "\n\nWrite a structured report: summary, key findings per "
              "sub-question, open questions, then a Sources list with the "
              "exact URLs above. Do not invent citations.")
    else:
        prompt = (
            f"Research topic: {topic}\n"
            "No web sources could be fetched (offline, or search unreachable). "
            "Answer from model knowledge only, start with a clear note that "
            "this is UNVERIFIED and contains no citations, and do not "
            "fabricate any URLs or references.")
    result = provider.chat([{"role": "user", "content": prompt}])
    report = result.get("content") or ""
    if sources and "Sources" not in report:
        report += "\n\n## Sources\n" + "\n".join(
            f"{i + 1}. {s['url']}" for i, s in enumerate(sources))
    if not sources and "UNVERIFIED" not in report.upper():
        report = ("NOTE: no web sources could be fetched, so this is "
                  "unverified model knowledge with no citations.\n\n" + report)
    return report


def duet(task, provider_a, provider_b):
    """Pair mode: A drafts, B critiques, A revises. Returns markdown."""
    draft = provider_a.chat([{"role": "user", "content":
                              f"Draft a response to this task:\n{task}"}]
                            ).get("content", "")
    critique = provider_b.chat([{"role": "user", "content":
                                 "Critique this draft for correctness, gaps, "
                                 f"and clarity:\n\n{draft}"}]).get("content", "")
    revised = provider_a.chat([{"role": "user", "content":
                                "Revise the draft using the critique.\n"
                                f"Draft:\n{draft}\n\nCritique:\n{critique}"}]
                              ).get("content", "")
    return (f"## Draft ({provider_a.name}:{provider_a.model})\n{draft}\n\n"
            f"## Critique ({provider_b.name}:{provider_b.model})\n{critique}\n\n"
            f"## Revised ({provider_a.name}:{provider_a.model})\n{revised}")
