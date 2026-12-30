import { useEffect, useState } from "react";
import { getRoutineHistory, getRoutines, runRoutine, updateRoutine } from "../api";
import { AgentCallButton } from "../components/AgentCallButton";
import type { Routine, RoutineInterval, RoutineRun } from "../types";
import { displayObservablesCopy, displayRoutineKind } from "../format";
import { btnOutline } from "../ui";

const INTERVALS: RoutineInterval[] = ["15m", "1h", "6h", "daily"];

export function RoutinesView() {
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [history, setHistory] = useState<RoutineRun[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const [nextRoutines, nextHistory] = await Promise.all([getRoutines(), getRoutineHistory()]);
    setRoutines(nextRoutines);
    setHistory(nextHistory);
  }

  useEffect(() => {
    refresh().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Failed to load routines");
    });
  }, []);

  async function toggle(routine: Routine) {
    setBusyId(routine.id);
    setError(null);
    try {
      await updateRoutine(routine.id, { enabled: !routine.enabled, interval: null });
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update routine");
    } finally {
      setBusyId(null);
    }
  }

  async function changeInterval(routine: Routine, interval: RoutineInterval) {
    setBusyId(routine.id);
    setError(null);
    try {
      await updateRoutine(routine.id, { enabled: null, interval });
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to update interval");
    } finally {
      setBusyId(null);
    }
  }

  async function runNow(routine: Routine) {
    setBusyId(routine.id);
    setError(null);
    try {
      await runRoutine(routine.id);
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Routine run failed");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="px-6 py-6">
      <h2 className="text-2xl font-semibold tracking-tight">Routines</h2>
      <p className="mt-1 text-sm text-muted">
        Scheduled Observables agent checks. Price rules use Python and yfinance only.
      </p>
      {error ? <p className="mt-3 text-sm text-crimson">{error}</p> : null}

      <div className="mt-5 space-y-3">
        {routines.map((routine) => (
          <article key={routine.id} className="border border-line bg-surface p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-lg">{displayObservablesCopy(routine.name)}</h3>
                <p className="mono mt-1 text-xs text-muted">{displayRoutineKind(routine.kind)}</p>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={routine.enabled}
                  disabled={busyId === routine.id}
                  onChange={() => {
                    void toggle(routine);
                  }}
                />
                {routine.enabled ? "Enabled" : "Disabled"}
              </label>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <label className="text-sm">
                Interval
                <select
                  className="mono ml-2 h-9 rounded-md border border-line bg-surface px-3 text-sm shadow-xs"
                  value={routine.interval}
                  disabled={busyId === routine.id}
                  onChange={(event) => {
                    void changeInterval(routine, event.target.value as RoutineInterval);
                  }}
                >
                  {INTERVALS.map((interval) => (
                    <option key={interval} value={interval}>
                      {interval === "daily" ? "Daily" : interval}
                    </option>
                  ))}
                </select>
              </label>
              <AgentCallButton
                hint="Use the Observables agent to run this check."
                className={btnOutline}
                disabled={busyId === routine.id}
                onClick={() => {
                  void runNow(routine);
                }}
              >
                Run Now
              </AgentCallButton>
              <p className="mono text-xs text-muted">
                Last run {routine.last_run_at ?? "never"}
                {routine.last_status ? ` · ${routine.last_status}` : ""}
              </p>
            </div>
          </article>
        ))}
      </div>

      <h3 className="mt-8 text-lg">Run History</h3>
      <div className="mt-3 divide-y divide-line border border-line">
        {history.map((run) => (
          <article key={run.id} className="bg-surface px-4 py-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="text-sm">
                {displayObservablesCopy(run.routine_name)}{" "}
                <span className={run.status === "ok" ? "text-forest" : "text-crimson"}>{run.status}</span>
              </p>
              <p className="mono text-[11px] text-muted">{run.finished_at}</p>
            </div>
            <p className="mt-1 text-sm">{displayObservablesCopy(run.summary)}</p>
            <p className="mono mt-1 text-xs text-muted">
              Checked {run.theses_checked.join(", ") || "none"}
            </p>
            {run.changes.length > 0 ? (
              <ul className="mt-2 space-y-1 text-xs text-muted">
                {run.changes.map((change) => (
                  <li key={`${run.id}-${change.observable_id}`}>
                    {change.thesis_slug}: {change.description} ({change.previous_status} → {change.new_status})
                  </li>
                ))}
              </ul>
            ) : null}
            {run.error ? <p className="mt-2 text-xs text-crimson">{run.error}</p> : null}
          </article>
        ))}
        {history.length === 0 ? <p className="bg-surface px-4 py-6 text-sm text-muted">No routine runs yet.</p> : null}
      </div>
    </div>
  );
}
