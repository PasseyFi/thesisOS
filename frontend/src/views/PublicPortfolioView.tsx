import { useEffect, useState } from "react";
import { forkThesis, getPublicPortfolio } from "../api";
import { ThemeToggle } from "../components/ThemeToggle";
import { formatLocaleTime } from "../format";
import { requireHostedSignIn } from "../session";
import type { PublicPortfolioPage } from "../types";
import { btnPrimary } from "../ui";

interface PublicPortfolioViewProps {
  handle: string;
  onForked: (slug: string) => void;
  dark?: boolean;
  onToggleTheme?: () => void;
}

export function PublicPortfolioView({ handle, onForked, dark = false, onToggleTheme }: PublicPortfolioViewProps) {
  const [page, setPage] = useState<PublicPortfolioPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busySlug, setBusySlug] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setPage(null);
    setError(null);
    getPublicPortfolio(handle)
      .then((payload) => {
        if (!cancelled) setPage(payload);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Portfolio unavailable");
      });
    return () => {
      cancelled = true;
    };
  }, [handle]);

  async function fork(slug: string) {
    if (!requireHostedSignIn()) return;
    setBusySlug(slug);
    setError(null);
    try {
      const forked = await forkThesis(slug);
      onForked(forked.slug);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Fork failed");
    } finally {
      setBusySlug(null);
    }
  }

  return (
    <div className="min-h-screen bg-paper p-2 text-ink">
      <div className="mx-auto min-h-[calc(100vh-1rem)] max-w-5xl overflow-hidden rounded-xl bg-surface shadow-card">
      <header className="border-b border-line">
        <div className="mx-auto flex max-w-5xl flex-wrap items-end justify-between gap-3 px-6 py-5">
          <div>
            <p className="text-xs uppercase tracking-[0.16em] text-muted">PasseyFi · Public Book</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight">{page?.display_name ?? handle}</h1>
            <p className="mono mt-1 text-sm text-muted">/p/{handle}</p>
          </div>
          <div className="flex items-center gap-3">
            {page?.risk ? (
              <p className="mono text-sm text-muted">
                Vol {page.risk.portfolio_vol_pct.toFixed(2)}% · Gross {page.risk.gross_exposure_pct.toFixed(1)}% · Cash{" "}
                {page.portfolio.cash_pct.toFixed(1)}%
              </p>
            ) : null}
            {onToggleTheme ? <ThemeToggle dark={dark} onToggle={onToggleTheme} /> : null}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl space-y-6 px-6 py-8">
        {error ? <p className="text-sm text-crimson">{error}</p> : null}
        {!page && !error ? <p className="text-sm text-muted">Loading public book…</p> : null}
        {page ? (
          <>
            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Allocation</h2>
              <table className="mt-3 w-full text-left">
                <thead>
                  <tr className="text-[11px] uppercase tracking-[0.12em] text-muted">
                    <th>Thesis</th>
                    <th>Weight</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {page.theses.map((thesis) => {
                    const weight =
                      page.portfolio.allocations.find((row) => row.thesis_slug === thesis.slug)?.size_pct ?? 0;
                    return (
                      <tr key={thesis.slug} className="border-t border-line">
                        <td className="py-2">
                          <a className="hover:underline" href={`/t/${thesis.slug}`}>
                            {thesis.title}
                          </a>
                          <p className="mono text-xs text-muted">{thesis.slug}</p>
                        </td>
                        <td className="mono">{weight.toFixed(1)}%</td>
                        <td className="text-right">
                          <button
                            type="button"
                            className={btnPrimary}
                            disabled={busySlug === thesis.slug}
                            onClick={() => void fork(thesis.slug)}
                          >
                            {busySlug === thesis.slug ? "Forking…" : "Fork to My Portfolio"}
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </section>
            {page.risk ? (
              <section className="border border-line bg-surface p-5">
                <h2 className="serif text-2xl">Vol & correlation</h2>
                <p className="mt-2 text-sm text-muted">
                  Target {page.risk.target_vol_pct.toFixed(1)}% · Achievable {page.risk.achievable_vol_pct.toFixed(2)}%
                </p>
                {(page.risk.thesis_corr_pairs ?? []).length > 0 ? (
                  <ul className="mt-3 space-y-1 text-sm">
                    {(page.risk.thesis_corr_pairs ?? []).slice(0, 6).map((pair) => (
                      <li key={`${pair.slug_a}-${pair.slug_b}`}>
                        {pair.title_a} / {pair.title_b}{" "}
                        <span className="mono">{pair.correlation.toFixed(2)}</span>
                      </li>
                    ))}
                  </ul>
                ) : page.risk.high_corr_pairs.length > 0 ? (
                  <ul className="mt-3 space-y-1 text-sm">
                    {page.risk.high_corr_pairs.slice(0, 6).map((pair) => (
                      <li key={`${pair.ticker_a}-${pair.ticker_b}`} className="mono">
                        {pair.ticker_a}/{pair.ticker_b} {pair.correlation.toFixed(2)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-3 text-sm text-muted">No cross-thesis correlation in the current window.</p>
                )}
              </section>
            ) : null}
            <section className="border border-line bg-surface p-5">
              <h2 className="serif text-2xl">Recent public changelog</h2>
              <ul className="mt-3 divide-y divide-line">
                {page.changelog.length === 0 ? (
                  <li className="py-2 text-sm text-muted">No public decisions yet.</li>
                ) : (
                  page.changelog.map((entry) => (
                    <li key={`${entry.ts}-${entry.action}-${entry.summary}`} className="py-2 text-sm">
                      <span className="mono text-xs text-muted">{formatLocaleTime(entry.ts)}</span>
                      <span> — {entry.summary}</span>
                    </li>
                  ))
                )}
              </ul>
            </section>
          </>
        ) : null}
      </main>
      </div>
    </div>
  );
}
