import { useEffect, useMemo, useState } from "react";
import {
  applyPortfolioSizing,
  getAlerts,
  getPortfolio,
  getPortfolioLive,
  getPortfolioRisk,
  patchThesis,
} from "../api";
import { AllocationStrip } from "../components/AllocationStrip";
import type {
  CioAlert,
  Conviction,
  Portfolio,
  PortfolioLive,
  PortfolioRiskReport,
  RiskPositionRow,
  SizingMode,
} from "../types";

interface PortfolioViewProps {
  onOpenThesis: (slug: string) => void;
  onGoToTheses: () => void;
  onAddThesis: () => void;
}

const CONVICTION_CYCLE: Conviction[] = ["low", "medium", "high"];

function statusClass(status: RiskPositionRow["status"]): string {
  if (status === "broken") return "text-crimson";
  if (status === "weakening") return "text-amber";
  return "text-forest";
}

function formatPct(value: number | null, digits = 2): string {
  if (value === null) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(digits)}%`;
}

function formatPrice(value: number | null): string {
  return value === null ? "—" : value.toFixed(2);
}

function convictionLabel(value: Conviction): string {
  if (value === "low") return "L";
  if (value === "high") return "H";
  return "M";
}

function nextConviction(value: Conviction): Conviction {
  const index = CONVICTION_CYCLE.indexOf(value);
  return CONVICTION_CYCLE[(index + 1) % CONVICTION_CYCLE.length];
}

function corrColor(value: number): string {
  if (value >= 0.7) return "bg-crimson/80 text-paper";
  if (value >= 0.4) return "bg-amber/70 text-ink";
  if (value <= -0.3) return "bg-slate text-paper";
  return "bg-paper text-muted";
}

function riskShareClass(share: number): string {
  if (share > 45) return "bg-crimson";
  if (share > 35) return "bg-amber";
  return "bg-slate";
}

export function PortfolioView({ onOpenThesis, onGoToTheses, onAddThesis }: PortfolioViewProps) {
  const [book, setBook] = useState<PortfolioLive | null>(null);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [alerts, setAlerts] = useState<CioAlert[]>([]);
  const [risk, setRisk] = useState<PortfolioRiskReport | null>(null);
  const [targetVol, setTargetVol] = useState(12);
  const [mode, setMode] = useState<SizingMode>("inverse_vol");
  const [maxGross, setMaxGross] = useState(100);
  const [busy, setBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refreshBook() {
    const [live, nextPortfolio, nextAlerts] = await Promise.all([
      getPortfolioLive(),
      getPortfolio(),
      getAlerts(),
    ]);
    setBook(live);
    setPortfolio(nextPortfolio);
    setAlerts(nextAlerts);
  }

  async function refreshRisk(nextTarget = targetVol, nextMode = mode, nextGross = maxGross) {
    const report = await getPortfolioRisk({
      targetVol: nextTarget,
      mode: nextMode,
      maxGross: nextGross,
    });
    setRisk(report);
  }

  useEffect(() => {
    refreshBook().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Failed to load portfolio");
    });
  }, []);

  useEffect(() => {
    if (!book) return;
    if (book.active_theses === 0 && book.rows.length === 0) {
      setRisk({
        portfolio_vol_pct: 0,
        target_vol_pct: targetVol,
        achievable_vol_pct: 0,
        capped: false,
        gross_exposure_pct: 0,
        net_exposure_pct: 0,
        cash_pct: book.cash_pct,
        projected_vol_pct: 0,
        new_cash_pct: book.cash_pct,
        mode,
        max_gross_pct: maxGross,
        max_single_pos_pct: 25,
        positions: [],
        theses: [],
        correlation_matrix: { tickers: [], values: [] },
        high_corr_pairs: [],
        stress_tests: [],
        warnings: ["No sized positions in the active book."],
      });
      return;
    }
    const handle = window.setTimeout(() => {
      refreshRisk().catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load risk report");
      });
    }, 150);
    return () => window.clearTimeout(handle);
    // Reload when vol-target controls change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book, targetVol, mode, maxGross]);

  const bookEmpty = Boolean(book && book.active_theses === 0 && book.rows.length === 0);

  const maxStress = useMemo(() => {
    const values = (risk?.stress_tests ?? [])
      .map((item) => Math.abs(item.estimated_pnl_pct ?? 0))
      .filter((value) => value > 0);
    return Math.max(1, ...values);
  }, [risk]);

  async function cycleConviction(row: RiskPositionRow) {
    setBusy(true);
    setError(null);
    try {
      await patchThesis(row.thesis_slug, { conviction: nextConviction(row.conviction) });
      await Promise.all([refreshBook(), refreshRisk()]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Conviction update failed");
    } finally {
      setBusy(false);
    }
  }

  async function applyRecommended() {
    setBusy(true);
    setError(null);
    try {
      const report = await applyPortfolioSizing({
        target_vol_pct: targetVol,
        mode,
        max_gross_pct: maxGross,
        max_single_pos_pct: 25,
      });
      setRisk(report);
      setConfirmOpen(false);
      await refreshBook();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Sizing apply failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {book || portfolio ? (
        <AllocationStrip
          cashPct={book?.cash_pct ?? portfolio?.cash_pct ?? 0}
          exposures={book?.tag_exposures ?? []}
          alerts={alerts}
        />
      ) : null}
      <div className="px-6 py-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-2xl">Portfolio risk</h2>
            <p className="mt-1 text-sm text-muted">
              Six-month realized vol, risk contribution, and vol-targeted sizing. No LLM inputs.
            </p>
          </div>
        </div>

        {error ? <p className="mt-3 text-sm text-crimson">{error}</p> : null}

        {bookEmpty ? (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border border-line bg-surface px-4 py-3">
            <p className="text-sm">Portfolio is empty. No thesis is running.</p>
            <div className="flex gap-2">
              <button
                type="button"
                className="border border-line px-3 py-1.5 text-sm hover:bg-hover"
                onClick={onGoToTheses}
              >
                Go to Theses
              </button>
              <button
                type="button"
                className="border border-slate bg-slate px-3 py-1.5 text-sm text-paper"
                onClick={onAddThesis}
              >
                Add new thesis
              </button>
            </div>
          </div>
        ) : null}

        <section className="mt-4 border border-line bg-surface p-4">
          <div className="grid gap-4 md:grid-cols-4">
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Current portfolio vol</p>
              <p className="mono mt-1 text-lg">{risk ? `${risk.portfolio_vol_pct.toFixed(2)}%` : "—"}</p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Target vol</p>
              <p className="mono mt-1 text-lg">{targetVol.toFixed(1)}%</p>
              <input
                className="mt-2 w-full"
                type="range"
                min={5}
                max={25}
                step={0.5}
                value={targetVol}
                onChange={(event) => setTargetVol(Number(event.target.value))}
              />
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Gross / net exposure</p>
              <p className="mono mt-1 text-lg">
                {risk ? `${risk.gross_exposure_pct.toFixed(1)}% / ${risk.net_exposure_pct.toFixed(1)}%` : "—"}
              </p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Cash</p>
              <p className="mono mt-1 text-lg">{(risk?.cash_pct ?? book?.cash_pct ?? 0).toFixed(1)}%</p>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2">
            <button
              type="button"
              className={`border px-3 py-1.5 text-sm ${mode === "inverse_vol" ? "border-slate text-ink" : "border-line text-muted"}`}
              onClick={() => setMode("inverse_vol")}
            >
              Equal-Risk / Inverse-Vol
            </button>
            <button
              type="button"
              className={`border px-3 py-1.5 text-sm ${mode === "scale_current" ? "border-slate text-ink" : "border-line text-muted"}`}
              onClick={() => setMode("scale_current")}
            >
              Scale Current
            </button>
            <button
              type="button"
              className={`border px-3 py-1.5 text-sm ${maxGross === 100 ? "border-slate text-ink" : "border-line text-muted"}`}
              onClick={() => setMaxGross(100)}
            >
              Unlevered 100%
            </button>
            <button
              type="button"
              className={`border px-3 py-1.5 text-sm ${maxGross === 150 ? "border-slate text-ink" : "border-line text-muted"}`}
              onClick={() => setMaxGross(150)}
            >
              Margin 150%
            </button>
            <button
              type="button"
              className="border border-slate bg-slate px-3 py-1.5 text-sm text-paper disabled:opacity-50"
              disabled={busy || !risk || bookEmpty}
              onClick={() => setConfirmOpen(true)}
            >
              Apply Recommended Weights
            </button>
          </div>

          {risk?.capped ? (
            <p className="mt-3 text-sm text-amber">
              Caps bind. Achievable vol {risk.achievable_vol_pct.toFixed(2)}% versus {risk.target_vol_pct.toFixed(1)}%
              target.
            </p>
          ) : null}
          {risk?.warnings.length ? (
            <ul className="mt-2 space-y-1 text-xs text-muted">
              {risk.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          ) : null}

          {confirmOpen && risk ? (
            <div className="mt-4 border border-line bg-paper p-3">
              <p className="text-sm">
                Apply recommended weights? Cash {risk.cash_pct.toFixed(1)}% → {risk.new_cash_pct.toFixed(1)}%.
                Projected vol {risk.projected_vol_pct.toFixed(2)}%.
              </p>
              <div className="mt-3 flex gap-2">
                <button
                  type="button"
                  className="border border-slate bg-slate px-3 py-1.5 text-sm text-paper disabled:opacity-50"
                  disabled={busy}
                  onClick={() => {
                    void applyRecommended();
                  }}
                >
                  Confirm apply
                </button>
                <button
                  type="button"
                  className="border border-line px-3 py-1.5 text-sm"
                  onClick={() => setConfirmOpen(false)}
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : null}
        </section>

        <div className="mt-4 overflow-x-auto border border-line">
          <table className="w-full min-w-[1180px] text-left text-sm">
            <thead className="bg-surface text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-3 py-2">Ticker</th>
                <th className="px-3 py-2">Thesis</th>
                <th className="px-3 py-2">Side</th>
                <th className="px-3 py-2">Ann. Vol %</th>
                <th className="px-3 py-2">Current Size %</th>
                <th className="px-3 py-2">Risk Share %</th>
                <th className="px-3 py-2">Rec. Size %</th>
                <th className="px-3 py-2">Delta</th>
                <th className="px-3 py-2">Live Price</th>
                <th className="px-3 py-2">P&amp;L %</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {(risk?.positions ?? []).map((row) => (
                <tr key={`${row.thesis_slug}-${row.ticker}`} className="border-t border-line">
                  <td className="mono px-3 py-2">{row.ticker}</td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        className="text-left text-slate underline-offset-2 hover:underline"
                        onClick={() => onOpenThesis(row.thesis_slug)}
                      >
                        {row.thesis_title}
                      </button>
                      <button
                        type="button"
                        className="mono border border-line px-1.5 py-0.5 text-[11px]"
                        disabled={busy}
                        title={`Conviction ${row.conviction}`}
                        onClick={() => {
                          void cycleConviction(row);
                        }}
                      >
                        {convictionLabel(row.conviction)}
                      </button>
                    </div>
                  </td>
                  <td className={`px-3 py-2 ${row.side === "short" ? "text-crimson" : "text-forest"}`}>{row.side}</td>
                  <td className="mono px-3 py-2">{row.ann_vol_pct.toFixed(1)}</td>
                  <td className="mono px-3 py-2">{row.current_size_pct.toFixed(1)}</td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-2">
                      <div className="h-1.5 w-16 bg-line">
                        <div
                          className={`h-1.5 ${riskShareClass(row.risk_share_pct)}`}
                          style={{ width: `${Math.max(0, Math.min(100, row.risk_share_pct))}%` }}
                        />
                      </div>
                      <span className={`mono ${row.risk_share_pct > 35 ? "text-amber" : ""}`}>
                        {row.risk_share_pct.toFixed(1)}
                      </span>
                    </div>
                  </td>
                  <td className="mono px-3 py-2">{row.recommended_size_pct.toFixed(1)}</td>
                  <td className={`mono px-3 py-2 ${row.delta_pct < 0 ? "text-crimson" : "text-forest"}`}>
                    {formatPct(row.delta_pct, 1)}
                  </td>
                  <td className="mono px-3 py-2">{formatPrice(row.live_price)}</td>
                  <td className={`mono px-3 py-2 ${(row.pnl_pct ?? 0) < 0 ? "text-crimson" : "text-forest"}`}>
                    {formatPct(row.pnl_pct)}
                  </td>
                  <td className={`px-3 py-2 capitalize ${statusClass(row.status)}`}>{row.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {risk && risk.positions.length === 0 ? (
            <p className="px-3 py-6 text-sm text-muted">No sized positions in the active book.</p>
          ) : null}
          {!book ? <p className="px-3 py-6 text-sm text-muted">Loading portfolio…</p> : null}
          {book && !bookEmpty && !risk ? (
            <p className="px-3 py-6 text-sm text-muted">Loading risk report…</p>
          ) : null}
          {!risk && bookEmpty ? (
            <p className="px-3 py-6 text-sm text-muted">No sized positions in the active book.</p>
          ) : null}
        </div>

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <section className="border border-line bg-surface p-4">
            <h3 className="text-lg">Correlation matrix</h3>
            {risk && risk.correlation_matrix.tickers.length > 0 ? (
              <div className="mt-3 overflow-x-auto">
                <table className="text-xs">
                  <thead>
                    <tr>
                      <th className="px-1 py-1" />
                      {risk.correlation_matrix.tickers.map((ticker) => (
                        <th key={ticker} className="mono px-1 py-1 font-medium">
                          {ticker}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {risk.correlation_matrix.tickers.map((rowTicker, rowIndex) => (
                      <tr key={rowTicker}>
                        <th className="mono px-1 py-1 text-left font-medium">{rowTicker}</th>
                        {risk.correlation_matrix.values[rowIndex]?.map((value, colIndex) => (
                          <td
                            key={`${rowTicker}-${risk.correlation_matrix.tickers[colIndex]}`}
                            className={`mono px-1 py-1 text-center ${corrColor(value)}`}
                          >
                            {value.toFixed(2)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="mt-3 text-sm text-muted">No correlation matrix yet.</p>
            )}
            <div className="mt-3 flex flex-wrap gap-2">
              {(risk?.high_corr_pairs ?? []).map((pair) => (
                <span
                  key={`${pair.ticker_a}-${pair.ticker_b}`}
                  className="border border-amber px-2 py-0.5 text-xs text-amber"
                >
                  {pair.ticker_a}/{pair.ticker_b} {pair.correlation.toFixed(2)}
                </span>
              ))}
              {risk && risk.high_corr_pairs.length === 0 ? (
                <span className="text-xs text-muted">No pair with |corr| ≥ 0.70</span>
              ) : null}
            </div>
          </section>

          <section className="border border-line bg-surface p-4">
            <h3 className="text-lg">Macro stress tests</h3>
            <ul className="mt-3 space-y-3">
              {(risk?.stress_tests ?? []).map((item) => {
                const pnl = item.estimated_pnl_pct;
                const width = pnl === null ? 0 : (Math.abs(pnl) / maxStress) * 100;
                return (
                  <li key={item.name}>
                    <div className="flex items-baseline justify-between gap-2">
                      <p className="text-sm">{item.name}</p>
                      <p className={`mono text-sm ${pnl !== null && pnl < 0 ? "text-crimson" : "text-forest"}`}>
                        {formatPct(pnl)}
                      </p>
                    </div>
                    <div className="mt-1 h-1.5 bg-line">
                      <div
                        className={`h-1.5 ${pnl !== null && pnl < 0 ? "bg-crimson" : "bg-forest"}`}
                        style={{ width: `${width}%` }}
                      />
                    </div>
                    <p className="mono mt-1 text-[11px] text-muted">
                      beta {item.beta === null ? "—" : item.beta.toFixed(3)}
                    </p>
                  </li>
                );
              })}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
