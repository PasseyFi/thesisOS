import type { Observable, ObservableKind } from "../types";

interface ObservableListProps {
  observables: Observable[];
}

const GROUPS: { kind: ObservableKind; label: string }[] = [
  { kind: "entry", label: "Entry" },
  { kind: "confirmation", label: "Confirmation" },
  { kind: "invalidation", label: "Invalidation" },
];

function statusClass(status: Observable["status"]): string {
  if (status === "broken") return "border-crimson/40 bg-crimson/15 text-crimson";
  if (status === "weakening") return "border-amber/40 bg-amber/15 text-amber";
  if (status === "triggered") return "border-forest/40 bg-forest/15 text-forest";
  return "border-forest/40 bg-forest/15 text-forest";
}

function ruleBadge(observable: Observable): string {
  if (observable.rule_type === "qualitative") {
    return "qualitative";
  }
  const ticker = observable.ticker ?? "—";
  const days = observable.days;
  if (observable.operator === "lt") {
    return `${ticker} < ${observable.threshold} for ${days}d`;
  }
  if (observable.operator === "gt") {
    return `${ticker} > ${observable.threshold} for ${days}d`;
  }
  if (observable.operator === "pct_below_high") {
    return `${ticker} ${observable.threshold}% below ${days}d high`;
  }
  return "price rule";
}

export function ObservableList({ observables }: ObservableListProps) {
  if (observables.length === 0) {
    return <p className="text-sm text-muted">No locked observables.</p>;
  }

  return (
    <div className="space-y-3">
      {GROUPS.map((group) => {
        const rows = observables.filter((item) => item.kind === group.kind);
        return (
          <div key={group.kind}>
            <h4 className="mb-1 text-xs uppercase tracking-[0.16em] text-muted">{group.label}</h4>
            {rows.length === 0 ? (
              <p className="text-sm text-muted">None locked.</p>
            ) : (
              <ul className="divide-y divide-line border border-line">
                {rows.map((observable) => (
                  <li key={observable.id} className="bg-surface px-3 py-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm">{observable.description}</p>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="mono border border-line px-2 py-0.5 text-[11px] text-muted">
                          {ruleBadge(observable)}
                        </span>
                        {observable.data_source ? (
                          <span className="border border-line px-2 py-0.5 text-[11px] text-muted">
                            {observable.data_source}
                          </span>
                        ) : null}
                        <span className={`border px-2 py-0.5 text-[11px] uppercase tracking-wide ${statusClass(observable.status)}`}>
                          {observable.status}
                        </span>
                      </div>
                    </div>
                    {observable.evidence ? <p className="mt-1 text-xs text-muted">{observable.evidence}</p> : null}
                    {observable.last_checked ? (
                      <p className="mono mt-1 text-[11px] text-muted">Checked {observable.last_checked}</p>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </div>
        );
      })}
    </div>
  );
}
