"""Scheduled Observables agent routines and run history."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.models import Routine, RoutineRun, RoutineUpdate
from backend.scheduler import run_routine
from backend.storage import StorageError, list_routine_history, list_routines, load_routine, save_routine

router = APIRouter(prefix="/api/routines", tags=["routines"])


@router.get("", response_model=list[Routine])
def get_routines() -> list[Routine]:
    return list_routines()


@router.get("/history", response_model=list[RoutineRun])
def get_routine_history() -> list[RoutineRun]:
    return list_routine_history()


@router.put("/{routine_id}", response_model=Routine)
def put_routine(routine_id: str, payload: RoutineUpdate) -> Routine:
    try:
        routine = load_routine(routine_id)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    updates: dict[str, object] = {}
    if payload.enabled is not None:
        updates["enabled"] = payload.enabled
    if payload.interval is not None:
        updates["interval"] = payload.interval
    return save_routine(routine.model_copy(update=updates))


@router.post("/{routine_id}/run", response_model=RoutineRun)
def post_run_routine(routine_id: str) -> RoutineRun:
    try:
        load_routine(routine_id)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return run_routine(routine_id)
