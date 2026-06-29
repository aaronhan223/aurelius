"""Your household portfolio, cash flow, and life-event context — EXAMPLE TEMPLATE.

Copy this file to `portfolio.py` (which is git-ignored) and replace the example
figures with your own. This is the ONLY place your personal financial data lives;
it stays on your machine and is never committed.

    cp portfolio.example.py portfolio.py    # then edit portfolio.py

All dollar amounts are current market value unless noted. Use `value=None` for
contribution-based positions (e.g. ESPP, 401k) that don't have a fixed balance.

The numbers below are FICTIONAL and only illustrate the format. The single-stock
concentration check keys off `CONCENTRATION_TICKER` in config.py (default "AAPL");
change it if your concentration risk is in a different employer stock.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Position:
    name: str
    value: float | None        # current USD value (None if contribution-based)
    notes: str = ""
    ticker: str | None = None   # for live re-pricing / concentration checks


@dataclass
class Portfolio:
    positions: list[Position]
    monthly_take_home: float          # combined post-tax, USD/month
    monthly_expenses: float           # household run-rate, USD/month
    emergency_fund_months_target: int
    apple_concentration_limit_pct: float   # single-stock concentration ceiling (%)
    risk_profile: str
    liquidity_constraint: str
    benchmark: str
    life_events: list[str]

    # --- Derived helpers -------------------------------------------------- #
    @property
    def liquid_reserves(self) -> float:
        """Cash + money-market available as an emergency buffer."""
        return sum(
            p.value or 0
            for p in self.positions
            if p.name in ("Joint checking", "VUSXX")
        )

    @property
    def total_invested(self) -> float:
        return sum(p.value or 0 for p in self.positions)

    @property
    def apple_exposure(self) -> float:
        """Actionable single-stock exposure (positions whose ticker is AAPL).

        Keyed off the ticker, not the name, so a diversified target-date fund that
        merely holds some of the stock isn't miscounted as concentration risk.
        """
        return sum(p.value or 0 for p in self.positions if p.ticker == "AAPL")

    def to_dict(self) -> dict:
        return {
            "positions": [vars(p) for p in self.positions],
            "monthly_take_home": self.monthly_take_home,
            "monthly_expenses_estimate": self.monthly_expenses,
            "liquid_reserves": self.liquid_reserves,
            "total_invested_estimate": self.total_invested,
            "apple_exposure_estimate": self.apple_exposure,
            "emergency_fund_months_target": self.emergency_fund_months_target,
            "apple_concentration_limit_pct": self.apple_concentration_limit_pct,
            "risk_profile": self.risk_profile,
            "liquidity_constraint": self.liquidity_constraint,
            "benchmark": self.benchmark,
            "life_events": self.life_events,
        }


# --------------------------------------------------------------------------- #
# YOUR reference portfolio — replace these EXAMPLE values with your own.
# --------------------------------------------------------------------------- #
HOUSEHOLD = Portfolio(
    positions=[
        Position("VOO / VFIAX", 300_000, "Core S&P 500 index — the benchmark to beat", ticker="VOO"),
        Position("VXUS", 40_000, "International diversification", ticker="VXUS"),
        Position("AVUV", 20_000, "US small-cap value tilt", ticker="AVUV"),
        Position("VUSXX", 60_000, "Money-market / long-term savings"),
        Position("GLD", 25_000, "Gold hedge", ticker="GLD"),
        Position("Employer RSU", 50_000, "Vested company stock — single-stock concentration risk", ticker="AAPL"),
        Position("Employer ESPP", None, "10% of paycheck; discount + lock-up applies", ticker="AAPL"),
        Position("Joint checking", 30_000, "Liquid reserve — maintain a 6-month floor"),
        Position("401k", None, "Pre-tax + employer match; broad target-date index fund"),
    ],
    monthly_take_home=12_000,            # combined post-tax, USD/month
    monthly_expenses=7_000,              # household run-rate (estimate)
    emergency_fund_months_target=6,
    apple_concentration_limit_pct=20.0,  # flag if single-stock exposure exceeds this
    risk_profile="Moderate risk, long-horizon growth with diversified hedging",
    liquidity_constraint="No large withdrawal needed for ~12 months",
    benchmark="Beat VOO/VFIAX on a risk-adjusted, after-tax basis",
    life_events=[
        "Example: newborn expected next year — model cash flow, insurance, emergency fund",
        "Example: possible home purchase within 18 months — preserve down-payment liquidity",
        "Example: review life & disability insurance",
    ],
)
