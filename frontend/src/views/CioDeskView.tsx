import { Check, Pencil, Share2, Trash2, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  buildIcCase,
  closeThesis,
  deleteThesis,
  exportDossierUrl,
  getChangelog,
  getPortfolio,
  getTheses,
  getThesisCharts,
  patchThesis,
  sizeThesis,
  runRiskCheck,
  runWatchtower,
} from "../api";
import { ChangelogFeed } from "../components/ChangelogFeed";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { DeskActionBar } from "../components/DeskActionBar";
import { ObservableList } from "../components/ObservableList";
import { RangeGaugeBar } from "../components/RangeGaugeBar";
import { RunBadge } from "../components/RunBadge";
import { LegsChart, ThesisSupportChart } from "../components/VisualBrief";
import { requireHostedSignIn } from "../session";
import { ASSET_CATEGORIES, inferAssetCategory } from "../category";
import { DEFAULT_BOOK_NAV, formatShares, formatTargetSize, targetShares } from "../size";
import { btnDanger, btnOutline, btnPrimary, btnSm, field, textarea } from "../ui";
import type {
  AssetCategory,
  ChangelogEntry,
  CloseStatus,
  Direction,
  ExecutionMeta,
  Observable,
  ObservableKind,
  Position,
  Thesis,
  ThesisCharts,
} from "../types";

type Filter = "active" | "watching";
type DossierTab = "sources" | "changelog";

function needsReview(thesis: Thesis): boolean {
  return thesis.observables.some(
    (item) => item.status === "broken" || item.status === "weakening",
  );
}

function isOpen(thesis: Thesis): boolean {
  return thesis.status === "active" || thesis.status === "watching" || thesis.status === "candidate";
}

interface CioDeskViewProps {
  canMutate?: boolean;
  focusSlug?: string | null;
  onSelectSlug?: (slug: string) => void;
  onBack?: () => void;
  onAddThesis?: () => void;
  onOpenCopilot?: () => void;
}

export function CioDeskView({
  canMutate = true,
  focusSlug = null,
  onSelectSlug,
  onBack,
  onAddThesis,
  onOpenCopilot,
}: CioDeskViewProps) {
  const [theses, setTheses] = useState<Thesis[]>([]);
  const [selectedSlug, setSelectedSlug] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("active");
  const [changelog, setChangelog] = useState<ChangelogEntry[]>([]);
  const [tab, setTab] = useState<DossierTab>("sources");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [closeOpen, setCloseOpen] = useState(false);
  const [closeNote, setCloseNote] = useState("");
  const [closeStatus, setCloseStatus] = useState<CloseStatus>("closed");
  const [deleteSlug, setDeleteSlug] = useState<string | null>(null);
  const [listCloseSlug, setListCloseSlug] = useState<string | null>(null);
  const [execution, setExecution] = useState<ExecutionMeta | null>(null);
  const [editingTitle, setEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState("");
  const [editingCore, setEditingCore] = useState(false);
  const [coreDraft, setCoreDraft] = useState("");
  const [editingBear, setEditingBear] = useState(false);
  const [bearDraft, setBearDraft] = useState("");
  const [editingTags, setEditingTags] = useState(false);
  const [tagsDraft, setTagsDraft] = useState("");
  const [editingObservables, setEditingObservables] = useState(false);
  const [observableDraft, setObservableDraft] = useState<Observable[]>([]);
  const [newObservableKind, setNewObservableKind] = useState<ObservableKind>("invalidation");
  const [newObservableText, setNewObservableText] = useState("");
  const [editingTickers, setEditingTickers] = useState(false);
  const [editingSizeTicker, setEditingSizeTicker] = useState<string | null>(null);
  const [sizeDraft, setSizeDraft] = useState("");
  const [tickerDraft, setTickerDraft] = useState<Position[]>([]);
  const [bookNav, setBookNav] = useState(DEFAULT_BOOK_NAV);
  const [newTicker, setNewTicker] = useState("");
  const [newTickerSide, setNewTickerSide] = useState<Direction>("long");
  const [newTickerRole, setNewTickerRole] = useState("");
  const [newTickerCategory, setNewTickerCategory] = useState<AssetCategory>("misc");
  const [buildStep, setBuildStep] = useState<string | null>(null);
  const [charts, setCharts] = useState<ThesisCharts | null>(null);
  const [chartsLoading, setChartsLoading] = useState(false);
  const [bookLoaded, setBookLoaded] = useState(false);

  const selected = theses.find((thesis) => thesis.slug === selectedSlug) ?? null;

  const visible = useMemo(() => {
    return theses.filter((thesis) => {
      if (!isOpen(thesis)) return false;
      if (filter === "active") return thesis.status === "active";
      return thesis.status === "watching" || thesis.status === "candidate";
    });
  }, [theses, filter]);

  useEffect(() => {
    if (!focusSlug) return;
    const focused = theses.find((thesis) => thesis.slug === focusSlug);
    if (!focused) return;
    if (focused.status === "watching" || focused.status === "candidate") setFilter("watching");
    else if (focused.status === "active") setFilter("active");
  }, [focusSlug, theses]);

  useEffect(() => {
    setSelectedSlug(focusSlug);
  }, [focusSlug]);

  async function refreshBook(preferSlug?: string) {
    const nextTheses = await getTheses();
    setTheses(nextTheses);
    const open = nextTheses.filter(isOpen);
    const nextSlug =
      preferSlug && open.some((thesis) => thesis.slug === preferSlug)
        ? preferSlug
        : selectedSlug && open.some((thesis) => thesis.slug === selectedSlug)
          ? selectedSlug
          : null;
    setSelectedSlug(nextSlug);
  }

  useEffect(() => {
    getPortfolio()
      .then((portfolio) => setBookNav(portfolio.nav || DEFAULT_BOOK_NAV))
      .catch(() => setBookNav(DEFAULT_BOOK_NAV));
  }, [selected?.updated_at]);

  useEffect(() => {
    refreshBook(focusSlug ?? undefined)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load the book");
      })
      .finally(() => setBookLoaded(true));
    // Initial book load only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusSlug]);

  useEffect(() => {
    if (!selectedSlug) {
      setChangelog([]);
      return;
    }
    getChangelog(selectedSlug)
      .then(setChangelog)
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Failed to load changelog");
      });
  }, [selectedSlug, selected?.updated_at]);

  useEffect(() => {
    setEditingCore(false);
    setEditingTags(false);
    setEditingObservables(false);
    setEditingTickers(false);
    setEditingSizeTicker(null);
    setNewObservableText("");
    setNewTicker("");
    setNewTickerRole("");
  }, [selectedSlug]);

  useEffect(() => {
    if (!selectedSlug) {
      setCharts(null);
      return;
    }
    let cancelled = false;
    setCharts(null);
    setChartsLoading(true);
    getThesisCharts(selectedSlug)
      .then((payload) => {
        if (!cancelled) setCharts(payload);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setCharts(null);
        setError(err instanceof Error ? err.message : "Failed to load visual brief");
      })
      .finally(() => {
        if (!cancelled) setChartsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedSlug, selected?.updated_at]);

  async function runDesk(action: () => Promise<{ execution?: ExecutionMeta | null } | unknown>) {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const result = await action();
      if (result && typeof result === "object" && "execution" in result) {
        setExecution((result as { execution?: ExecutionMeta | null }).execution ?? null);
      }
      await refreshBook(selected.slug);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Agent action failed");
    } finally {
      setBusy(false);
      setBuildStep(null);
    }
  }

  async function runBuildIcCase() {
    if (!requireHostedSignIn()) return;
    if (!selected) return;
    const steps = [
      "Gathering live context",
      "Constructing the directional expression",
      "Writing the bear case and observables",
    ];
    let index = 0;
    setBuildStep(steps[0]);
    const timer = window.setInterval(() => {
      index = Math.min(index + 1, steps.length - 1);
      setBuildStep(steps[index]);
    }, 4000);
    try {
      await runDesk(() => buildIcCase(selected.slug));
    } finally {
      window.clearInterval(timer);
    }
  }

  async function savePatch(payload: Parameters<typeof patchThesis>[1]): Promise<boolean> {
    if (!requireHostedSignIn() || !canMutate) return false;
    if (!selected) return false;
    setBusy(true);
    setError(null);
    try {
      await patchThesis(selected.slug, payload);
      await refreshBook(selected.slug);
      return true;
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Thesis update failed");
      return false;
    } finally {
      setBusy(false);
    }
  }

  function pendingTicker(): Position | null {
    const ticker = newTicker.trim().toUpperCase();
    if (!ticker) return null;
    return {
      ticker,
      direction: newTickerSide,
      size_pct: 0,
      role: newTickerRole.trim() || "added by CIO",
      entry_price: null,
      invalidation_price: null,
      leg_type: "primary",
      rationale: "",
      category: newTickerCategory,
    };
  }

  function addPendingTicker(): boolean {
    const pending = pendingTicker();
    if (!pending) return false;
    if (tickerDraft.some((item) => item.ticker === pending.ticker)) {
      setError(`${pending.ticker} is already on this thesis.`);
      return false;
    }
    setTickerDraft((rows) => [...rows, pending]);
    setNewTicker("");
    setNewTickerRole("");
    setNewTickerCategory("misc");
    setError(null);
    return true;
  }

  function positionsForSave(): Position[] | null {
    const pending = pendingTicker();
    if (!pending) return tickerDraft;
    if (tickerDraft.some((item) => item.ticker === pending.ticker)) {
      setError(`${pending.ticker} is already on this thesis.`);
      return null;
    }
    return [...tickerDraft, pending];
  }

  function addPendingObservable(): boolean {
    if (!selected) return false;
    const description = newObservableText.trim();
    if (!description) return false;
    setObservableDraft((rows) => [
      ...rows,
      {
        id: `${selected.slug}-edit-${Date.now()}`,
        kind: newObservableKind,
        description,
        rule_type: "qualitative",
        ticker: null,
        operator: null,
        threshold: null,
        days: 1,
        status: "holding",
        evidence: "",
        last_checked: null,
        data_source: "",
      },
    ]);
    setNewObservableText("");
    return true;
  }

  function observablesForSave(): Observable[] {
    if (!selected) return observableDraft;
    const description = newObservableText.trim();
    if (!description) return observableDraft;
    return [
      ...observableDraft,
      {
        id: `${selected.slug}-edit-${Date.now()}`,
        kind: newObservableKind,
        description,
        rule_type: "qualitative",
        ticker: null,
        operator: null,
        threshold: null,
        days: 1,
        status: "holding",
        evidence: "",
        last_checked: null,
        data_source: "",
      },
    ];
  }

  async function confirmClose(slug?: string) {
    const target = slug ?? selected?.slug;
    if (!target || !closeNote.trim()) {
      setError("A post-mortem note is required to close the thesis.");
      return;
    }
    if (!requireHostedSignIn() || !canMutate) return;
    setBusy(true);
    setError(null);
    try {
      await closeThesis(target, { close_note: closeNote.trim(), status: closeStatus });
      setCloseOpen(false);
      setListCloseSlug(null);
      setCloseNote("");
      await refreshBook(target);
      if (focusSlug === target) onBack?.();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not close thesis");
    } finally {
      setBusy(false);
    }
  }

  async function confirmDelete(slug: string) {
    if (!requireHostedSignIn() || !canMutate) return;
    setBusy(true);
    setError(null);
    try {
      await deleteThesis(slug);
      setDeleteSlug(null);
      await refreshBook();
      if (focusSlug === slug) onBack?.();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not delete thesis");
    } finally {
      setBusy(false);
    }
  }

  if (!focusSlug) {
    return (
      <div className="px-6 py-6">
        {error ? <p className="mb-3 text-sm text-crimson">{error}</p> : null}
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Theses</h2>
            <p className="mt-1 text-sm text-muted">Open a thesis to work the dossier. Share opens the HTML memo.</p>
          </div>
          {onAddThesis ? (
            <button type="button" className={btnPrimary} onClick={onAddThesis}>
              Add new thesis
            </button>
          ) : null}
        </div>
        <div className="mt-5 inline-flex rounded-lg bg-hover p-1">
          {(
            [
              ["active", "Active"],
              ["watching", "Watching"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              className={`h-8 rounded-md px-3 text-sm ${filter === value ? "bg-surface text-ink shadow-xs" : "text-muted"}`}
              onClick={() => setFilter(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="mt-5 space-y-3">
          {!bookLoaded ? <p className="text-sm text-muted">Loading theses…</p> : null}
          {bookLoaded && visible.length === 0 ? (
            <p className="text-sm text-muted">
              {theses.filter(isOpen).length === 0 ? "No thesis is running." : "No theses in this filter."}
            </p>
          ) : null}
          {visible.map((thesis) => (
            <article key={thesis.slug} className="rounded-xl border border-line bg-surface p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs uppercase tracking-[0.16em] text-muted">{thesis.market}</p>
                  <button
                    type="button"
                    className="mt-1 text-left text-lg font-semibold tracking-tight hover:underline"
                    onClick={() => onSelectSlug?.(thesis.slug)}
                  >
                    {thesis.title}
                  </button>
                  <p className="mt-1 text-xs text-muted">
                    {thesis.status} · visibility: {thesis.visibility}
                  </p>
                  {needsReview(thesis) ? <p className="mt-1 text-xs text-amber">Needs review</p> : null}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className={btnOutline} onClick={() => onSelectSlug?.(thesis.slug)}>
                    Open
                  </button>
                  <button
                    type="button"
                    className={btnOutline}
                    onClick={() => window.open(exportDossierUrl(thesis.slug), "_blank", "noopener,noreferrer")}
                  >
                    <Share2 size={14} aria-hidden="true" />
                    Share
                  </button>
                  {thesis.status === "watching" || thesis.status === "candidate" ? (
                    <>
                      <button
                        type="button"
                        className={btnPrimary}
                        disabled={busy || !canMutate}
                        onClick={() => {
                          if (!requireHostedSignIn()) return;
                          setBusy(true);
                          void patchThesis(thesis.slug, { status: "active" })
                            .then(() => refreshBook())
                            .catch((err: unknown) => {
                              setError(err instanceof Error ? err.message : "Could not move thesis to active");
                            })
                            .finally(() => setBusy(false));
                        }}
                      >
                        Activate
                      </button>
                      <button
                        type="button"
                        className={`${btnDanger} px-2.5`}
                        aria-label={`Delete ${thesis.title}`}
                        title="Delete"
                        disabled={busy || !canMutate}
                        onClick={() => {
                          if (!requireHostedSignIn()) return;
                          setDeleteSlug(thesis.slug);
                          setListCloseSlug(null);
                        }}
                      >
                        <Trash2 size={16} aria-hidden="true" />
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      className={btnDanger}
                      disabled={busy || !canMutate}
                      onClick={() => {
                        if (!requireHostedSignIn()) return;
                        setListCloseSlug(thesis.slug);
                        setDeleteSlug(null);
                        setCloseNote("");
                        setCloseStatus(
                          thesis.observables.some(
                            (item) => item.kind === "invalidation" && item.status === "broken",
                          )
                            ? "invalidated"
                            : "closed",
                        );
                      }}
                    >
                      Close
                    </button>
                  )}
                </div>
              </div>
              <p className="mt-3 text-sm text-muted">{thesis.core_thesis}</p>
            </article>
          ))}
        </div>
        {deleteSlug ? (
          <ConfirmDialog
            title="Delete thesis"
            confirmLabel="Confirm delete"
            busy={busy}
            onConfirm={() => {
              void confirmDelete(deleteSlug);
            }}
            onCancel={() => setDeleteSlug(null)}
          >
            <p className="mt-2 text-sm text-muted">
              This watching thesis has not been run. Delete removes the dossier instead of moving it to Closed.
            </p>
          </ConfirmDialog>
        ) : null}
        {listCloseSlug ? (
          <ConfirmDialog
            title="Close thesis"
            confirmLabel="Confirm close"
            busy={busy}
            onConfirm={() => {
              void confirmClose(listCloseSlug);
            }}
            onCancel={() => setListCloseSlug(null)}
          >
            <label className="mt-3 block text-sm">
              Exit status
              <select
                className={`mt-1 ${field}`}
                value={closeStatus}
                onChange={(event) => setCloseStatus(event.target.value as CloseStatus)}
              >
                <option value="closed">closed</option>
                <option value="invalidated">invalidated</option>
                <option value="validated">validated</option>
              </select>
            </label>
            <label className="mt-3 block text-sm">
              Post-mortem note
              <textarea
                className={`mt-1 h-24 ${textarea}`}
                value={closeNote}
                onChange={(event) => setCloseNote(event.target.value)}
              />
            </label>
          </ConfirmDialog>
        ) : null}
      </div>
    );
  }

  return (
    <div>
      {error ? <p className="border-b border-crimson px-6 py-2 text-sm text-crimson">{error}</p> : null}
      <div className="px-6 py-5">
          {!selected ? (
            <p className="text-sm text-muted">
              {!bookLoaded ? "Loading thesis…" : "This thesis is not on the open book."}
            </p>
          ) : (
            <div className="space-y-6">
              <button type="button" className={btnOutline} onClick={() => onBack?.()}>
                Back to list
              </button>
              <header className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="text-xs uppercase tracking-[0.16em] text-muted">{selected.market}</p>
                  {editingTitle ? (
                    <div className="mt-1">
                      <input
                        className={field}
                        value={titleDraft}
                        onChange={(event) => setTitleDraft(event.target.value)}
                      />
                      <div className="mt-2 flex gap-2">
                        <button
                          type="button"
                          className={`${btnOutline} ${btnSm}`}
                          disabled={busy}
                          onClick={() => {
                            void savePatch({ title: titleDraft }).then((ok) => {
                              if (ok) setEditingTitle(false);
                            });
                          }}
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          className={`${btnOutline} ${btnSm}`}
                          onClick={() => setEditingTitle(false)}
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-2xl font-semibold tracking-tight">{selected.title}</h2>
                      <button
                        type="button"
                        className="border border-line px-2 py-0.5 text-xs text-muted"
                        onClick={() => {
                          setTitleDraft(selected.title);
                          setEditingTitle(true);
                        }}
                      >
                        Edit
                      </button>
                    </div>
                  )}
                  <p className="mt-1 text-sm text-muted">
                    {selected.stance} · {selected.timeframe} · {selected.status}
                    {selected.forked_from ? ` · forked from ${selected.forked_from}` : ""}
                  </p>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    {editingTags ? (
                      <>
                        <input
                          className={`min-w-[16rem] ${field}`}
                          value={tagsDraft}
                          onChange={(event) => setTagsDraft(event.target.value)}
                          placeholder="ai-capex, uranium, us-rates"
                        />
                        <button
                          type="button"
                          className={`${btnOutline} ${btnSm}`}
                          disabled={busy}
                          onClick={() => {
                            void savePatch({
                              theme_tags: tagsDraft
                                .split(",")
                                .map((tag) => tag.trim())
                                .filter(Boolean),
                            }).then((ok) => {
                              if (ok) setEditingTags(false);
                            });
                          }}
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          className={`${btnOutline} ${btnSm}`}
                          onClick={() => setEditingTags(false)}
                        >
                          Cancel
                        </button>
                      </>
                    ) : (
                      <>
                        <p className="text-xs text-muted">
                          {selected.theme_tags.join(" · ") || "No tags"}
                        </p>
                        <button
                          type="button"
                          className="border border-line px-2 py-0.5 text-xs text-muted"
                          onClick={() => {
                            setTagsDraft(selected.theme_tags.join(", "));
                            setEditingTags(true);
                          }}
                        >
                          Edit
                        </button>
                      </>
                    )}
                  </div>
                </div>
                <DeskActionBar
                  busy={busy}
                  closed={!isOpen(selected)}
                  canMutate={canMutate}
                  icCaseBuilt={Boolean(selected.ic_case_built)}
                  status={selected.status}
                  visibility={selected.visibility}
                  buildStep={buildStep}
                  onActivate={() => {
                    void savePatch({ status: "active" });
                  }}
                  onInterrogate={() => {
                    if (!requireHostedSignIn()) return;
                    onOpenCopilot?.();
                  }}
                  onBuildIcCase={() => {
                    void runBuildIcCase();
                  }}
                  onRiskCheck={() => runDesk(() => runRiskCheck(selected.slug))}
                  onWatchtower={() => runDesk(() => runWatchtower(selected.slug))}
                  onToggleVisibility={() => {
                    void savePatch({
                      visibility: selected.visibility === "public" ? "private" : "public",
                    });
                  }}
                  onExport={() => {
                    window.open(exportDossierUrl(selected.slug), "_blank", "noopener,noreferrer");
                  }}
                  onClose={() => {
                    setCloseStatus(
                      selected.observables.some(
                        (item) => item.kind === "invalidation" && item.status === "broken",
                      )
                        ? "invalidated"
                        : "closed",
                    );
                    setCloseOpen(true);
                  }}
                  onDelete={() => {
                    if (!requireHostedSignIn()) return;
                    setDeleteSlug(selected.slug);
                  }}
                />
              </header>
              <RunBadge execution={execution} />

              {deleteSlug === selected.slug ? (
                <ConfirmDialog
                  title="Delete thesis"
                  confirmLabel="Confirm delete"
                  busy={busy}
                  onConfirm={() => {
                    void confirmDelete(selected.slug);
                  }}
                  onCancel={() => setDeleteSlug(null)}
                >
                  <p className="mt-2 text-sm text-muted">
                    This watching thesis has not been run. Delete removes the dossier instead of moving it to Closed.
                  </p>
                </ConfirmDialog>
              ) : null}

              {closeOpen ? (
                <ConfirmDialog
                  title="Close thesis"
                  confirmLabel="Confirm close"
                  busy={busy}
                  onConfirm={() => {
                    void confirmClose();
                  }}
                  onCancel={() => setCloseOpen(false)}
                >
                  <label className="mt-3 block text-sm">
                    Exit status
                    <select
                      className={`mt-1 ${field}`}
                      value={closeStatus}
                      onChange={(event) => setCloseStatus(event.target.value as CloseStatus)}
                    >
                      <option value="closed">closed</option>
                      <option value="invalidated">invalidated</option>
                      <option value="validated">validated</option>
                    </select>
                  </label>
                  <label className="mt-3 block text-sm">
                    Post-mortem note
                    <textarea
                      className={`mt-1 h-24 ${textarea}`}
                      value={closeNote}
                      onChange={(event) => setCloseNote(event.target.value)}
                    />
                  </label>
                </ConfirmDialog>
              ) : null}

              <div className="grid gap-4 md:grid-cols-2">
                <div className="border border-line bg-surface p-4">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-base font-semibold tracking-tight">Core thesis</h3>
                    {editingCore ? null : (
                      <button
                        type="button"
                        className="border border-line px-2 py-0.5 text-xs text-muted"
                        onClick={() => {
                          setCoreDraft(selected.core_thesis);
                          setEditingCore(true);
                        }}
                      >
                        Edit
                      </button>
                    )}
                  </div>
                  {editingCore ? (
                    <div className="mt-2">
                      <textarea
                        className={`h-24 ${textarea}`}
                        value={coreDraft}
                        onChange={(event) => setCoreDraft(event.target.value)}
                      />
                      <div className="mt-2 flex gap-2">
                        <button
                          type="button"
                          className={`${btnOutline} ${btnSm}`}
                          disabled={busy}
                          onClick={() => {
                            void savePatch({ core_thesis: coreDraft }).then((ok) => {
                              if (ok) setEditingCore(false);
                            });
                          }}
                        >
                          Save
                        </button>
                        <button
                          type="button"
                          className={`${btnOutline} ${btnSm}`}
                          onClick={() => setEditingCore(false)}
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <p className="mt-2 text-sm leading-6">{selected.core_thesis}</p>
                  )}
                  <div className="mt-4 border-t border-line pt-3">
                    <div className="flex items-center justify-between gap-2">
                      <h4 className="text-sm font-medium">Thesis invalidation</h4>
                      {editingBear ? null : (
                        <button
                          type="button"
                          className="border border-line px-2 py-0.5 text-xs text-muted"
                          onClick={() => {
                            setBearDraft(selected.contrarian_view);
                            setEditingBear(true);
                          }}
                        >
                          Edit
                        </button>
                      )}
                    </div>
                    {editingBear ? (
                      <div className="mt-2">
                        <textarea
                          className={`h-28 ${textarea}`}
                          value={bearDraft}
                          onChange={(event) => setBearDraft(event.target.value)}
                        />
                        <div className="mt-2 flex gap-2">
                          <button
                            type="button"
                            className={`${btnOutline} ${btnSm}`}
                            disabled={busy}
                            onClick={() => {
                              void savePatch({ contrarian_view: bearDraft }).then((ok) => {
                                if (ok) setEditingBear(false);
                              });
                            }}
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            className={`${btnOutline} ${btnSm}`}
                            onClick={() => setEditingBear(false)}
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <ul className="mt-2 list-disc space-y-1 pl-5">
                        {selected.contrarian_view
                          .split("\n")
                          .map((line) => line.trim())
                          .filter(Boolean)
                          .map((line) => (
                            <li key={line} className="text-sm leading-5">
                              {line}
                            </li>
                          ))}
                      </ul>
                    )}
                    {selected.red_team_summary ? (
                      <p className="mt-3 text-sm text-muted">{selected.red_team_summary}</p>
                    ) : null}
                  </div>
                </div>
                <div className="border border-line bg-surface p-4">
                  <ThesisSupportChart charts={charts} loading={chartsLoading} />
                </div>
              </div>

              <div className="border border-line bg-surface p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold tracking-tight">Expression</h3>
                    {selected.expression_strategy ? (
                      <span className="border border-line px-2 py-0.5 text-[11px] uppercase tracking-wide text-muted">
                        {selected.expression_strategy.structure.replaceAll("_", " ")}
                      </span>
                    ) : null}
                  </div>
                  {editingTickers || !canMutate ? null : (
                    <button
                      type="button"
                      className="border border-line px-2 py-0.5 text-xs text-muted"
                      onClick={() => {
                        setTickerDraft(selected.positions);
                        setEditingTickers(true);
                      }}
                    >
                      Edit
                    </button>
                  )}
                </div>
                {selected.expression_strategy ? (
                  <>
                    <p className="mt-2 text-sm leading-6">{selected.expression_strategy.rationale}</p>
                    {selected.expression_strategy.hedge_rationale ? (
                      <p className="mt-2 text-sm text-muted">{selected.expression_strategy.hedge_rationale}</p>
                    ) : null}
                  </>
                ) : null}
                <h4 className="mt-4 text-sm font-medium">Portfolio expression</h4>
                <table className="mt-2 w-full border border-line text-sm">
                  <thead className="bg-paper text-left text-xs uppercase tracking-wide text-muted">
                    <tr>
                      <th className="px-3 py-2">Ticker</th>
                      <th className="px-3 py-2">Category</th>
                      <th className="px-3 py-2">Leg</th>
                      <th className="px-3 py-2">Side</th>
                      <th className="px-3 py-2">Role</th>
                      <th className="px-3 py-2">52w range</th>
                      <th className="px-3 py-2">Target size</th>
                      {editingTickers ? <th className="px-3 py-2"> </th> : null}
                    </tr>
                  </thead>
                  <tbody>
                    {(editingTickers ? tickerDraft : selected.positions).map((position) => (
                      <tr key={position.ticker} className="border-t border-line">
                        <td className="mono px-3 py-2">{position.ticker}</td>
                        <td className="px-3 py-2">
                          {editingTickers ? (
                            <select
                              className={field}
                              value={position.category ?? "misc"}
                              onChange={(event) => {
                                const category = event.target.value as AssetCategory;
                                setTickerDraft((rows) =>
                                  rows.map((item) =>
                                    item.ticker === position.ticker ? { ...item, category } : item,
                                  ),
                                );
                              }}
                            >
                              {ASSET_CATEGORIES.map((category) => (
                                <option key={category} value={category}>
                                  {category}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <span className="capitalize">{position.category ?? "misc"}</span>
                          )}
                        </td>
                        <td className="px-3 py-2">
                          <span className="border border-line px-2 py-0.5 text-[11px] uppercase tracking-wide text-muted">
                            {position.leg_type ?? "primary"}
                          </span>
                        </td>
                        <td className={`px-3 py-2 ${position.direction === "short" ? "text-crimson" : "text-forest"}`}>
                          {position.direction}
                        </td>
                        <td className="px-3 py-2 text-muted">
                          {position.role}
                          {position.rationale ? <p className="mt-1 text-xs">{position.rationale}</p> : null}
                        </td>
                        <td className="px-3 py-2">
                          <RangeGaugeBar gauge={charts?.ranges.find((item) => item.ticker === position.ticker)} />
                        </td>
                        <td className="mono px-3 py-2">
                          {editingTickers || editingSizeTicker === position.ticker ? (
                            <div className="flex items-center gap-2">
                              <input
                                className={`mono w-20 ${field}`}
                                type="number"
                                min={0}
                                step={0.1}
                                value={
                                  editingSizeTicker === position.ticker ? sizeDraft : String(position.size_pct)
                                }
                                onChange={(event) => {
                                  const next = event.target.value;
                                  if (editingSizeTicker === position.ticker) {
                                    setSizeDraft(next);
                                    return;
                                  }
                                  const sizePct = Number(next);
                                  setTickerDraft((rows) =>
                                    rows.map((item) =>
                                      item.ticker === position.ticker
                                        ? { ...item, size_pct: Number.isFinite(sizePct) ? sizePct : 0 }
                                        : item,
                                    ),
                                  );
                                }}
                              />
                              <span className="text-muted">
                                {(() => {
                                  const sizePct =
                                    editingSizeTicker === position.ticker
                                      ? Number(sizeDraft)
                                      : position.size_pct;
                                  const shares = targetShares(
                                    Number.isFinite(sizePct) ? sizePct : 0,
                                    charts?.ranges.find((item) => item.ticker === position.ticker)?.price,
                                    bookNav,
                                  );
                                  return shares == null ? "" : `(${formatShares(shares)} sh)`;
                                })()}
                              </span>
                              {editingSizeTicker === position.ticker ? (
                                <>
                                  <button
                                    type="button"
                                    className="inline-flex h-6 w-6 items-center justify-center rounded text-muted hover:bg-hover hover:text-ink"
                                    aria-label={`Save ${position.ticker} target size`}
                                    disabled={busy}
                                    onClick={() => {
                                      if (!selected || !requireHostedSignIn() || !canMutate) return;
                                      const parsed = Number(sizeDraft);
                                      if (!Number.isFinite(parsed) || parsed < 0) {
                                        setError("Target size cannot be negative.");
                                        return;
                                      }
                                      const positions = selected.positions.map((item) =>
                                        item.ticker === position.ticker ? { ...item, size_pct: parsed } : item,
                                      );
                                      setBusy(true);
                                      setError(null);
                                      void sizeThesis(selected.slug, { positions })
                                        .then(() => refreshBook(selected.slug))
                                        .then(() => setEditingSizeTicker(null))
                                        .catch((err: unknown) => {
                                          setError(err instanceof Error ? err.message : "Size update failed");
                                        })
                                        .finally(() => setBusy(false));
                                    }}
                                  >
                                    <Check size={14} />
                                  </button>
                                  <button
                                    type="button"
                                    className="inline-flex h-6 w-6 items-center justify-center rounded text-muted hover:bg-hover hover:text-ink"
                                    aria-label={`Cancel ${position.ticker} target size`}
                                    onClick={() => setEditingSizeTicker(null)}
                                  >
                                    <X size={14} />
                                  </button>
                                </>
                              ) : null}
                            </div>
                          ) : (
                            <div className="flex items-center gap-1.5">
                              <span>
                                {formatTargetSize(
                                  position.size_pct,
                                  charts?.ranges.find((item) => item.ticker === position.ticker)?.price,
                                  bookNav,
                                )}
                              </span>
                              {canMutate ? (
                                <button
                                  type="button"
                                  className="inline-flex h-6 w-6 items-center justify-center rounded text-muted hover:bg-hover hover:text-ink"
                                  aria-label={`Edit ${position.ticker} target size`}
                                  onClick={() => {
                                    if (!requireHostedSignIn()) return;
                                    setEditingSizeTicker(position.ticker);
                                    setSizeDraft(String(position.size_pct));
                                  }}
                                >
                                  <Pencil size={13} />
                                </button>
                              ) : null}
                            </div>
                          )}
                        </td>
                        {editingTickers ? (
                          <td className="px-3 py-2">
                            <button
                              type="button"
                              className="border border-line px-2 py-0.5 text-xs text-crimson"
                              onClick={() =>
                                setTickerDraft((rows) => rows.filter((item) => item.ticker !== position.ticker))
                              }
                            >
                              Delete
                            </button>
                          </td>
                        ) : null}
                      </tr>
                    ))}
                  </tbody>
                </table>
                {editingTickers ? (
                  <div className="mt-3 border border-line bg-surface p-3">
                    <form
                      onSubmit={(event) => {
                        event.preventDefault();
                        addPendingTicker();
                      }}
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          className={`${field} !w-24 mono`}
                          value={newTicker}
                          onChange={(event) => {
                            const ticker = event.target.value.toUpperCase();
                            setNewTicker(ticker);
                            setNewTickerCategory(inferAssetCategory(ticker));
                          }}
                          placeholder="TICKER"
                        />
                        <select
                          className={`${field} !w-24`}
                          value={newTickerSide}
                          onChange={(event) => setNewTickerSide(event.target.value as Direction)}
                        >
                          <option value="long">long</option>
                          <option value="short">short</option>
                        </select>
                        <select
                          className={`${field} !w-28`}
                          value={newTickerCategory}
                          onChange={(event) => setNewTickerCategory(event.target.value as AssetCategory)}
                        >
                          {ASSET_CATEGORIES.map((category) => (
                            <option key={category} value={category}>
                              {category}
                            </option>
                          ))}
                        </select>
                        <input
                          className={`${field} min-w-[10rem] flex-1`}
                          value={newTickerRole}
                          onChange={(event) => setNewTickerRole(event.target.value)}
                          placeholder="Role"
                        />
                      </div>
                      <button type="submit" className={`${btnOutline} mt-2`}>
                        Add ticker
                      </button>
                    </form>
                    <div className="mt-3 flex gap-2">
                      <button
                        type="button"
                        className={`${btnOutline} ${btnSm}`}
                        disabled={busy}
                        onClick={() => {
                          const positions = positionsForSave();
                          if (!positions) return;
                          void savePatch({ positions }).then((ok) => {
                            if (ok) {
                              setEditingTickers(false);
                              setNewTicker("");
                              setNewTickerRole("");
                              setNewTickerCategory("misc");
                            }
                          });
                        }}
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className={`${btnOutline} ${btnSm}`}
                        onClick={() => setEditingTickers(false)}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}
                <div className="mt-4 grid gap-4 md:grid-cols-2">
                  <LegsChart charts={charts} loading={chartsLoading} />
                  <div>
                    <h4 className="text-sm font-medium">Book impact</h4>
                    {selected.risk_pm_notes ? (
                      <p className="mt-2 border border-line bg-paper px-3 py-2 text-sm">{selected.risk_pm_notes}</p>
                    ) : (
                      <p className="mt-2 text-sm text-muted">Run Risk/PM Check with the risk/pm agent to write the overlap callout.</p>
                    )}
                  </div>
                </div>
              </div>

              <div>
                <div className="mb-2 flex items-center justify-between gap-2">
                  <h3 className="text-base font-semibold tracking-tight">Observables</h3>
                  {editingObservables ? null : (
                    <button
                      type="button"
                      className="border border-line px-2 py-0.5 text-xs text-muted"
                      onClick={() => {
                        setObservableDraft(selected.observables);
                        setEditingObservables(true);
                      }}
                    >
                      Edit
                    </button>
                  )}
                </div>
                {editingObservables ? (
                  <div className="border border-line bg-surface p-3">
                    <ul className="divide-y divide-line border border-line">
                      {observableDraft.map((observable) => (
                        <li key={observable.id} className="flex items-start justify-between gap-3 px-3 py-2">
                          <div>
                            <p className="text-xs uppercase tracking-wide text-muted">
                              {observable.kind}
                            </p>
                            <p className="text-sm">{observable.description}</p>
                          </div>
                          <button
                            type="button"
                            className="border border-line px-2 py-0.5 text-xs text-crimson"
                            onClick={() =>
                              setObservableDraft((rows) => rows.filter((item) => item.id !== observable.id))
                            }
                          >
                            Delete
                          </button>
                        </li>
                      ))}
                    </ul>
                    <form
                      className="mt-3 flex flex-wrap gap-2"
                      onSubmit={(event) => {
                        event.preventDefault();
                        addPendingObservable();
                      }}
                    >
                      <select
                        className={field}
                        value={newObservableKind}
                        onChange={(event) => setNewObservableKind(event.target.value as ObservableKind)}
                      >
                        <option value="entry">entry</option>
                        <option value="invalidation">invalidation</option>
                        <option value="confirmation">confirmation</option>
                      </select>
                      <input
                        className={`min-w-[16rem] flex-1 ${field}`}
                        value={newObservableText}
                        onChange={(event) => setNewObservableText(event.target.value)}
                        placeholder="Add an observable"
                      />
                      <button type="submit" className={`${btnOutline} ${btnSm}`}>
                        Add
                      </button>
                    </form>
                    <div className="mt-3 flex gap-2">
                      <button
                        type="button"
                        className={`${btnOutline} ${btnSm}`}
                        disabled={busy}
                        onClick={() => {
                          void savePatch({ observables: observablesForSave() }).then((ok) => {
                            if (ok) {
                              setEditingObservables(false);
                              setNewObservableText("");
                            }
                          });
                        }}
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className={`${btnOutline} ${btnSm}`}
                        onClick={() => setEditingObservables(false)}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <ObservableList observables={selected.observables} />
                )}
              </div>

              {(selected.catalysts ?? []).length > 0 ? (
                <div className="border border-line bg-surface p-4">
                  <h3 className="text-base font-semibold tracking-tight">Catalyst calendar</h3>
                  <ul className="mt-2 divide-y divide-line border border-line">
                    {(selected.catalysts ?? []).map((item, index) => (
                      <li key={`${item.event}-${index}`} className="px-3 py-1.5">
                        <p className="text-sm">
                          <span className="mono text-xs text-muted">{item.date_or_window}</span>
                          {" · "}
                          {item.event}
                        </p>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {(selected.key_facts ?? []).length > 0 ? (
                <div className="border border-line bg-surface p-4">
                  <h3 className="text-base font-semibold tracking-tight">Key facts</h3>
                  <ul className="mt-2 space-y-1.5">
                    {(selected.key_facts ?? []).map((fact, index) => (
                      <li key={`${fact.source_title}-${index}`} className="text-sm leading-5">
                        {fact.claim}{" "}
                        {fact.url ? (
                          <a className="text-slate underline" href={fact.url} target="_blank" rel="noreferrer">
                            {fact.source_title}
                          </a>
                        ) : (
                          <span className="text-muted">{fact.source_title}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div>
                <div className="mb-2 flex gap-2">
                  <button
                    type="button"
                    className={`border px-3 py-1 text-sm ${tab === "sources" ? "border-slate text-slate" : "border-line text-muted"}`}
                    onClick={() => setTab("sources")}
                  >
                    Sources
                  </button>
                  <button
                    type="button"
                    className={`border px-3 py-1 text-sm ${tab === "changelog" ? "border-slate text-slate" : "border-line text-muted"}`}
                    onClick={() => setTab("changelog")}
                  >
                    Decision changelog
                  </button>
                </div>
                {tab === "sources" ? (
                  <ul className="divide-y divide-line border border-line">
                    {selected.sources.map((source) => (
                      <li key={source.id} className="bg-surface px-4 py-3">
                        <p className="text-sm font-medium">{source.title}</p>
                        <p className="mono mt-1 text-[11px] text-muted">
                          {source.author} · {source.source_type} · {source.date} · {source.stance}
                        </p>
                        {source.url ? (
                          /^https?:\/\//i.test(source.url) ? (
                            <a
                              className="mt-1 block text-xs text-slate underline"
                              href={source.url}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {source.url}
                            </a>
                          ) : (
                            <p className="mt-1 text-xs text-muted">{source.url}</p>
                          )
                        ) : null}
                        <p className="mt-1 text-sm">{source.summary}</p>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <ChangelogFeed entries={changelog} />
                )}
              </div>
            </div>
          )}
      </div>
    </div>
  );
}
