import type { InboxClaim } from "../types";

interface MergeDiffCardProps {
  claim: InboxClaim;
  busy: boolean;
  onCreate: () => void;
  onMerge: () => void;
  onDiscard: () => void;
}

function kindLabel(kind: InboxClaim["suggested_observables"][number]["kind"]): string {
  return kind === "entry" ? "Entry" : "Exit";
}

export function MergeDiffCard({ claim, busy, onCreate, onMerge, onDiscard }: MergeDiffCardProps) {
  const pending = claim.triage_status === "pending";

  return (
    <article className="border border-line bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs uppercase tracking-[0.14em] text-muted">{claim.source_title}</p>
          <h3 className="serif text-2xl">{claim.title}</h3>
        </div>
        <span className="border border-line px-2 py-1 text-xs uppercase tracking-wide text-muted">
          {claim.market}
        </span>
      </div>
      <p className="mt-3 text-sm leading-6">{claim.core_thesis}</p>
      <p className="mt-2 text-sm text-muted">{claim.contrarian_view}</p>
      <dl className="mt-3 grid gap-2 text-sm md:grid-cols-2">
        <div>
          <dt className="text-xs uppercase tracking-wide text-muted">Tickers</dt>
          <dd className="mono">{claim.tickers.join(", ") || "—"}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wide text-muted">Timeframe</dt>
          <dd>{claim.timeframe || "—"}</dd>
        </div>
        <div className="md:col-span-2">
          <dt className="text-xs uppercase tracking-wide text-muted">Tags</dt>
          <dd>{claim.theme_tags.join(", ") || "—"}</dd>
        </div>
      </dl>
      <div className="mt-3">
        <p className="text-xs uppercase tracking-wide text-muted">Observables</p>
        {claim.suggested_observables.length === 0 ? (
          <p className="mt-1 text-sm text-muted">No entry or exit criteria extracted.</p>
        ) : (
          <ul className="mt-2 divide-y divide-line border border-line">
            {claim.suggested_observables.map((observable, index) => (
              <li key={`${claim.id}-obs-${index}`} className="flex gap-3 bg-paper px-3 py-2 text-sm">
                <span
                  className={`shrink-0 text-xs uppercase tracking-wide ${
                    observable.kind === "entry" ? "text-forest" : "text-crimson"
                  }`}
                >
                  {kindLabel(observable.kind)}
                </span>
                <span>{observable.description}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <p className="mono text-xs text-muted">
          {claim.triage_status} · {claim.date}
        </p>
        {pending ? (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="border border-slate bg-slate px-3 py-1.5 text-sm text-white disabled:opacity-50"
              disabled={busy}
              onClick={onCreate}
            >
              Create new thesis
            </button>
            <button
              type="button"
              className="border border-line px-3 py-1.5 text-sm disabled:opacity-50"
              disabled={busy}
              onClick={onMerge}
            >
              Merge with running thesis
            </button>
            <button
              type="button"
              className="border border-line px-3 py-1.5 text-sm disabled:opacity-50"
              disabled={busy}
              onClick={onDiscard}
            >
              Discard
            </button>
          </div>
        ) : null}
      </div>
    </article>
  );
}
