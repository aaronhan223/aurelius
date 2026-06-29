"""Congressional trading disclosures from the official House Clerk feed.

The House publishes a yearly ZIP of financial-disclosure metadata at
disclosures-clerk.house.gov. FilingType "P" = Periodic Transaction Report (the
stock-trade disclosures, e.g. Pelosi's). The ZIP's XML index gives the member,
district, filing date, and a DocID that links to the underlying PDF.

This satisfies the "flag new disclosures in the last 30 days" requirement with an
official, free, no-key source. Ticker-level detail lives in the linked PDFs
(not parsed here); the PDF URL is included for click-through. The Senate eFD
system is session-gated and not covered — note that to the user.
"""
from __future__ import annotations

import io
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

import requests

_FD_ZIP = "https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.ZIP"
_PTR_PDF = "https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{year}/{doc_id}.pdf"
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
}
_TIMEOUT = 30

# Unofficial Capitol Trades JSON API — ticker-level Congressional trades. Often
# blocked from data-center IPs (CloudFront 503); we degrade to the House Clerk
# feed when it fails. Used best-effort per the user's chosen design.
_CAPITOL_TRADES_API = "https://bff.capitoltrades.com/trades"

# The TOP 10 most active US political traders the agent focuses on (last names,
# matched case-insensitively against the House Clerk feed). Overridable per call;
# the default mirrors config.TOP_POLITICAL_TRADERS so the data source stays
# importable on its own. Order = display/priority rank.
TOP_POLITICAL_TRADERS = [
    "Pelosi", "Khanna", "Gottheimer", "Greene", "Crenshaw",
    "McCaul", "Manning", "Goldman", "Green", "Foxx",
]
# Back-compat alias (older callers referenced WATCHED_FILERS as a set of names).
WATCHED_FILERS = {n.lower() for n in TOP_POLITICAL_TRADERS}


def _parse_date(s: str) -> datetime | None:
    for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s.strip(), fmt).replace(tzinfo=timezone.utc)
        except (ValueError, AttributeError):
            continue
    return None


def recent_disclosures(
    days: int = 30,
    year: int | None = None,
    top_traders: list[str] | None = None,
) -> dict:
    """Periodic Transaction Reports filed in the last `days` days, newest first.

    Focuses on the TOP 10 active political traders (`top_traders`, last names):
    every filing is flagged with whether it belongs to one of them and that
    trader's priority rank, and a `top_traders` rollup groups each focus trader's
    detailed filing records (date + PDF link) in the window. The full `filings`
    list, `count`, and `watched` are kept intact for the rest of the tracking.
    """
    as_of = datetime.now(timezone.utc)
    year = year or as_of.year
    cutoff = as_of - timedelta(days=days)
    focus = list(top_traders) if top_traders else list(TOP_POLITICAL_TRADERS)
    rank_of = {name.lower(): i + 1 for i, name in enumerate(focus)}
    out: dict[str, object] = {
        "as_of": as_of.isoformat(),
        "window_days": days,
        "source": "US House Clerk financial disclosures (Periodic Transaction Reports)",
        "focus_traders": focus,
        "note": "Focused on the top-10 active political traders. Ticker-level detail "
                "is in each linked PDF; Senate disclosures are not included (eFD is "
                "session-gated).",
    }
    try:
        resp = requests.get(_FD_ZIP.format(year=year), headers=_HEADERS, timeout=_TIMEOUT)
        resp.raise_for_status()
        zf = zipfile.ZipFile(io.BytesIO(resp.content))
        xml_name = next(n for n in zf.namelist() if n.lower().endswith(".xml"))
        root = ET.fromstring(zf.read(xml_name))
    except Exception as exc:
        out.update(available=False, error=str(exc), filings=[])
        return out

    filings = []
    for m in root:
        filing_type = (m.findtext("FilingType") or "").strip()
        if filing_type != "P":
            continue  # only periodic transaction reports (actual trades)
        filed = _parse_date(m.findtext("FilingDate") or "")
        if not filed or filed < cutoff:
            continue
        last = (m.findtext("Last") or "").strip()
        first = (m.findtext("First") or "").strip()
        doc_id = (m.findtext("DocID") or "").strip()
        rank = rank_of.get(last.lower())
        filings.append({
            "member": f"{first} {last}".strip(),
            "last_name": last,
            "district": (m.findtext("StateDst") or "").strip(),
            "filing_date": filed.date().isoformat(),
            "filing_year": (m.findtext("Year") or str(year)).strip(),
            "filing_type": filing_type,            # "P" = Periodic Transaction Report
            "doc_id": doc_id,
            "pdf": _PTR_PDF.format(year=year, doc_id=doc_id) if doc_id.isdigit() else None,
            "watched": rank is not None,           # in the top-10 focus list
            "top_trader_rank": rank,               # 1-10 priority, or None
        })

    filings.sort(key=lambda f: f["filing_date"], reverse=True)

    # Detailed rollup of the focus traders' filing records, in priority order.
    by_last: dict[str, list[dict]] = defaultdict(list)
    for f in filings:
        if f["watched"]:
            by_last[f["last_name"].lower()].append(f)
    top_traders_detail = []
    for name in focus:
        recs = sorted(by_last.get(name.lower(), []), key=lambda f: f["filing_date"], reverse=True)
        if not recs:
            continue
        top_traders_detail.append({
            "trader": name,
            "rank": rank_of[name.lower()],
            "member": recs[0]["member"],
            "district": recs[0]["district"],
            "filing_count": len(recs),
            "filings": [
                {"filing_date": r["filing_date"], "doc_id": r["doc_id"], "pdf": r["pdf"]}
                for r in recs
            ],
        })

    out.update(
        available=True,
        count=len(filings),
        watched=[f for f in filings if f["watched"]],
        top_traders=top_traders_detail,
        filings=filings,
    )
    return out


# --------------------------------------------------------------------------- #
# Ticker-level Congressional trades + a most-active-trader leaderboard.
# Best-effort via the unofficial Capitol Trades API; the caller falls back to
# the official House Clerk feed (recent_disclosures) when this is unavailable.
# --------------------------------------------------------------------------- #
def _ct_amount_midpoint(value) -> float | None:
    """Capitol Trades reports a size *bucket*; use its midpoint for ranking."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def capitol_trades(days: int = 30, max_pages: int = 4, per_page: int = 100) -> dict:
    """Ticker-level trades from Capitol Trades (unofficial). Graceful on failure.

    Returns {available, count, trades, leaderboard, ...}. The leaderboard ranks
    the most active politicians in the window by number of disclosed trades.
    """
    as_of = datetime.now(timezone.utc)
    cutoff = (as_of - timedelta(days=days)).date()
    out: dict[str, object] = {
        "as_of": as_of.isoformat(),
        "window_days": days,
        "source": "Capitol Trades (unofficial API)",
        "available": False,
        "trades": [],
        "leaderboard": [],
    }
    trades: list[dict] = []
    try:
        for page in range(1, max_pages + 1):
            resp = requests.get(
                _CAPITOL_TRADES_API,
                params={"pageSize": per_page, "page": page, "sortBy": "-txDate"},
                headers={**_HEADERS, "Accept": "application/json"},
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            rows = (resp.json() or {}).get("data", [])
            if not rows:
                break
            stop = False
            for r in rows:
                tx_raw = (r.get("txDate") or r.get("pubDate") or "")[:10]
                tx_date = _parse_date(tx_raw)
                if tx_date and tx_date.date() < cutoff:
                    stop = True
                    continue
                pol = r.get("politician") or {}
                asset = r.get("asset") or {}
                name = " ".join(x for x in (pol.get("firstName"), pol.get("lastName")) if x).strip()
                trades.append({
                    "politician": name,
                    "party": pol.get("party"),
                    "chamber": pol.get("chamber"),
                    "ticker": asset.get("assetTicker") or asset.get("issuerTicker"),
                    "issuer": asset.get("issuerName") or asset.get("assetType"),
                    "tx_type": r.get("txType"),
                    "size_bucket": r.get("value") or r.get("size"),
                    "tx_date": tx_raw,
                    "pub_date": (r.get("pubDate") or "")[:10],
                })
            if stop:
                break
    except Exception as exc:
        out["error"] = str(exc)
        return out

    # Leaderboard: most active politicians by trade count in the window.
    agg: dict[str, dict] = defaultdict(lambda: {"trades": 0, "buys": 0, "sells": 0, "tickers": set()})
    for t in trades:
        who = t["politician"] or "(unknown)"
        a = agg[who]
        a["trades"] += 1
        tt = (t.get("tx_type") or "").lower()
        if "buy" in tt or "purchase" in tt:
            a["buys"] += 1
        elif "sell" in tt or "sale" in tt:
            a["sells"] += 1
        if t.get("ticker"):
            a["tickers"].add(t["ticker"])
    leaderboard = sorted(
        (
            {
                "politician": who,
                "trades": a["trades"],
                "buys": a["buys"],
                "sells": a["sells"],
                "unique_tickers": len(a["tickers"]),
                "top_tickers": sorted(a["tickers"])[:8],
            }
            for who, a in agg.items()
        ),
        key=lambda x: x["trades"],
        reverse=True,
    )[:10]

    out.update(available=True, count=len(trades), trades=trades[:120], leaderboard=leaderboard)
    return out


def political_intel(days: int = 30, top_traders: list[str] | None = None) -> dict:
    """Unified Congressional-trading view focused on the top-10 active traders.

    Tries Capitol Trades (ticker-level trades + a most-active TOP-10 leaderboard).
    Whether or not that succeeds, it always attaches the official House Clerk
    disclosures — now with detailed filing records grouped by the top-10 focus
    traders (member / date / PDF link) — as the reliable source-of-record fallback.
    """
    focus = list(top_traders) if top_traders else list(TOP_POLITICAL_TRADERS)
    ct = capitol_trades(days=days)
    official = recent_disclosures(days=days, top_traders=focus)
    return {
        "as_of": datetime.now(timezone.utc).isoformat(),
        "window_days": days,
        "focus_traders": focus,
        "ticker_level": ct,                  # may be unavailable (then use official)
        "official_house_clerk": official,    # reliable fallback (detailed records)
        "note": "Focused on the top-10 active US political traders. Ticker-level "
                "trades + the most-active leaderboard come from Capitol Trades "
                "(unofficial; often IP-blocked). The official House Clerk feed — with "
                "detailed filing records per focus trader — is always included as the "
                "reliable fallback.",
    }
