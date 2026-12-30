"""Local Observables agent scheduler. Price routines never call an LLM."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone

from backend.desks.watchtower import interrogate_thesis
from backend.models import (
    ChangelogEntry,
    ObservableChange,
    Routine,
    RoutineRun,
    Thesis,
)
from backend.storage import (
    append_changelog,
    append_routine_run,
    list_routines,
    list_theses,
    load_routine,
    save_artifact_text,
    save_thesis,
)

INTERVAL_SECONDS: dict[str, int] = {
    "15m": 15 * 60,
    "1h": 60 * 60,
    "6h": 6 * 60 * 60,
    "daily": 24 * 60 * 60,
}

_ACTIVE_STATUSES = {"candidate", "watching", "active"}
_loop_task: asyncio.Task[None] | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _now_iso() -> str:
    return _now().isoformat().replace("+00:00", "Z")


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def routine_is_due(routine: Routine, now: datetime | None = None) -> bool:
    if not routine.enabled:
        return False
    last = _parse_ts(routine.last_run_at)
    if last is None:
        return True
    current = now or _now()
    elapsed = (current - last).total_seconds()
    return elapsed >= INTERVAL_SECONDS[routine.interval]


def _active_theses() -> list[Thesis]:
    return [thesis for thesis in list_theses() if thesis.status in _ACTIVE_STATUSES]


def _apply_watchtower(thesis: Thesis, *, qualitative: bool) -> tuple[Thesis, list[ObservableChange]]:
    before = {item.id: item.status for item in thesis.observables}
    report = interrogate_thesis(thesis, qualitative=qualitative)
    now = _now_iso()
    updated = thesis.model_copy(update={"observables": report.observables, "updated_at": now})
    save_thesis(updated)
    save_artifact_text(thesis.slug, "watchtower_report.json", report.model_dump_json(indent=2) + "\n")
    changes: list[ObservableChange] = []
    for observable in report.observables:
        previous = before.get(observable.id, observable.status)
        if previous != observable.status:
            changes.append(
                ObservableChange(
                    thesis_slug=thesis.slug,
                    observable_id=observable.id,
                    description=observable.description,
                    previous_status=previous,
                    new_status=observable.status,
                )
            )
    action = "invalidation_broken" if report.alert else "watchtower_run"
    summary = report.alert_summary or (
        f"Scheduled Observables agent checked {len(report.observables)} observables on {thesis.slug}."
    )
    append_changelog(
        thesis.slug,
        ChangelogEntry(ts=now, actor="watchtower", action=action, summary=summary),
    )
    return updated, changes


def run_routine(routine_id: str) -> RoutineRun:
    routine = load_routine(routine_id)
    started = _now_iso()
    theses_checked: list[str] = []
    changes: list[ObservableChange] = []
    error: str | None = None
    status: str = "ok"
    try:
        qualitative = routine.kind == "full_watchtower"
        for thesis in _active_theses():
            _updated, thesis_changes = _apply_watchtower(thesis, qualitative=qualitative)
            theses_checked.append(thesis.slug)
            changes.extend(thesis_changes)
    except Exception as exc:  # noqa: BLE001 — scheduler must record failures, not crash the API
        status = "error"
        error = str(exc)

    finished = _now_iso()
    if status == "ok":
        change_note = (
            f"{len(changes)} observable status change(s)"
            if changes
            else "no observable status changes"
        )
        summary = f"{routine.name} checked {len(theses_checked)} theses; {change_note}."
    else:
        summary = f"{routine.name} failed: {error}"

    run = RoutineRun(
        id=f"run-{uuid.uuid4().hex[:12]}",
        routine_id=routine.id,
        routine_name=routine.name,
        started_at=started,
        finished_at=finished,
        status=status,  # type: ignore[arg-type]
        theses_checked=theses_checked,
        changes=changes,
        error=error,
        summary=summary,
    )
    return append_routine_run(run)


def tick_due_routines() -> list[RoutineRun]:
    ran: list[RoutineRun] = []
    for routine in list_routines():
        if routine_is_due(routine):
            ran.append(run_routine(routine.id))
    return ran


async def scheduler_loop(poll_seconds: float = 20.0) -> None:
    while True:
        try:
            await asyncio.to_thread(tick_due_routines)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — keep the loop alive across transient errors
            pass
        await asyncio.sleep(poll_seconds)


def start_scheduler() -> asyncio.Task[None]:
    global _loop_task
    if _loop_task is None or _loop_task.done():
        _loop_task = asyncio.create_task(scheduler_loop())
    return _loop_task


async def stop_scheduler() -> None:
    global _loop_task
    if _loop_task is None:
        return
    _loop_task.cancel()
    try:
        await _loop_task
    except asyncio.CancelledError:
        pass
    _loop_task = None
