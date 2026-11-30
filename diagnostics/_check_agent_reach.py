"""The open web, through Agent Reach.

This checks the two new paths on their own: the Exa search through
Agent Reach, and the Jina Reader.  The search is asked a question about
Presidency University, because that is the question the student asked
for: a web search that cannot find the university's own fee table is
not worth having.
"""

from __future__ import annotations

import pathlib
import sys
import time

WORK = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
sys.path.insert(0, str(WORK))


def main() -> int:
    from campus_pu.integrations import websearch
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    print("Agent Reach is on this machine:", websearch.agent_reach_available())

    print()
    print("== the Exa search ==")
    started = time.perf_counter()
    results = websearch.search_exa(
        "Presidency University Bangladesh BSc in CSE tuition fee", max_results=4
    )
    print(f"  {len(results)} results in {time.perf_counter() - started:.1f}s")
    for result in results:
        print("  -", result.title[:70])
        print("    ", result.url)
        print("    ", (result.snippet or "")[:220].replace("\n", " "))

    print()
    print("== the Jina Reader ==")
    started = time.perf_counter()
    if results:
        text = websearch.read_page(results[0].url)
        print(f"  {len(text)} characters in {time.perf_counter() - started:.1f}s")
        print("  ", text[:400].replace("\n", " | "))

    print()
    print("== the whole search, as the assistant calls it ==")
    started = time.perf_counter()
    found = websearch.search("Presidency University Bangladesh admission test schedule")
    print(f"  ok: {found.ok}  error: {found.error or 'none'}  in {time.perf_counter() - started:.1f}s")
    for result in found.results:
        print("  -", result.title[:70], "|", result.url[:70], "| read:", result.read)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
