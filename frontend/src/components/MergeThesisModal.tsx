import { useEffect, useMemo, useState } from "react";
import type { ClaimTicker, InboxClaim, MergeAppendRequest, SuggestedObservable, Thesis } from "../types";
import { btnOutline, btnPrimary, field } from "../ui";

interface MergeThesisModalProps {
  claim: InboxClaim;
  theses: Thesis[];
  busy: boolean;
  onCancel: () => void;
  onConfirm: (payload: MergeAppendRequest) => void;
}

function openTheses(theses: Thesis[]): Thesis[] {
  return theses.filter(
    (thesis) => thesis.status === "active" || thesis.status === "watching" || thesis.status === "candidate",
  );
}

function sameTicker(left: ClaimTicker, right: ClaimTicker): boolean {
  return left.ticker.toUpperCase() === right.ticker.toUpperCase();
}

export function MergeThesisModal({ claim, theses, busy, onCancel, onConfirm }: MergeThesisModalProps) {
  const running = useMemo(() => openTheses(theses), [theses]);
  const [slug, setSlug] = useState(running[0]?.slug ?? "");
  const selected = running.find((thesis) => thesis.slug === slug) ?? null;
  const existingTickers = useMemo(
    () => new Set((selected?.positions ?? []).map((position) => position.ticker.toUpperCase())),
    [selected],
  );
  const existingObservables = useMemo(
    () => new Set((selected?.observables ?? []).map((item) => item.description)),
    [selected],
  );

  const [tickers, setTickers] = useState<ClaimTicker[]>([]);
  const [observables, setObservables] = useState<SuggestedObservable[]>([]);
  const [appendSource, setAppendSource] = useState(true);
  const [appendCore, setAppendCore] = useState(true);
  const [appendBear, setAppendBear] = useState(true);

  useEffect(() => {
    if (!selected) {
      setTickers([]);
      setObservables([]);
      return;
    }
    setTickers(claim.tickers.filter((item) => !existingTickers.has(item.ticker.toUpperCase())));
    setObservables(
      claim.suggested_observables.filter((item) => !existingObservables.has(item.description)),
    );
  }, [claim, selected, existingTickers, existingObservables]);

  function toggleTicker(leg: ClaimTicker) {
    setTickers((current) =>
      current.some((item) => sameTicker(item, leg))
        ? current.filter((item) => !sameTicker(item, leg))
        : [...current, leg],
    );
  }

  function toggleObservable(observable: SuggestedObservable) {
    setObservables((current) =>
      current.some((item) => item.description === observable.description)
        ? current.filter((item) => item.description !== observable.description)
        : [...current, observable],
    );
  }

  const coreAlready = Boolean(
    selected && claim.core_thesis.trim() && selected.core_thesis.toLowerCase().includes(claim.core_thesis.trim().toLowerCase()),
  );
  const bearAlready = Boolean(
    selected &&
      claim.contrarian_view.trim() &&
      selected.contrarian_view.toLowerCase().includes(claim.contrarian_view.trim().toLowerCase()),
  );

  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/50 px-4 py-6">
      <div className="max-h-[90vh] w-full max-w-5xl overflow-auto rounded-xl border border-line bg-surface p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-xl font-semibold tracking-tight">Merge with running thesis</h3>
            <p className="mt-1 text-sm text-muted">
            Choose a running thesis, then append the extracted core thesis, thesis invalidation, tickers, or entry/exit criteria.
            </p>
          </div>
          <button type="button" className={btnOutline} onClick={onCancel}>
            Cancel
          </button>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-4">
          <section className="border border-line bg-paper p-4">
            <label className="block text-sm">
              Running thesis
              <select
                className={`mt-1 ${field}`}
                value={slug}
                onChange={(event) => setSlug(event.target.value)}
              >
                {running.map((thesis) => (
                  <option key={thesis.slug} value={thesis.slug}>
                    {thesis.title}
                  </option>
                ))}
              </select>
            </label>
            {selected ? (
              <div className="mt-4 space-y-3">
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted">{selected.market}</p>
                  <h4 className="serif text-xl">{selected.title}</h4>
                  <p className="mono mt-1 text-xs text-muted">{selected.status}</p>
                </div>
                <p className="text-sm leading-6">{selected.core_thesis}</p>
                <p className="text-sm text-muted">{selected.contrarian_view}</p>
                <p className="text-sm">
                  <span className="text-xs uppercase tracking-wide text-muted">Tickers </span>
                  <span className="mono">
                    {selected.positions.map((position) => `${position.ticker} ${position.direction}`).join(", ") || "—"}
                  </span>
                </p>
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted">Observables</p>
                  <ul className="mt-2 space-y-2">
                    {selected.observables.map((observable) => (
                      <li key={observable.id} className="text-sm">
                        <span className="mr-2 text-xs uppercase tracking-wide text-muted">
                          {observable.kind === "entry" ? "Entry" : observable.kind === "invalidation" ? "Exit" : "Check"}
                        </span>
                        {observable.description}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <p className="mt-4 text-sm text-muted">No running theses available.</p>
            )}
          </section>

          <section className="border border-line bg-paper p-4">
            <p className="text-xs uppercase tracking-wide text-muted">{claim.source_title}</p>
            {claim.url ? (
              /^https?:\/\//i.test(claim.url) ? (
                <a className="mt-1 block text-xs text-slate underline" href={claim.url} target="_blank" rel="noreferrer">
                  {claim.url}
                </a>
              ) : (
                <p className="mt-1 text-xs text-muted">{claim.url}</p>
              )
            ) : null}
            <h4 className="serif text-xl">{claim.title}</h4>
            <p className="mt-2 text-sm leading-6">{claim.core_thesis}</p>
            <p className="mt-2 text-sm text-muted">{claim.contrarian_view}</p>

            <label className="mt-4 flex items-start gap-2 text-sm">
              <input
                className="mt-1"
                type="checkbox"
                checked={appendCore && !coreAlready}
                disabled={busy || coreAlready}
                onChange={(event) => setAppendCore(event.target.checked)}
              />
              <span>
                Append core thesis
                {coreAlready ? <span className="ml-2 text-xs text-muted">already on thesis</span> : null}
              </span>
            </label>
            <label className="mt-2 flex items-start gap-2 text-sm">
              <input
                className="mt-1"
                type="checkbox"
                checked={appendBear && !bearAlready}
                disabled={busy || bearAlready}
                onChange={(event) => setAppendBear(event.target.checked)}
              />
              <span>
                Append thesis invalidation
                {bearAlready ? <span className="ml-2 text-xs text-muted">already on thesis</span> : null}
              </span>
            </label>

            <div className="mt-4">
              <p className="text-xs uppercase tracking-wide text-muted">Append tickers</p>
              {claim.tickers.length === 0 ? (
                <p className="mt-1 text-sm text-muted">No tickers on this extract.</p>
              ) : (
                <ul className="mt-2 space-y-1">
                  {claim.tickers.map((leg) => {
                    const already = existingTickers.has(leg.ticker.toUpperCase());
                    return (
                      <li key={leg.ticker}>
                        <label className="flex items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={tickers.some((item) => sameTicker(item, leg))}
                            disabled={already || busy}
                            onChange={() => toggleTicker(leg)}
                          />
                          <span className="mono">
                            {leg.ticker} {leg.direction}
                          </span>
                          {already ? <span className="text-xs text-muted">already on thesis</span> : null}
                        </label>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            <div className="mt-4">
              <p className="text-xs uppercase tracking-wide text-muted">Append observables</p>
              {claim.suggested_observables.length === 0 ? (
                <p className="mt-1 text-sm text-muted">No entry or exit criteria on this extract.</p>
              ) : (
                <ul className="mt-2 space-y-2">
                  {claim.suggested_observables.map((observable) => {
                    const already = existingObservables.has(observable.description);
                    const checked = observables.some((item) => item.description === observable.description);
                    return (
                      <li key={observable.description}>
                        <label className="flex items-start gap-2 text-sm">
                          <input
                            className="mt-1"
                            type="checkbox"
                            checked={checked}
                            disabled={already || busy}
                            onChange={() => toggleObservable(observable)}
                          />
                          <span>
                            <span
                              className={`mr-2 text-xs uppercase tracking-wide ${
                                observable.kind === "entry" ? "text-forest" : "text-crimson"
                              }`}
                            >
                              {observable.kind === "entry" ? "Entry" : "Exit"}
                            </span>
                            {observable.description}
                            {already ? <span className="ml-2 text-xs text-muted">already on thesis</span> : null}
                          </span>
                        </label>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            <label className="mt-4 flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={appendSource}
                disabled={busy}
                onChange={(event) => setAppendSource(event.target.checked)}
              />
              Append source citation
            </label>
          </section>
        </div>

        <div className="mt-4 flex justify-end gap-2">
          <button type="button" className={btnOutline} onClick={onCancel}>
            Cancel
          </button>
          <button
            type="button"
            className={btnPrimary}
            disabled={busy || !selected}
            onClick={() => {
              if (!selected) return;
              onConfirm({
                target_thesis_slug: selected.slug,
                tickers,
                observables,
                append_source: appendSource,
                append_core_thesis: appendCore && !coreAlready,
                append_contrarian_view: appendBear && !bearAlready,
              });
            }}
          >
            Append selected fields
          </button>
        </div>
      </div>
    </div>
  );
}
