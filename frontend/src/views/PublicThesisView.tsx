import { useEffect, useState } from "react";
import { exportDossierUrl, forkThesis, getPublicDossier } from "../api";
import { ChangelogFeed } from "../components/ChangelogFeed";
import { ObservableList } from "../components/ObservableList";
import { RangeGaugeBar } from "../components/RangeGaugeBar";
import { VisualBrief } from "../components/VisualBrief";
import { requireHostedSignIn } from "../session";
import type { PublicThesisDossier } from "../types";

interface PublicThesisViewProps {
  slug: string;
  onForked: (slug: string) => void;
}

export function PublicThesisView({ slug, onForked }: PublicThesisViewProps) {
  const [dossier, setDossier] = useState<PublicThesisDossier | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setDossier(null);
    setError(null);
    getPublicDossier(slug)
      .then((payload) => {
        if (!cancelled) setDossier(payload);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Dossier unavailable");
      });
    return () => {
      cancelled = true;
    };
  }, [slug]);

  async function copyLink() {
    const url = `${window.location.origin}/t/${slug}`;
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setError("Could not copy the dossier link.");
    }
  }

  async function forkToBook() {
    if (!requireHostedSignIn()) return;
    setBusy(true);
    setError(null);
    try {
      const forked = await forkThesis(slug);
      onForked(forked.slug);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Fork failed");
    } finally {
      setBusy(false);
    }
  }

  const thesis = dossier?.thesis;
  const rangeMap = new Map((dossier?.charts.ranges ?? []).map((item) => [item.ticker, item]));

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-3 px-6 py-3">
          <p className="text-xs uppercase tracking-[0.16em] text-muted">ThesisOS · Public Dossier</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="border border-line px-3 py-1.5 text-sm hover:bg-hover" onClick={() => void copyLink()}>
              {copied ? "Copied" : "Copy Link"}
            </button>
            <button
              type="button"
              className="border border-line px-3 py-1.5 text-sm hover:bg-hover"
              onClick={() => window.open(exportDossierUrl(slug), "_blank", "noopener,noreferrer")}
            >
              Export HTML
            </button>
            <button
              type="button"
              className="border border-slate bg-slate px-3 py-1.5 text-sm text-paper disabled:opacity-50"
              disabled={busy || !thesis}
              onClick={() => void forkToBook()}
            >
              {busy ? "Forking…" : "Fork to My Book"}
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-6 py-8">
        {error ? <p className="mb-4 text-sm text-crimson">{error}</p> : null}
        {!thesis && !error ? <p className="text-sm text-muted">Loading public dossier…</p> : null}
        {thesis && dossier ? (
          <article className="space-y-6">
            <section>
              <p className="text-xs uppercase tracking-[0.16em] text-muted">{thesis.market}</p>
              <h1 className="serif mt-1 text-5xl leading-tight">{thesis.title}</h1>
              <p className="mt-2 text-sm text-muted">
                {thesis.stance} · {thesis.timeframe}
                {thesis.forked_from ? (
                  <>
                    {" "}
                    · Forked from <span className="mono">{thesis.forked_from}</span>
                  </>
                ) : null}
              </p>
              <div className="mt-4 grid gap-3 border border-line bg-surface p-4 sm:grid-cols-3">
                <div>
                  <p className="text-[11px] uppercase tracking-[0.14em] text-muted">Tickers</p>
                  <p className="mono mt-1 text-sm">
                    {thesis.positions.map((position) => position.ticker).join(" · ") || "—"}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] uppercase tracking-[0.14em] text-muted">Thesis vol</p>
                  <p className="mono mt-1 text-sm">
                    {dossier.thesis_vol_pct != null ? `${dossier.thesis_vol_pct.toFixed(2)}%` : "—"}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] uppercase tracking-[0.14em] text-muted">Last checked</p>
                  <p className="mono mt-1 text-sm">{dossier.last_checked ?? "—"}</p>
                </div>
              </div>
            </section>

            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Core thesis</h2>
              <p className="mt-2 text-sm leading-6">{thesis.core_thesis}</p>
              <div className="mt-4">
                <VisualBrief charts={dossier.charts} loading={false} />
              </div>
            </section>

            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Expression & hedge</h2>
              {thesis.expression_strategy ? (
                <p className="mt-2 text-sm text-muted">{thesis.expression_strategy.rationale}</p>
              ) : null}
              <table className="mt-3 w-full text-left">
                <thead>
                  <tr className="text-[11px] uppercase tracking-[0.12em] text-muted">
                    <th>Ticker</th>
                    <th>Leg</th>
                    <th>Side</th>
                    <th>Rationale</th>
                    <th>52w range</th>
                  </tr>
                </thead>
                <tbody>
                  {thesis.positions.map((position) => (
                    <tr key={position.ticker} className="border-t border-line">
                      <td className="mono py-2">{position.ticker}</td>
                      <td>
                        <span
                          className={`border px-2 py-0.5 text-[11px] uppercase ${
                            position.leg_type === "hedge" ? "border-amber text-amber" : "border-forest text-forest"
                          }`}
                        >
                          {position.leg_type}
                        </span>
                      </td>
                      <td className={position.direction === "short" ? "text-crimson" : "text-forest"}>
                        {position.direction}
                      </td>
                      <td className="text-sm">{position.rationale || position.role}</td>
                      <td>
                        <RangeGaugeBar gauge={rangeMap.get(position.ticker)} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>

            <section className="grid gap-4 lg:grid-cols-2">
              <div className="border border-line bg-surface p-5">
                <h2 className="serif text-2xl">Key facts</h2>
                <ul className="mt-3 space-y-3">
                  {thesis.key_facts.length === 0 ? (
                    <li className="text-sm text-muted">No cited key facts yet.</li>
                  ) : (
                    thesis.key_facts.map((fact) => (
                      <li key={`${fact.source_title}-${fact.claim}`}>
                        <p className="text-sm">{fact.claim}</p>
                        {fact.url ? (
                          <a className="text-xs text-slate" href={fact.url} target="_blank" rel="noreferrer">
                            {fact.source_title}
                          </a>
                        ) : (
                          <p className="text-xs text-muted">{fact.source_title}</p>
                        )}
                      </li>
                    ))
                  )}
                </ul>
              </div>
              <div className="border border-line bg-surface p-5">
                <h2 className="serif text-2xl">Bear case</h2>
                {thesis.pre_mortem ? <p className="mt-2 text-sm">{thesis.pre_mortem}</p> : null}
                <p className="mt-2 text-sm leading-6">{thesis.contrarian_view}</p>
              </div>
            </section>

            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Catalyst calendar</h2>
              <ul className="mt-3 divide-y divide-line">
                {thesis.catalysts.length === 0 ? (
                  <li className="py-2 text-sm text-muted">No catalyst calendar yet.</li>
                ) : (
                  thesis.catalysts.map((item) => (
                    <li key={`${item.date_or_window}-${item.event}`} className="py-2 text-sm">
                      <span className="mono text-xs text-muted">{item.date_or_window}</span>
                      <span> — {item.event}</span>
                    </li>
                  ))
                )}
              </ul>
            </section>

            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Observables</h2>
              <div className="mt-3">
                <ObservableList observables={thesis.observables} />
              </div>
            </section>

            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Decision changelog</h2>
              <div className="mt-3">
                <ChangelogFeed entries={dossier.changelog} />
              </div>
            </section>
          </article>
        ) : null}
      </main>
    </div>
  );
}
