"""Rule-based risk/opportunity signal detection and portfolio analytics.

These are deterministic, explainable flags computed from the gathered data — the
"early warning" layer the agent context calls for (VIX spikes, curve inversion,
spread widening, Apple concentration, liquidity floor). The LLM layer reasons
*over* these flags; it doesn't have to rediscover them. Each signal carries a
severity so the executive email can lead with what matters.
"""
from __future__ import annotations

# Severity ordering for sorting/coloring.
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def _sig(severity: str, category: str, title: str, detail: str, action: str = "") -> dict:
    return {
        "severity": severity,
        "category": category,
        "title": title,
        "detail": detail,
        "suggested_action": action,
    }


def _find(instruments: list[dict], ticker: str) -> dict | None:
    for row in instruments or []:
        if row.get("ticker") == ticker:
            return row
    return None


def detect_signals(bundle: dict) -> list[dict]:
    """Scan the full data bundle and return signals sorted by severity."""
    signals: list[dict] = []
    signals += _recession_signal(bundle)
    signals += _volatility_signals(bundle)
    signals += _rate_signals(bundle)
    signals += _macro_signals(bundle)
    signals += _commodity_signals(bundle)
    signals += _concentration_signals(bundle)
    signals += _liquidity_signals(bundle)
    signals += _congress_signals(bundle)
    signals.sort(key=lambda s: SEVERITY_ORDER.get(s["severity"], 9))
    return signals


# --------------------------------------------------------------------------- #
# Recession early-warning composite — the "don't get blindsided like 2008" gauge
# --------------------------------------------------------------------------- #
def recession_watch(bundle: dict) -> dict:
    """Composite recession-risk score (0-100) from the gauges that actually led
    past recessions: the yield curve (10Y-3M & 10Y-2Y), the Sahm rule on
    unemployment, a model-based recession probability, and high-yield credit
    stress. Returns a score, a plain-English level, and the contributing drivers.
    """
    macro = bundle.get("macro") or {}
    if not macro.get("available"):
        return {"available": False,
                "note": "Recession watch needs FRED data (set FRED_API_KEY)."}
    series = macro.get("series", {})
    drivers: list[dict] = []
    score = 0.0

    def add(points: float, indicator: str, reading: str, note: str) -> None:
        nonlocal score
        points = round(points, 1)
        score += points
        drivers.append({"indicator": indicator, "reading": reading,
                        "points": points, "note": note})

    # 1. 10Y-3M curve — the NY Fed's preferred single predictor (up to 25 pts).
    t3m = series.get("T10Y3M", {}).get("latest")
    if t3m is not None:
        if t3m < 0:
            add(min(25, 12 + abs(t3m) * 10), "10Y-3M spread", f"{t3m:+.2f}%",
                "Inverted — the NY Fed's best-known recession predictor.")
        elif t3m < 0.5:
            add(7, "10Y-3M spread", f"{t3m:+.2f}%", "Very flat — late-cycle.")

    # 2. 10Y-2Y curve (up to 15 pts).
    t2 = series.get("T10Y2Y", {}).get("latest")
    if t2 is not None and t2 < 0:
        add(min(15, 8 + abs(t2) * 8), "10Y-2Y spread", f"{t2:+.2f}%",
            "Inverted — classic late-cycle signal.")

    # 3. Sahm rule — real-time unemployment trigger (up to 30 pts).
    sahm = series.get("SAHMREALTIME", {}).get("latest")
    if sahm is not None:
        if sahm >= 0.5:
            add(30, "Sahm Rule", f"{sahm:.2f}",
                "TRIGGERED (>=0.50) — a recession has reliably already begun.")
        elif sahm >= 0.3:
            add(15, "Sahm Rule", f"{sahm:.2f}", "Rising toward the 0.50 trigger.")
        else:
            add(0, "Sahm Rule", f"{sahm:.2f}", "Benign — labor market stable.")

    # 4. Model-based recession probability (up to 20 pts).
    prob = series.get("RECPROUSM156N", {}).get("latest")
    if prob is not None:
        if prob >= 50:
            add(20, "Recession probability", f"{prob:.1f}%", "Elevated model reading.")
        elif prob >= 20:
            add(10, "Recession probability", f"{prob:.1f}%", "Climbing.")
        else:
            add(0, "Recession probability", f"{prob:.1f}%", "Low.")

    # 5. High-yield credit stress — credit leads equities (up to 20 pts).
    hy = series.get("BAMLH0A0HYM2", {})
    hy_oas, hy_chg = hy.get("latest"), hy.get("change")
    if hy_oas is not None:
        pts = 0.0
        if hy_oas >= 6:
            pts += 12
        elif hy_oas >= 5:
            pts += 7
        if hy_chg and hy_chg > 0.3:
            pts += 6
        if pts:
            add(min(20, pts), "High-yield credit spread", f"{hy_oas:.2f}% OAS",
                "Credit stress typically widens before equities sell off.")

    score = round(min(100.0, score), 1)
    level = ("Severe" if score >= 60 else "High" if score >= 40
             else "Elevated" if score >= 20 else "Low")
    return {
        "available": True,
        "score": score,
        "level": level,
        "drivers": sorted(drivers, key=lambda d: d["points"], reverse=True),
        "summary": f"Recession-risk composite {score}/100 ({level}).",
        "methodology": "Weighted blend of yield-curve inversion (10Y-3M, 10Y-2Y), "
                       "the Sahm rule, model recession probability, and high-yield "
                       "credit spreads — the indicators that led prior recessions.",
    }


def _recession_signal(bundle: dict) -> list[dict]:
    rw = bundle.get("recession_watch") or {}
    if not rw.get("available"):
        return []
    level, score = rw["level"], rw["score"]
    top = "; ".join(f"{d['indicator']} {d['reading']}" for d in rw["drivers"][:3] if d["points"] > 0)
    detail = f"Composite {score}/100. Top drivers: {top or 'none material'}."
    if level == "Severe":
        return [_sig("high", "recession", f"Recession watch: SEVERE ({score}/100)", detail,
                     "De-risk now: trim equity beta, raise cash/T-bills (SGOV), add hedges (SH).")]
    if level == "High":
        return [_sig("high", "recession", f"Recession watch: HIGH ({score}/100)", detail,
                     "Tilt defensive: shorten duration, build cash buffer, prep hedges.")]
    if level == "Elevated":
        return [_sig("medium", "recession", f"Recession watch: ELEVATED ({score}/100)", detail,
                     "Stay invested but raise quality; keep the home-down-payment cash safe.")]
    return [_sig("info", "recession", f"Recession watch: LOW ({score}/100)", detail,
                 "No imminent recession signal — maintain the long-term plan.")]


# --------------------------------------------------------------------------- #
# Volatility & sentiment
# --------------------------------------------------------------------------- #
def _volatility_signals(bundle: dict) -> list[dict]:
    out = []
    vol = (bundle.get("volatility") or {}).get("instruments", [])
    vix = _find(vol, "^VIX")
    if vix and vix.get("price") is not None:
        v = vix["price"]
        if v >= 30:
            out.append(_sig("high", "volatility", f"VIX elevated at {v:.1f}",
                            "Sustained VIX > 30 signals market stress.",
                            "Consider hedges (SH/SQQQ) or adding to quality on capitulation."))
        elif v >= 25:
            out.append(_sig("medium", "volatility", f"VIX at {v:.1f} (>25 watch level)",
                            "Per the playbook, a sustained spike above 25 is a hedge/buy trigger.",
                            "Watch for confirmation from credit spreads + PMI before acting."))

    fg = bundle.get("sentiment") or {}
    score = fg.get("score")
    if score is not None:
        if score >= 75:
            out.append(_sig("medium", "sentiment", f"Fear & Greed at {score:.0f} (extreme greed)",
                            "Contrarian froth warning.",
                            "Trim/rebalance into strength; avoid chasing."))
        elif score <= 25:
            out.append(_sig("medium", "sentiment", f"Fear & Greed at {score:.0f} (extreme fear)",
                            "Contrarian capitulation zone.",
                            "Favorable for disciplined buying of the core index."))
    return out


# --------------------------------------------------------------------------- #
# Rates & credit
# --------------------------------------------------------------------------- #
def _rate_signals(bundle: dict) -> list[dict]:
    out = []
    macro = bundle.get("macro") or {}
    if not macro.get("available"):
        return out
    derived = macro.get("derived", {})
    if derived.get("curve_inverted"):
        out.append(_sig("high", "rates", f"Yield curve inverted ({derived.get('yield_curve_2s10s')})",
                        "10Y-2Y is negative — the primary recession predictor.",
                        "Bias toward quality/duration barbell; validate with PMI + spreads."))
    if derived.get("hy_widening"):
        out.append(_sig("medium", "rates", "High-yield credit spreads widening",
                        f"HY OAS at {derived.get('high_yield_oas')} and rising — early stress signal.",
                        "Credit often leads equities; watch for confirmation."))
    return out


# --------------------------------------------------------------------------- #
# Macro
# --------------------------------------------------------------------------- #
def _macro_signals(bundle: dict) -> list[dict]:
    out = []
    macro = bundle.get("macro") or {}
    series = macro.get("series", {})
    cpi = series.get("CPIAUCSL", {})
    if cpi.get("yoy_pct") is not None and cpi["yoy_pct"] >= 3.0:
        out.append(_sig("low", "macro", f"Headline CPI {cpi['yoy_pct']:.1f}% YoY",
                        "Inflation above ~3% erodes real returns on the core index and cash.",
                        "Favor real-return hedges (already hold GLD); keep duration modest."))
    return out


# --------------------------------------------------------------------------- #
# Commodities / dollar
# --------------------------------------------------------------------------- #
def _commodity_signals(bundle: dict) -> list[dict]:
    out = []
    comm = (bundle.get("commodities") or {}).get("instruments", [])
    dxy = _find(comm, "DX-Y.NYB")
    if dxy and dxy.get("return_1m_pct") is not None and dxy["return_1m_pct"] >= 3:
        out.append(_sig("low", "commodities", f"DXY up {dxy['return_1m_pct']:.1f}% in 1M (dollar breakout)",
                        "A strong dollar pressures gold (GLD), commodities, and intl returns.",
                        "Headwind for the $50K GLD hedge; monitor."))
    return out


# --------------------------------------------------------------------------- #
# Apple single-name concentration
# --------------------------------------------------------------------------- #
def _concentration_signals(bundle: dict) -> list[dict]:
    out = []
    apple = bundle.get("apple") or {}
    conc = apple.get("concentration") or {}
    pct = conc.get("apple_pct_of_invested")
    limit = conc.get("limit_pct", 20.0)
    if pct is not None and pct >= limit:
        out.append(_sig("high", "concentration",
                        f"Apple exposure {pct:.1f}% of invested assets (limit {limit:.0f}%)",
                        "Single-stock concentration above policy threshold across RSU/ESPP/401k.",
                        "Diversify vest proceeds rather than holding; consider 10b5-1 schedule."))
    elif pct is not None and pct >= limit * 0.75:
        out.append(_sig("medium", "concentration",
                        f"Apple exposure {pct:.1f}% — approaching {limit:.0f}% limit",
                        "Concentration building toward the policy threshold.",
                        "Plan to diversify upcoming RSU vests."))
    return out


# --------------------------------------------------------------------------- #
# Liquidity runway
# --------------------------------------------------------------------------- #
def _liquidity_signals(bundle: dict) -> list[dict]:
    out = []
    pf = bundle.get("portfolio") or {}
    reserves = pf.get("liquid_reserves")
    monthly = pf.get("monthly_expenses_estimate")
    target = pf.get("emergency_fund_months_target", 6)
    if reserves is not None and monthly:
        months = reserves / monthly if monthly else None
        if months is not None and months < target:
            out.append(_sig("medium", "liquidity",
                            f"Liquid reserves cover ~{months:.1f} months (< {target}-month floor)",
                            f"${reserves:,.0f} liquid vs ${monthly:,.0f}/mo expenses.",
                            "Top up VUSXX/checking before discretionary investing; newborn arriving Sept 2026."))
        else:
            out.append(_sig("info", "liquidity",
                            f"Emergency fund OK (~{months:.1f} months covered)" if months else "Emergency fund: review",
                            f"${reserves:,.0f} liquid vs ${monthly:,.0f}/mo.",
                            "Maintain through home-purchase + newborn window."))
    return out


# --------------------------------------------------------------------------- #
# Congressional disclosures
# --------------------------------------------------------------------------- #
def _congress_signals(bundle: dict) -> list[dict]:
    out = []
    cg = bundle.get("congress") or {}
    watched = cg.get("watched") or []
    if watched:
        names = ", ".join(sorted({f["member"] for f in watched}))
        out.append(_sig("low", "congress",
                        f"{len(watched)} disclosure(s) from watched filers in last {cg.get('window_days',30)}d",
                        f"Filers: {names}. Ticker detail in the linked PDFs.",
                        "Review PDFs for direction/size before treating as signal."))
    return out


# --------------------------------------------------------------------------- #
# Apple concentration computation (called by the gather layer)
# --------------------------------------------------------------------------- #
def apple_concentration(portfolio: dict, assume_401k_apple_pct: float = 0.0) -> dict:
    """Estimate Apple exposure as a % of total invested assets.

    ESPP and 401k values are unknown in the reference portfolio (contribution-
    based), so this is a lower-bound estimate from known Apple-linked value.
    `assume_401k_apple_pct` optionally attributes part of an (unknown) 401k to
    Apple — left at 0 by default to avoid overstating.
    """
    apple_value = portfolio.get("apple_exposure_estimate", 0) or 0
    total = portfolio.get("total_invested_estimate", 0) or 0
    pct = round(apple_value / total * 100, 1) if total else None
    return {
        "apple_value_estimate": apple_value,
        "total_invested_estimate": total,
        "apple_pct_of_invested": pct,
        "limit_pct": portfolio.get("apple_concentration_limit_pct", 20.0),
        "over_limit": (pct is not None and pct >= portfolio.get("apple_concentration_limit_pct", 20.0)),
        "note": "Lower-bound: ESPP/401k Apple value not fully counted (contribution-based). "
                "Actual exposure is likely higher once ESPP shares + any 401k Apple are included.",
    }
