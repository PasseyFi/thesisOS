import { useEffect, useMemo, useState } from "react";
import {
  buildIcCase,
  closeThesis,
  exportDossierUrl,
  getChangelog,
  getTheses,
  getThesisCharts,
  patchThesis,
  runRiskCheck,
  runWatchtower,
} from "../api";
import { ChangelogFeed } from "../components/ChangelogFeed";
import { DeskActionBar } from "../components/DeskActionBar";
import { ObservableList } from "../components/ObservableList";
import { RangeGaugeBar } from "../components/RangeGaugeBar";
import { RunBadge } from "../components/RunBadge";
import { ThesisChatDrawer } from "../components/ThesisChatDrawer";
import { VisualBrief } from "../components/VisualBrief";
import { requireHostedSignIn } from "../session";
import type {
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
  focusSlug?: string | null;
  onSelectSlug?: (slug: string) => void;
  onAddThesis?: () => void;
}

export function CioDeskView({ focusSlug = null, onSelectSlug, onAddThesis }: CioDeskViewProps) {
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
  const [execution, setExecution] = useState<ExecutionMeta | null>(null);
  const [editingCore, setEditingCore] = useState(false);
  const [coreDraft, setCoreDraft] = useState("");
  const [editingTags, setEditingTags] = useState(false);
  const [tagsDraft, setTagsDraft] = useState("");
  const [editingObservables, setEditingObservables] = useState(false);
  const [observableDraft, setObservableDraft] = useState<Observable[]>([]);
  const [newObservableKind, setNewObservableKind] = useState<ObservableKind>("invalidation");
  const [newObservableText, setNewObservableText] = useState("");
  const [editingTickers, setEditingTickers] = useState(false);
  const [tickerDraft, setTickerDraft] = useState<Position[]>([]);
  const [newTicker, setNewTicker] = useState("");
  const [newTickerSide, setNewTickerSide] = useState<Direction>("long");
  const [newTickerRole, setNewTickerRole] = useState("");
  const [buildStep, setBuildStep] = useState<string | null>(null);
  const [charts, setCharts] = useState<ThesisCharts | null>(null);
  const [chartsLoading, setChartsLoading] = useState(false);
  const [bookLoaded, setBookLoaded] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);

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
    if (visible.length === 0) return;
    if (!selectedSlug || !visible.some((thesis) => thesis.slug === selectedSlug)) {
      setSelectedSlug(visible[0].slug);
    }
  }, [visible, selectedSlug]);

  async function refreshBook(preferSlug?: string) {
    const nextTheses = await getTheses();
    setTheses(nextTheses);
    const open = nextTheses.filter(isOpen);
    const nextSlug =
      preferSlug && open.some((thesis) => thesis.slug === preferSlug)
        ? preferSlug
        : selectedSlug && open.some((thesis) => thesis.slug === selectedSlug)
          ? selectedSlug
          : (open[0]?.slug ?? null);
    setSelectedSlug(nextSlug);
  }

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
      setError(err instanceof Error ? err.message : "Desk action failed");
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

  async function confirmClose() {
    if (!selected || !closeNote.trim()) {
      setError("A post-mortem note is required to close the thesis.");
      return;
    }
    await runDesk(() =>
      closeThesis(selected.slug, { close_note: closeNote.trim(), status: closeStatus }),
    );
    setCloseOpen(false);
    setCloseNote("");
  }

  return (
    <div>
      {error ? <p className="border-b border-crimson px-6 py-2 text-sm text-crimson">{error}</p> : null}
      <div className="grid min-h-[70vh] grid-cols-1 lg:grid-cols-[280px_1fr]">
        <aside className="border-r border-line bg-surface">
          <div className="flex border-b border-line">
            {(
              [
                ["active", "Active"],
                ["watching", "Watching"],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                className={`flex-1 px-2 py-2 text-xs ${filter === value ? "bg-paper text-ink" : "text-muted"}`}
                onClick={() => setFilter(value)}
              >
                {label}
              </button>
            ))}
          </div>
          <ul>
            {visible.map((thesis) => (
              <li key={thesis.slug}>
                <button
                  type="button"
                  className={`w-full border-b border-line px-4 py-3 text-left ${
                    thesis.slug === selectedSlug ? "bg-paper" : "bg-surface"
                  }`}
                  onClick={() => {
                    setSelectedSlug(thesis.slug);
                    onSelectSlug?.(thesis.slug);
                  }}
                >
                  <p className="serif text-base leading-5">{thesis.title}</p>
                  <p className="mt-1 text-xs text-muted">
                    {thesis.market} · <span className="mono">{thesis.status}</span>
                  </p>
                  {needsReview(thesis) ? (
                    <p className="mt-1 text-xs text-amber">Needs review</p>
                  ) : null}
                </button>
              </li>
            ))}
          </ul>
          {!bookLoaded ? (
            <p className="px-4 py-6 text-sm text-muted">Loading theses…</p>
          ) : null}
          {bookLoaded && visible.length === 0 ? (
            <div className="px-4 py-6">
              <p className="text-sm text-muted">
                {theses.filter(isOpen).length === 0 ? "No thesis is running." : "No theses in this filter."}
              </p>
              {theses.filter(isOpen).length === 0 && onAddThesis ? (
                <button
                  type="button"
                  className="mt-3 border border-slate bg-slate px-3 py-1.5 text-sm text-paper"
                  onClick={onAddThesis}
                >
                  Add new thesis
                </button>
              ) : null}
            </div>
          ) : null}
        </aside>

        <section className="px-6 py-5">
          {!selected ? (
            <p className="text-sm text-muted">
              {!bookLoaded
                ? "Loading theses…"
                : theses.filter(isOpen).length === 0
                  ? "No thesis is running. Add a thesis to open a workspace."
                  : "Select a thesis to open the workspace dossier."}
            </p>
          ) : (
            <div className="space-y-6">
              <header className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <p className="text-xs uppercase tracking-[0.16em] text-muted">{selected.market}</p>
                  <h2 className="serif text-4xl">{selected.title}</h2>
                  <p className="mt-1 text-sm text-muted">
                    {selected.stance} · {selected.timeframe} ·{" "}
                    <span className="mono">{selected.status}</span>
                    {selected.forked_from ? (
                      <>
                        {" "}
                        · forked from <span className="mono">{selected.forked_from}</span>
                      </>
                    ) : null}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="border border-line px-2 py-1 text-xs hover:bg-hover"
                      onClick={() => {
                        window.open(`/t/${selected.slug}`, "_blank", "noopener,noreferrer");
                      }}
                    >
                      Public Dossier
                    </button>
                    <button
                      type="button"
                      className="border border-line px-2 py-1 text-xs hover:bg-hover"
                      disabled={busy}
                      onClick={() => {
                        void savePatch({
                          visibility: selected.visibility === "public" ? "private" : "public",
                        });
                      }}
                    >
                      {selected.visibility === "private" ? "Private" : "Public"}
                    </button>
                    <button
                      type="button"
                      className="border border-slate px-2 py-1 text-xs text-slate hover:bg-hover"
                      onClick={() => {
                        if (!requireHostedSignIn()) return;
                        setChatOpen(true);
                      }}
                    >
                      Interrogate
                    </button>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    {editingTags ? (
                      <>
                        <input
                          className="min-w-[16rem] border border-line bg-paper px-2 py-1 text-sm"
                          value={tagsDraft}
                          onChange={(event) => setTagsDraft(event.target.value)}
                          placeholder="ai-capex, uranium, us-rates"
                        />
                        <button
                          type="button"
                          className="border border-line px-2 py-1 text-xs"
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
                          className="border border-line px-2 py-1 text-xs"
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
                  icCaseBuilt={Boolean(selected.ic_case_built)}
                  status={selected.status}
                  buildStep={buildStep}
                  onBuildIcCase={() => {
                    void runBuildIcCase();
                  }}
                  onRiskCheck={() => runDesk(() => runRiskCheck(selected.slug))}
                  onWatchtower={() => runDesk(() => runWatchtower(selected.slug))}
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
                />
              </header>
              <RunBadge execution={execution} />

              {closeOpen ? (
                <div className="border border-line bg-surface p-4">
                  <h3 className="serif text-xl">Close thesis</h3>
                  <label className="mt-3 block text-sm">
                    Exit status
                    <select
                      className="mt-1 w-full border border-line bg-paper px-2 py-1"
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
                      className="mt-1 h-24 w-full border border-line bg-paper px-2 py-1"
                      value={closeNote}
                      onChange={(event) => setCloseNote(event.target.value)}
                    />
                  </label>
                  <div className="mt-3 flex gap-2">
                    <button
                      type="button"
                      className="border border-crimson px-3 py-1.5 text-sm text-crimson"
                      disabled={busy}
                      onClick={() => {
                        void confirmClose();
                      }}
                    >
                      Confirm close
                    </button>
                    <button
                      type="button"
                      className="border border-line px-3 py-1.5 text-sm"
                      onClick={() => setCloseOpen(false)}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : null}

              <div className="border border-line bg-surface p-4">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-xl">Core thesis</h3>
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
                      className="h-24 w-full border border-line bg-paper px-2 py-1 text-sm leading-6"
                      value={coreDraft}
                      onChange={(event) => setCoreDraft(event.target.value)}
                    />
                    <div className="mt-2 flex gap-2">
                      <button
                        type="button"
                        className="border border-line px-2 py-1 text-xs"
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
                        className="border border-line px-2 py-1 text-xs"
                        onClick={() => setEditingCore(false)}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <p className="mt-2 text-sm leading-6">{selected.core_thesis}</p>
                )}
              </div>

              <div className="border border-line bg-surface p-4">
                <h3 className="text-xl">Visual brief</h3>
                <div className="mt-3">
                  <VisualBrief charts={charts} loading={chartsLoading} />
                </div>
              </div>

              {(selected.key_facts ?? []).length > 0 ? (
                <div className="border border-line bg-surface p-4">
                  <h3 className="text-xl">Key facts</h3>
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

              <div className="border border-line bg-surface p-4">
                <h3 className="text-xl">Bear case</h3>
                {selected.pre_mortem ? <p className="mt-2 text-sm leading-5">{selected.pre_mortem}</p> : null}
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
                {selected.red_team_summary ? (
                  <p className="mt-3 text-sm text-muted">{selected.red_team_summary}</p>
                ) : null}
              </div>

              {(selected.catalysts ?? []).length > 0 ? (
                <div className="border border-line bg-surface p-4">
                  <h3 className="text-xl">Catalyst calendar</h3>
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

              <div>
                <div className="mb-2 flex items-center justify-between gap-2">
                  <h3 className="text-xl">Observables</h3>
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
                    <div className="mt-3 flex flex-wrap gap-2">
                      <select
                        className="border border-line bg-paper px-2 py-1 text-sm"
                        value={newObservableKind}
                        onChange={(event) => setNewObservableKind(event.target.value as ObservableKind)}
                      >
                        <option value="entry">entry</option>
                        <option value="invalidation">invalidation</option>
                        <option value="confirmation">confirmation</option>
                      </select>
                      <input
                        className="min-w-[16rem] flex-1 border border-line bg-paper px-2 py-1 text-sm"
                        value={newObservableText}
                        onChange={(event) => setNewObservableText(event.target.value)}
                        placeholder="Add an observable"
                      />
                      <button
                        type="button"
                        className="border border-line px-2 py-1 text-xs"
                        onClick={() => {
                          const description = newObservableText.trim();
                          if (!description) return;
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
                        }}
                      >
                        Add
                      </button>
                    </div>
                    <div className="mt-3 flex gap-2">
                      <button
                        type="button"
                        className="border border-line px-2 py-1 text-xs"
                        disabled={busy}
                        onClick={() => {
                          void savePatch({ observables: observableDraft }).then((ok) => {
                            if (ok) setEditingObservables(false);
                          });
                        }}
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className="border border-line px-2 py-1 text-xs"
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

              {selected.expression_strategy ? (
                <div className="border border-line bg-surface p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-xl">Expression</h3>
                    <span className="border border-line px-2 py-0.5 text-[11px] uppercase tracking-wide text-muted">
                      {selected.expression_strategy.structure.replaceAll("_", " ")}
                    </span>
                  </div>
                  <p className="mt-2 text-sm leading-6">{selected.expression_strategy.rationale}</p>
                  {selected.expression_strategy.hedge_rationale ? (
                    <p className="mt-2 text-sm text-muted">{selected.expression_strategy.hedge_rationale}</p>
                  ) : null}
                </div>
              ) : null}

              <div>
                <div className="mb-2 flex items-center justify-between gap-2">
                  <h3 className="text-xl">Portfolio expression</h3>
                  {editingTickers ? null : (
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
                <table className="w-full border border-line text-sm">
                  <thead className="bg-paper text-left text-xs uppercase tracking-wide text-muted">
                    <tr>
                      <th className="px-3 py-2">Ticker</th>
                      <th className="px-3 py-2">Leg</th>
                      <th className="px-3 py-2">Side</th>
                      <th className="px-3 py-2">Role</th>
                      <th className="px-3 py-2">52w range</th>
                      <th className="px-3 py-2">Size</th>
                      {editingTickers ? <th className="px-3 py-2"> </th> : null}
                    </tr>
                  </thead>
                  <tbody>
                    {(editingTickers ? tickerDraft : selected.positions).map((position) => (
                      <tr key={position.ticker} className="border-t border-line">
                        <td className="mono px-3 py-2">{position.ticker}</td>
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
                        <td className="mono px-3 py-2">{position.size_pct.toFixed(1)}%</td>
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
                    <div className="flex flex-wrap gap-2">
                      <input
                        className="mono w-24 border border-line bg-paper px-2 py-1 text-sm"
                        value={newTicker}
                        onChange={(event) => setNewTicker(event.target.value.toUpperCase())}
                        placeholder="TICKER"
                      />
                      <select
                        className="border border-line bg-paper px-2 py-1 text-sm"
                        value={newTickerSide}
                        onChange={(event) => setNewTickerSide(event.target.value as Direction)}
                      >
                        <option value="long">long</option>
                        <option value="short">short</option>
                      </select>
                      <input
                        className="min-w-[12rem] flex-1 border border-line bg-paper px-2 py-1 text-sm"
                        value={newTickerRole}
                        onChange={(event) => setNewTickerRole(event.target.value)}
                        placeholder="Role"
                      />
                      <button
                        type="button"
                        className="border border-line px-2 py-1 text-xs"
                        onClick={() => {
                          const ticker = newTicker.trim().toUpperCase();
                          if (!ticker) return;
                          if (tickerDraft.some((item) => item.ticker === ticker)) {
                            setError(`${ticker} is already on this thesis.`);
                            return;
                          }
                          setTickerDraft((rows) => [
                            ...rows,
                            {
                              ticker,
                              direction: newTickerSide,
                              size_pct: 0,
                              role: newTickerRole.trim() || "added by CIO",
                              entry_price: null,
                              invalidation_price: null,
                              leg_type: "primary",
                              rationale: "",
                            },
                          ]);
                          setNewTicker("");
                          setNewTickerRole("");
                        }}
                      >
                        Add
                      </button>
                    </div>
                    <div className="mt-3 flex gap-2">
                      <button
                        type="button"
                        className="border border-line px-2 py-1 text-xs"
                        disabled={busy}
                        onClick={() => {
                          void savePatch({ positions: tickerDraft }).then((ok) => {
                            if (ok) setEditingTickers(false);
                          });
                        }}
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className="border border-line px-2 py-1 text-xs"
                        onClick={() => setEditingTickers(false)}
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : null}
                {selected.risk_pm_notes ? (
                  <p className="mt-3 border border-line bg-paper px-3 py-2 text-sm">{selected.risk_pm_notes}</p>
                ) : (
                  <p className="mt-3 text-sm text-muted">Run Risk/PM Check to write the overlap callout.</p>
                )}
              </div>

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
        </section>
      </div>
      {selected ? (
        <ThesisChatDrawer
          thesis={selected}
          open={chatOpen}
          onClose={() => setChatOpen(false)}
          onInsightSaved={() => {
            void refreshBook(selected.slug);
          }}
        />
      ) : null}
    </div>
  );
}
