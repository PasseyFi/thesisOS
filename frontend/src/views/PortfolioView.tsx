import { Check, ChevronDown, ChevronRight, Loader2, Pencil, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  getPortfolio,
  getPortfolioLive,
  getPortfolioRisk,
  getTheses,
  getThesis,
  patchPortfolio,
  sizeThesis,
} from "../api";
import { AlertBanner } from "../components/AlertBanner";
import { CategoryBreakdown } from "../components/CategoryBreakdown";
import { HelpPopover } from "../components/HelpPopover";
import {
  formatCheckedAgo,
  formatNav,
  formatNumber,
  formatPct,
  formatPlainPct,
  formatPrice,
} from "../format";
import { requireHostedSignIn } from "../session";
import { DEFAULT_BOOK_NAV, formatShares, targetShares } from "../size";
import { btnOutline, btnPrimary, field } from "../ui";
import type {
  AssetCategory,
  CategoryExposure,
  Direction,
  Portfolio,
  PortfolioLive,
  PortfolioRiskReport,
  PortfolioRowStatus,
  RiskPositionRow,
  SizingMode,
  Thesis,
  ThesisCorrPair,
  ThesisRiskRow,
} from "../types";

interface PortfolioViewProps {
  canMutate?: boolean;
  onOpenThesis: (slug: string) => void;
  onGoToTheses: () => void;
  onAddThesis: () => void;
}

interface Diagnostic {
  id: string;
  tone: "crimson" | "amber";
  text: string;
  action?: string;
  onAction?: () => void;
}

const OPEN_STATUSES = new Set(["active", "watching", "candidate"]);
const DEFAULT_MAX_GROSS = 100;
const CATEGORY_ORDER: AssetCategory[] = ["stock", "metals", "bonds", "misc"];
const iconBtn =
  "inline-flex h-6 w-6 items-center justify-center rounded text-muted hover:bg-hover hover:text-ink disabled:opacity-50";

const EMPTY_RISK = (cashPct: number, targetVol: number, mode: SizingMode): PortfolioRiskReport => ({
  portfolio_vol_pct: 0,
  target_vol_pct: targetVol,
  achievable_vol_pct: 0,
  capped: false,
  gross_exposure_pct: 0,
  net_exposure_pct: 0,
  cash_pct: cashPct,
  projected_vol_pct: 0,
  new_cash_pct: cashPct,
  mode,
  max_gross_pct: DEFAULT_MAX_GROSS,
  max_single_pos_pct: 25,
  positions: [],
  theses: [],
  correlation_matrix: { tickers: [], values: [] },
  high_corr_pairs: [],
  thesis_correlation_matrix: { slugs: [], titles: [], values: [] },
  thesis_corr_pairs: [],
  stress_tests: [],
  warnings: ["No tickers on the active book."],
});

function statusClass(status: RiskPositionRow["status"]): string {
  if (status === "broken") return "text-crimson";
  if (status === "weakening") return "text-amber";
  return "text-forest";
}

function corrColor(value: number): string {
  if (value >= 0.7) return "bg-crimson/80 text-paper";
  if (value >= 0.4) return "bg-amber/70 text-ink";
  if (value <= -0.3) return "bg-slate text-paper";
  return "bg-paper text-muted";
}

function shortTitle(title: string): string {
  if (title.length <= 18) return title;
  return `${title.slice(0, 16)}…`;
}

function CellLoader({ label }: { label: string }) {
  return (
    <span className="inline-flex text-muted" aria-label={label} title={label}>
      <Loader2 size={14} className="animate-spin" aria-hidden="true" />
    </span>
  );
}

function thesisRowStatus(thesis: Thesis): PortfolioRowStatus {
  if (thesis.observables.some((item) => item.kind === "invalidation" && item.status === "broken")) {
    return "broken";
  }
  if (thesis.observables.some((item) => item.status === "weakening")) {
    return "weakening";
  }
  return "intact";
}

function lastChecked(thesis: Thesis): string | null {
  const stamps = thesis.observables
    .map((item) => item.last_checked)
    .filter((value): value is string => Boolean(value));
  if (stamps.length === 0) return null;
  return stamps.reduce((latest, stamp) => (stamp > latest ? stamp : latest));
}

function bookPositions(thesis: Thesis) {
  if (!OPEN_STATUSES.has(thesis.status)) return [];
  return thesis.positions.filter((position) => {
    if (!position.ticker.trim()) return false;
    return thesis.status === "active" || position.size_pct > 0;
  });
}

function localCategoryExposures(theses: Thesis[]): CategoryExposure[] {
  const longPct: Partial<Record<AssetCategory, number>> = {};
  const shortPct: Partial<Record<AssetCategory, number>> = {};
  for (const thesis of theses) {
    if (!OPEN_STATUSES.has(thesis.status)) continue;
    for (const position of thesis.positions) {
      if (position.size_pct <= 0) continue;
      const bucket = position.direction === "short" ? shortPct : longPct;
      bucket[position.category] = (bucket[position.category] ?? 0) + position.size_pct;
    }
  }
  return CATEGORY_ORDER.flatMap((category) => {
    const longValue = Math.round((longPct[category] ?? 0) * 10000) / 10000;
    const shortValue = Math.round((shortPct[category] ?? 0) * 10000) / 10000;
    if (longValue === 0 && shortValue === 0) return [];
    return [
      {
        category,
        allocation_pct: Math.round((longValue + shortValue) * 10000) / 10000,
        long_pct: longValue,
        short_pct: shortValue,
        delta_pct: Math.round((longValue - shortValue) * 10000) / 10000,
      },
    ];
  });
}

function localExposure(theses: Thesis[]): { gross: number; net: number } {
  let gross = 0;
  let net = 0;
  for (const thesis of theses) {
    for (const position of bookPositions(thesis)) {
      gross += Math.abs(position.size_pct);
      net += position.direction === "short" ? -position.size_pct : position.size_pct;
    }
  }
  return { gross, net };
}

function thesisPnl(legs: RiskPositionRow[]): number | null {
  let weighted = 0;
  let capital = 0;
  for (const row of legs) {
    if (row.pnl_pct == null || row.current_size_pct <= 0) continue;
    weighted += row.pnl_pct * row.current_size_pct;
    capital += row.current_size_pct;
  }
  if (capital <= 0) return null;
  return Math.round((weighted / capital) * 100) / 100;
}

function liveLookup(book: PortfolioLive | null): Map<string, PortfolioLive["rows"][number]> {
  const lookup = new Map<string, PortfolioLive["rows"][number]>();
  for (const row of book?.rows ?? []) {
    lookup.set(`${row.thesis_slug}-${row.ticker.toUpperCase()}`, row);
  }
  return lookup;
}

function thesisNetSize(legs: RiskPositionRow[]): number {
  return legs.reduce(
    (sum, row) => sum + (row.side === "short" ? -row.current_size_pct : row.current_size_pct),
    0,
  );
}

function CorrMatrix({
  labels,
  values,
}: {
  labels: string[];
  values: number[][];
}) {
  return (
    <div className="overflow-x-auto">
      <table className="text-xs">
        <thead>
          <tr>
            <th className="px-1 py-1" />
            {labels.map((label) => (
              <th key={label} className="max-w-[5.5rem] truncate px-1 py-1 font-medium" title={label}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {labels.map((rowLabel, rowIndex) => (
            <tr key={rowLabel}>
              <th className="max-w-[7rem] truncate px-1 py-1 text-left font-medium" title={rowLabel}>
                {rowLabel}
              </th>
              {values[rowIndex]?.map((value, colIndex) => {
                const sameAsset = rowIndex === colIndex;
                return (
                  <td
                    key={`${rowLabel}-${labels[colIndex]}`}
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
  );
}

export function PortfolioView({
  canMutate = true,
  onOpenThesis,
  onGoToTheses,
  onAddThesis,
}: PortfolioViewProps) {
  const [book, setBook] = useState<PortfolioLive | null>(null);
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [theses, setTheses] = useState<Thesis[] | null>(null);
  const [risk, setRisk] = useState<PortfolioRiskReport | null>(null);
  const [pricesLoading, setPricesLoading] = useState(false);
  const [pricesReady, setPricesReady] = useState(false);
  const [riskLoading, setRiskLoading] = useState(false);
  const [targetVol, setTargetVol] = useState(12);
  const [mode, setMode] = useState<SizingMode>("inverse_vol");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingNav, setEditingNav] = useState(false);
  const [navDraft, setNavDraft] = useState(String(DEFAULT_BOOK_NAV));
  const [editingTargetVol, setEditingTargetVol] = useState(false);
  const [targetVolDraft, setTargetVolDraft] = useState("12");
  const [editingSizeKey, setEditingSizeKey] = useState<string | null>(null);
  const [sizeDraft, setSizeDraft] = useState("");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [showTickerMatrix, setShowTickerMatrix] = useState(false);

  async function refreshLocal() {
    const [nextPortfolio, nextTheses] = await Promise.all([getPortfolio(), getTheses()]);
    setPortfolio(nextPortfolio);
    setTheses(nextTheses);
    setNavDraft(String(nextPortfolio.nav || DEFAULT_BOOK_NAV));
    return nextTheses;
  }

  async function refreshPrices() {
    setPricesLoading(true);
    try {
      const live = await getPortfolioLive();
      setBook(live);
    } finally {
      setPricesLoading(false);
      setPricesReady(true);
    }
  }

  async function refreshRisk(nextTarget = targetVol, nextMode = mode) {
    setRiskLoading(true);
    try {
      const report = await getPortfolioRisk({
        targetVol: nextTarget,
        mode: nextMode,
        maxGross: DEFAULT_MAX_GROSS,
      });
      setRisk(report);
    } finally {
      setRiskLoading(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    refreshLocal()
      .then((nextTheses) => {
        if (cancelled) return;
        const hasRows = nextTheses.some((thesis) => bookPositions(thesis).length > 0);
        if (!hasRows) {
          setPricesReady(true);
          return;
        }
        return refreshPrices().catch((err: unknown) => {
          if (!cancelled) {
            setError(err instanceof Error ? err.message : "Failed to load live prices");
          }
        });
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load portfolio");
        }
      });
    return () => {
      cancelled = true;
    };
    // Initial local paint, then prices, then risk.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!theses || !pricesReady || pricesLoading) return;
    if (!theses.some((thesis) => bookPositions(thesis).length > 0)) {
      setRisk(EMPTY_RISK(portfolio?.cash_pct ?? 0, targetVol, mode));
      return;
    }
    refreshRisk().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Failed to load risk report");
    });
    // Reload risk after prices land and whenever sizing controls change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [theses, pricesReady, pricesLoading, targetVol, mode]);

  const localReady = theses != null && portfolio != null;
  const bookEmpty = Boolean(localReady && theses && !theses.some((thesis) => bookPositions(thesis).length > 0));
  const bookNav = portfolio?.nav || DEFAULT_BOOK_NAV;
  const localBook = theses ? localExposure(theses) : { gross: 0, net: 0 };
  const pricePending = Boolean(localReady && !bookEmpty && (!pricesReady || pricesLoading));
  const volPending = Boolean(localReady && !bookEmpty && (riskLoading || !risk));

  const grouped = useMemo(() => {
    if (risk) {
      const bySlug = new Map<string, RiskPositionRow[]>();
      for (const row of risk.positions) {
        const list = bySlug.get(row.thesis_slug) ?? [];
        list.push(row);
        bySlug.set(row.thesis_slug, list);
      }
      return [...risk.theses]
        .sort((left, right) => right.capital_weight_pct - left.capital_weight_pct)
        .map((thesis) => ({ thesis, legs: bySlug.get(thesis.thesis_slug) ?? [] }));
    }
    if (!theses) return [];
    const prices = liveLookup(book);
    return theses
      .map((thesis) => {
        const positions = bookPositions(thesis);
        if (positions.length === 0) return null;
        const status = thesisRowStatus(thesis);
        const legs: RiskPositionRow[] = positions.map((position) => {
          const live = prices.get(`${thesis.slug}-${position.ticker.toUpperCase()}`);
          return {
            ticker: position.ticker.toUpperCase(),
            thesis_slug: thesis.slug,
            thesis_title: thesis.title,
            conviction: thesis.conviction,
            side: position.direction as Direction,
            current_size_pct: position.size_pct,
            signed_weight: position.direction === "short" ? -position.size_pct / 100 : position.size_pct / 100,
            ann_vol_pct: 0,
            risk_share_pct: 0,
            recommended_size_pct: position.size_pct,
            delta_pct: 0,
            live_price: live?.live_price ?? null,
            pnl_pct: live?.pnl_pct ?? null,
            status,
            recommended_risk_share_pct: 0,
          };
        });
        const capital = legs.reduce((sum, row) => sum + Math.abs(row.current_size_pct), 0);
        const thesisRow: ThesisRiskRow = {
          thesis_slug: thesis.slug,
          thesis_title: thesis.title,
          conviction: thesis.conviction,
          capital_weight_pct: capital,
          risk_share_pct: 0,
          thesis_vol_pct: 0,
          status,
          last_checked: lastChecked(thesis),
          observables_total: thesis.observables.length,
          observables_broken: thesis.observables.filter((item) => item.status === "broken").length,
          pnl_pct: thesisPnl(legs),
          recommended_capital_weight_pct: capital,
          recommended_risk_share_pct: 0,
        };
        return { thesis: thesisRow, legs };
      })
      .filter((item): item is { thesis: ThesisRiskRow; legs: RiskPositionRow[] } => item != null)
      .sort((left, right) => right.thesis.capital_weight_pct - left.thesis.capital_weight_pct);
  }, [book, risk, theses]);

  const diagnostics = useMemo((): Diagnostic[] => {
    if (!risk || bookEmpty) return [];
    const items: Diagnostic[] = [];
    const broken = [...risk.theses]
      .filter((thesis) => thesis.status === "broken")
      .sort((left, right) => right.risk_share_pct - left.risk_share_pct);
    if (broken[0]) {
      const thesis = broken[0];
      const extra = broken.length > 1 ? ` ${broken.length} theses have broken invalidations.` : "";
      items.push({
        id: `broken-${thesis.thesis_slug}`,
        tone: "crimson",
        text: `${thesis.thesis_title} has a broken invalidation (${formatCheckedAgo(thesis.last_checked)}) and drives ${formatNumber(thesis.risk_share_pct, 1)}% of book risk.${extra}`,
        action: "Review Thesis",
        onAction: () => onOpenThesis(thesis.thesis_slug),
      });
    }
    const volGap = risk.portfolio_vol_pct - risk.target_vol_pct;
    if (Math.abs(volGap) >= 0.5) {
      const direction = volGap > 0 ? "above" : "below";
      const signed = `${volGap > 0 ? "+" : ""}${formatNumber(volGap, 1)}%`;
      items.push({
        id: "vol-gap",
        tone: "amber",
        text: `Book vol is running ${signed} ${direction} your ${formatPlainPct(risk.target_vol_pct, 1)} target.`,
        action: "Edit target vol",
        onAction: () => {
          document.getElementById("vol-target")?.scrollIntoView({ behavior: "smooth", block: "start" });
          setTargetVolDraft(String(targetVol));
          setEditingTargetVol(true);
        },
      });
    }
    const pair = [...risk.thesis_corr_pairs].sort(
      (left, right) => Math.abs(right.correlation) - Math.abs(left.correlation),
    )[0];
    if (pair && Math.abs(pair.correlation) >= 0.4) {
      const left = risk.theses.find((thesis) => thesis.thesis_slug === pair.slug_a);
      const right = risk.theses.find((thesis) => thesis.thesis_slug === pair.slug_b);
      const combined = (left?.risk_share_pct ?? 0) + (right?.risk_share_pct ?? 0);
      items.push({
        id: `overlap-${pair.slug_a}-${pair.slug_b}`,
        tone: "amber",
        text: `Cross-thesis overlap: ${pair.title_a} and ${pair.title_b} are ${formatNumber(pair.correlation, 2)} correlated (${formatNumber(combined, 0)}% of book risk).`,
      });
    }
    return items.slice(0, 3);
  }, [bookEmpty, onOpenThesis, risk]);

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
      await refreshLocal();
      await refreshPrices();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Size update failed");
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
    setTargetVol(Math.round(next * 2) / 2);
    setEditingTargetVol(false);
  }

  function observableSummary(thesis: ThesisRiskRow): string {
    const checked = formatCheckedAgo(thesis.last_checked);
    if (thesis.observables_total === 0) return checked;
    return `${checked} · ${thesis.observables_broken}/${thesis.observables_total} broken`;
  }

  return (
    <div>
      <div className="px-6 py-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Portfolio</h2>
            <p className="mt-1 text-sm text-muted">
              What you own, what is broken, and where the book’s real risk sits.
            </p>
          </div>
        </div>

        {error ? (
          <div className="mt-3">
            <AlertBanner tone="destructive" title="Could not load the book">
              {error}
            </AlertBanner>
          </div>
        ) : null}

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
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Portfolio vol</p>
              <p className="mono mt-1 text-lg">
                {volPending ? <CellLoader label="Loading portfolio vol" /> : risk ? formatPlainPct(risk.portfolio_vol_pct, 2) : "—"}
              </p>
              <p className="text-xs text-muted">vs {formatPlainPct(targetVol, 1)} target</p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Gross / net</p>
              <p className="mono mt-1 text-lg">
                {localReady
                  ? `${formatPlainPct(risk?.gross_exposure_pct ?? localBook.gross)} / ${formatPlainPct(risk?.net_exposure_pct ?? localBook.net)}`
                  : "—"}
              </p>
            </div>
            <div>
              <p className="text-xs uppercase tracking-wide text-muted">Cash</p>
              <p className="mono mt-1 text-lg">
                {localReady ? formatPlainPct(risk?.cash_pct ?? portfolio?.cash_pct ?? 0) : "—"}
              </p>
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
        </section>

        {diagnostics.length > 0 ? (
          <section className="mt-4 space-y-2">
            {diagnostics.map((item) => (
              <AlertBanner
                key={item.id}
                tone={item.tone === "crimson" ? "destructive" : "warning"}
                title={item.tone === "crimson" ? "Action required" : "Watch"}
                action={
                  item.action && item.onAction ? (
                    <button type="button" className={btnOutline} onClick={item.onAction}>
                      {item.action}
                    </button>
                  ) : undefined
                }
              >
                {item.text}
              </AlertBanner>
            ))}
          </section>
        ) : null}

        <section className="mt-4 overflow-x-auto border border-line">
          <table className="w-full text-left text-sm">
            <thead className="bg-surface text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-2 py-2">Thesis / ticker</th>
                <th className="px-2 py-2">Status</th>
                <th className="px-2 py-2">Side</th>
                <th className="px-2 py-2">Vol %</th>
                <th className="px-2 py-2">Net size</th>
                <th className="px-2 py-2">
                  <span className="inline-flex items-center gap-1">
                    Suggested size
                    <HelpPopover
                      label="What suggested size means"
                      text="Preview weights for the current target vol and sizing method. They do not change the book until you edit a size yourself."
                    />
                  </span>
                </th>
                <th className="px-2 py-2">Live price</th>
                <th className="px-2 py-2">P&amp;L %</th>
              </tr>
            </thead>
            <tbody>
              {grouped.map(({ thesis, legs }) => {
                const open = !collapsed[thesis.thesis_slug];
                return (
                  <ThesisGroup
                    key={thesis.thesis_slug}
                    thesis={thesis}
                    legs={legs}
                    open={open}
                    busy={busy}
                    canMutate={canMutate}
                    bookNav={bookNav}
                    editingSizeKey={editingSizeKey}
                    sizeDraft={sizeDraft}
                    pricePending={pricePending}
                    volPending={volPending}
                    observableSummary={observableSummary(thesis)}
                    onToggle={() =>
                      setCollapsed((current) => ({
                        ...current,
                        [thesis.thesis_slug]: !current[thesis.thesis_slug],
                      }))
                    }
                    onOpenThesis={onOpenThesis}
                    onEditSize={(row) => {
                      if (!requireHostedSignIn()) return;
                      setEditingSizeKey(`${row.thesis_slug}-${row.ticker}`);
                      setSizeDraft(String(row.current_size_pct));
                    }}
                    onSizeDraft={setSizeDraft}
                    onSaveSize={(row) => {
                      void saveTargetSize(row);
                    }}
                    onCancelSize={() => setEditingSizeKey(null)}
                  />
                );
              })}
            </tbody>
          </table>
          {localReady && grouped.length === 0 && !bookEmpty ? (
            <p className="px-3 py-6 text-sm text-muted">No tickers on the active book.</p>
          ) : null}
          {!localReady ? <p className="px-3 py-6 text-sm text-muted">Loading portfolio…</p> : null}
        </section>

        <section id="vol-target" className="mt-6 border border-line bg-surface p-4">
          <div>
            <h3 className="text-lg">Vol target</h3>
            <p className="mt-1 text-sm text-muted">
              Preview suggested sizes for a target volatility. The book stays unchanged until you edit a size.
            </p>
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-2 sm:items-end">
            <div>
              <p className="mb-1 text-xs uppercase tracking-wide text-muted">Target vol</p>
              {editingTargetVol ? (
                <div className="flex items-center gap-1">
                  <input
                    id="target-vol"
                    className={`mono w-24 ${field}`}
                    type="number"
                    min={5}
                    max={25}
                    step={0.5}
                    value={targetVolDraft}
                    onChange={(event) => setTargetVolDraft(event.target.value)}
                  />
                  <span className="text-sm text-muted">%</span>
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
                <div className="flex items-center gap-1.5">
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
              <div className="mb-1 flex items-center gap-1 text-xs uppercase tracking-wide text-muted">
                <label htmlFor="sizing-method">Sizing method</label>
                <HelpPopover
                  label="What the sizing methods mean"
                  text="Equal-Risk / Inverse-Vol sizes each ticker so higher-volatility names get a smaller weight. Conviction still scales that inverse-vol weight. Scale Current keeps today's relative weights and only scales the book up or down until projected volatility matches the target."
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
          </div>

          {risk?.warnings.length ? (
            <div className="mt-3">
              <AlertBanner tone="warning" title="Risk warnings">
                <ul className="space-y-1">
                  {risk.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              </AlertBanner>
            </div>
          ) : null}
        </section>

        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <section className="border border-line bg-surface p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-lg">Cross-thesis correlation</h3>
              <button
                type="button"
                className="text-xs text-slate underline-offset-2 hover:underline"
                onClick={() => setShowTickerMatrix((value) => !value)}
              >
                {showTickerMatrix ? "Hide ticker matrix" : "Show full ticker matrix"}
              </button>
            </div>
            {volPending ? (
              <p className="mt-3 text-sm text-muted">
                <CellLoader label="Loading correlation" />
              </p>
            ) : risk && risk.thesis_correlation_matrix.slugs.length > 0 ? (
              <div className="mt-3">
                <CorrMatrix
                  labels={risk.thesis_correlation_matrix.titles.map(shortTitle)}
                  values={risk.thesis_correlation_matrix.values}
                />
              </div>
            ) : (
              <p className="mt-3 text-sm text-muted">No thesis correlation yet.</p>
            )}
            <div className="mt-3 flex flex-wrap gap-2">
              {(risk?.thesis_corr_pairs ?? []).map((pair: ThesisCorrPair) => (
                <span
                  key={`${pair.slug_a}-${pair.slug_b}`}
                  className="rounded-md border border-amber/50 bg-amber/15 px-2 py-0.5 text-xs text-amber"
                >
                  {pair.title_a} / {pair.title_b} {formatNumber(pair.correlation, 2)}
                </span>
              ))}
              {risk && risk.thesis_corr_pairs.length === 0 ? (
                <span className="text-xs text-muted">No cross-thesis pair with |corr| ≥ 0.40</span>
              ) : null}
            </div>
            {showTickerMatrix && risk && risk.correlation_matrix.tickers.length > 0 ? (
              <div className="mt-4 border-t border-line pt-4">
                <p className="mb-2 text-xs uppercase tracking-wide text-muted">Ticker matrix</p>
                <CorrMatrix labels={risk.correlation_matrix.tickers} values={risk.correlation_matrix.values} />
              </div>
            ) : null}
          </section>

          <section className="border border-line bg-surface p-4">
            <h3 className="text-lg">Macro stress tests</h3>
            {volPending ? (
              <p className="mt-3 text-sm text-muted">
                <CellLoader label="Loading stress tests" />
              </p>
            ) : risk && risk.stress_tests.length > 0 ? (
              <table className="mt-3 w-full text-left text-sm">
                <thead className="text-xs uppercase tracking-wide text-muted">
                  <tr>
                    <th className="py-1 pr-3 font-medium">Shock</th>
                    <th className="py-1 pr-3 font-medium">Beta</th>
                    <th className="py-1 font-medium">Est. P&amp;L</th>
                  </tr>
                </thead>
                <tbody>
                  {risk.stress_tests.map((row) => (
                    <tr key={row.name} className="border-t border-line">
                      <td className="py-2 pr-3">{row.name}</td>
                      <td className="mono py-2 pr-3">{row.beta == null ? "—" : formatNumber(row.beta, 2)}</td>
                      <td
                        className={`mono py-2 ${(row.estimated_pnl_pct ?? 0) < 0 ? "text-crimson" : "text-forest"}`}
                      >
                        {formatPct(row.estimated_pnl_pct)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="mt-3 text-sm text-muted">No stress tests yet.</p>
            )}
          </section>
        </div>

        <div className="mt-4">
          <CategoryBreakdown
            embedded
            exposures={book?.category_exposures ?? (theses ? localCategoryExposures(theses) : [])}
          />
        </div>
      </div>

    </div>
  );
}

function ThesisGroup({
  thesis,
  legs,
  open,
  busy,
  canMutate,
  bookNav,
  editingSizeKey,
  sizeDraft,
  pricePending,
  volPending,
  observableSummary,
  onToggle,
  onOpenThesis,
  onEditSize,
  onSizeDraft,
  onSaveSize,
  onCancelSize,
}: {
  thesis: ThesisRiskRow;
  legs: RiskPositionRow[];
  open: boolean;
  busy: boolean;
  canMutate: boolean;
  bookNav: number;
  editingSizeKey: string | null;
  sizeDraft: string;
  pricePending: boolean;
  volPending: boolean;
  observableSummary: string;
  onToggle: () => void;
  onOpenThesis: (slug: string) => void;
  onEditSize: (row: RiskPositionRow) => void;
  onSizeDraft: (value: string) => void;
  onSaveSize: (row: RiskPositionRow) => void;
  onCancelSize: () => void;
}) {
  const netSize = thesisNetSize(legs);
  return (
    <>
      <tr className="border-t border-line bg-surface">
        <td className="px-2 py-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              className={iconBtn}
              aria-label={open ? `Collapse ${thesis.thesis_title}` : `Expand ${thesis.thesis_title}`}
              onClick={onToggle}
            >
              {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
            </button>
            <button
              type="button"
              className="text-left font-medium text-slate underline-offset-2 hover:underline"
              onClick={() => onOpenThesis(thesis.thesis_slug)}
            >
              {thesis.thesis_title}
            </button>
          </div>
        </td>
        <td className={`px-2 py-2 ${statusClass(thesis.status)}`}>
          <div className="capitalize">{thesis.status}</div>
          <div className="text-xs text-muted">{observableSummary}</div>
        </td>
        <td className="px-2 py-2 text-muted">—</td>
        <td className="mono px-2 py-2">
          {volPending ? <CellLoader label={`Loading ${thesis.thesis_title} vol`} /> : formatNumber(thesis.thesis_vol_pct, 1)}
        </td>
        <td className="mono px-2 py-2">{formatPct(netSize, 1)}</td>
        <td className="mono px-2 py-2">
          {volPending ? (
            <CellLoader label={`Loading ${thesis.thesis_title} suggested size`} />
          ) : (
            formatPlainPct(thesis.recommended_capital_weight_pct)
          )}
        </td>
        <td className="px-2 py-2 text-muted">—</td>
        <td className={`mono px-2 py-2 ${(thesis.pnl_pct ?? 0) < 0 ? "text-crimson" : "text-forest"}`}>
          {pricePending ? <CellLoader label={`Loading ${thesis.thesis_title} P and L`} /> : formatPct(thesis.pnl_pct)}
        </td>
      </tr>
      {open
        ? legs.map((row) => {
            const sizeKey = `${row.thesis_slug}-${row.ticker}`;
            const editing = editingSizeKey === sizeKey;
            return (
              <tr key={sizeKey} className="border-t border-line">
                <td className="mono px-2 py-2 pl-10">{row.ticker}</td>
                <td className={`px-2 py-2 capitalize ${statusClass(row.status)}`}>{row.status}</td>
                <td className={`px-2 py-2 ${row.side === "short" ? "text-crimson" : "text-forest"}`}>{row.side}</td>
                <td className="mono px-2 py-2">
                  {volPending ? <CellLoader label={`Loading ${row.ticker} vol`} /> : formatNumber(row.ann_vol_pct, 1)}
                </td>
                <td className="mono whitespace-nowrap px-2 py-2">
                  {editing ? (
                    <div className="flex items-center gap-1.5">
                      <input
                        className={`mono w-20 ${field}`}
                        type="number"
                        min={0}
                        step={0.1}
                        value={sizeDraft}
                        onChange={(event) => onSizeDraft(event.target.value)}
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
                        onClick={() => onSaveSize(row)}
                      >
                        <Check size={14} />
                      </button>
                      <button
                        type="button"
                        className={iconBtn}
                        aria-label={`Cancel ${row.ticker} target size`}
                        onClick={onCancelSize}
                      >
                        <X size={14} />
                      </button>
                    </div>
                  ) : (
                    <div className="flex items-center gap-1.5">
                      <span>{formatPlainPct(row.current_size_pct)}</span>
                      {canMutate ? (
                        <button
                          type="button"
                          className={iconBtn}
                          aria-label={`Edit ${row.ticker} target size`}
                          disabled={busy}
                          onClick={() => onEditSize(row)}
                        >
                          <Pencil size={13} />
                        </button>
                      ) : null}
                    </div>
                  )}
                </td>
                <td className="mono px-2 py-2">
                  {volPending ? (
                    <CellLoader label={`Loading ${row.ticker} suggested size`} />
                  ) : (
                    formatPlainPct(row.recommended_size_pct)
                  )}
                </td>
                <td className="mono px-2 py-2">
                  {pricePending ? <CellLoader label={`Loading ${row.ticker} price`} /> : formatPrice(row.live_price)}
                </td>
                <td className={`mono px-2 py-2 ${(row.pnl_pct ?? 0) < 0 ? "text-crimson" : "text-forest"}`}>
                  {pricePending ? <CellLoader label={`Loading ${row.ticker} P and L`} /> : formatPct(row.pnl_pct)}
                </td>
              </tr>
            );
          })
        : null}
    </>
  );
}

