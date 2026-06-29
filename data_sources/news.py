"""Market news ingestion from free RSS feeds via feedparser."""
from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

import feedparser

_USER_AGENT = "trading-agent/0.1 (+https://example.com)"
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class NewsItem:
    source: str
    title: str
    link: str
    published: str  # ISO 8601, best effort
    summary: str

    def to_dict(self) -> dict:
        return asdict(self)


def _clean(text: str | None) -> str:
    if not text:
        return ""
    return _TAG_RE.sub("", text).strip()


def _published_iso(entry) -> str:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        return datetime.fromtimestamp(time.mktime(parsed), tz=timezone.utc).isoformat()
    return ""


def fetch_feed(name: str, url: str, limit: int = 15) -> list[NewsItem]:
    """Parse a single RSS feed. Returns [] on failure (never raises)."""
    try:
        parsed = feedparser.parse(url, agent=_USER_AGENT)
    except Exception:
        return []
    items: list[NewsItem] = []
    for entry in parsed.entries[:limit]:
        items.append(
            NewsItem(
                source=name,
                title=_clean(entry.get("title")),
                link=entry.get("link", ""),
                published=_published_iso(entry),
                summary=_clean(entry.get("summary"))[:500],
            )
        )
    return items


def fetch_all_news(feeds: dict[str, str], per_feed_limit: int = 15) -> list[NewsItem]:
    """Aggregate across feeds, dedupe by title, sort newest first."""
    seen: set[str] = set()
    all_items: list[NewsItem] = []
    for name, url in feeds.items():
        for item in fetch_feed(name, url, per_feed_limit):
            key = item.title.lower()
            if not key or key in seen:
                continue
            seen.add(key)
            all_items.append(item)
    all_items.sort(key=lambda i: i.published, reverse=True)
    return all_items


def filter_by_keywords(items: list[NewsItem], keywords: list[str]) -> list[NewsItem]:
    """Keep items whose title/summary mention any of the keywords (case-insensitive)."""
    if not keywords:
        return items
    lowered = [k.lower() for k in keywords if k.strip()]
    out = []
    for item in items:
        haystack = f"{item.title} {item.summary}".lower()
        if any(k in haystack for k in lowered):
            out.append(item)
    return out


def news_digest(feeds: dict[str, str], keywords: list[str] | None = None, limit: int = 40) -> dict:
    """Structured news payload for the agent."""
    items = fetch_all_news(feeds)
    if keywords:
        items = filter_by_keywords(items, keywords)
    items = items[:limit]
    return {
        "as_of": datetime.now(timezone.utc).isoformat(),
        "count": len(items),
        "headlines": [i.to_dict() for i in items],
    }
