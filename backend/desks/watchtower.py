"""Observables agent: deterministic price rules + qualitative LLM checks.

Raw OHLCV candles never enter an LLM prompt.
"""

from __future__ import annotations

import time
from datetime import date

from backend.desks.prompts import load_desk_prompt
from backend.llm import complete_json, current_execution, merge_execution
from backend.market_data import evaluate_price_rule, get_price_history, prefetch_price_histories
from backend.models import ExecutionMeta, Observable, QualitativeCheck, Thesis, WatchtowerReport
from backend.storage import list_source_files, load_source_text


def _source_digest(thesis: Thesis) -> str:
    parts = [f"{source.date} {source.title}: {source.summary}" for source in thesis.sources]
    for filename in list_source_files(thesis.slug):
        try:
            text = load_source_text(thesis.slug, filename)
        except Exception:  # noqa: BLE001 — missing source files must not crash the Observables agent
            continue
        parts.append(text[:1200])
    return "\n".join(parts) if parts else "No ingested sources."


def _mock_qualitative(thesis: Thesis, observable: Observable) -> dict:
    blob = f"{observable.description} {observable.evidence} {_source_digest(thesis)}".lower()
    if observable.status == "broken":
        return {
            "status": "broken",
            "evidence": observable.evidence or "Latest sources confirm the qualitative invalidation.",
        }
    weakening_hints = ("flatten", "weakening", "guide-down", "guide down", "slowing", "cut capex", "digest")
    if observable.status == "weakening" or any(hint in blob for hint in weakening_hints):
        if thesis.slug == "ai-power-bottleneck" and "capex" in observable.description.lower():
            return {
                "status": "weakening",
                "evidence": (
                    "Latest ingested sources still show one hyperscaler flattening capex language. "
                    "Confirmation is weakening, not yet broken."
                ),
            }
        if any(hint in blob for hint in weakening_hints):
            return {
                "status": "weakening",
                "evidence": "Latest sources soften the confirmation without a clean break.",
            }
    return {
        "status": "holding",
        "evidence": observable.evidence or "Latest ingested sources do not contradict the qualitative observable.",
    }


def _evaluate_qualitative(thesis: Thesis, observable: Observable) -> tuple[Observable, ExecutionMeta]:
    mock = _mock_qualitative(thesis, observable)
    result = complete_json(
        purpose="watchtower.qualitative",
        system_prompt=load_desk_prompt("watchtower.md", "Qualitative"),
        user_prompt=(
            f"THESIS: {thesis.slug}\n"
            f"OBSERVABLE: {observable.model_dump_json()}\n"
            f"SOURCES:\n{_source_digest(thesis)}"
        ),
        response_model=QualitativeCheck,
        mock_override=mock,
    )
    payload = result.data
    check = payload if isinstance(payload, QualitativeCheck) else QualitativeCheck.model_validate(payload)
    updated = observable.model_copy(
        update={
            "status": check.status,
            "evidence": check.evidence,
            "last_checked": date.today().isoformat(),
        }
    )
    return updated, result.execution


def interrogate_thesis(thesis: Thesis, *, qualitative: bool = True) -> WatchtowerReport:
    started = time.perf_counter()
    updated: list[Observable] = []
    executions: list[ExecutionMeta] = []
    history_cache: dict[str, object] = {}
    price_tickers = [
        (observable.ticker or "").upper()
        for observable in thesis.observables
        if observable.rule_type == "price_rule" and observable.ticker
    ]
    prefetch_price_histories(price_tickers)
    for observable in thesis.observables:
        if observable.rule_type == "price_rule":
            ticker = (observable.ticker or "").upper()
            history = None
            if ticker:
                if ticker not in history_cache:
                    history_cache[ticker] = get_price_history(ticker)
                history = history_cache[ticker]
            updated.append(evaluate_price_rule(observable, history))  # type: ignore[arg-type]
        elif qualitative:
            checked, execution = _evaluate_qualitative(thesis, observable)
            updated.append(checked)
            executions.append(execution)
        else:
            updated.append(observable)

    broken = [
        item
        for item in updated
        if item.kind == "invalidation" and item.status == "broken"
    ]
    alert = bool(broken)
    summary = ""
    if broken:
        summary = "CIO Alert: " + "; ".join(item.description for item in broken)
    latency_ms = int((time.perf_counter() - started) * 1000)
    return WatchtowerReport(
        thesis_slug=thesis.slug,
        observables=updated,
        alert=alert,
        alert_summary=summary,
        execution=merge_execution(executions, latency_ms) if executions else current_execution(latency_ms),
    )
