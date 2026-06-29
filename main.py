#!/usr/bin/env python3
"""Investment agent — command-line interface.

Runs entirely in the terminal. Examples:
    python main.py brief                       # full AI briefing across all inputs
    python main.py brief --investor buffett --focus "tech megacaps"
    python main.py market --tickers AAPL,MSFT,NVDA
    python main.py investor --name burry --top 20
    python main.py news --keywords fed,inflation
    python main.py list-investors
"""
from __future__ import annotations

import argparse
import sys

from config import AgentConfig
from data_sources import congress as congress_src
from data_sources import investor_filings as filings
from data_sources import macro as macro_src
from data_sources import market_data as md
from data_sources import news as news_src
from data_sources import politics as politics_src
from data_sources import sentiment as sentiment_src
from data_sources import youtube as youtube_src

# --------------------------------------------------------------------------- #
# Terminal formatting helpers (ANSI, auto-disabled when output is piped).
# --------------------------------------------------------------------------- #
_TTY = sys.stdout.isatty()


def _c(text: str, code: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _TTY else text


def bold(t: str) -> str:
    return _c(t, "1")


def dim(t: str) -> str:
    return _c(t, "2")


def green(t: str) -> str:
    return _c(t, "32")


def red(t: str) -> str:
    return _c(t, "31")


def cyan(t: str) -> str:
    return _c(t, "36")


def yellow(t: str) -> str:
    return _c(t, "33")


def header(title: str) -> None:
    line = "═" * len(title)
    print(f"\n{bold(cyan(title))}\n{cyan(line)}")


def signed(val, suffix: str = "", places: int = 2) -> str:
    """Format a number with +/- color: green positive, red negative."""
    if val is None:
        return dim("—")
    txt = f"{val:+.{places}f}{suffix}"
    return green(txt) if val > 0 else red(txt) if val < 0 else txt


def plain(val, suffix: str = "", places: int = 2) -> str:
    if val is None:
        return dim("—")
    return f"{val:.{places}f}{suffix}"


def print_table(rows: list[dict], columns: list[tuple[str, str]], formatters: dict | None = None) -> None:
    """Render rows as an aligned table.

    columns: list of (key, header) pairs. formatters: optional {key: fn(value)->str}.
    """
    formatters = formatters or {}
    headers = [h for _, h in columns]
    # Build display cells (with color) and a parallel plain version for width calc.
    display, widths = [], [len(h) for h in headers]
    for r in rows:
        cells = []
        for i, (key, _) in enumerate(columns):
            raw = r.get(key)
            cell = formatters.get(key, lambda v: dim("—") if v is None else str(v))(raw)
            cells.append(cell)
            widths[i] = max(widths[i], _vlen(cell))
        display.append(cells)

    head = "  ".join(bold(h.ljust(widths[i])) for i, h in enumerate(headers))
    print(head)
    print(dim("  ".join("─" * widths[i] for i in range(len(headers)))))
    for cells in display:
        print("  ".join(_vljust(c, widths[i]) for i, c in enumerate(cells)))


def _vlen(s: str) -> int:
    """Visible length, ignoring ANSI escape codes."""
    out, i = 0, 0
    while i < len(s):
        if s[i] == "\033":
            while i < len(s) and s[i] != "m":
                i += 1
        else:
            out += 1
        i += 1
    return out


def _vljust(s: str, width: int) -> str:
    pad = width - _vlen(s)
    return s + " " * max(0, pad)


# --------------------------------------------------------------------------- #
# Data gathering + display
# --------------------------------------------------------------------------- #
def resolve_investor(cfg: AgentConfig, name: str | None, index: int | None) -> tuple[str, str]:
    """Return (display_name, cik). Defaults to the first investor (Berkshire)."""
    names = list(cfg.investors.keys())
    if index is not None:
        if not 0 <= index < len(names):
            raise SystemExit(red(f"Investor index {index} out of range (0–{len(names)-1})."))
        return names[index], cfg.investors[names[index]]
    if name:
        matches = [n for n in names if name.lower() in n.lower()]
        if not matches:
            raise SystemExit(red(f"No investor matches '{name}'. Try `list-investors`."))
        if len(matches) > 1:
            print(yellow(f"'{name}' matched {len(matches)}; using first: {matches[0]}"))
        return matches[0], cfg.investors[matches[0]]
    return names[0], cfg.investors[names[0]]


def show_market(tickers: list[str]) -> dict:
    header("MARKET OVERVIEW")
    print(dim(f"Fetching {len(tickers)} instruments…"))
    snap = md.market_snapshot(tickers)
    print_table(
        snap["instruments"],
        columns=[
            ("ticker", "Ticker"), ("price", "Price"), ("day_change_pct", "Day%"),
            ("return_1m_pct", "1M%"), ("return_3m_pct", "3M%"), ("return_1y_pct", "1Y%"),
            ("sma_50", "SMA50"), ("sma_200", "SMA200"), ("rsi_14", "RSI"),
            ("pct_off_52w_high", "Off52wH%"),
        ],
        formatters={
            "price": lambda v: plain(v),
            "day_change_pct": lambda v: signed(v, "%"),
            "return_1m_pct": lambda v: signed(v, "%"),
            "return_3m_pct": lambda v: signed(v, "%"),
            "return_1y_pct": lambda v: signed(v, "%"),
            "sma_50": lambda v: plain(v), "sma_200": lambda v: plain(v),
            "rsi_14": lambda v: plain(v, places=1),
            "pct_off_52w_high": lambda v: signed(v, "%"),
        },
    )
    return snap


def show_investor(cfg: AgentConfig, display_name: str, cik: str, top: int) -> dict:
    header(f"13F HOLDINGS — {display_name.upper()}")
    print(dim("Fetching SEC EDGAR filing… (first call can take a few seconds)"))
    act = filings.get_investor_activity(cik, cfg.sec_user_agent, top_n=top)
    if "error" in act:
        print(red(f"Could not load 13F: {act['error']}"))
        return act
    print(f"Report quarter: {bold(act['latest_report_date'])}   "
          f"Filed: {bold(act['latest_filing_date'])}   "
          f"Holdings: {bold(str(act['num_holdings']))}")
    print(dim(act["value_units_note"]))

    print(f"\n{bold('Top holdings')}")
    print_table(
        act["top_holdings"],
        columns=[("issuer", "Issuer"), ("value", "Value ($)"), ("pct_of_portfolio", "% Port"), ("shares", "Shares")],
        formatters={
            "value": lambda v: f"{v:,}" if v is not None else dim("—"),
            "shares": lambda v: f"{v:,}" if v is not None else dim("—"),
            "pct_of_portfolio": lambda v: plain(v, "%"),
        },
    )

    ch = act.get("changes_vs_prior_quarter")
    if ch:
        print(f"\n{bold('Changes vs prior quarter')} {dim('(' + ch['prior_report_date'] + ')')}")
        _show_change_list(green("  🟢 NEW positions"), ch["new_positions"], "value")
        _show_change_list(red("  🔴 EXITED positions"), ch["exited_positions"], "value")
        _show_change_list(green("  ⬆️  INCREASED"), ch["increased"], "delta_pct", is_delta=True)
        _show_change_list(red("  ⬇️  TRIMMED"), ch["decreased"], "delta_pct", is_delta=True)
    return act


def _show_change_list(label: str, items: list[dict], sort_key: str, is_delta: bool = False, limit: int = 8) -> None:
    print(label + dim(f"  ({len(items)})"))
    if not items:
        print(dim("     none"))
        return
    for it in items[:limit]:
        if is_delta:
            print(f"     {it['issuer'][:40]:<40} {signed(it.get('delta_pct'), '%', 1)} "
                  f"{dim(str(it.get('from')) + ' → ' + str(it.get('to')))}")
        else:
            val = it.get("value")
            print(f"     {it['issuer'][:40]:<40} {('$' + format(val, ',')) if val else ''}")
    if len(items) > limit:
        print(dim(f"     … and {len(items) - limit} more"))


def show_news(cfg: AgentConfig, keywords: list[str], limit: int) -> dict:
    header("MARKET NEWS")
    print(dim("Fetching headlines…"))
    digest = news_src.news_digest(cfg.news_feeds, keywords or None, limit=limit)
    print(dim(f"{digest['count']} headlines"
              + (f" matching {keywords}" if keywords else "")))
    for item in digest["headlines"]:
        when = item["published"][:16].replace("T", " ") if item["published"] else ""
        print(f"\n{bold(item['title'])}")
        print(dim(f"  {item['source']}  {when}"))
        if item["link"]:
            print(dim(f"  {item['link']}"))
    return digest


# --------------------------------------------------------------------------- #
# AI briefing
# --------------------------------------------------------------------------- #
def _synth_line(cfg: AgentConfig) -> str:
    """Provider-aware 'Synthesizing with …' status line."""
    if cfg.provider == "deepseek":
        return f"Synthesizing with {cfg.resolved_model} (DeepSeek)…\n"
    return f"Synthesizing with {cfg.resolved_model} (Anthropic, effort={cfg.effort})…\n"


def _missing_key_msg(cfg: AgentConfig) -> str:
    key = "DEEPSEEK_API_KEY" if cfg.provider == "deepseek" else "ANTHROPIC_API_KEY"
    return f"{key} not set — cannot generate the AI briefing (model '{cfg.model}')."


def _model_footer(cfg: AgentConfig) -> str:
    """Markdown footer noting the exact model that generated the briefing."""
    if cfg.provider == "deepseek":
        provider = "DeepSeek"
        # Show the selector alias too when it differs from the API model id.
        model = cfg.resolved_model
        if cfg.model.strip().lower() != cfg.resolved_model.lower():
            model = f"{cfg.resolved_model} (selected as '{cfg.model}')"
    else:
        provider = "Anthropic"
        model = f"{cfg.resolved_model} (effort: {cfg.effort})"
    return f"\n\n---\n\n*Generated by {provider} model `{model}`.*\n"


def run_brief(cfg: AgentConfig, args) -> None:
    tickers = parse_tickers(args.tickers) or cfg.watchlist
    keywords = parse_csv(args.keywords)
    display_name, cik = resolve_investor(cfg, args.investor, args.index)

    market = show_market(tickers)
    investor = show_investor(cfg, display_name, cik, args.top)
    digest = show_news(cfg, keywords, args.news_limit)

    header("🤖 AI INVESTMENT BRIEFING")
    if not cfg.has_api_key:
        print(red(_missing_key_msg(cfg)))
        print(dim("Set it in your .env, then re-run. The data sections above still work."))
        return

    from agent.analyst import InvestmentAnalyst

    print(dim(_synth_line(cfg)))
    try:
        analyst = InvestmentAnalyst(cfg)
        if args.no_stream:
            print(analyst.analyze(market=market, investors=investor, news=digest, focus=args.focus or None))
        else:
            for chunk in analyst.analyze_stream(
                market=market, investors=investor, news=digest, focus=args.focus or None
            ):
                sys.stdout.write(chunk)
                sys.stdout.flush()
            print()
    except Exception as exc:
        print(red(f"\nBriefing failed: {exc}"))


# --------------------------------------------------------------------------- #
# New sections: macro, rates, commodities, sectors, global, sentiment, congress
# --------------------------------------------------------------------------- #
_GROUP_COLUMNS = [
    ("ticker", "Ticker"), ("name", "Name"), ("price", "Price"),
    ("day_change_pct", "Day%"), ("return_1w_pct", "1W%"), ("return_1m_pct", "1M%"),
    ("return_1y_pct", "1Y%"), ("rsi_14", "RSI"), ("pct_off_52w_high", "Off52wH%"),
]
_GROUP_FORMATTERS = {
    "price": lambda v: plain(v),
    "day_change_pct": lambda v: signed(v, "%"),
    "return_1w_pct": lambda v: signed(v, "%"),
    "return_1m_pct": lambda v: signed(v, "%"),
    "return_1y_pct": lambda v: signed(v, "%"),
    "rsi_14": lambda v: plain(v, places=1),
    "pct_off_52w_high": lambda v: signed(v, "%"),
}


def show_group(title: str, name_map: dict) -> dict:
    header(title)
    print(dim(f"Fetching {len(name_map)} instruments…"))
    snap = md.group_snapshot(name_map)
    print_table(snap["instruments"], columns=_GROUP_COLUMNS, formatters=_GROUP_FORMATTERS)
    return snap


def show_macro(cfg: AgentConfig) -> dict:
    header("MACRO · RATES · HOUSING (FRED)")
    if not cfg.has_fred_key:
        print(yellow("FRED_API_KEY not set — add it to .env to unlock this section."))
        print(dim("Free key: https://fred.stlouisfed.org/docs/api/api_key.html"))
        return {"available": False}
    print(dim("Fetching FRED series…"))
    data = macro_src.macro_snapshot(cfg.fred_api_key, cfg.fred_series)
    rows = []
    for sid, s in data.get("series", {}).items():
        val = s.get("latest")
        chg = s.get("yoy_pct", s.get("mom_change", s.get("change")))
        rows.append({
            "label": s.get("label", sid),
            "value": val,
            "change": chg,
            "as_of": s.get("as_of", s.get("error", "")),
        })
    print_table(
        rows,
        columns=[("label", "Indicator"), ("value", "Latest"), ("change", "Δ (YoY/MoM)"), ("as_of", "As of")],
        formatters={
            "value": lambda v: plain(v) if isinstance(v, (int, float)) else dim("—"),
            "change": lambda v: signed(v) if isinstance(v, (int, float)) else dim("—"),
        },
    )
    d = data.get("derived", {})
    if d:
        curve = d.get("curve_note", "")
        c = red if d.get("curve_inverted") else green
        print(f"\n{bold('Yield curve (10Y-2Y):')} {c(str(d.get('yield_curve_2s10s')))}  {dim(curve)}")
    return data


def show_sentiment() -> dict:
    header("VOLATILITY & SENTIMENT")
    vol = md.group_snapshot({"^VIX": "Cboe VIX", "^MOVE": "ICE BofA MOVE"})
    print_table(vol["instruments"], columns=_GROUP_COLUMNS, formatters=_GROUP_FORMATTERS)
    fg = sentiment_src.fear_and_greed()
    if fg.get("available"):
        score = fg.get("score")
        rating = (fg.get("rating") or "").upper()
        color = red if score is not None and (score <= 25 or score >= 75) else yellow
        print(f"\n{bold('CNN Fear & Greed:')} {color(f'{score:.0f} — {rating}')}  "
              f"{dim('(1w ago ' + str(fg.get('previous_1_week')) + ', 1m ago ' + str(fg.get('previous_1_month')) + ')')}")
        for k, comp in (fg.get("components") or {}).items():
            print(f"    {k:<26} {plain(comp.get('score'), places=0):>5}  {dim(comp.get('rating') or '')}")
    else:
        print(red(f"Fear & Greed unavailable: {fg.get('error')}"))
    return {"volatility": vol, "fear_greed": fg}


def show_congress(days: int) -> dict:
    header(f"CONGRESSIONAL DISCLOSURES — LAST {days} DAYS")
    print(dim("Fetching House Clerk financial disclosures…"))
    data = congress_src.recent_disclosures(days=days)
    if not data.get("available"):
        print(red(f"Unavailable: {data.get('error')}"))
        return data
    print(dim(data["note"]))
    print(f"{bold(str(data['count']))} Periodic Transaction Reports filed.\n")
    watched = data.get("watched", [])
    if watched:
        print(bold(yellow("⭐ Watched filers:")))
        for f in watched:
            print(f"   {f['filing_date']}  {bold(f['member'])} ({f['district']})  {dim(f.get('pdf') or '')}")
        print()
    for f in data["filings"][:25]:
        star = yellow("⭐ ") if f["watched"] else "   "
        print(f"{star}{f['filing_date']}  {f['member']:<28} {dim(f['district'])}")
    if data["count"] > 25:
        print(dim(f"   … and {data['count'] - 25} more"))
    return data


def show_portfolio() -> dict:
    header("HOUSEHOLD PORTFOLIO")
    try:
        from portfolio import HOUSEHOLD
    except Exception as exc:
        print(red(f"portfolio.py not loaded: {exc}"))
        print(dim("Copy portfolio.example.py to portfolio.py and fill in your figures."))
        return {}
    pf = HOUSEHOLD
    print_table(
        [{"name": p.name, "value": p.value, "notes": p.notes} for p in pf.positions],
        columns=[("name", "Position"), ("value", "Value ($)"), ("notes", "Notes")],
        formatters={"value": lambda v: f"{v:,.0f}" if isinstance(v, (int, float)) else dim("(contrib.)")},
    )
    months = pf.liquid_reserves / pf.monthly_expenses if pf.monthly_expenses else None
    print(f"\n{bold('Liquid reserves:')} ${pf.liquid_reserves:,.0f}  "
          f"{dim(f'(~{months:.1f} mo of ${pf.monthly_expenses:,.0f}/mo expenses; target {pf.emergency_fund_months_target})')}")
    conc = pf.apple_exposure / pf.total_invested * 100 if pf.total_invested else 0
    c = red if conc >= pf.apple_concentration_limit_pct else green
    print(f"{bold('Apple exposure:')} {c(f'{conc:.1f}%')} of invested  "
          f"{dim(f'(limit {pf.apple_concentration_limit_pct:.0f}%; lower-bound, ESPP/401k not fully counted)')}")
    print(f"{bold('Benchmark:')} {pf.benchmark}")
    print(f"\n{bold('Life events:')}")
    for e in pf.life_events:
        print(f"   • {e}")
    return pf.to_dict()


def show_recession(rw: dict) -> None:
    header("🚨 RECESSION WATCH")
    if not rw or not rw.get("available"):
        print(yellow(rw.get("note", "Unavailable — needs FRED data.")) if rw else dim("—"))
        return
    score, level = rw["score"], rw["level"]
    color = {"Severe": red, "High": red, "Elevated": yellow, "Low": green}.get(level, plain)
    bar = "█" * int(round(score / 5)) + "·" * (20 - int(round(score / 5)))
    print(f"{bold('Composite:')} {color(f'{score:.0f}/100  [{level}]')}  {dim(bar)}")
    for d in rw.get("drivers", []):
        if d["points"] > 0:
            print(f"   {color('●')} {d['indicator']:<24} {bold(d['reading']):<10} "
                  f"{dim('+' + str(d['points']) + 'pt · ' + d['note'])}")
    print(dim(f"\n   {rw.get('methodology','')}"))


def show_signals(signals: list[dict]) -> None:
    header("🚦 RISK & OPPORTUNITY SIGNALS")
    if not signals:
        print(green("No signals triggered."))
        return
    color = {"high": red, "medium": yellow, "low": cyan, "info": dim}
    for s in signals:
        c = color.get(s["severity"], plain)
        tag = ("● " + s["severity"].upper()).ljust(9)
        print(f"{c(tag)} {bold(s['title'])}  {dim('[' + s['category'] + ']')}")
        print(f"            {s['detail']}")
        if s.get("suggested_action"):
            print(f"            {dim('→ ' + s['suggested_action'])}")


# --------------------------------------------------------------------------- #
# Politics / policy / finance-creator display
# --------------------------------------------------------------------------- #
def show_policy(data: dict) -> dict:
    header("🏛️  POLICY & GOVERNMENT")
    if not data or not data.get("available"):
        print(yellow("No policy/government items available right now."))
        return data or {}
    for label, key in (("White House", "white_house"), ("State Dept", "state_dept"), ("Policy news", "policy_news")):
        items = data.get(key) or []
        print(f"\n{bold(label)} {dim('(' + str(len(items)) + ')')}")
        for it in items[:6]:
            when = (it.get("published") or "")[:10]
            print(f"   • {it.get('title','')[:90]}  {dim(when)}")
    return data


def show_political_trades(data: dict) -> dict:
    header("🏛️  POLITICAL TRADES — TOP 10 ACTIVE TRADERS")
    if not data:
        print(yellow("Unavailable."))
        return {}
    focus = data.get("focus_traders") or []
    if focus:
        print(dim("Focus: " + ", ".join(focus)))
    ct = data.get("ticker_level") or {}
    if ct.get("available"):
        print(dim(f"Capitol Trades — {ct.get('count', 0)} trades in window"))
        lb = ct.get("leaderboard") or []
        if lb:
            print(f"\n{bold('Most active traders (top 10)')}")
            for r in lb:
                tickers = ", ".join(r.get("top_tickers", [])[:6])
                detail = f"(buys {r['buys']}/sells {r['sells']}) {tickers}"
                print(f"   {r['politician'][:28]:<28} {bold(str(r['trades']))} trades  {dim(detail)}")
    else:
        print(yellow(f"Capitol Trades unavailable ({ct.get('error', 'blocked')}); using official House Clerk feed."))
    # Detailed filing records for the focus traders (works with either source).
    official = data.get("official_house_clerk") or {}
    top = official.get("top_traders") or []
    if top:
        print(f"\n{bold('📋 Detailed filing records — focus traders (House Clerk):')}")
        for t in top:
            print(f"   {bold('#' + str(t['rank']) + ' ' + t['member'])} ({t['district']})  "
                  f"{dim(str(t['filing_count']) + ' filing(s)')}")
            for fr in t["filings"][:5]:
                print(f"      {fr['filing_date']}  {dim(fr.get('pdf') or 'doc ' + str(fr.get('doc_id')))}")
    else:
        print(dim("No focus-trader filings in window."))
    print(dim(f"{official.get('count', 0)} total House Clerk PTRs in window."))
    return data


def show_youtube(data: dict) -> dict:
    header("🎥 FINANCE CREATORS (YouTube)")
    if not data or not data.get("available"):
        print(yellow(data.get("note", "Unavailable.") if data else "Unavailable."))
        return data or {}
    for ch in data.get("channels", []):
        vids = ch.get("videos") or []
        if not vids:
            continue
        print(f"\n{bold(ch['name'])} {dim('· ' + ch.get('category',''))}")
        for v in vids[:3]:
            views = f"{v['views']:,} views" if v.get("views") else ""
            print(f"   • {v.get('title','')[:88]}  {dim(views)}")
    return data


# --------------------------------------------------------------------------- #
# Daily executive briefing (full bundle → AI → file → optional email)
# --------------------------------------------------------------------------- #
def run_daily(cfg: AgentConfig, args) -> None:
    import gather

    header("📥 GATHERING DATA")
    bundle = gather.gather_bundle(
        cfg,
        investor_names=parse_csv(args.investors),
        news_keywords=parse_csv(args.keywords),
        news_limit=args.news_limit,
        congress_days=args.congress_days,
        force_weekly=getattr(args, "weekly", False),
        force_monthly=getattr(args, "monthly", False),
        log=lambda m: print(dim(m)),
    )

    cad = bundle.get("cadence", {})
    tags = []
    if cad.get("is_weekly"):
        tags.append(green("WEEKLY optimization"))
    if cad.get("is_monthly"):
        tags.append(cyan("MONTHLY planning"))
    cad_line = f"  {dim('+ ' + ' + '.join(tags))}" if tags else dim("  (daily core only)")
    print(f"\n{bold('Cadence:')} {cad.get('date','')} {cad.get('weekday','')}{cad_line}")

    show_recession(bundle.get("recession_watch", {}))
    show_signals(bundle.get("signals", []))
    show_political_trades(bundle.get("political_trades", {}))
    show_policy(bundle.get("policy", {}))
    show_youtube(bundle.get("youtube", {}))

    header("🤖 DAILY EXECUTIVE BRIEFING")
    if not cfg.has_api_key:
        print(red(_missing_key_msg(cfg)))
        return

    from agent.analyst import InvestmentAnalyst
    print(dim(_synth_line(cfg)))
    analyst = InvestmentAnalyst(cfg)
    parts: list[str] = []
    try:
        if args.no_stream:
            text = analyst.executive_briefing(bundle, focus=args.focus or None)
            print(text)
            parts.append(text)
        else:
            for chunk in analyst.executive_briefing_stream(bundle, focus=args.focus or None):
                sys.stdout.write(chunk)
                sys.stdout.flush()
                parts.append(chunk)
            print()
    except Exception as exc:
        print(red(f"\nBriefing failed: {exc}"))
        return

    footer = _model_footer(cfg)
    print(footer)  # keep terminal output consistent with the saved/emailed copy
    briefing = "".join(parts) + footer
    path = _write_report(briefing)
    if path:
        print(dim(f"Saved: {path}"))

    if args.email:
        _email_report(cfg, briefing)


# --------------------------------------------------------------------------- #
# Self-evolution: fold actions/ logs into the agent's curated memory
# --------------------------------------------------------------------------- #
def run_update(cfg: AgentConfig, args) -> None:
    import evolve

    header("🧬 SELF-EVOLVE — UPDATE AGENT MEMORY")
    files = evolve.load_action_files()
    if not files:
        print(yellow(f"No action logs found in ./{evolve.ACTIONS_DIR}/."))
        print(dim("Drop a .txt or .md file describing actions you've taken, then re-run."))
        return
    print(dim(f"Found {len(files)} action file(s): " + ", ".join(f['name'] for f in files)))

    if not cfg.has_api_key:
        print(red(_missing_key_msg(cfg)))
        return

    try:
        result = evolve.run_update(
            cfg,
            reprocess_all=args.all,
            dry_run=args.dry_run,
            propose_portfolio=not args.no_portfolio,
            apply_portfolio=args.apply_portfolio,
            log=lambda m: print(dim(m)),
        )
    except Exception as exc:
        print(red(f"Update failed: {exc}"))
        return

    status = result["status"]
    if status == "nothing_new":
        print(green("Memory already up to date — no new action files to fold in."))
        print(dim(f"Use `update --all` to rebuild from all {result['total']} file(s)."))
        return
    if status == "no_actions":
        print(yellow("No action logs found."))
        return

    print(green(f"\nFolded in: {', '.join(result['processed_now'])}"))
    if result.get("dry_run"):
        header("DRY RUN — proposed memory (NOT written)")
        print(result["memory"])
    else:
        print(dim(f"Saved curated memory → {result['memory_path']}"))
        print(dim("The next `daily` briefing will honor these rules and actions."))
        header("CURRENT AGENT MEMORY")
        print(result["memory"])

    _show_portfolio_proposal(result)

    if result.get("dry_run"):
        print(dim("\nRe-run without --dry-run to save the memory and the portfolio proposal."))


def _color_diff(diff: str) -> str:
    """Colorize a unified diff for the terminal (green adds, red removes)."""
    out = []
    for line in diff.splitlines():
        if line.startswith(("+++", "---")):
            out.append(dim(line))
        elif line.startswith("+"):
            out.append(green(line))
        elif line.startswith("-"):
            out.append(red(line))
        elif line.startswith("@@"):
            out.append(cyan(line))
        else:
            out.append(line)
    return "\n".join(out)


def _show_portfolio_proposal(result: dict) -> None:
    """Render the suggested portfolio.py edits (never silently applied)."""
    pf = result.get("portfolio") or {}
    pstatus = pf.get("status")
    if pstatus == "proposed":
        header("📝 PROPOSED portfolio.py EDITS — review before applying")
        print(_color_diff(pf["diff"]))
        if pf.get("applied"):
            print(green(f"\nApplied → {pf['portfolio_path']} (you passed --apply-portfolio)."))
        elif result.get("dry_run"):
            print(dim("\nDry run — proposal not saved."))
        else:
            print(dim(f"\nProposal saved → {pf['proposal_path']} (portfolio.py NOT changed)."))
            print(dim(f"If it looks right, apply it with:  cp {pf['proposal_path']} {pf['portfolio_path']}"))
            print(dim("Or re-run `update --apply-portfolio` to write it automatically."))
    elif pstatus == "no_change":
        print(dim("\nportfolio.py already reflects these actions — no edits proposed."))
    elif pstatus == "no_portfolio":
        print(dim("\nportfolio.py not found — skipped the portfolio proposal."))


def _write_report(markdown_body: str) -> str | None:
    import os
    from datetime import datetime
    os.makedirs("reports", exist_ok=True)
    path = os.path.join("reports", f"{datetime.now():%Y-%m-%d-%H%M}-briefing.md")
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(markdown_body)
        return path
    except OSError:
        return None


def _email_report(cfg: AgentConfig, markdown_body: str) -> None:
    from datetime import datetime
    from delivery import email as email_mod
    header("✉️  EMAIL")
    if not cfg.can_email:
        print(yellow("Email not configured — set GMAIL_USER, GMAIL_APP_PASSWORD, EMAIL_TO in .env."))
        return
    subject = f"Daily Investment Briefing — {datetime.now():%Y-%m-%d}"
    print(dim(f"Sending to {', '.join(cfg.email_to)}…"))
    res = email_mod.send_briefing(
        gmail_user=cfg.gmail_user,
        gmail_app_password=cfg.gmail_app_password,
        recipients=cfg.email_to,
        subject=subject,
        markdown_body=markdown_body,
    )
    if res.get("sent"):
        print(green(f"Sent to {', '.join(res['recipients'])}."))
    else:
        print(red(f"Send failed: {res.get('error')}"))


# --------------------------------------------------------------------------- #
# Arg parsing
# --------------------------------------------------------------------------- #
def parse_tickers(val: str | None) -> list[str]:
    return [t.strip().upper() for t in val.split(",")] if val else []


def parse_csv(val: str | None) -> list[str]:
    return [t.strip() for t in val.split(",") if t.strip()] if val else []


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="main.py",
        description="Investment research agent (market data · 13F tracking · news · AI synthesis).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = p.add_subparsers(dest="command")

    b = sub.add_parser("brief", help="Full AI briefing across all inputs (recommended).")
    b.add_argument("--tickers", help="Comma-separated tickers (default: config watchlist).")
    b.add_argument("--investor", help="Investor name substring (e.g. 'buffett').")
    b.add_argument("--index", type=int, help="Investor by index (see list-investors).")
    b.add_argument("--focus", help="Optional focus, e.g. 'energy' or 'rate-sensitive names'.")
    b.add_argument("--keywords", help="Comma-separated news keyword filter.")
    b.add_argument("--top", type=int, default=15, help="Top N holdings (default 15).")
    b.add_argument("--news-limit", type=int, default=30, help="Max headlines (default 30).")
    b.add_argument("--model", help="Override analyst model (e.g. claude-opus-4-8, deepseek-v4-pro).")
    b.add_argument("--no-stream", action="store_true", help="Wait for full output instead of streaming.")

    m = sub.add_parser("market", help="Market overview table only.")
    m.add_argument("--tickers", help="Comma-separated tickers (default: config watchlist).")

    inv = sub.add_parser("investor", help="13F holdings for one investor.")
    inv.add_argument("--name", help="Investor name substring.")
    inv.add_argument("--index", type=int, help="Investor by index.")
    inv.add_argument("--top", type=int, default=15, help="Top N holdings (default 15).")

    n = sub.add_parser("news", help="Market news headlines.")
    n.add_argument("--keywords", help="Comma-separated keyword filter.")
    n.add_argument("--limit", type=int, default=30, help="Max headlines (default 30).")

    sub.add_parser("list-investors", help="List tracked investors and their index.")
    sub.add_parser("models", help="List available analyst models and the active one.")

    # New dashboard sections.
    sub.add_parser("macro", help="Macro/rates/housing dashboard (FRED).")
    sub.add_parser("commodities", help="Gold, oil, energy, and the dollar (DXY).")
    sub.add_parser("rates", help="Treasury yield proxies (yfinance).")
    sub.add_parser("sectors", help="Sector-rotation heatmap (sector SPDRs).")
    sub.add_parser("global", help="Major global indices.")
    sub.add_parser("sentiment", help="VIX/MOVE + CNN Fear & Greed.")
    sub.add_parser("portfolio", help="Household portfolio, liquidity, Apple concentration.")

    cg = sub.add_parser("congress", help="Recent Congressional trading disclosures.")
    cg.add_argument("--days", type=int, default=30, help="Lookback window (default 30).")

    pt = sub.add_parser("poltrades", help="Ticker-level political trades + most-active leaderboard.")
    pt.add_argument("--days", type=int, default=30, help="Lookback window (default 30).")

    sub.add_parser("policy", help="White House / State Dept / market-moving policy news.")
    sub.add_parser("creators", help="Latest videos from curated finance YouTube creators.")

    d = sub.add_parser("daily", help="Full personalized executive briefing (+ optional email).")
    d.add_argument("--investors", help="Comma-separated investor substrings (default: Berkshire,Citadel).")
    d.add_argument("--keywords", help="Comma-separated news keyword filter.")
    d.add_argument("--focus", help="Optional focus for the briefing.")
    d.add_argument("--news-limit", type=int, default=25, help="Max headlines (default 25).")
    d.add_argument("--congress-days", type=int, default=30, help="Congress lookback (default 30).")
    d.add_argument("--email", action="store_true", help="Email the briefing to EMAIL_TO.")
    d.add_argument("--weekly", action="store_true", help="Force-include the weekly optimization section (auto on Mondays).")
    d.add_argument("--monthly", action="store_true", help="Force-include the monthly planning section (auto on the 1st business day).")
    d.add_argument("--model", help="Override analyst model (e.g. claude-opus-4-8, deepseek-v4-pro).")
    d.add_argument("--no-stream", action="store_true", help="Wait for full output instead of streaming.")

    u = sub.add_parser("update", help="Self-evolve: fold new ./actions logs into the agent's memory.")
    u.add_argument("--all", action="store_true", help="Rebuild memory from ALL action files, not just new ones.")
    u.add_argument("--dry-run", action="store_true", help="Show the proposed memory + portfolio diff without writing anything.")
    u.add_argument("--no-portfolio", action="store_true", help="Skip the suggested portfolio.py edits.")
    u.add_argument("--apply-portfolio", action="store_true",
                   help="Also overwrite portfolio.py with the proposed edits (default: propose only).")
    u.add_argument("--model", help="Override analyst model used for the synthesis.")
    return p


def main(argv: list[str] | None = None) -> None:
    cfg = AgentConfig()
    parser = build_parser()
    args = parser.parse_args(argv)
    # No subcommand → default to `brief` with its default flag values.
    if args.command is None:
        args = parser.parse_args(["brief"])
    cmd = args.command

    # Per-run analyst-model override (brief / daily).
    if getattr(args, "model", None):
        cfg.model = args.model

    if cmd == "list-investors":
        header("TRACKED INVESTORS")
        for i, (name, cik) in enumerate(cfg.investors.items()):
            print(f"  {bold(str(i)):>3}  {name}  {dim('CIK ' + cik)}")
        return

    if cmd == "models":
        from config import AVAILABLE_MODELS
        header("ANALYST MODELS")
        for name, desc in AVAILABLE_MODELS.items():
            mark = green("  ● active") if name == cfg.model else ""
            print(f"  {bold(name):<22} {dim(desc)}{mark}")
        print(f"\nActive: {bold(cfg.model)}  →  provider {bold(cfg.provider)}, "
              f"API model {bold(cfg.resolved_model)}")
        key_ok = green("set") if cfg.has_api_key else red("MISSING")
        print(dim(f"Provider key: {key_ok}. Set ANALYST_MODEL in .env or pass --model."))
        return

    if cmd == "market":
        show_market(parse_tickers(args.tickers) or cfg.watchlist)
        return

    if cmd == "investor":
        name, cik = resolve_investor(cfg, args.name, args.index)
        show_investor(cfg, name, cik, args.top)
        return

    if cmd == "news":
        show_news(cfg, parse_csv(args.keywords), args.limit)
        return

    if cmd == "macro":
        show_macro(cfg)
        return

    if cmd == "commodities":
        show_group("COMMODITIES & DOLLAR", cfg.commodities)
        return

    if cmd == "rates":
        show_group("TREASURY YIELD PROXIES", cfg.rate_proxies)
        return

    if cmd == "sectors":
        show_group("SECTOR ROTATION HEATMAP", cfg.sector_etfs)
        return

    if cmd == "global":
        show_group("GLOBAL INDICES", cfg.global_indices)
        return

    if cmd == "sentiment":
        show_sentiment()
        return

    if cmd == "congress":
        show_congress(args.days)
        return

    if cmd == "poltrades":
        show_political_trades(congress_src.political_intel(days=args.days))
        return

    if cmd == "policy":
        show_policy(politics_src.policy_snapshot(
            cfg.whitehouse_feeds, cfg.state_dept_feeds, cfg.news_feeds, cfg.policy_keywords))
        return

    if cmd == "creators":
        if not cfg.has_youtube_key:
            header("🎥 FINANCE CREATORS (YouTube)")
            print(yellow("YOUTUBE_API_KEY not set — add it to .env to enable this pillar."))
            print(dim("Free key: Google Cloud console → enable 'YouTube Data API v3' → create API key."))
            return
        show_youtube(youtube_src.creator_digest(cfg.youtube_channels, cfg.youtube_api_key))
        return

    if cmd == "portfolio":
        show_portfolio()
        return

    if cmd == "daily":
        run_daily(cfg, args)
        return

    if cmd == "update":
        run_update(cfg, args)
        return

    # default: brief
    run_brief(cfg, args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n" + dim("Interrupted."))
        sys.exit(130)
