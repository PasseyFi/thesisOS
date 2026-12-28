import { formatPlainPct } from "../format";
import type { CioAlert, TagExposure } from "../types";
import { AllocationPie } from "./AllocationPie";

interface AllocationStripProps {
  cashPct: number;
  exposures: TagExposure[];
  alerts: CioAlert[];
}

function deltaClass(delta: number): string {
  if (delta > 0) return "text-forest";
  if (delta < 0) return "text-crimson";
  return "text-muted";
}

function formatDelta(delta: number): string {
  const sign = delta > 0 ? "+" : "";
  return `${sign}${formatPlainPct(delta)}`;
}

export function AllocationStrip({ cashPct, exposures, alerts }: AllocationStripProps) {
  const firstAlert = alerts[0];
  const scale = Math.max(100, ...exposures.map((row) => row.allocation_pct), 0);

  return (
    <section className="mt-4 rounded-xl bg-surface px-4 py-4 ring-1 ring-ink/10">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs uppercase tracking-[0.16em] text-muted">Active book</p>
          <h2 className="text-2xl font-semibold tracking-tight">Allocation by tag</h2>
        </div>
        <div className="flex items-center gap-3">
          <p className="mono text-sm">
            Cash <span className="text-slate">{formatPlainPct(cashPct)}</span>
          </p>
          {firstAlert ? (
            <p className="rounded-md bg-crimson/10 px-2 py-1 text-xs text-crimson">
              Invalidation broken · {firstAlert.thesis_title}
            </p>
          ) : (
            <p className="rounded-md bg-hover px-2 py-1 text-xs text-muted">No broken invalidations</p>
          )}
        </div>
      </div>
      {exposures.length === 0 ? (
        <p className="text-sm text-muted">No sized tag exposure in the open book.</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-[minmax(0,16rem)_minmax(0,1fr)] md:items-center">
          <AllocationPie
            slices={exposures.map((row) => ({ name: row.tag, value: row.allocation_pct }))}
            emptyLabel="No sized tag exposure in the open book."
          />
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="py-1 pr-3 font-medium">Tag</th>
                <th className="py-1 pr-3 font-medium">Allocation</th>
                <th className="py-1 pr-3 font-medium">Delta</th>
                <th className="py-1 font-medium"> </th>
              </tr>
            </thead>
            <tbody>
              {exposures.map((row) => (
                <tr key={row.tag} className="border-t border-line">
                  <td className="py-2 pr-3">{row.tag}</td>
                  <td className="mono py-2 pr-3">{formatPlainPct(row.allocation_pct)}</td>
                  <td className={`mono py-2 pr-3 ${deltaClass(row.delta_pct)}`}>{formatDelta(row.delta_pct)}</td>
                  <td className="py-2">
                    <div className="h-2 w-40 max-w-xs overflow-hidden rounded-full bg-hover">
                      <div
                        className="h-full bg-slate"
                        style={{ width: `${Math.min(100, (row.allocation_pct / scale) * 100)}%` }}
                        title={`${row.tag} ${formatPlainPct(row.allocation_pct)} · long ${formatPlainPct(row.long_pct)} · short ${formatPlainPct(row.short_pct)}`}
                      />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-muted">
        Tag totals can exceed 100% when a thesis carries more than one tag. Delta is long minus short.
      </p>
    </section>
  );
}
