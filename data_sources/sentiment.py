"""Market sentiment: CNN Fear & Greed Index + its component gauges.

CNN's dataviz endpoint is unofficial but stable; it requires browser-like
headers or it returns a bot challenge. It bundles the headline 0-100 score plus
seven components, including put/call ratio and a market-volatility (VIX) read —
so it doubles as a free source for those sentiment inputs.
"""
from __future__ import annotations

from datetime import datetime, timezone

import requests

FNG_URL = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://www.cnn.com/markets/fear-and-greed",
}
_TIMEOUT = 15

# Components CNN exposes; we surface the most useful ones.
_COMPONENTS = [
    "market_momentum_sp500",
    "stock_price_strength",
    "stock_price_breadth",
    "put_call_options",
    "market_volatility_vix",
    "safe_haven_demand",
    "junk_bond_demand",
]


def fear_and_greed() -> dict:
    """Return the CNN Fear & Greed headline score and component ratings."""
    as_of = datetime.now(timezone.utc).isoformat()
    try:
        resp = requests.get(FNG_URL, headers=_HEADERS, timeout=_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return {"as_of": as_of, "available": False, "error": str(exc)}

    fng = data.get("fear_and_greed", {})
    components = {}
    for key in _COMPONENTS:
        block = data.get(key)
        if isinstance(block, dict):
            components[key] = {
                "score": round(block["score"], 1) if block.get("score") is not None else None,
                "rating": block.get("rating"),
            }

    return {
        "as_of": as_of,
        "available": True,
        "score": round(fng.get("score"), 1) if fng.get("score") is not None else None,
        "rating": fng.get("rating"),
        "previous_close": round(fng["previous_close"], 1) if fng.get("previous_close") is not None else None,
        "previous_1_week": round(fng["previous_1_week"], 1) if fng.get("previous_1_week") is not None else None,
        "previous_1_month": round(fng["previous_1_month"], 1) if fng.get("previous_1_month") is not None else None,
        "components": components,
        "interpretation": "Contrarian gauge: extreme fear (<25) can mark bottoms; "
                          "extreme greed (>75) can mark froth.",
    }
