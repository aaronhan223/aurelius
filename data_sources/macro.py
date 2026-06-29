"""Macro, rates, and housing data via the FRED API (free key required).

FRED returns clean time series for the economic indicators that aren't on
yfinance: CPI/PCE inflation, payrolls, unemployment, GDP, the Treasury curve,
credit spreads, mortgage rates, and Case-Shiller. Without a key, every call
degrades gracefully to a flagged "needs FRED_API_KEY" payload.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import requests

FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"
_TIMEOUT = 20
_REQUEST_DELAY = 0.25   # space requests; FRED allows ~120/min
_MAX_RETRIES = 2        # retry on transient 429 (rate limit)


def _observations(series_id: str, api_key: str, limit: int = 18) -> list[dict]:
    """Most-recent `limit` observations (newest first), skipping missing values.

    Retries once on a 429 (rate limit) with a short backoff so a burst of series
    fetches doesn't drop the recession-watch gauges.
    """
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "sort_order": "desc",
        "limit": limit,
    }
    resp = None
    for attempt in range(_MAX_RETRIES + 1):
        resp = requests.get(FRED_BASE, params=params, timeout=_TIMEOUT)
        if resp.status_code == 429 and attempt < _MAX_RETRIES:
            time.sleep(1.0 + attempt)
            continue
        break
    resp.raise_for_status()
    obs = resp.json().get("observations", [])
    out = []
    for o in obs:
        val = o.get("value")
        if val in (None, ".", ""):
            continue
        try:
            out.append({"date": o["date"], "value": float(val)})
        except (ValueError, KeyError):
            continue
    return out


def _transform(obs: list[dict], how: str) -> dict:
    """Reduce a series to {latest, prior, change, ...} per the transform type."""
    if not obs:
        return {"error": "no observations"}
    latest = obs[0]
    result = {"as_of": latest["date"], "latest": round(latest["value"], 3)}

    if how == "level":
        if len(obs) > 1:
            result["prior"] = round(obs[1]["value"], 3)
            result["change"] = round(latest["value"] - obs[1]["value"], 3)
        return result

    if how == "mom":
        # Month-over-month change in the level (e.g. payrolls added).
        if len(obs) > 1:
            result["mom_change"] = round(latest["value"] - obs[1]["value"], 1)
        return result

    if how == "yoy":
        # Year-over-year % change; needs the observation ~12 periods back.
        year_ago = obs[12] if len(obs) > 12 else (obs[-1] if obs else None)
        if year_ago and year_ago["value"]:
            result["yoy_pct"] = round(
                (latest["value"] - year_ago["value"]) / year_ago["value"] * 100, 2
            )
            result["yoy_ref_date"] = year_ago["date"]
        if len(obs) > 1 and obs[1]["value"]:
            result["mom_pct"] = round(
                (latest["value"] - obs[1]["value"]) / obs[1]["value"] * 100, 2
            )
        return result

    return result


def macro_snapshot(api_key: str, series: dict[str, tuple[str, str]]) -> dict:
    """Fetch and reduce every configured FRED series into one payload.

    `series` maps FRED id -> (label, transform). Returns a dict keyed by id with
    label + reduced values, plus a derived yield-curve read.
    """
    as_of = datetime.now(timezone.utc).isoformat()
    if not api_key:
        return {
            "as_of": as_of,
            "available": False,
            "note": "FRED_API_KEY not set — macro/rates/housing series skipped. "
                    "Get a free key at fred.stlouisfed.org/docs/api/api_key.html.",
            "series": {},
        }

    out: dict[str, dict] = {}
    for i, (sid, (label, how)) in enumerate(series.items()):
        if i:
            time.sleep(_REQUEST_DELAY)  # be polite to FRED's rate limit
        try:
            obs = _observations(sid, api_key)
            reduced = _transform(obs, how)
            reduced["label"] = label
            out[sid] = reduced
        except Exception as exc:  # network / API error — flag, keep going
            out[sid] = {"label": label, "error": str(exc)}

    payload = {"as_of": as_of, "available": True, "series": out}
    payload["derived"] = _derive(out)
    return payload


def _derive(series: dict[str, dict]) -> dict:
    """Human-readable reads of the most decision-relevant relationships."""
    derived: dict[str, object] = {}

    spread = series.get("T10Y2Y", {}).get("latest")
    if spread is not None:
        derived["yield_curve_2s10s"] = spread
        derived["curve_inverted"] = spread < 0
        derived["curve_note"] = (
            "INVERTED — historically a recession precursor" if spread < 0
            else "positively sloped"
        )

    hy = series.get("BAMLH0A0HYM2", {})
    ig = series.get("BAMLC0A0CM", {})
    if "latest" in hy:
        hy_chg = hy.get("change")
        derived["high_yield_oas"] = hy["latest"]
        derived["hy_widening"] = bool(hy_chg and hy_chg > 0)
    if "latest" in ig:
        derived["ig_oas"] = ig["latest"]

    return derived
