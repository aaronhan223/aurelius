"""Finance-creator intelligence via the YouTube Data API v3 (Requirement 3).

Tracks a curated list of reputable finance creators (personal finance, investing/
macro, business/fintech) and pulls their most recent video titles + descriptions
so the analyst can fold in what high-signal commentators are discussing — what
topics/events/products/stocks they focus on and how they read the news. This is a
COMPLEMENTARY, opinion-flavored signal, not a replacement for price/macro/13F data.

Needs a free YOUTUBE_API_KEY (Google Cloud → enable "YouTube Data API v3"). Channel
handles are resolved to channel IDs once and cached in state/youtube_channels.json
to save quota; if a handle is stale, resolution falls back to a name search.
Everything degrades gracefully: a missing key or any API error yields
{"available": False, ...} rather than raising.

Quota note: per channel we spend ~1 unit (resolve, cached after first run) + 1
(uploads playlist) + 1 (stats) ≈ 3 units; ~11 channels ≈ ~35 units/day, far under
the default 10,000/day quota.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

import requests

_API = "https://www.googleapis.com/youtube/v3"
_CACHE_PATH = os.path.join("state", "youtube_channels.json")
_TIMEOUT = 20


def _get(endpoint: str, params: dict, key: str) -> dict:
    params = {**params, "key": key}
    resp = requests.get(f"{_API}/{endpoint}", params=params, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp.json() or {}


def _load_cache() -> dict:
    try:
        with open(_CACHE_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict) -> None:
    try:
        os.makedirs(os.path.dirname(_CACHE_PATH), exist_ok=True)
        with open(_CACHE_PATH, "w", encoding="utf-8") as fh:
            json.dump(cache, fh, indent=2)
    except OSError:
        pass


def _resolve_channel(ch: dict, key: str, cache: dict) -> dict | None:
    """Resolve {name, handle} → {channel_id, uploads_playlist}. Cached by key.

    Tries channels.list?forHandle first, then a name search as a fallback.
    """
    cache_key = ch.get("handle") or ch.get("name")
    if cache_key in cache:
        return cache[cache_key]

    cid = None
    handle = (ch.get("handle") or "").lstrip("@")
    try:
        if handle:
            data = _get("channels", {"part": "contentDetails", "forHandle": handle}, key)
            items = data.get("items") or []
            if items:
                cid = items[0]["id"]
                uploads = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
                resolved = {"channel_id": cid, "uploads_playlist": uploads}
                cache[cache_key] = resolved
                return resolved
        # Fallback: search by display name, then fetch its uploads playlist.
        search = _get("search", {"part": "snippet", "q": ch["name"], "type": "channel", "maxResults": 1}, key)
        s_items = search.get("items") or []
        if not s_items:
            return None
        cid = s_items[0]["snippet"]["channelId"]
        data = _get("channels", {"part": "contentDetails", "id": cid}, key)
        items = data.get("items") or []
        if not items:
            return None
        uploads = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
        resolved = {"channel_id": cid, "uploads_playlist": uploads}
        cache[cache_key] = resolved
        return resolved
    except Exception:
        return None


def _recent_uploads(uploads_playlist: str, key: str, max_results: int) -> list[dict]:
    data = _get(
        "playlistItems",
        {"part": "snippet", "playlistId": uploads_playlist, "maxResults": max_results},
        key,
    )
    vids = []
    for it in data.get("items", []):
        sn = it.get("snippet") or {}
        rid = (sn.get("resourceId") or {}).get("videoId")
        if not rid:
            continue
        vids.append({
            "video_id": rid,
            "title": sn.get("title", ""),
            "description": (sn.get("description") or "")[:500],
            "published": sn.get("publishedAt", ""),
            "url": f"https://www.youtube.com/watch?v={rid}",
        })
    return vids


def _attach_views(videos: list[dict], key: str) -> None:
    """Add viewCount to each video via a single videos.list batch (best-effort)."""
    ids = [v["video_id"] for v in videos if v.get("video_id")]
    if not ids:
        return
    try:
        data = _get("videos", {"part": "statistics", "id": ",".join(ids[:50])}, key)
        stats = {it["id"]: it.get("statistics", {}) for it in data.get("items", [])}
        for v in videos:
            vc = stats.get(v["video_id"], {}).get("viewCount")
            v["views"] = int(vc) if vc is not None else None
    except Exception:
        pass


def creator_digest(
    channels: list[dict],
    api_key: str,
    per_channel: int = 4,
    days: int = 21,
) -> dict:
    """Latest videos (title + description + views) per curated creator.

    Returns {available, channels:[{name,category,channel_url,videos:[...]}], ...}.
    """
    as_of = datetime.now(timezone.utc)
    if not api_key:
        return {
            "as_of": as_of.isoformat(),
            "available": False,
            "note": "YOUTUBE_API_KEY not set — add it to .env to enable the finance-creator pillar.",
            "channels": [],
        }

    cutoff = as_of - timedelta(days=days)
    cache = _load_cache()
    results: list[dict] = []
    errors = 0
    for ch in channels:
        resolved = _resolve_channel(ch, api_key, cache)
        if not resolved:
            errors += 1
            continue
        try:
            vids = _recent_uploads(resolved["uploads_playlist"], api_key, per_channel + 4)
        except Exception:
            errors += 1
            continue
        # Keep only recent uploads (within window), capped per channel.
        recent = []
        for v in vids:
            pub = v.get("published", "")
            try:
                when = datetime.fromisoformat(pub.replace("Z", "+00:00")) if pub else None
            except ValueError:
                when = None
            if when is None or when >= cutoff:
                recent.append(v)
            if len(recent) >= per_channel:
                break
        _attach_views(recent, api_key)
        results.append({
            "name": ch["name"],
            "category": ch.get("category", ""),
            "channel_url": f"https://www.youtube.com/channel/{resolved['channel_id']}",
            "videos": recent,
        })
    _save_cache(cache)

    return {
        "as_of": as_of.isoformat(),
        "available": any(c["videos"] for c in results),
        "window_days": days,
        "channels": results,
        "resolve_errors": errors,
        "note": "Recent video titles + descriptions from curated finance creators "
                "(YouTube Data API). Complementary, opinion-flavored signal — weigh "
                "against the hard data; creators may be promotional or sensational.",
    }
