import { displayChangelogAction, displayChangelogActor, displayObservablesCopy, formatLocaleTime } from "../format";
import type { ChangelogEntry } from "../types";

interface ChangelogFeedProps {
  entries: ChangelogEntry[];
}

export function ChangelogFeed({ entries }: ChangelogFeedProps) {
  if (entries.length === 0) {
    return <p className="text-sm text-muted">No decision log entries yet.</p>;
  }

  return (
    <ol className="divide-y divide-line border border-line">
      {[...entries].reverse().map((entry) => (
        <li key={`${entry.ts}-${entry.action}-${entry.summary}`} className="bg-surface px-4 py-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-sm">
              <span className="uppercase tracking-wide text-slate">{displayChangelogActor(entry.actor)}</span>
              <span className="text-muted"> · {displayChangelogAction(entry.action)}</span>
            </p>
            <p className="mono text-[11px] text-muted">{formatLocaleTime(entry.ts)}</p>
          </div>
          <p className="mt-1 text-sm">{displayObservablesCopy(entry.summary)}</p>
        </li>
      ))}
    </ol>
  );
}
