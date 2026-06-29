"""Market data via yfinance: quotes, history, and basic technical indicators."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import yfinance as yf


@dataclass
class Quote:
    ticker: str
    name: str
    price: float | None
    prev_close: float | None
    change: float | None
    change_pct: float | None
    currency: str | None = None

    @property
    def ok(self) -> bool:
        return self.price is not None


def get_history(ticker: str, period: str = "1y", interval: str = "1d") -> pd.DataFrame:
    """Return OHLCV history for a single ticker. Empty DataFrame on failure."""
    try:
        df = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=False)
    except Exception:
        return pd.DataFrame()
    return df if df is not None else pd.DataFrame()


def get_quote(ticker: str) -> Quote:
    """Fetch a single quote with last price and day change."""
    name = ticker
    currency = None
    try:
        tk = yf.Ticker(ticker)
        fi = getattr(tk, "fast_info", {}) or {}
        price = fi.get("last_price")
        prev_close = fi.get("previous_close")
        currency = fi.get("currency")
        # fast_info doesn't carry a display name; fall back to the symbol.
        if price is None or prev_close is None:
            hist = tk.history(period="5d", interval="1d", auto_adjust=False)
            if not hist.empty:
                price = float(hist["Close"].iloc[-1]) if price is None else price
                if prev_close is None and len(hist) >= 2:
                    prev_close = float(hist["Close"].iloc[-2])
    except Exception:
        price = prev_close = None

    change = change_pct = None
    if price is not None and prev_close not in (None, 0):
        change = round(price - prev_close, 4)
        change_pct = round((price - prev_close) / prev_close * 100, 2)

    return Quote(
        ticker=ticker,
        name=name,
        price=round(price, 4) if price is not None else None,
        prev_close=round(prev_close, 4) if prev_close is not None else None,
        change=change,
        change_pct=change_pct,
        currency=currency,
    )


def get_quotes(tickers: list[str]) -> list[Quote]:
    return [get_quote(t) for t in tickers]


def _rsi(close: pd.Series, window: int = 14) -> float | None:
    if len(close) < window + 1:
        return None
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(window).mean()
    loss = (-delta.clip(upper=0)).rolling(window).mean()
    rs = gain / loss.replace(0, pd.NA)
    rsi = 100 - (100 / (1 + rs))
    val = rsi.iloc[-1]
    return round(float(val), 2) if pd.notna(val) else None


def compute_indicators(ticker: str, history: pd.DataFrame | None = None) -> dict:
    """Compute trailing returns, moving averages, RSI, and 52w range."""
    df = history if history is not None and not history.empty else get_history(ticker, period="1y")
    if df.empty or "Close" not in df:
        return {"ticker": ticker, "error": "no data"}

    close = df["Close"].dropna()
    last = float(close.iloc[-1])

    def trailing_return(days: int) -> float | None:
        if len(close) <= days:
            return None
        past = float(close.iloc[-1 - days])
        return round((last - past) / past * 100, 2) if past else None

    def sma(window: int) -> float | None:
        if len(close) < window:
            return None
        return round(float(close.rolling(window).mean().iloc[-1]), 2)

    hi_52 = round(float(close.tail(252).max()), 2)
    lo_52 = round(float(close.tail(252).min()), 2)

    return {
        "ticker": ticker,
        "last_close": round(last, 2),
        "return_1w_pct": trailing_return(5),
        "return_1m_pct": trailing_return(21),
        "return_3m_pct": trailing_return(63),
        "return_1y_pct": trailing_return(252),
        "sma_50": sma(50),
        "sma_200": sma(200),
        "rsi_14": _rsi(close),
        "high_52w": hi_52,
        "low_52w": lo_52,
        "pct_off_52w_high": round((last - hi_52) / hi_52 * 100, 2) if hi_52 else None,
    }


def market_snapshot(tickers: list[str], labels: dict[str, str] | None = None) -> dict:
    """Structured market overview combining quotes + indicators for the agent.

    `labels` optionally maps ticker -> human name (added to each row as "name").
    """
    labels = labels or {}
    rows = []
    for t in tickers:
        hist = get_history(t, period="1y")
        q = get_quote(t)
        ind = compute_indicators(t, hist)
        row = {
            "ticker": t,
            "price": q.price,
            "day_change_pct": q.change_pct,
            "return_1w_pct": ind.get("return_1w_pct"),
            "return_1m_pct": ind.get("return_1m_pct"),
            "return_3m_pct": ind.get("return_3m_pct"),
            "return_1y_pct": ind.get("return_1y_pct"),
            "sma_50": ind.get("sma_50"),
            "sma_200": ind.get("sma_200"),
            "rsi_14": ind.get("rsi_14"),
            "pct_off_52w_high": ind.get("pct_off_52w_high"),
        }
        if t in labels:
            row["name"] = labels[t]
        rows.append(row)
    return {"as_of": pd.Timestamp.utcnow().isoformat(), "instruments": rows}


def group_snapshot(name_map: dict[str, str]) -> dict:
    """Snapshot for a labeled instrument group (e.g. SECTOR_ETFS, COMMODITIES)."""
    return market_snapshot(list(name_map.keys()), labels=name_map)


def beta_correlation(ticker: str, benchmark: str = "^GSPC", period: str = "1y") -> dict:
    """Beta and return-correlation of `ticker` vs a benchmark over `period`."""
    a = get_history(ticker, period=period)
    b = get_history(benchmark, period=period)
    if a.empty or b.empty or "Close" not in a or "Close" not in b:
        return {"ticker": ticker, "benchmark": benchmark, "error": "insufficient data"}
    ra = a["Close"].pct_change().dropna()
    rb = b["Close"].pct_change().dropna()
    joined = pd.concat([ra, rb], axis=1, join="inner").dropna()
    if len(joined) < 30:
        return {"ticker": ticker, "benchmark": benchmark, "error": "insufficient overlap"}
    ra, rb = joined.iloc[:, 0], joined.iloc[:, 1]
    var_b = float(rb.var())
    beta = float(ra.cov(rb) / var_b) if var_b else None
    corr = float(ra.corr(rb))
    return {
        "ticker": ticker,
        "benchmark": benchmark,
        "beta": round(beta, 2) if beta is not None else None,
        "correlation": round(corr, 2) if pd.notna(corr) else None,
        "observations": len(joined),
    }
