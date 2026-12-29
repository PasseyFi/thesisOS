import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import {
  createThesisFromAggregatedClaim,
  discardAggregatedClaim,
  getAggregation,
  getTheses,
  mergeAggregatedClaim,
  runAggregation,
} from "../api";
import { ClaimTriageLayout } from "../components/ClaimTriageLayout";
import { MergeDiffCard } from "../components/MergeDiffCard";
import { MergeThesisModal } from "../components/MergeThesisModal";
import { AgentCallButton } from "../components/AgentCallButton";
import { RunBadge } from "../components/RunBadge";
import { requireHostedSignIn } from "../session";
import { btnPrimary } from "../ui";
import type {
  AggregatedClaim,
  AggregationBook,
  ExecutionMeta,
  InboxClaim,
  MergeAppendRequest,
  Thesis,
} from "../types";

interface AggregatedThesesViewProps {
  onOpenThesis: (slug: string) => void;
}

const OVERVIEW_ID = "overview";

export function AggregatedThesesView({ onOpenThesis }: AggregatedThesesViewProps) {
  const [book, setBook] = useState<AggregationBook>({ overview: null, claims: [], execution: null });
  const [theses, setTheses] = useState<Thesis[]>([]);
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [execution, setExecution] = useState<ExecutionMeta | null>(null);
  const [mergeClaimState, setMergeClaimState] = useState<InboxClaim | null>(null);
  const [triageTab, setTriageTab] = useState<"pending" | "triaged">("pending");
  const [selectedId, setSelectedId] = useState<string>(OVERVIEW_ID);

  async function refresh() {
    const [nextBook, nextTheses] = await Promise.all([getAggregation(), getTheses()]);
    setBook(nextBook);
    setTheses(nextTheses);
    setExecution(nextBook.execution);
  }

  useEffect(() => {
    refresh().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Failed to load aggregated theses");
    });
  }, []);

  async function aggregate() {
    if (!requireHostedSignIn()) return;
    setBusy(true);
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const result = await runAggregation();
      setBook(result.book);
      setExecution(result.execution);
      setTriageTab("pending");
      setSelectedId(OVERVIEW_ID);
      setNotice("Aggregated theses are ready for triage.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Aggregation failed");
    } finally {
      setRunning(false);
      setBusy(false);
    }
  }

  async function createThesis(claim: AggregatedClaim) {
    setBusy(true);
    setError(null);
    try {
      const thesis = await createThesisFromAggregatedClaim(claim.id);
      setNotice(`Created thesis ${thesis.slug}.`);
      await refresh();
      onOpenThesis(thesis.slug);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Create thesis failed");
    } finally {
      setBusy(false);
    }
  }

  async function confirmMerge(payload: MergeAppendRequest) {
    if (!mergeClaimState) return;
    setBusy(true);
    setError(null);
    try {
      const thesis = await mergeAggregatedClaim(mergeClaimState.id, payload);
      setNotice(`Appended selected fields to ${thesis.slug}.`);
      setMergeClaimState(null);
      await refresh();
      onOpenThesis(thesis.slug);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Merge failed");
    } finally {
      setBusy(false);
    }
  }

  async function discard(claim: AggregatedClaim) {
    setBusy(true);
    setError(null);
    try {
      await discardAggregatedClaim(claim.id);
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Discard failed");
    } finally {
      setBusy(false);
    }
  }

  const pending = book.claims.filter((claim) => claim.triage_status === "pending");
  const archived = book.claims.filter((claim) => claim.triage_status !== "pending");
  const visible = triageTab === "pending" ? pending : archived;
  const selectedClaim = visible.find((claim) => claim.id === selectedId) ?? null;
  const showOverview = selectedId === OVERVIEW_ID || !selectedClaim;

  const sidebarItems = [
    ...(book.overview ? [{ id: OVERVIEW_ID, title: "Overview", subtitle: "Situation, not a thesis" }] : []),
    ...visible.map((claim) => ({
      id: claim.id,
      title: claim.title,
      subtitle: claim.source_title,
    })),
  ];

  return (
    <div>
      <p className="max-w-2xl text-sm text-muted">
        Run every pending extracted thesis through one aggregation pass. Related claims from different sources
        can merge into a basket, including long and short legs when both appear. You still create, merge, or
        discard each aggregated thesis.
      </p>

      <AgentCallButton
        hint="Use the Analyst agent to merge related extracts."
        className={`mt-4 ${btnPrimary}`}
        disabled={busy}
        onClick={() => {
          void aggregate();
        }}
      >
        Aggregate extracted theses
        {running ? <Loader2 size={16} className="animate-spin" aria-hidden="true" /> : null}
      </AgentCallButton>
      <div className="mt-3">
        <RunBadge execution={execution} />
      </div>

      {error ? <p className="mt-3 text-sm text-crimson">{error}</p> : null}
      {notice ? <p className="mt-3 text-sm text-forest">{notice}</p> : null}

      <div className="mt-6 flex gap-2">
        <button
          type="button"
          className={`border px-3 py-1 text-sm ${triageTab === "pending" ? "border-slate text-slate" : "border-line text-muted"}`}
          onClick={() => {
            setTriageTab("pending");
            setSelectedId(OVERVIEW_ID);
          }}
        >
          To triage
        </button>
        <button
          type="button"
          className={`border px-3 py-1 text-sm ${triageTab === "triaged" ? "border-slate text-slate" : "border-line text-muted"}`}
          onClick={() => {
            setTriageTab("triaged");
            setSelectedId(OVERVIEW_ID);
          }}
        >
          Already triaged
        </button>
      </div>

      <div className="mt-4">
        {sidebarItems.length === 0 ? (
          <p className="text-sm text-muted">
            No aggregated theses yet. Extract theses first, then run aggregation.
          </p>
        ) : (
          <ClaimTriageLayout
            items={sidebarItems}
            selectedId={showOverview ? OVERVIEW_ID : (selectedClaim?.id ?? OVERVIEW_ID)}
            onSelect={setSelectedId}
            emptyLabel="No aggregated theses yet."
          >
            {showOverview && book.overview ? (
              <article className="border border-line bg-surface p-4">
                <p className="text-xs uppercase tracking-[0.14em] text-muted">Situation</p>
                <h3 className="text-lg font-semibold tracking-tight">Overview</h3>
                <p className="mt-3 text-sm leading-6">{book.overview.summary}</p>
                <dl className="mt-3 grid gap-2 text-sm md:grid-cols-2">
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-muted">Extracted theses</dt>
                    <dd className="mono">{book.overview.source_count}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-muted">Generated</dt>
                    <dd className="mono">{book.overview.generated_at.slice(0, 10) || "—"}</dd>
                  </div>
                </dl>
                {book.overview.clusters.length > 0 ? (
                  <div className="mt-3">
                    <p className="text-xs uppercase tracking-wide text-muted">Clusters</p>
                    <ul className="mt-2 divide-y divide-line border border-line">
                      {book.overview.clusters.map((cluster) => (
                        <li key={cluster} className="bg-paper px-3 py-2 text-sm">
                          {cluster}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </article>
            ) : selectedClaim ? (
              <MergeDiffCard
                claim={selectedClaim}
                busy={busy}
                sourceCount={selectedClaim.source_claim_ids.length}
                onCreate={() => {
                  if (triageTab === "pending") void createThesis(selectedClaim);
                }}
                onMerge={() => {
                  if (triageTab === "pending") setMergeClaimState(selectedClaim);
                }}
                onDiscard={() => {
                  if (triageTab === "pending") void discard(selectedClaim);
                }}
              />
            ) : (
              <p className="text-sm text-muted">
                {triageTab === "pending" ? "No pending aggregated theses." : "No triaged aggregated theses."}
              </p>
            )}
          </ClaimTriageLayout>
        )}
      </div>

      {mergeClaimState ? (
        <MergeThesisModal
          claim={mergeClaimState}
          theses={theses}
          busy={busy}
          onCancel={() => setMergeClaimState(null)}
          onConfirm={(payload) => {
            void confirmMerge(payload);
          }}
        />
      ) : null}
    </div>
  );
}
