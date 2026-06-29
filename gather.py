"""Assemble the full data bundle the executive briefing reasons over.

Each pillar is fetched independently and degrades gracefully: a failure in one
source becomes an {"error": ...} entry rather than aborting the run. The bundle
shape is the contract consumed by agent.analyst.executive_briefing and
analysis.signals.detect_signals.
"""
from __future__ import annotations

from datetime import datetime, timezone

try:  # cadence is anchored to the household's US/Eastern calendar, not UTC
    from zoneinfo import ZoneInfo
    EASTERN = ZoneInfo("America/New_York")
except Exception:  # pragma: no cover - fallback if tzdata is unavailable
    EASTERN = timezone.utc

from config import AgentConfig, CONCENTRATION_TICKER
from analysis import signals as sig
from data_sources import congress as congress_src
from data_sources import investor_filings as filings
from data_sources import macro as macro_src
from data_sources import market_data as md
from data_sources import news as news_src
from data_sources import politics as politics_src
from data_sources import sentiment as sentiment_src
from data_sources import youtube as youtube_src


def compute_cadence(
    now: datetime | None = None,
    *,
    force_weekly: bool = False,
    force_monthly: bool = False,
) -> dict:
    """Decide whether today's cumulative briefing includes weekly/monthly sections.

    Weekly section → Mondays (start of week). Monthly section → the first weekday
    (business day) of the month. The daily cron runs Mon–Fri, so anchoring to the
    first weekday avoids missing a 1st that lands on a weekend. Either can be
    forced via flags (for manual runs / testing).

    The "day" is the household's US/Eastern calendar day, NOT UTC — otherwise an
    evening run (e.g. 9pm EDT Monday = 1am UTC Tuesday) would wrongly read as the
    next weekday and drop the Monday weekly section.
    """
    now = now or datetime.now(EASTERN)
    weekday = now.weekday()  # Mon=0 … Sun=6
    is_weekly = force_weekly or weekday == 0
    # First *business day* of the month. Derive the weekday of the 1st, then the
    # day-number of the first weekday (Mon–Fri): if the 1st is Sat→3rd, Sun→2nd.
    first_wd = (weekday - (now.day - 1)) % 7
    first_bday = {5: 3, 6: 2}.get(first_wd, 1)  # Sat→3, Sun→2, else→1
    is_monthly = force_monthly or (weekday < 5 and now.day == first_bday)
    return {
        "date": now.date().isoformat(),
        "weekday": now.strftime("%A"),
        "is_weekly": is_weekly,
        "is_monthly": is_monthly,
    }


def load_previous_briefing(
    reports_dir: str = "reports",
    cadence_date: str | None = None,
    max_chars: int = 6000,
) -> dict:
    """Return the most recent briefing from a PRIOR day (text + its date).

    Reports are named ``YYYY-MM-DD-HHMM-briefing.md``. We pick the newest one whose
    date is before today's (Eastern) cadence date, so a re-run later the same day
    doesn't diff against itself. Returns {"date","path","text"} ('' text if none).
    The text is trimmed to `max_chars` (the model only needs it to detect deltas).
    """
    import glob
    import os
    import re

    out = {"date": "", "path": "", "text": ""}
    try:
        paths = sorted(glob.glob(os.path.join(reports_dir, "*-briefing.md")))
    except Exception:
        return out
    pat = re.compile(r"(\d{4}-\d{2}-\d{2})-\d{4}-briefing\.md$")
    dated = []
    for p in paths:
        m = pat.search(os.path.basename(p))
        if m:
            dated.append((m.group(1), p))
    dated.sort()  # ascending by date+name
    for date_str, path in reversed(dated):
        if cadence_date and date_str >= cadence_date:
            continue  # skip today's (or future-dated) report
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            continue
        out.update(date=date_str, path=path, text=text[:max_chars])
        return out
    return out


def _safe(fn, label, log):
    try:
        return fn()
    except Exception as exc:  # never let one pillar abort the bundle
        log(f"  ! {label} failed: {exc}")
        return {"error": str(exc)}


def gather_bundle(
    cfg: AgentConfig,
    *,
    investor_names: list[str] | None = None,
    news_keywords: list[str] | None = None,
    news_limit: int = 25,
    top_holdings: int = 12,
    congress_days: int = 30,
    force_weekly: bool = False,
    force_monthly: bool = False,
    log=lambda m: None,
) -> dict:
    """Fetch every pillar and return the structured bundle (+ computed signals)."""
    try:
        from portfolio import HOUSEHOLD
        portfolio = HOUSEHOLD.to_dict()
    except Exception as exc:
        log(f"  ! portfolio.py not loaded ({exc}); proceeding without household context")
        portfolio = {}

    bundle: dict = {"as_of": datetime.now(timezone.utc).isoformat(), "portfolio": portfolio}
    bundle["cadence"] = compute_cadence(force_weekly=force_weekly, force_monthly=force_monthly)

    # Self-evolution context: curated memory + verbatim most-recent action logs,
    # so the briefing honors standing rules and what we've already done.
    try:
        import evolve
        bundle["agent_memory"] = evolve.load_memory()
        bundle["recent_actions"] = evolve.recent_actions_text()
    except Exception as exc:
        log(f"  ! agent memory/actions not loaded ({exc}); proceeding without them")
        bundle["agent_memory"] = ""
        bundle["recent_actions"] = ""

    # Yesterday's briefing, so today's email can surface ONLY what changed and not
    # repeat unchanged content (keeps it digestible). Newest report from a prior day.
    prev = load_previous_briefing(cadence_date=bundle["cadence"].get("date"))
    bundle["previous_briefing"] = prev.get("text", "")
    bundle["previous_briefing_date"] = prev.get("date", "")

    log("• Benchmarks & watchlist…")
    bundle["market"] = _safe(
        lambda: md.market_snapshot(
            cfg.watchlist + [t for t in cfg.benchmarks if t not in cfg.watchlist],
            labels=cfg.benchmarks,
        ),
        "market", log,
    )

    log("• Commodities & dollar…")
    bundle["commodities"] = _safe(lambda: md.group_snapshot(cfg.commodities), "commodities", log)

    log("• Rate proxies (yfinance)…")
    bundle["rates"] = _safe(lambda: md.group_snapshot(cfg.rate_proxies), "rates", log)

    log("• Macro / rates / housing (FRED)…")
    bundle["macro"] = _safe(lambda: macro_src.macro_snapshot(cfg.fred_api_key, cfg.fred_series), "macro", log)

    log("• Volatility (VIX/MOVE)…")
    bundle["volatility"] = _safe(lambda: md.group_snapshot(cfg.volatility), "volatility", log)

    log("• Sentiment (CNN Fear & Greed)…")
    bundle["sentiment"] = _safe(sentiment_src.fear_and_greed, "sentiment", log)

    log("• Sector rotation…")
    bundle["sectors"] = _safe(lambda: md.group_snapshot(cfg.sector_etfs), "sectors", log)

    log("• Global indices…")
    bundle["global"] = _safe(lambda: md.group_snapshot(cfg.global_indices), "global", log)

    log("• Opportunity set (candidate funds for new ideas)…")
    bundle["opportunity_set"] = _safe(lambda: md.group_snapshot(cfg.candidate_etfs), "opportunity_set", log)

    log("• Apple concentration…")
    bundle["apple"] = _safe(lambda: _apple_block(cfg, portfolio), "apple", log)

    log("• Institutional 13F moves…")
    bundle["institutions"] = _safe(
        lambda: _institutions(cfg, investor_names, top_holdings, log), "institutions", log
    )

    log("• Congressional disclosures…")
    bundle["congress"] = _safe(lambda: congress_src.recent_disclosures(days=congress_days), "congress", log)

    log("• Political trades (top-10 focus: Capitol Trades + House Clerk)…")
    bundle["political_trades"] = _safe(
        lambda: congress_src.political_intel(days=congress_days, top_traders=cfg.top_political_traders),
        "political_trades", log,
    )

    log("• Policy & government (White House / State / policy news)…")
    bundle["policy"] = _safe(
        lambda: politics_src.policy_snapshot(
            cfg.whitehouse_feeds, cfg.state_dept_feeds, cfg.news_feeds, cfg.policy_keywords
        ),
        "policy", log,
    )

    log("• Finance creators (YouTube)…")
    bundle["youtube"] = _safe(
        lambda: youtube_src.creator_digest(cfg.youtube_channels, cfg.youtube_api_key), "youtube", log
    )

    log("• Market news…")
    bundle["news"] = _safe(
        lambda: news_src.news_digest(cfg.news_feeds, news_keywords or None, limit=news_limit), "news", log
    )

    log("• Recession watch + signals…")
    bundle["recession_watch"] = sig.recession_watch(bundle)
    bundle["signals"] = sig.detect_signals(bundle)
    return bundle


def _apple_block(cfg: AgentConfig, portfolio: dict) -> dict:
    tkr = CONCENTRATION_TICKER
    snap = md.market_snapshot([tkr])
    bc = md.beta_correlation(tkr, "^GSPC")
    bc_qqq = md.beta_correlation(tkr, "QQQ")
    return {
        "quote": snap["instruments"][0] if snap.get("instruments") else None,
        "beta_vs_sp500": bc,
        "beta_vs_qqq": bc_qqq,
        "concentration": sig.apple_concentration(portfolio) if portfolio else {},
    }


def _institutions(cfg: AgentConfig, names: list[str] | None, top: int, log) -> list[dict]:
    """13F activity for the requested investors (default: Berkshire + Citadel)."""
    chosen: list[tuple[str, str]] = []
    all_names = list(cfg.investors.keys())
    if names:
        for want in names:
            match = next((n for n in all_names if want.lower() in n.lower()), None)
            if match:
                chosen.append((match, cfg.investors[match]))
    if not chosen:
        # Sensible default: Buffett + Citadel.
        defaults = ["Berkshire", "Citadel"]
        for d in defaults:
            match = next((n for n in all_names if d.lower() in n.lower()), None)
            if match:
                chosen.append((match, cfg.investors[match]))

    out = []
    for name, cik in chosen:
        log(f"    - {name}")
        act = _safe(lambda: filings.get_investor_activity(cik, cfg.sec_user_agent, top_n=top), name, log)
        act["investor"] = name
        out.append(act)
    return out
