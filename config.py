"""Central configuration: env loading, model settings, and the investor registry."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "aurelius-agent your-email@example.com")
ANALYST_MODEL = os.getenv("ANALYST_MODEL", "claude-opus-4-8")
ANALYST_EFFORT = os.getenv("ANALYST_EFFORT", "high")

# --- DeepSeek (OpenAI-compatible API) as an alternative analyst provider ---
# Select it by setting ANALYST_MODEL to a name containing "deepseek"
# (e.g. "deepseek-v4-pro", "deepseek-chat", "deepseek-reasoner") or pass
# `--model deepseek-v4-pro` on the CLI. Needs DEEPSEEK_API_KEY + the openai SDK.
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
# Exact model id DeepSeek's API expects for the V4 Pro / flagship tier. Their
# "deepseek-chat" alias tracks the latest flagship; override with the precise id
# (e.g. "deepseek-v4-pro") once published, via the DEEPSEEK_MODEL env var.
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# Friendly analyst-model selectors shown to the user (for docs / a future picker).
AVAILABLE_MODELS: dict[str, str] = {
    "claude-opus-4-8": "Anthropic Claude Opus 4.8 (default)",
    "claude-sonnet-4-6": "Anthropic Claude Sonnet 4.6",
    "deepseek-v4-pro": "DeepSeek V4 Pro (via DeepSeek API)",
    "deepseek-reasoner": "DeepSeek Reasoner (chain-of-thought)",
}

# DeepSeek model ids that are real API identifiers (used literally, not remapped).
_DEEPSEEK_LITERAL_IDS = {"deepseek-chat", "deepseek-reasoner"}

# FRED (Federal Reserve Economic Data) — free API key from
# https://fred.stlouisfed.org/docs/api/api_key.html. Macro/rates series degrade
# gracefully (skipped, with a note) when this is unset.
FRED_API_KEY = os.getenv("FRED_API_KEY", "")

# YouTube Data API v3 — free key from the Google Cloud console
# (console.cloud.google.com → enable "YouTube Data API v3" → create API key).
# Powers the finance-creator pillar (latest video titles + descriptions from a
# curated channel list). Degrades gracefully (skipped, with a note) when unset.
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")

# Email delivery for the daily executive briefing (Gmail SMTP + App Password).
GMAIL_USER = os.getenv("GMAIL_USER", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
EMAIL_TO = [a.strip() for a in os.getenv("EMAIL_TO", "").split(",") if a.strip()]

# Famous institutional investors and their SEC CIK numbers (13F filers).
# CIKs are stable identifiers; the manager name is for display.
FAMOUS_INVESTORS: dict[str, str] = {
    "Berkshire Hathaway (Warren Buffett)": "0001067983",
    "Scion Asset Management (Michael Burry)": "0001649339",
    "Bridgewater Associates (Ray Dalio)": "0001350694",
    "Pershing Square (Bill Ackman)": "0001336528",
    "Renaissance Technologies": "0001037389",
    "Duquesne Family Office (Stanley Druckenmiller)": "0001536411",
    "Appaloosa (David Tepper)": "0001656456",
    "Third Point (Daniel Loeb)": "0001040273",
    "Greenlight Capital (David Einhorn)": "0001079114",
    "Tiger Global Management": "0001167483",
    "Citadel Advisors (Ken Griffin)": "0001423053",
    "Two Sigma Investments": "0001179392",
    "Millennium Management": "0001273087",
}

# Default tickers/indices for the market overview.
DEFAULT_WATCHLIST: list[str] = [
    "^GSPC",  # S&P 500
    "^IXIC",  # Nasdaq Composite
    "^DJI",   # Dow Jones
    "AAPL",
    "MSFT",
    "NVDA",
    "GOOGL",
    "AMZN",
]

# Free financial-news RSS feeds (no API key required).
NEWS_FEEDS: dict[str, str] = {
    "Yahoo Finance": "https://finance.yahoo.com/news/rssindex",
    "CNBC Top News": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100003114",
    "CNBC Markets": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258",
    "MarketWatch Top Stories": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "SEC Press Releases": "https://www.sec.gov/news/pressreleases.rss",
}

# --------------------------------------------------------------------------- #
# Political / policy sources (Requirement 2).
# --------------------------------------------------------------------------- #
# Official government RSS feeds. NOTE: these sites block short/bot User-Agents,
# so data_sources/politics.py fetches them with a full browser UA. (The State
# Dept Rubio-specific feed currently errors; the Press Releases feed carries his
# remarks/meetings and is used instead.) TruthSocial is intentionally NOT
# scraped — no free/official API, and credential/ToS issues — so Trump/policy
# market-movers are captured via these official feeds + the policy-news filter.
WHITEHOUSE_FEEDS: dict[str, str] = {
    "White House — News": "https://www.whitehouse.gov/news/feed/",
    "White House — Presidential Actions": "https://www.whitehouse.gov/presidential-actions/feed/",
}
STATE_DEPT_FEEDS: dict[str, str] = {
    "State Dept — Press Releases (incl. Sec. Rubio)": "https://www.state.gov/rss-feed/press-releases/feed/",
}
# Used to surface market-moving political/policy items from the general news
# feeds (the "news proxy" for Trump/policy signals).
POLICY_KEYWORDS: list[str] = [
    "tariff", "tariffs", "trade war", "sanction", "sanctions", "executive order",
    "tax cut", "tax hike", "trump", "white house", "congress", "senate",
    "government shutdown", "debt ceiling", "stimulus", "deregulation", "regulation",
    "treasury", "deficit", "fed chair", "powell", "immigration", "antitrust",
]
# Capitol Trades unofficial JSON API (ticker-level Congressional trades). Often
# blocked from data-center IPs; data_sources/congress.py falls back to the
# official House Clerk feed when it fails.
CAPITOL_TRADES_API = "https://bff.capitoltrades.com/trades"

# The TOP 10 most ACTIVE US political traders to focus on (by last name, matched
# against the House Clerk feed; the Capitol Trades leaderboard ranks both chambers
# by live trade count). These are the perennially high-volume filers; the agent
# prioritizes their detailed filing records. Senate names (e.g. Tuberville) appear
# only in the Capitol Trades path — the House Clerk feed is House-only. Edit freely.
TOP_POLITICAL_TRADERS: list[str] = [
    "Pelosi",      # Nancy Pelosi (CA) — via Paul Pelosi
    "Khanna",      # Ro Khanna (CA) — very high filing count
    "Gottheimer",  # Josh Gottheimer (NJ)
    "Greene",      # Marjorie Taylor Greene (GA)
    "Crenshaw",    # Dan Crenshaw (TX)
    "McCaul",      # Michael McCaul (TX)
    "Manning",     # Kathy Manning (NC)
    "Goldman",     # Daniel Goldman (NY)
    "Green",       # Mark Green (TN) — note: exact match, not "Greene"
    "Foxx",        # Virginia Foxx (NC)
]

# --------------------------------------------------------------------------- #
# Finance creators on YouTube (Requirement 3).
# --------------------------------------------------------------------------- #
# Curated, reputable creators across Personal Finance / Investing-Macro /
# Business-Fintech. Handles are resolved to channel IDs at runtime (cached); if a
# handle is stale, the resolver falls back to a name search. Edit freely.
YOUTUBE_CHANNELS: list[dict] = [
    # Personal Finance
    {"name": "The Plain Bagel", "handle": "ThePlainBagel", "category": "Personal Finance / Education"},
    {"name": "Graham Stephan", "handle": "GrahamStephan", "category": "Personal Finance"},
    {"name": "The Money Guy Show", "handle": "MoneyGuyShow", "category": "Personal Finance"},
    # Investing / Macro
    {"name": "Patrick Boyle", "handle": "PatrickBoyleOnFinance", "category": "Investing / Macro"},
    {"name": "Ben Felix", "handle": "BenFelixCSI", "category": "Investing / Evidence-based"},
    {"name": "Joseph Carlson", "handle": "JosephCarlsonShow", "category": "Investing / Portfolio"},
    {"name": "Eurodollar University", "handle": "eurodollaruniversity", "category": "Macro / Monetary"},
    {"name": "New Money", "handle": "NewMoneyYT", "category": "Investing"},
    # Business / Fintech / Markets News
    {"name": "CNBC Television", "handle": "CNBCtelevision", "category": "Business News"},
    {"name": "Yahoo Finance", "handle": "YahooFinance", "category": "Markets News"},
    {"name": "Bloomberg Television", "handle": "BloombergTelevision", "category": "Markets News"},
]

# --------------------------------------------------------------------------- #
# Instrument groups for the macro/markets dashboard (all yfinance symbols).
# --------------------------------------------------------------------------- #
# Core benchmarks the portfolio is measured against.
BENCHMARKS: dict[str, str] = {
    "VOO": "Vanguard S&P 500 ETF",
    "VFIAX": "Vanguard 500 Index Admiral",
    "SPY": "SPDR S&P 500",
    "QQQ": "Invesco QQQ (Nasdaq 100)",
    "AGG": "iShares US Aggregate Bond",
    "BND": "Vanguard Total Bond",
}

# Commodities, energy, and the dollar.
COMMODITIES: dict[str, str] = {
    "GC=F": "Gold (COMEX front month)",
    "GLD": "SPDR Gold Shares",
    "CL=F": "Crude Oil WTI",
    "BZ=F": "Crude Oil Brent",
    "XLE": "Energy Select Sector SPDR",
    "DX-Y.NYB": "US Dollar Index (DXY)",
}

# Rate proxies available on yfinance (yields ×10 implied; FRED is authoritative).
RATE_PROXIES: dict[str, str] = {
    "^IRX": "13-week T-bill yield",
    "^FVX": "5-year Treasury yield",
    "^TNX": "10-year Treasury yield",
    "^TYX": "30-year Treasury yield",
}

# GICS sector SPDRs for the rotation heatmap.
SECTOR_ETFS: dict[str, str] = {
    "XLK": "Technology",
    "XLF": "Financials",
    "XLV": "Health Care",
    "XLE": "Energy",
    "XLI": "Industrials",
    "XLC": "Communication Svcs",
    "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples",
    "XLRE": "Real Estate",
    "XLB": "Materials",
    "XLU": "Utilities",
}

# Major global indices (USD-adjusted performance computed against home currency).
GLOBAL_INDICES: dict[str, str] = {
    "^GSPC": "S&P 500 (US)",
    "URTH": "MSCI World (iShares)",
    "^N225": "Nikkei 225 (Japan)",
    "^GDAXI": "DAX (Germany)",
    "^FTSE": "FTSE 100 (UK)",
    "^HSI": "Hang Seng (Hong Kong)",
}

# Volatility gauges.
VOLATILITY: dict[str, str] = {
    "^VIX": "Cboe Volatility Index",
    "^MOVE": "ICE BofA MOVE (bond vol)",
}

# The single-name concentration the household is most exposed to.
CONCENTRATION_TICKER = "AAPL"

# FRED series for the macro / rates / housing dashboard.
# id -> (label, transform) where transform is "level", "yoy", or "mom".
FRED_SERIES: dict[str, tuple[str, str]] = {
    "CPIAUCSL": ("CPI (headline, YoY)", "yoy"),
    "CPILFESL": ("Core CPI (YoY)", "yoy"),
    "PCEPI": ("PCE price index (YoY)", "yoy"),
    "PCEPILFE": ("Core PCE (YoY)", "yoy"),
    "PAYEMS": ("Nonfarm payrolls (MoM, k)", "mom"),
    "UNRATE": ("Unemployment rate", "level"),
    "A191RL1Q225SBEA": ("Real GDP (QoQ SAAR)", "level"),
    "DFF": ("Fed funds rate (effective)", "level"),
    "DGS2": ("2Y Treasury yield", "level"),
    "DGS10": ("10Y Treasury yield", "level"),
    "DGS30": ("30Y Treasury yield", "level"),
    "T10Y2Y": ("10Y-2Y spread", "level"),
    "T10Y3M": ("10Y-3M spread", "level"),
    "BAMLH0A0HYM2": ("High-yield OAS", "level"),
    "BAMLC0A0CM": ("Investment-grade OAS", "level"),
    "MORTGAGE30US": ("30Y fixed mortgage", "level"),
    "CSUSHPINSA": ("Case-Shiller Home Price (YoY)", "yoy"),
    # Recession early-warning gauges (the "don't get blindsided like 2008" set).
    "SAHMREALTIME": ("Sahm Rule recession indicator", "level"),
    "RECPROUSM156N": ("Recession probability (%)", "level"),
}

# A grounded "opportunity set" of liquid funds the agent can suggest as NEW
# positions (not just reshuffles), spanning factor tilts, income, international,
# duration, inflation, and defensive/hedge sleeves. Snapshotting these gives the
# analyst real recent performance to cite when recommending fresh ideas.
CANDIDATE_ETFS: dict[str, str] = {
    "AVUV": "Avantis US Small-Cap Value (factor tilt)",
    "SCHD": "Schwab US Dividend Equity (quality income)",
    "VXUS": "Vanguard Total International Stock",
    "VWO": "Vanguard Emerging Markets",
    "VGIT": "Vanguard Intermediate Treasury (duration)",
    "VGSH": "Vanguard Short Treasury (low duration)",
    "TIP": "iShares TIPS (inflation-protected)",
    "SGOV": "iShares 0-3mo T-Bill (cash-like)",
    "VNQ": "Vanguard Real Estate",
    "IAU": "iShares Gold Trust (low-fee gold)",
    "BRK-B": "Berkshire Hathaway B (defensive compounder)",
    "SH": "ProShares Short S&P 500 (hedge)",
}


@dataclass
class AgentConfig:
    """Bundles everything the agent layer needs at runtime."""

    api_key: str = ANTHROPIC_API_KEY
    model: str = ANALYST_MODEL
    effort: str = ANALYST_EFFORT
    deepseek_api_key: str = DEEPSEEK_API_KEY
    deepseek_base_url: str = DEEPSEEK_BASE_URL
    deepseek_model: str = DEEPSEEK_MODEL
    sec_user_agent: str = SEC_USER_AGENT
    fred_api_key: str = FRED_API_KEY
    youtube_api_key: str = YOUTUBE_API_KEY
    gmail_user: str = GMAIL_USER
    gmail_app_password: str = GMAIL_APP_PASSWORD
    email_to: list[str] = field(default_factory=lambda: list(EMAIL_TO))
    investors: dict[str, str] = field(default_factory=lambda: dict(FAMOUS_INVESTORS))
    watchlist: list[str] = field(default_factory=lambda: list(DEFAULT_WATCHLIST))
    news_feeds: dict[str, str] = field(default_factory=lambda: dict(NEWS_FEEDS))
    benchmarks: dict[str, str] = field(default_factory=lambda: dict(BENCHMARKS))
    commodities: dict[str, str] = field(default_factory=lambda: dict(COMMODITIES))
    rate_proxies: dict[str, str] = field(default_factory=lambda: dict(RATE_PROXIES))
    sector_etfs: dict[str, str] = field(default_factory=lambda: dict(SECTOR_ETFS))
    global_indices: dict[str, str] = field(default_factory=lambda: dict(GLOBAL_INDICES))
    volatility: dict[str, str] = field(default_factory=lambda: dict(VOLATILITY))
    candidate_etfs: dict[str, str] = field(default_factory=lambda: dict(CANDIDATE_ETFS))
    fred_series: dict[str, tuple[str, str]] = field(default_factory=lambda: dict(FRED_SERIES))
    whitehouse_feeds: dict[str, str] = field(default_factory=lambda: dict(WHITEHOUSE_FEEDS))
    state_dept_feeds: dict[str, str] = field(default_factory=lambda: dict(STATE_DEPT_FEEDS))
    policy_keywords: list[str] = field(default_factory=lambda: list(POLICY_KEYWORDS))
    youtube_channels: list[dict] = field(default_factory=lambda: [dict(c) for c in YOUTUBE_CHANNELS])
    top_political_traders: list[str] = field(default_factory=lambda: list(TOP_POLITICAL_TRADERS))

    @property
    def provider(self) -> str:
        """Which LLM backend the configured model routes to."""
        return "deepseek" if "deepseek" in self.model.lower() else "anthropic"

    @property
    def resolved_model(self) -> str:
        """The exact model id to send to the provider's API."""
        if self.provider == "deepseek":
            m = self.model.strip()
            # A concrete DeepSeek API id (e.g. "deepseek-chat", "deepseek-v4-pro")
            # is sent verbatim. Only a friendly *label* with spaces (e.g.
            # "DeepSeek V4 Pro") falls back to the configured DEEPSEEK_MODEL.
            if m.lower().startswith("deepseek-") and " " not in m:
                return m
            return self.deepseek_model
        return self.model

    @property
    def has_api_key(self) -> bool:
        """True when the key for the *active* provider is present."""
        if self.provider == "deepseek":
            return bool(self.deepseek_api_key)
        return bool(self.api_key)

    @property
    def has_fred_key(self) -> bool:
        return bool(self.fred_api_key)

    @property
    def has_youtube_key(self) -> bool:
        return bool(self.youtube_api_key)

    @property
    def can_email(self) -> bool:
        return bool(self.gmail_user and self.gmail_app_password and self.email_to)
