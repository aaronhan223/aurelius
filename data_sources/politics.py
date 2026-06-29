"""Political & policy intelligence: official government feeds + a policy-news proxy.

Requirement 2 asks for politics/policy impact on markets. This module captures:
  • White House releases (news + presidential actions) — whitehouse.gov RSS
  • State Department press releases (incl. Secretary Rubio's remarks/meetings)
  • a "policy news" proxy: market-moving political headlines filtered from the
    general financial-news feeds (Trump/tariffs/Fed/tax/etc.).

TruthSocial is deliberately NOT scraped: there is no free/official API, unofficial
scrapers need credentials and break often, and it raises ToS concerns. The
official feeds plus the news filter cover the same policy signals reliably.

Government sites reject short/bot User-Agents, so every request here uses a full
browser UA. Each pillar degrades gracefully — a failure becomes an empty list
with a note, never an exception that aborts the bundle.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone

import feedparser

from . import news as news_src

# Gov sites (whitehouse.gov, state.gov) return a "Technical Difficulties" page or
# block outright for non-browser agents; this UA gets the real RSS.
_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
_TAG_RE = re.compile(r"<[^>]+>")


def _clean(text: str | None) -> str:
    if not text:
        return ""
    return _TAG_RE.sub("", text).strip()


def _published_iso(entry) -> str:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        return datetime.fromtimestamp(time.mktime(parsed), tz=timezone.utc).isoformat()
    return ""


def _fetch_feed(name: str, url: str, limit: int) -> list[dict]:
    """Parse one RSS feed with a browser UA. Returns [] on any failure."""
    try:
        parsed = feedparser.parse(url, agent=_BROWSER_UA)
    except Exception:
        return []
    items = []
    for entry in parsed.entries[:limit]:
        items.append({
            "source": name,
            "title": _clean(entry.get("title")),
            "link": entry.get("link", ""),
            "published": _published_iso(entry),
            "summary": _clean(entry.get("summary"))[:400],
        })
    return items


def _gather(feeds: dict[str, str], limit_per_feed: int) -> list[dict]:
    out: list[dict] = []
    for name, url in feeds.items():
        out.extend(_fetch_feed(name, url, limit_per_feed))
    out.sort(key=lambda i: i["published"], reverse=True)
    return out


def policy_snapshot(
    whitehouse_feeds: dict[str, str],
    state_dept_feeds: dict[str, str],
    news_feeds: dict[str, str],
    policy_keywords: list[str],
    limit_per_feed: int = 8,
    policy_news_limit: int = 15,
) -> dict:
    """Combined policy/government view for the executive briefing.

    Returns white_house / state_dept items plus a keyword-filtered policy_news
    list pulled from the general financial-news feeds (the TruthSocial proxy).
    """
    white_house = _gather(whitehouse_feeds, limit_per_feed)
    state_dept = _gather(state_dept_feeds, limit_per_feed)

    # Policy-news proxy: filter the general news feeds for market-moving politics.
    policy_news: list[dict] = []
    try:
        items = news_src.fetch_all_news(news_feeds)
        items = news_src.filter_by_keywords(items, policy_keywords)
        policy_news = [i.to_dict() for i in items[:policy_news_limit]]
    except Exception:
        policy_news = []

    available = bool(white_house or state_dept or policy_news)
    return {
        "as_of": datetime.now(timezone.utc).isoformat(),
        "available": available,
        "white_house": white_house,
        "state_dept": state_dept,
        "policy_news": policy_news,
        "note": "Official White House + State Dept RSS, plus market-moving policy "
                "headlines filtered from financial-news feeds. TruthSocial is not "
                "scraped (no free/official API); policy signals are proxied here.",
    }
