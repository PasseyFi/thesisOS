import { useEffect, useState } from "react";
import { exportDossierUrl, forkThesis, getPublicDossier } from "../api";
import { ChangelogFeed } from "../components/ChangelogFeed";
import { ObservableList } from "../components/ObservableList";
import { RangeGaugeBar } from "../components/RangeGaugeBar";
import { ThemeToggle } from "../components/ThemeToggle";
import { LegsChart, ThesisSupportChart } from "../components/VisualBrief";
import { requireHostedSignIn } from "../session";
import type { PublicThesisDossier } from "../types";
import { btnOutline, btnPrimary } from "../ui";

interface PublicThesisViewProps {
  slug: string;
  onForked: (slug: string) => void;
  embedded?: boolean;
  onBack?: () => void;
  dark?: boolean;
  onToggleTheme?: () => void;
}

export function PublicThesisView({
  slug,
  onForked,
  embedded = false,
  onBack,
  dark = false,
  onToggleTheme,
}: PublicThesisViewProps) {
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
    <div className={embedded ? "text-ink" : "min-h-screen bg-paper p-2 text-ink"}>
      <div className={embedded ? "" : "mx-auto min-h-[calc(100vh-1rem)] max-w-5xl overflow-hidden rounded-xl bg-surface shadow-card"}>
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex flex-wrap items-center justify-between gap-3 px-8 py-3">
          <div className="flex flex-wrap items-center gap-2">
            {onBack ? (
              <button type="button" className={btnOutline} onClick={onBack}>
                Back to list
              </button>
            ) : null}
            <p className="text-xs uppercase tracking-[0.16em] text-muted">ThesisOS · Public Dossier</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={btnOutline} onClick={() => void copyLink()}>
              {copied ? "Copied" : "Copy Link"}
            </button>
            <button
              type="button"
              className={btnOutline}
              onClick={() => window.open(exportDossierUrl(slug), "_blank", "noopener,noreferrer")}
            >
              View / Share
            </button>
            <button
              type="button"
              className={btnPrimary}
              disabled={busy || !thesis}
              onClick={() => void forkToBook()}
            >
              {busy ? "Forking…" : "Fork to My Portfolio"}
            </button>
            {!embedded && onToggleTheme ? <ThemeToggle dark={dark} onToggle={onToggleTheme} /> : null}
          </div>
        </div>
      </header>

      <main className="mx-auto px-8 py-8">
        {error ? <p className="mb-4 text-sm text-crimson">{error}</p> : null}
        {!thesis && !error ? <p className="text-sm text-muted">Loading public dossier…</p> : null}
        {thesis && dossier ? (
          <article className="space-y-6">
            <section>
              <p className="text-xs uppercase tracking-[0.16em] text-muted">{thesis.market}</p>
              <h1 className="mt-1 text-2xl font-semibold tracking-tight">{thesis.title}</h1>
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

            <div className="grid gap-4 md:grid-cols-2">
              <section className="border border-line bg-surface p-5">
                <h2 className="serif text-2xl">Core thesis</h2>
                <p className="mt-2 text-sm leading-6">{thesis.core_thesis}</p>
              </section>
              <section className="border border-line bg-surface p-5">
                <ThesisSupportChart charts={dossier.charts} loading={false} />
              </section>
            </div>

            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Expression & hedge</h2>
              {thesis.expression_strategy ? (
                <p className="mt-2 text-sm text-muted">{thesis.expression_strategy.rationale}</p>
              ) : null}
              <h3 className="mt-4 text-sm font-medium">Portfolio expression</h3>
              <table className="mt-3 w-full text-left">
                <thead>
                  <tr className="text-[11px] uppercase tracking-[0.12em] text-muted">
                    <th>Ticker</th>
                    <th>Category</th>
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
                      <td className="capitalize">{position.category ?? "misc"}</td>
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
              <div className="mt-4">
                <LegsChart charts={dossier.charts} loading={false} />
              </div>
            </section>

            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Bear case</h2>
              {thesis.pre_mortem ? <p className="mt-2 text-sm">{thesis.pre_mortem}</p> : null}
              <p className="mt-2 text-sm leading-6">{thesis.contrarian_view}</p>
            </section>

            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Observables</h2>
              <div className="mt-3">
                <ObservableList observables={thesis.observables} />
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
    </div>
  );
}
