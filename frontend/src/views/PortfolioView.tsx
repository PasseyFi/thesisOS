import { Check, Pencil, X } from "lucide-react";
import { useEffect, useState } from "react";
import {
  getAlerts,
  getPortfolio,
  getPortfolioLive,
  getPortfolioRisk,
  getThesis,
  patchPortfolio,
  patchThesis,
  sizeThesis,
} from "../api";
import { AllocationStrip } from "../components/AllocationStrip";
import { CategoryBreakdown } from "../components/CategoryBreakdown";
import { HelpPopover } from "../components/HelpPopover";
import { formatNav, formatNumber, formatPct, formatPlainPct, formatPrice } from "../format";
import { requireHostedSignIn } from "../session";
import { DEFAULT_BOOK_NAV, formatShares, targetShares } from "../size";
import { btnOutline, btnPrimary, field } from "../ui";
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
  canMutate?: boolean;
  onOpenThesis: (slug: string) => void;
  onGoToTheses: () => void;
  onAddThesis: () => void;
}

const CONVICTION_CYCLE: Conviction[] = ["low", "medium", "high"];
const iconBtn =
  "inline-flex h-6 w-6 items-center justify-center rounded text-muted hover:bg-hover hover:text-ink disabled:opacity-50";

function statusClass(status: RiskPositionRow["status"]): string {
  if (status === "broken") return "text-crimson";
  if (status === "weakening") return "text-amber";
  return "text-forest";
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

export function PortfolioView({
  canMutate = true,
  onOpenThesis,
  onGoToTheses,
  onAddThesis,
}: PortfolioViewProps) {
  const [book, setBook] = useState<PortfolioLive | null>(null);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [alerts, setAlerts] = useState<CioAlert[]>([]);
  const [risk, setRisk] = useState<PortfolioRiskReport | null>(null);
  const [targetVol, setTargetVol] = useState(12);
  const [mode, setMode] = useState<SizingMode>("inverse_vol");
  const [maxGross, setMaxGross] = useState(100);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingNav, setEditingNav] = useState(false);
  const [navDraft, setNavDraft] = useState(String(DEFAULT_BOOK_NAV));
  const [editingTargetVol, setEditingTargetVol] = useState(false);
  const [targetVolDraft, setTargetVolDraft] = useState("12");
  const [showSuggested, setShowSuggested] = useState(false);
  const [editingSizeKey, setEditingSizeKey] = useState<string | null>(null);
  const [sizeDraft, setSizeDraft] = useState("");

  async function refreshBook() {
    const [live, nextPortfolio, nextAlerts] = await Promise.all([
      getPortfolioLive(),
      getPortfolio(),
      getAlerts(),
    ]);
    setBook(live);
    setPortfolio(nextPortfolio);
    setNavDraft(String(nextPortfolio.nav || DEFAULT_BOOK_NAV));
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
        warnings: ["No tickers on the active book."],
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
  const bookNav = portfolio?.nav || DEFAULT_BOOK_NAV;

  async function saveNav() {
    if (!requireHostedSignIn() || !canMutate) return;
    const nav = Number(navDraft);
    if (!Number.isFinite(nav) || nav <= 0) {
      setError("Book NAV must be greater than zero.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await patchPortfolio({ nav });
      setPortfolio(next);
      setNavDraft(String(next.nav));
      setEditingNav(false);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "NAV update failed");
    } finally {
      setBusy(false);
    }
  }

  async function saveTargetSize(row: RiskPositionRow) {
    if (!requireHostedSignIn() || !canMutate) return;
    const nextSize = Number(sizeDraft);
    if (!Number.isFinite(nextSize) || nextSize < 0) {
      setError("Target size cannot be negative.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const thesis = await getThesis(row.thesis_slug);
      const positions = thesis.positions.map((position) =>
        position.ticker.toUpperCase() === row.ticker.toUpperCase()
          ? { ...position, size_pct: nextSize }
          : position,
      );
      await sizeThesis(row.thesis_slug, { positions });
      setEditingSizeKey(null);
      await Promise.all([refreshBook(), refreshRisk()]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Size update failed");
    } finally {
      setBusy(false);
    }
  }

  async function cycleConviction(row: RiskPositionRow) {
    if (!requireHostedSignIn() || !canMutate) return;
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

  function saveTargetVol() {
    const next = Number(targetVolDraft);
    if (!Number.isFinite(next) || next < 5 || next > 25) {
      setError("Target vol must be between 5% and 25%.");
      return;
    }
    setError(null);
    setTargetVol(next);
    setEditingTargetVol(false);
  }

  async function suggestWeights() {
    setBusy(true);
    setError(null);
    try {
      await refreshRisk();
      setShowSuggested(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Weight suggestion failed");
    } finally {
      setBusy(false);
    }
  }

  const firstAlert = alerts[0];

  return (
    <div>
      <div className="px-6 py-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Portfolio</h2>
            <p className="mt-1 text-sm text-muted">
              Six-month realized vol, risk contribution, and vol-targeted sizing. No LLM inputs.
            </p>
          </div>
          {firstAlert ? (
            <p className="rounded-md bg-crimson/10 px-2 py-1 text-xs text-crimson">
              Invalidation broken · {firstAlert.thesis_title}
            </p>
          ) : null}
        </div>

        {error ? <p className="mt-3 text-sm text-crimson">{error}</p> : null}

        {bookEmpty ? (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border border-line bg-surface px-4 py-3">
            <p className="text-sm">Portfolio is empty. No thesis is running.</p>
            <div className="flex gap-2">
              <button type="button" className={btnOutline} onClick={onGoToTheses}>
                Go to Theses
              </button>
              <button type="button" className={btnPrimary} onClick={onAddThesis}>
                Add new thesis
              </button>
            </div>
          </div>
        ) : null}

        <section className="mt-4 border border-line bg-surface p-4">
          <div className="grid gap-4 md:grid-cols-5">
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Current portfolio vol</p>
              <p className="mono mt-1 text-lg">{risk ? formatPlainPct(risk.portfolio_vol_pct, 2) : "—"}</p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Target vol</p>
              {editingTargetVol ? (
                <div className="mt-1 flex items-center gap-1">
                  <input
                    className={`mono w-20 ${field}`}
                    type="number"
                    min={5}
                    max={25}
                    step={0.5}
                    value={targetVolDraft}
                    onChange={(event) => setTargetVolDraft(event.target.value)}
                  />
                  <button
                    type="button"
                    className={iconBtn}
                    aria-label="Save target vol"
                    onClick={saveTargetVol}
                  >
                    <Check size={14} />
                  </button>
                  <button
                    type="button"
                    className={iconBtn}
                    aria-label="Cancel target vol edit"
                    onClick={() => {
                      setTargetVolDraft(String(targetVol));
                      setEditingTargetVol(false);
                    }}
                  >
                    <X size={14} />
                  </button>
                </div>
              ) : (
                <div className="mt-1 flex items-center gap-1.5">
                  <p className="mono text-lg">{formatPlainPct(targetVol, 1)}</p>
                  <button
                    type="button"
                    className={iconBtn}
                    aria-label="Edit target vol"
                    onClick={() => {
                      setTargetVolDraft(String(targetVol));
                      setEditingTargetVol(true);
                    }}
                  >
                    <Pencil size={13} />
                  </button>
                </div>
              )}
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Gross / net exposure</p>
              <p className="mono mt-1 text-lg">
                {risk
                  ? `${formatPlainPct(risk.gross_exposure_pct)} / ${formatPlainPct(risk.net_exposure_pct)}`
                  : "—"}
              </p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Cash</p>
              <p className="mono mt-1 text-lg">{formatPlainPct(risk?.cash_pct ?? book?.cash_pct ?? 0)}</p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Book NAV</p>
              {editingNav ? (
                <div className="mt-1 flex items-center gap-1">
                  <input
                    className={`mono w-28 ${field}`}
                    type="number"
                    min={1}
                    step={1000}
                    value={navDraft}
                    onChange={(event) => setNavDraft(event.target.value)}
                  />
                  <button
                    type="button"
                    className={iconBtn}
                    aria-label="Save book NAV"
                    disabled={busy}
                    onClick={() => {
                      void saveNav();
                    }}
                  >
                    <Check size={14} />
                  </button>
                  <button
                    type="button"
                    className={iconBtn}
                    aria-label="Cancel book NAV edit"
                    onClick={() => {
                      setNavDraft(String(bookNav));
                      setEditingNav(false);
                    }}
                  >
                    <X size={14} />
                  </button>
                </div>
              ) : (
                <div className="mt-1 flex items-center gap-1.5">
                  <p className="mono text-lg">{formatNav(bookNav)}</p>
                  {canMutate ? (
                    <button
                      type="button"
                      className={iconBtn}
                      aria-label="Edit book NAV"
                      onClick={() => {
                        if (!requireHostedSignIn()) return;
                        setNavDraft(String(bookNav));
                        setEditingNav(true);
                      }}
                    >
                      <Pencil size={13} />
                    </button>
                  ) : null}
                </div>
              )}
            </div>
          </div>

          <div className="mt-4 grid gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] md:items-end">
            <div>
              <div className="mb-1 flex items-center gap-1 text-xs uppercase tracking-wide text-muted">
                <label htmlFor="sizing-method">Sizing method</label>
                <HelpPopover
                  label="What the sizing methods mean"
                  text="Equal-Risk / Inverse-Vol sizes each ticker so higher-volatility names get a smaller weight. Conviction still scales that inverse-vol weight. Scale Current keeps today's relative weights and only scales the book up or down until projected volatility matches the target. Both methods respect the gross and single-name caps."
                />
              </div>
              <select
                id="sizing-method"
                className={field}
                value={mode}
                onChange={(event) => setMode(event.target.value as SizingMode)}
              >
                <option value="inverse_vol">Equal-Risk / Inverse-Vol</option>
                <option value="scale_current">Scale Current</option>
              </select>
            </div>
            <div>
              <div className="mb-1 flex items-center gap-1 text-xs uppercase tracking-wide text-muted">
                <label htmlFor="gross-cap">Gross cap</label>
                <HelpPopover
                  label="What the gross cap means"
                  text="Unlevered 100% keeps recommended weights inside a fully invested book. Margin 150% allows recommended gross exposure up to 150% of NAV."
                />
              </div>
              <select
                id="gross-cap"
                className={field}
                value={maxGross}
                onChange={(event) => setMaxGross(Number(event.target.value))}
              >
                <option value={100}>Unlevered 100%</option>
                <option value={150}>Margin 150%</option>
              </select>
            </div>
            <button
              type="button"
              className={btnPrimary}
              disabled={busy || !risk || bookEmpty}
              onClick={() => {
                void suggestWeights();
              }}
            >
              Suggest weights
            </button>
          </div>

          {risk?.capped ? (
            <p className="mt-3 text-sm text-amber">
              Caps bind. Achievable vol {formatPlainPct(risk.achievable_vol_pct, 2)} versus{" "}
              {formatPlainPct(risk.target_vol_pct, 1)} target.
            </p>
          ) : null}
          {risk?.warnings.length ? (
            <ul className="mt-2 space-y-1 text-xs text-muted">
              {risk.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          ) : null}

          {showSuggested && risk ? (
            <p className="mt-3 text-sm text-muted">
              Suggested targets are shown next to target size. Projected vol{" "}
              {formatPlainPct(risk.projected_vol_pct, 2)}. Cash would be {formatPlainPct(risk.new_cash_pct)} if you
              follow them.
            </p>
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
                <th className="px-3 py-2">Target Size</th>
                {showSuggested ? <th className="px-3 py-2">Suggested target</th> : null}
                <th className="px-3 py-2">Risk Share %</th>
                {showSuggested ? <th className="px-3 py-2">Delta</th> : null}
                <th className="px-3 py-2">Live Price</th>
                <th className="px-3 py-2">P&amp;L %</th>
                <th className="px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody>
              {(risk?.positions ?? []).map((row) => {
                const sizeKey = `${row.thesis_slug}-${row.ticker}`;
                const editing = editingSizeKey === sizeKey;
                return (
                  <tr key={sizeKey} className="border-t border-line">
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
                          disabled={busy || !canMutate}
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
                    <td className="mono px-3 py-2">{formatNumber(row.ann_vol_pct, 1)}</td>
                    <td className="mono px-3 py-2">
                      {editing ? (
                        <div className="flex items-center gap-1.5">
                          <input
                            className={`mono w-20 ${field}`}
                            type="number"
                            min={0}
                            step={0.1}
                            value={sizeDraft}
                            onChange={(event) => setSizeDraft(event.target.value)}
                          />
                          <span className="text-muted">
                            {(() => {
                              const shares = targetShares(Number(sizeDraft) || 0, row.live_price, bookNav);
                              return shares == null ? "" : `(${formatShares(shares)} sh)`;
                            })()}
                          </span>
                          <button
                            type="button"
                            className={iconBtn}
                            aria-label={`Save ${row.ticker} target size`}
                            disabled={busy}
                            onClick={() => {
                              void saveTargetSize(row);
                            }}
                          >
                            <Check size={14} />
                          </button>
                          <button
                            type="button"
                            className={iconBtn}
                            aria-label={`Cancel ${row.ticker} target size`}
                            onClick={() => setEditingSizeKey(null)}
                          >
                            <X size={14} />
                          </button>
                        </div>
                      ) : (
                        <div className="flex items-center gap-1.5">
                          <span>
                            {formatPlainPct(row.current_size_pct)}
                            {(() => {
                              const shares = targetShares(row.current_size_pct, row.live_price, bookNav);
                              return shares == null ? "" : ` (${formatShares(shares)} sh)`;
                            })()}
                          </span>
                          {canMutate ? (
                            <button
                              type="button"
                              className={iconBtn}
                              aria-label={`Edit ${row.ticker} target size`}
                              disabled={busy}
                              onClick={() => {
                                if (!requireHostedSignIn()) return;
                                setEditingSizeKey(sizeKey);
                                setSizeDraft(String(row.current_size_pct));
                              }}
                            >
                              <Pencil size={13} />
                            </button>
                          ) : null}
                        </div>
                      )}
                    </td>
                    {showSuggested ? (
                      <td className="mono px-3 py-2">
                        {formatPlainPct(row.recommended_size_pct)}
                        {(() => {
                          const shares = targetShares(row.recommended_size_pct, row.live_price, bookNav);
                          return shares == null ? "" : ` (${formatShares(shares)} sh)`;
                        })()}
                      </td>
                    ) : null}
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <div className="h-1.5 w-16 bg-line">
                          <div
                            className={`h-1.5 ${riskShareClass(row.risk_share_pct)}`}
                            style={{ width: `${Math.max(0, Math.min(100, row.risk_share_pct))}%` }}
                          />
                        </div>
                        <span className={`mono ${row.risk_share_pct > 35 ? "text-amber" : ""}`}>
                          {formatNumber(row.risk_share_pct, 1)}
                        </span>
                      </div>
                    </td>
                    {showSuggested ? (
                      <td className={`mono px-3 py-2 ${row.delta_pct < 0 ? "text-crimson" : "text-forest"}`}>
                        {formatPct(row.delta_pct, 1)}
                      </td>
                    ) : null}
                    <td className="mono px-3 py-2">{formatPrice(row.live_price)}</td>
                    <td className={`mono px-3 py-2 ${(row.pnl_pct ?? 0) < 0 ? "text-crimson" : "text-forest"}`}>
                      {formatPct(row.pnl_pct)}
                    </td>
                    <td className={`px-3 py-2 capitalize ${statusClass(row.status)}`}>{row.status}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {risk && risk.positions.length === 0 ? (
            <p className="px-3 py-6 text-sm text-muted">No tickers on the active book.</p>
          ) : null}
          {!book ? <p className="px-3 py-6 text-sm text-muted">Loading portfolio…</p> : null}
          {book && !bookEmpty && !risk ? (
            <p className="px-3 py-6 text-sm text-muted">Loading risk report…</p>
          ) : null}
          {!risk && bookEmpty ? (
            <p className="px-3 py-6 text-sm text-muted">No tickers on the active book.</p>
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
                        {risk.correlation_matrix.values[rowIndex]?.map((value, colIndex) => {
                          const sameAsset = rowIndex === colIndex;
                          return (
                            <td
                              key={`${rowTicker}-${risk.correlation_matrix.tickers[colIndex]}`}
                              className={`mono px-1 py-1 text-center ${sameAsset ? "bg-paper text-muted" : corrColor(value)}`}
                            >
                              {sameAsset ? "—" : formatNumber(value, 2)}
                            </td>
                          );
                        })}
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
                  {pair.ticker_a}/{pair.ticker_b} {formatNumber(pair.correlation, 2)}
                </span>
              ))}
              {risk && risk.high_corr_pairs.length === 0 ? (
                <span className="text-xs text-muted">No pair with |corr| ≥ 0.70</span>
              ) : null}
            </div>
          </section>

          <CategoryBreakdown embedded exposures={book?.category_exposures ?? []} />
        </div>

        {book || portfolio ? (
          <AllocationStrip
            cashPct={book?.cash_pct ?? portfolio?.cash_pct ?? 0}
            exposures={book?.tag_exposures ?? []}
            alerts={alerts}
          />
        ) : null}
      </div>
    </div>
  );
}
