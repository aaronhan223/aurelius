<div align="center">

<img src="./assets/banner.svg" alt="Aurelius — Your AI Senior VP of Wealth Management" width="100%"/>

<h1>Aurelius</h1>

<a href="./README.md"><b>English</b></a> &nbsp;·&nbsp; <a href="./README.zh-CN.md">简体中文</a>

<b>An AI wealth manager that emails you a tailored daily, weekly, and monthly briefing —<br/>
built on a senior practitioner's playbook to help you grow your money and never get blindsided.</b>

<br/><br/>

[![License: MIT](https://img.shields.io/badge/License-MIT-c9a23a.svg?style=flat-square)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Powered by Claude](https://img.shields.io/badge/AI-Claude%20%7C%20DeepSeek-8A5CF6.svg?style=flat-square)](https://www.anthropic.com/)
[![Privacy: local-first](https://img.shields.io/badge/Privacy-local--first-2ea44f.svg?style=flat-square&logo=gnuprivacyguard&logoColor=white)](#-your-data-stays-yours)
[![No account needed](https://img.shields.io/badge/Account-not%20required-2ea44f.svg?style=flat-square)](#-your-data-stays-yours)
[![Delivery: email](https://img.shields.io/badge/Delivery-email-EA4335.svg?style=flat-square&logo=gmail&logoColor=white)](#-the-core-idea-a-briefing-in-your-inbox)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-blue.svg?style=flat-square)](#-contributing)
[![Status: active](https://img.shields.io/badge/status-active-success.svg?style=flat-square)](#)

</div>

---

> **Aurelius** *(from the Roman gold coin, the* aureus *— wealth — and Marcus Aurelius — measured, long-view judgment).*
> It reads the market the way a seasoned wealth manager does, then writes you a plain-English briefing with **clear, specific actions** for *your* portfolio. No jargon. No hype. No noise — just what changed and what to do about it.

## ✨ Why Aurelius

- 🎓 **Built on a senior wealth-manager's playbook.** Aurelius doesn't give generic tips. Its reasoning is engineered around the methodology of a **Senior VP of Wealth Management** — risk-adjusted vs. your benchmark, tax-aware, concentration-aware, and obsessively focused on **not getting blindsided by a downturn** the way most people were in 2008.
- 🎯 **Tailored to *your* situation.** Point it at your real holdings, cash flow, and life events (a newborn, a home purchase, RSU vesting) and every recommendation is sized to *your* accounts and goals — built to **maximize your odds of compounding wealth**, not to sell you anything.
- 🌐 **Sees the whole board.** It fuses signals most people never connect: market & macro data, the yield curve and credit spreads, **institutional 13F filings**, the **top-10 most active political traders**, **White House & State Dept policy**, and even what **reputable finance YouTubers** are saying — into one coherent view.
- ✅ **Action-first & digestible.** Each daily email leads with what to *do* today, surfaces **only what changed since yesterday**, and is built to read in **2–3 minutes**.
- 🔒 **100% yours.** No brokerage login. No account. No servers we run. It can't move your money or touch your accounts — it only reads the figures *you* type in. ([details](#-your-data-stays-yours))

---

## 📬 The core idea: a briefing in your inbox

Aurelius runs on a schedule and emails a single **cumulative** briefing that expands itself over time:

| Cadence | When | What you get |
|---|---|---|
| 🗞️ **Daily** | Every weekday | Risk & recession watch, policy/political signals, **clear actions**, one new idea, how you're tracking vs. the market, and what top finance voices are saying — *only what changed*, in 2–3 minutes. |
| 📈 **Weekly** | Start of week | Everything daily **plus** a full **portfolio-optimization** pass: concrete rebalancing and genuinely *new* fund/ETF/hedge ideas, fit to your liquidity, taxes, and goals. |
| 🧭 **Monthly** | First business day | Everything daily **plus** a **life & wealth review**: 529, HSA, emergency-fund floor, insurance, beneficiaries/estate, Roth windows, RSU/ESPP tax timing. |

One cron job delivers all three — Aurelius knows what day it is and includes the right sections automatically.

<details>
<summary><b>📄 See a sample daily briefing (fictional data)</b></summary>

```markdown
# Daily Wealth Briefing — June 28, 2026

## 🧠 Bottom Line
Hold steady — no action to take today. Recession risk is still 0/100, but a
geopolitical flare-up over the weekend is the biggest new risk. Your cash runway
for the home purchase is safe.

## 🚨 Risk & Recession Watch
Recession composite unchanged at 0/100 (Low). New worry: a geopolitical spike could
reverse this week's oil slide — watching Monday's open.

## 🏛️ Policy & Political Signals
- Tariff proposal on imported semiconductors (White House, 6/27) → mild headwind for
  hardware names; no direct hit to your index funds.
- Top-10 traders: Pelosi filed 6/23 (tech calls), no new filings since → no change.

## ✅ Actions To Take
1. Hold — nothing to do today. If markets gap down Monday on the conflict, a small
   tactical hedge (SH) is on the table — not yet.

## 💡 New Idea To Grow Wealth
No new idea today; last week's dividend-growth sleeve (SCHD) still stands.

## 📊 How We're Doing vs. The Market
Core index in line with the S&P; small-cap tilt outperforming; single-stock
concentration a calm 2.4% of invested assets.
```

</details>

---

## 🔒 Your data stays yours

Aurelius is **read-only and local-first** by design:

- 🏦 **No brokerage connection, ever.** It has no login to any account and **cannot buy, sell, or move money**. It only reads the numbers you put in `portfolio.py` — a plain text file on your own machine.
- 🙅 **No account, no signup, no servers.** There is no "Aurelius cloud." You run it on your computer or server. We never see your data because there's no *we* in the loop.
- 🔑 **Your keys, your control.** It talks only to the services *you* configure with *your own* API keys (your AI provider + free public data feeds). The only outbound traffic is your portfolio context going to the **AI provider you choose** (Anthropic or DeepSeek) to write the briefing — exactly like typing it into a chat yourself. Nothing else is uploaded; there is **no telemetry**.
- 🚫 **Secrets never get committed.** `.env` (keys) and `portfolio.py` (your holdings) are git-ignored out of the box, so publishing or forking the repo can't leak them.

> In short: Aurelius personalizes advice from **whatever you feed it** — and nothing more.

---

## 🚀 Quick start

```bash
# 1. Clone
git clone https://github.com/<your-username>/aurelius.git
cd aurelius

# 2. Install (Python 3.10+)
pip install -r requirements.txt

# 3. Add your keys (this file is git-ignored)
cp .env.example .env        # then open .env and fill in at least your AI key

# 4. Add your holdings (this file is git-ignored)
cp portfolio.example.py portfolio.py   # then edit portfolio.py with your real figures

# 5. Run your first briefing — printed to the terminal
python main.py daily
```

Add `--email` once you've set up Gmail (below) to deliver it to your inbox:

```bash
python main.py daily --email
```

That's it. Every section degrades gracefully — if you skip an optional key, Aurelius simply notes that source is unavailable and reasons from the rest.

---

## 🔑 Getting your API keys (most are free)

You only **need one** key — for the AI that writes the briefing. Everything else is optional and unlocks more signal.

| Key | Cost | Needed for | Where to get it |
|---|---|---|---|
| **`ANTHROPIC_API_KEY`** | paid | The AI analyst (default) | [console.anthropic.com](https://console.anthropic.com/settings/keys) → *API Keys* → *Create Key* |
| `DEEPSEEK_API_KEY` | paid (cheaper) | Alternative AI analyst | [platform.deepseek.com](https://platform.deepseek.com/api_keys) → *API keys* (then set `ANALYST_MODEL=deepseek-v4-pro`) |
| `FRED_API_KEY` | **free** | Macro, rates, recession watch | [fred.stlouisfed.org](https://fred.stlouisfed.org/docs/api/api_key.html) → request a key (instant) |
| `YOUTUBE_API_KEY` | **free** | Finance-creator pillar | [Google Cloud Console](https://console.cloud.google.com/) → enable **YouTube Data API v3** → *Credentials* → *Create API key* |
| `GMAIL_USER` + `GMAIL_APP_PASSWORD` | **free** | Emailing the briefing | [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) → create a 16-char **App Password** (requires 2-Step Verification; use this, **not** your login password) |
| `SEC_USER_AGENT` | **free** | 13F filings (just a contact string) | Set it to `your-app your-email@example.com` |

Paste them into `.env`. Pick your AI model with `ANALYST_MODEL` (`claude-opus-4-8` default, or `deepseek-v4-pro`), or per-run with `--model`.

```bash
python main.py models    # list available models and show the active one
```

---

## ⏰ Schedule it (daily/weekly/monthly auto-delivery)

Aurelius is built to run itself from `cron`. A small guard script (`run_briefing.sh`) makes it **reboot-safe** (plain cron silently skips a job if the machine was down) and **idempotent** (one email per day, even with retries):

```cron
# Edit with `crontab -e`. Times are your server's local time.
30 7  * * 1-5  /path/to/aurelius/run_briefing.sh
30 12 * * 1-5  /path/to/aurelius/run_briefing.sh   # catch-up if the box was down at 7:30
@reboot        /path/to/aurelius/run_briefing.sh
```

The weekly and monthly sections appear automatically on the right days — no extra jobs.
(If your Python isn't on the default `PATH`, set `export AURELIUS_PYTHON=/path/to/python`.)

---

## 🧠 It learns what you actually do

Tell Aurelius about trades you made or rules you want it to follow, and it folds them into a durable memory so it never re-pitches something you've already done or breaks one of your rules.

```bash
# Drop a plain-text note in ./actions/ (e.g. "Bought $20k VXUS; never tax-loss-harvest GLD")
python main.py update              # fold new notes into the agent's memory
python main.py update --dry-run    # preview the memory + a suggested portfolio.py edit
```

It can even **propose** precise edits to your `portfolio.py` from your notes — shown as a diff for your approval, never applied silently.

---

## 🔭 What Aurelius watches

<div align="center">

| Pillar | Source | Pillar | Source |
|---|---|---|---|
| Benchmarks & watchlist | yfinance | Recession watch (0–100) | FRED composite |
| Commodities & the dollar | yfinance | Rates, credit spreads, MOVE | FRED |
| Macro (CPI/PCE/jobs/GDP) | FRED | Volatility & sentiment | VIX/MOVE + CNN F&G |
| Sector rotation | yfinance | Global indices | yfinance |
| Institutional 13F moves | SEC EDGAR | **Top-10 political traders** | Capitol Trades → House Clerk |
| **Policy & government** | White House / State Dept | Finance creators | YouTube |
| Single-stock concentration | yfinance + your portfolio | Market news | RSS |

</div>

Prefer to explore on the command line? Every pillar has its own command:

```bash
python main.py portfolio     # holdings, liquidity runway, concentration
python main.py macro         # FRED macro / rates / housing dashboard
python main.py sectors       # sector-rotation heatmap
python main.py poltrades     # top-10 political traders + detailed filings
python main.py policy        # White House / State Dept / policy news
python main.py creators      # latest finance-creator videos
python main.py congress      # House Clerk disclosures
python main.py --help        # full list
```

---

## 🛠️ Customize it

Everything is plain Python config in `config.py`:

- **Watchlists & opportunity set** — the tickers and candidate funds it tracks and can suggest.
- **`CONCENTRATION_TICKER`** — your employer/concentration stock (default `AAPL`).
- **`TOP_POLITICAL_TRADERS`** — the 10 politicians whose filings to focus on.
- **`YOUTUBE_CHANNELS`** — the finance creators to follow.
- **`FRED_SERIES`** — the macro indicators on the dashboard.
- **Tone & sections** — the analyst's persona and output live in `agent/prompts.py`.

---

## 🧩 Architecture

```
config.py            # all configuration (keys via env, tickers, sources)
portfolio.py         # YOUR holdings + life events (git-ignored; from portfolio.example.py)
gather.py            # orchestrator: builds the full data bundle (graceful per-pillar)
data_sources/        # market, macro, sentiment, congress, politics, youtube, news, 13F
analysis/signals.py  # deterministic risk/opportunity flags + recession watch
agent/               # prompts + the provider-aware AI analyst (Claude / DeepSeek)
delivery/email.py    # markdown → HTML → Gmail SMTP
evolve.py            # self-evolution: learn from ./actions notes
main.py              # CLI entry point
run_briefing.sh      # reboot-safe, idempotent cron runner
```

Each data source fails independently — one outage never aborts your briefing.

---

## 🤝 Contributing

Issues and PRs are welcome — new data sources, better signals, more creators, additional delivery channels (Slack/Telegram), or prompt improvements. Please don't commit personal data or keys (the `.gitignore` is set up to help).

---

## ⚠️ Disclaimer

Aurelius is **educational decision-support, not financial advice.** It is not a licensed fiduciary, broker, or CPA, and nothing it outputs is a recommendation to buy or sell any security. 13F and congressional filings are **lagging disclosures**, not signals to copy. Markets carry risk; you can lose money. Always do your own due diligence and confirm irreversible tax or estate moves with a qualified professional. You are solely responsible for your decisions.

## 📄 License

[MIT](LICENSE) — free to use, modify, and share.

<div align="center">
<br/>
<i>Build wealth on a steady upward path — and never get blindsided.</i>
</div>
