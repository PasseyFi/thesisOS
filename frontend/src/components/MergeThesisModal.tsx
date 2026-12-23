import { useEffect, useMemo, useState } from "react";
import type { InboxClaim, SuggestedObservable, Thesis } from "../types";

interface MergeThesisModalProps {
  claim: InboxClaim;
  theses: Thesis[];
  busy: boolean;
  onCancel: () => void;
  onConfirm: (payload: {
    target_thesis_slug: string;
    tickers: string[];
    observables: SuggestedObservable[];
    append_source: boolean;
  }) => void;
}

function openTheses(theses: Thesis[]): Thesis[] {
  return theses.filter(
    (thesis) => thesis.status === "active" || thesis.status === "watching" || thesis.status === "candidate",
  );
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

  const [tickers, setTickers] = useState<string[]>([]);
  const [observables, setObservables] = useState<SuggestedObservable[]>([]);
  const [appendSource, setAppendSource] = useState(true);

  useEffect(() => {
    if (!selected) {
      setTickers([]);
      setObservables([]);
      return;
    }
    setTickers(claim.tickers.filter((ticker) => !existingTickers.has(ticker.toUpperCase())));
    setObservables(
      claim.suggested_observables.filter((item) => !existingObservables.has(item.description)),
    );
  }, [claim, selected, existingTickers, existingObservables]);

  function toggleTicker(ticker: string) {
    setTickers((current) =>
      current.includes(ticker) ? current.filter((item) => item !== ticker) : [...current, ticker],
    );
  }

  function toggleObservable(observable: SuggestedObservable) {
    setObservables((current) =>
      current.some((item) => item.description === observable.description)
        ? current.filter((item) => item.description !== observable.description)
        : [...current, observable],
    );
  }

  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/50 px-4 py-6">
      <div className="max-h-[90vh] w-full max-w-5xl overflow-auto border border-line bg-surface p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="serif text-2xl">Merge with running thesis</h3>
            <p className="mt-1 text-sm text-muted">
              Choose a running thesis, then append tickers or entry/exit criteria. Core thesis text stays unchanged.
            </p>
          </div>
          <button type="button" className="border border-line px-3 py-1.5 text-sm" onClick={onCancel}>
            Cancel
          </button>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-4">
          <section className="border border-line bg-paper p-4">
            <label className="block text-sm">
              Running thesis
              <select
                className="mt-1 w-full border border-line bg-surface px-2 py-1"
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
                    {selected.positions.map((position) => position.ticker).join(", ") || "—"}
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
            <h4 className="serif text-xl">{claim.title}</h4>
            <p className="mt-2 text-sm leading-6">{claim.core_thesis}</p>

            <div className="mt-4">
              <p className="text-xs uppercase tracking-wide text-muted">Append tickers</p>
              {claim.tickers.length === 0 ? (
                <p className="mt-1 text-sm text-muted">No tickers on this extract.</p>
              ) : (
                <ul className="mt-2 space-y-1">
                  {claim.tickers.map((ticker) => {
                    const already = existingTickers.has(ticker.toUpperCase());
                    return (
                      <li key={ticker}>
                        <label className="flex items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            checked={tickers.includes(ticker)}
                            disabled={already || busy}
                            onChange={() => toggleTicker(ticker)}
                          />
                          <span className="mono">{ticker}</span>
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
          <button type="button" className="border border-line px-3 py-1.5 text-sm" onClick={onCancel}>
            Cancel
          </button>
          <button
            type="button"
            className="border border-slate bg-slate px-3 py-1.5 text-sm text-white disabled:opacity-50"
            disabled={busy || !selected}
            onClick={() => {
              if (!selected) return;
              onConfirm({
                target_thesis_slug: selected.slug,
                tickers,
                observables,
                append_source: appendSource,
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
