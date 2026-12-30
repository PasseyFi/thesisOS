import { formatPlainPct } from "../format";
import type { CategoryExposure } from "../types";
import { AllocationPie } from "./AllocationPie";

interface CategoryBreakdownProps {
  exposures: CategoryExposure[];
  embedded?: boolean;
}

function labelFor(category: CategoryExposure["category"]): string {
  if (category === "stock") return "Stock";
  if (category === "metals") return "Metals";
  if (category === "bonds") return "Bonds";
  return "Misc";
}

export function CategoryBreakdown({ exposures, embedded = false }: CategoryBreakdownProps) {
  return (
    <section className={embedded ? "rounded-xl border border-line bg-surface p-4" : "mt-4 rounded-xl bg-surface px-4 py-4 ring-1 ring-ink/10"}>
      <div className="mb-3">
        {embedded ? null : <p className="text-xs uppercase tracking-[0.16em] text-muted">Active book</p>}
        <h2 className={embedded ? "text-base font-semibold tracking-tight" : "text-2xl font-semibold tracking-tight"}>
          Category breakdown
        </h2>
        <p className="mt-1 text-sm text-muted">Gross allocation by asset category in the open book.</p>
      </div>
      {exposures.length === 0 ? (
        <p className="text-sm text-muted">No sized category exposure in the open book.</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-[minmax(0,16rem)_minmax(0,1fr)] md:items-center">
          <AllocationPie
            slices={exposures.map((row) => ({ name: labelFor(row.category), value: row.allocation_pct }))}
            emptyLabel="No sized category exposure in the open book."
          />
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="py-1 pr-3 font-medium">Category</th>
                <th className="py-1 pr-3 font-medium">Allocation</th>
                <th className="py-1 pr-3 font-medium">Long</th>
                <th className="py-1 font-medium">Short</th>
              </tr>
            </thead>
            <tbody>
              {exposures.map((row) => (
                <tr key={row.category} className="border-t border-line">
                  <td className="py-2 pr-3">{labelFor(row.category)}</td>
                  <td className="mono py-2 pr-3">{formatPlainPct(row.allocation_pct)}</td>
                  <td className="mono py-2 pr-3">{formatPlainPct(row.long_pct)}</td>
                  <td className="mono py-2">{formatPlainPct(row.short_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-muted">
        Each ticker belongs to one category. Allocation is gross size in the open book.
      </p>
    </section>
  );
}
