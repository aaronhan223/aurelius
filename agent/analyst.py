"""LLM synthesis layer: combines market/13F/news data into a briefing.

Provider-aware. The Anthropic path uses Claude's adaptive thinking, effort, and
prompt caching; the DeepSeek path uses its OpenAI-compatible Chat Completions
endpoint (server-side context caching, no thinking/effort knobs). The active
provider is decided by cfg.provider (derived from the configured model name).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Iterator

from config import AgentConfig
from .prompts import (
    ANALYST_SYSTEM_PROMPT,
    EXECUTIVE_SYSTEM_PROMPT,
    EXECUTIVE_TEMPLATE,
    MEMORY_SYSTEM_PROMPT,
    MEMORY_TEMPLATE,
    PORTFOLIO_DIFF_SYSTEM_PROMPT,
    PORTFOLIO_DIFF_TEMPLATE,
    USER_TEMPLATE,
)

_MAX_TOKENS = 16000          # Anthropic output budget
_DEEPSEEK_MAX_TOKENS = 8000  # DeepSeek's typical max completion length


def _cadence_block(cadence: dict | None) -> str:
    """Explicit instructions telling the model which cadence sections to include."""
    c = cadence or {}
    date = c.get("date", "today")
    weekday = c.get("weekday", "")
    is_weekly = bool(c.get("is_weekly"))
    is_monthly = bool(c.get("is_monthly"))
    lines = [f"Date: {date} ({weekday}). This is ONE cumulative email."]
    if is_weekly:
        lines.append("WEEKLY day: YES → INCLUDE the '## 📈 Weekly Portfolio Optimization' section.")
    else:
        lines.append("WEEKLY day: no → OMIT the weekly optimization section entirely.")
    if is_monthly:
        lines.append("MONTHLY day: YES → INCLUDE the '## 🧭 Monthly Planning & Wealth Review' section.")
    else:
        lines.append("MONTHLY day: no → OMIT the monthly planning section entirely.")
    lines.append("Always include the DAILY core sections regardless.")
    return "\n".join(lines)


def _strip_code_fences(text: str) -> str:
    """Drop a leading/trailing ```...``` fence if the model wrapped its output.

    The portfolio-proposal prompt asks for raw source with no fences, but models
    occasionally add them anyway; stripping keeps the saved file runnable.
    """
    s = text.strip()
    if not s.startswith("```"):
        return text
    lines = s.splitlines()
    # Drop the opening fence (``` or ```python) and a matching closing fence.
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines)


class InvestmentAnalyst:
    def __init__(self, cfg: AgentConfig):
        if not cfg.has_api_key:
            need = "DEEPSEEK_API_KEY" if cfg.provider == "deepseek" else "ANTHROPIC_API_KEY"
            raise ValueError(f"{need} is not set — the analyst cannot run with model "
                             f"'{cfg.model}' ({cfg.provider}).")
        self.cfg = cfg
        self.provider = cfg.provider
        self.model = cfg.resolved_model
        if self.provider == "deepseek":
            try:
                from openai import OpenAI
            except ImportError as exc:  # pragma: no cover - import guard
                raise ImportError(
                    "The DeepSeek provider needs the OpenAI SDK. Install it with "
                    "`pip install openai` (it is optional and only used for DeepSeek)."
                ) from exc
            self.client = OpenAI(api_key=cfg.deepseek_api_key, base_url=cfg.deepseek_base_url)
        else:
            import anthropic
            self.client = anthropic.Anthropic(api_key=cfg.api_key)

    def _build_user_message(
        self,
        market: dict | None,
        investors: dict | None,
        news: dict | None,
        focus: str | None,
    ) -> str:
        def dump(obj) -> str:
            return json.dumps(obj, indent=2, default=str) if obj else "(no data provided)"

        focus_clause = f"FOCUS REQUEST FROM USER: {focus}\n" if focus else ""
        return USER_TEMPLATE.format(
            as_of=datetime.now(timezone.utc).isoformat(),
            market_json=dump(market),
            investors_json=dump(investors),
            news_json=dump(news),
            focus_clause=focus_clause,
        )

    def _anthropic_kwargs(self, user_message: str, system_prompt: str) -> dict:
        return dict(
            model=self.model,
            max_tokens=_MAX_TOKENS,
            thinking={"type": "adaptive"},
            output_config={"effort": self.cfg.effort},
            # Stable, large instructions cached across requests; data stays uncached.
            system=[
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[{"role": "user", "content": user_message}],
        )

    # ----------------------------------------------------------------- #
    # Provider-agnostic completion dispatch.
    # ----------------------------------------------------------------- #
    def _complete(self, user_message: str, system_prompt: str) -> str:
        """Return the full briefing text from whichever provider is active."""
        if self.provider == "deepseek":
            resp = self.client.chat.completions.create(
                model=self.model,
                max_tokens=_DEEPSEEK_MAX_TOKENS,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
            )
            return resp.choices[0].message.content or ""
        with self.client.messages.stream(**self._anthropic_kwargs(user_message, system_prompt)) as stream:
            final = stream.get_final_message()
        return "".join(b.text for b in final.content if b.type == "text")

    def _stream(self, user_message: str, system_prompt: str) -> Iterator[str]:
        """Yield briefing text chunks from whichever provider is active."""
        if self.provider == "deepseek":
            stream = self.client.chat.completions.create(
                model=self.model,
                max_tokens=_DEEPSEEK_MAX_TOKENS,
                stream=True,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
            )
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if getattr(delta, "content", None):
                    yield delta.content
            return
        with self.client.messages.stream(**self._anthropic_kwargs(user_message, system_prompt)) as stream:
            for text in stream.text_stream:
                yield text

    # ----------------------------------------------------------------- #
    # Executive (personalized household) briefing over the full bundle.
    # ----------------------------------------------------------------- #
    def _build_executive_message(self, bundle: dict, focus: str | None) -> str:
        def dump(obj) -> str:
            return json.dumps(obj, indent=2, default=str) if obj else "(no data provided)"

        # Executive briefing is dated in the household's US/Eastern day so the
        # title and cadence agree even for evening runs (UTC would roll to tomorrow).
        try:
            from zoneinfo import ZoneInfo
            now = datetime.now(ZoneInfo("America/New_York"))
        except Exception:
            now = datetime.now(timezone.utc)
        focus_clause = f"FOCUS REQUEST FROM USER: {focus}\n" if focus else ""
        agent_memory = bundle.get("agent_memory") or "(no curated memory yet — run `python main.py update`)"
        recent_actions = bundle.get("recent_actions") or "(no action logs yet)"
        prev = bundle.get("previous_briefing") or ""
        prev_date = bundle.get("previous_briefing_date") or ""
        previous_briefing = (
            f"(dated {prev_date})\n{prev}" if prev
            else "(no prior briefing on file — write the full daily briefing this once)"
        )
        return EXECUTIVE_TEMPLATE.format(
            as_of=now.isoformat(),
            cadence_block=_cadence_block(bundle.get("cadence")),
            previous_briefing=previous_briefing,
            agent_memory=agent_memory,
            recent_actions=recent_actions,
            portfolio_json=dump(bundle.get("portfolio")),
            recession_json=dump(bundle.get("recession_watch")),
            signals_json=dump(bundle.get("signals")),
            opportunity_json=dump(bundle.get("opportunity_set")),
            apple_json=dump(bundle.get("apple")),
            market_json=dump(bundle.get("market")),
            commodities_json=dump(bundle.get("commodities")),
            macro_json=dump({"rates_macro": bundle.get("macro"), "rate_proxies": bundle.get("rates")}),
            sentiment_json=dump({"vix_move": bundle.get("volatility"), "fear_greed": bundle.get("sentiment")}),
            sectors_json=dump(bundle.get("sectors")),
            global_json=dump(bundle.get("global")),
            investors_json=dump(bundle.get("institutions")),
            congress_json=dump(bundle.get("congress")),
            political_trades_json=dump(bundle.get("political_trades")),
            policy_json=dump(bundle.get("policy")),
            youtube_json=dump(bundle.get("youtube")),
            news_json=dump(bundle.get("news")),
            focus_clause=focus_clause,
        )

    def executive_briefing(self, bundle: dict, focus: str | None = None) -> str:
        """Generate the personalized daily executive briefing (full markdown)."""
        msg = self._build_executive_message(bundle, focus)
        return self._complete(msg, EXECUTIVE_SYSTEM_PROMPT)

    def executive_briefing_stream(self, bundle: dict, focus: str | None = None) -> Iterator[str]:
        """Stream the personalized daily executive briefing as text chunks."""
        msg = self._build_executive_message(bundle, focus)
        yield from self._stream(msg, EXECUTIVE_SYSTEM_PROMPT)

    # ----------------------------------------------------------------- #
    # Self-evolution: fold the household's action logs into curated memory.
    # ----------------------------------------------------------------- #
    def evolve_memory(self, current_memory: str, actions_text: str) -> str:
        """Merge new action logs into the agent's persistent memory document."""
        msg = MEMORY_TEMPLATE.format(
            current_memory=current_memory.strip() or "(empty — this is the first update)",
            actions_text=actions_text.strip() or "(none)",
        )
        return self._complete(msg, MEMORY_SYSTEM_PROMPT)

    def propose_portfolio(self, portfolio_source: str, actions_text: str, current_memory: str) -> str:
        """Return a full proposed portfolio.py reflecting the action logs.

        Returns the complete updated source (fences stripped). The caller diffs
        it against the current file locally and shows it for human approval — it
        is never auto-applied here.
        """
        msg = PORTFOLIO_DIFF_TEMPLATE.format(
            portfolio_source=portfolio_source,
            actions_text=actions_text.strip() or "(none)",
            current_memory=current_memory.strip() or "(none)",
        )
        return _strip_code_fences(self._complete(msg, PORTFOLIO_DIFF_SYSTEM_PROMPT))

    def analyze(
        self,
        market: dict | None = None,
        investors: dict | None = None,
        news: dict | None = None,
        focus: str | None = None,
    ) -> str:
        """Run the briefing and return the full markdown text."""
        user_message = self._build_user_message(market, investors, news, focus)
        return self._complete(user_message, ANALYST_SYSTEM_PROMPT)

    def analyze_stream(
        self,
        market: dict | None = None,
        investors: dict | None = None,
        news: dict | None = None,
        focus: str | None = None,
    ) -> Iterator[str]:
        """Yield markdown text chunks as they stream (for live UI rendering)."""
        user_message = self._build_user_message(market, investors, news, focus)
        yield from self._stream(user_message, ANALYST_SYSTEM_PROMPT)
