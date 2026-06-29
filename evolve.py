"""Self-evolution engine: fold the actions we take into the agent's memory.

The household drops plain-text logs of real actions (trades, corrections, rules,
feedback on the briefings) into the `actions/` folder. `run_update()` reads any
not-yet-processed action files, hands them to the analyst LLM together with the
current curated memory, and writes back an updated `state/agent_memory.md`.

That memory document is the agent's evolving "brain":
  • Standing Rules & Corrections the daily briefing must always honor.
  • a Portfolio Changes Ledger of what we've already done (so the briefing
    never re-recommends an action we've taken as if it were new), and
  • Open Intents / Watch-fors (conditional triggers to monitor over time).

The daily briefing loads this memory (see gather.py) so each run is aware of the
latest changes. Processing is incremental: only new action files are folded in,
tracked in `state/processed.json`. Pass reprocess_all=True to rebuild from
scratch.
"""
from __future__ import annotations

import difflib
import json
import os
from datetime import datetime, timezone

ACTIONS_DIR = "actions"
STATE_DIR = "state"
MEMORY_PATH = os.path.join(STATE_DIR, "agent_memory.md")
PROCESSED_PATH = os.path.join(STATE_DIR, "processed.json")
PORTFOLIO_PATH = "portfolio.py"
PROPOSAL_PATH = os.path.join(STATE_DIR, "portfolio_proposed.py")

_ACTION_EXTS = (".txt", ".md")


# --------------------------------------------------------------------------- #
# Filesystem helpers
# --------------------------------------------------------------------------- #
def load_action_files(actions_dir: str = ACTIONS_DIR) -> list[dict]:
    """Every action log in the folder, sorted by filename (chronological)."""
    if not os.path.isdir(actions_dir):
        return []
    out: list[dict] = []
    for name in sorted(os.listdir(actions_dir)):
        if not name.lower().endswith(_ACTION_EXTS):
            continue
        path = os.path.join(actions_dir, name)
        try:
            with open(path, encoding="utf-8") as fh:
                out.append({"name": name, "content": fh.read()})
        except OSError:
            continue
    return out


def load_memory(memory_path: str = MEMORY_PATH) -> str:
    """Current curated agent memory (empty string if none yet)."""
    try:
        with open(memory_path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def _load_processed(processed_path: str = PROCESSED_PATH) -> list[str]:
    try:
        with open(processed_path, encoding="utf-8") as fh:
            return list(json.load(fh).get("processed", []))
    except (OSError, ValueError):
        return []


def _save_processed(names: list[str], processed_path: str = PROCESSED_PATH) -> None:
    os.makedirs(os.path.dirname(processed_path), exist_ok=True)
    payload = {"processed": sorted(set(names)), "updated": datetime.now(timezone.utc).isoformat()}
    with open(processed_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)


def _write_memory(text: str, memory_path: str = MEMORY_PATH) -> None:
    os.makedirs(os.path.dirname(memory_path), exist_ok=True)
    with open(memory_path, "w", encoding="utf-8") as fh:
        fh.write(text)


def load_portfolio_source(path: str = PORTFOLIO_PATH) -> str:
    """Current portfolio.py source (empty string if missing)."""
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return ""


def _write_text(text: str, path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def _portfolio_diff(current: str, proposed: str) -> str:
    """Unified diff (locally computed, so always valid) current → proposed."""
    return "".join(
        difflib.unified_diff(
            current.splitlines(keepends=True),
            proposed.splitlines(keepends=True),
            fromfile="portfolio.py (current)",
            tofile="portfolio.py (proposed)",
        )
    )


def recent_actions_text(actions_dir: str = ACTIONS_DIR, limit: int = 2) -> str:
    """Raw text of the most recent action log(s), for the daily prompt.

    Gives the briefing the verbatim latest actions in addition to the curated
    memory, so freshly-dropped files inform the next run even before `update`.
    """
    files = load_action_files(actions_dir)
    if not files:
        return ""
    chosen = files[-limit:]
    return "\n\n".join(f"----- {f['name']} -----\n{f['content']}" for f in chosen)


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def run_update(
    cfg,
    *,
    reprocess_all: bool = False,
    dry_run: bool = False,
    propose_portfolio: bool = True,
    apply_portfolio: bool = False,
    log=lambda m: None,
) -> dict:
    """Fold new action files into the curated memory via the analyst LLM.

    Also (when propose_portfolio) asks the analyst for an updated portfolio.py
    reflecting the same action logs, computes the diff locally, and saves the
    proposal to state/portfolio_proposed.py for human review. The live
    portfolio.py is overwritten ONLY when apply_portfolio is True (never on a
    dry_run).

    Returns a result dict: {status, processed_now, already_processed, total,
    memory, memory_path, dry_run, portfolio}. status is one of: "no_actions",
    "nothing_new", "updated". result["portfolio"] is a dict with its own
    "status": "skipped" | "no_portfolio" | "no_change" | "proposed".
    """
    files = load_action_files()
    if not files:
        return {"status": "no_actions", "processed_now": [], "total": 0}

    processed = [] if reprocess_all else _load_processed()
    pending = [f for f in files if f["name"] not in processed]
    if not pending:
        return {
            "status": "nothing_new",
            "processed_now": [],
            "already_processed": processed,
            "total": len(files),
        }

    current_memory = "" if reprocess_all else load_memory()

    # Build the action text to fold in: all files on a rebuild, else just new.
    to_fold = files if reprocess_all else pending
    actions_text = "\n\n".join(
        f"===== ACTION LOG: {f['name']} =====\n{f['content']}" for f in to_fold
    )
    log(f"Folding {len(to_fold)} action file(s) into memory via "
        f"{cfg.resolved_model} ({cfg.provider})…")

    from agent.analyst import InvestmentAnalyst
    analyst = InvestmentAnalyst(cfg)
    new_memory = analyst.evolve_memory(current_memory, actions_text)

    stamp = f"<!-- agent memory · updated {datetime.now():%Y-%m-%d %H:%M} · "\
            f"folded {len(to_fold)} action file(s) -->\n"
    new_memory = stamp + new_memory.strip() + "\n"

    # Suggest concrete portfolio.py edits from the same logs (proposal only).
    portfolio = {"status": "skipped"}
    if propose_portfolio:
        current_src = load_portfolio_source()
        if not current_src.strip():
            portfolio = {"status": "no_portfolio", "portfolio_path": PORTFOLIO_PATH}
        else:
            log("Proposing portfolio.py edits from the same action log(s)…")
            proposed_src = analyst.propose_portfolio(current_src, actions_text, new_memory)
            proposed_src = proposed_src.rstrip("\n") + "\n"
            diff = _portfolio_diff(current_src, proposed_src)
            if not diff.strip():
                portfolio = {"status": "no_change", "portfolio_path": PORTFOLIO_PATH}
            else:
                portfolio = {
                    "status": "proposed",
                    "diff": diff,
                    "proposed_source": proposed_src,
                    "proposal_path": PROPOSAL_PATH,
                    "portfolio_path": PORTFOLIO_PATH,
                    "applied": False,
                }

    result = {
        "status": "updated",
        "processed_now": [f["name"] for f in pending],
        "total": len(files),
        "memory": new_memory,
        "memory_path": MEMORY_PATH,
        "dry_run": dry_run,
        "portfolio": portfolio,
    }
    if dry_run:
        return result

    _write_memory(new_memory)
    all_processed = sorted({*processed, *[f["name"] for f in files]})
    _save_processed(all_processed)

    if portfolio.get("status") == "proposed":
        _write_text(portfolio["proposed_source"], PROPOSAL_PATH)
        if apply_portfolio:
            _write_text(portfolio["proposed_source"], PORTFOLIO_PATH)
            portfolio["applied"] = True
    return result
