import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import {
  createThesisFromClaim,
  discardClaim,
  getInbox,
  getTheses,
  ingestSource,
  mergeClaim,
} from "../api";
import { ClaimTriageLayout } from "../components/ClaimTriageLayout";
import { MergeDiffCard } from "../components/MergeDiffCard";
import { MergeThesisModal } from "../components/MergeThesisModal";
import { AgentCallButton } from "../components/AgentCallButton";
import { RunBadge } from "../components/RunBadge";
import { requireHostedSignIn } from "../session";
import { btnPrimary, field, textarea } from "../ui";
import type { ExecutionMeta, InboxClaim, MergeAppendRequest, SourceType, Thesis } from "../types";

interface InboxViewProps {
  onOpenThesis: (slug: string) => void;
}

export function InboxView({ onOpenThesis }: InboxViewProps) {
  const [text, setText] = useState("");
  const [title, setTitle] = useState("Untitled source");
  const [author, setAuthor] = useState("CIO");
  const [source, setSource] = useState("");
  const [sourceType, setSourceType] = useState<SourceType>("letter");
  const [claims, setClaims] = useState<InboxClaim[]>([]);
  const [theses, setTheses] = useState<Thesis[]>([]);
  const [busy, setBusy] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [execution, setExecution] = useState<ExecutionMeta | null>(null);
  const [mergeClaimState, setMergeClaimState] = useState<InboxClaim | null>(null);
  const [triageTab, setTriageTab] = useState<"pending" | "triaged">("pending");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  async function refreshInbox() {
    const [nextClaims, nextTheses] = await Promise.all([getInbox(), getTheses()]);
    setClaims(nextClaims);
    setTheses(nextTheses);
  }

  useEffect(() => {
    refreshInbox().catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Failed to load inbox");
    });
  }, []);

  async function extractTheses() {
    if (!requireHostedSignIn()) return;
    if (!text.trim()) {
      setError("Paste a transcript, letter, or post before extracting.");
      return;
    }
    setBusy(true);
    setExtracting(true);
    setError(null);
    setNotice(null);
    try {
      const result = await ingestSource({
        text,
        meta: {
          title,
          author,
          source_type: sourceType,
          date: new Date().toISOString().slice(0, 10),
          url: source.trim(),
        },
      });
      setExecution(result.execution);
      await refreshInbox();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Extract theses failed");
    } finally {
      setExtracting(false);
      setBusy(false);
    }
  }

  async function createThesis(claim: InboxClaim) {
    setBusy(true);
    setError(null);
    try {
      const thesis = await createThesisFromClaim(claim.id);
      setNotice(`Created thesis ${thesis.slug}.`);
      await refreshInbox();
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
      const thesis = await mergeClaim(mergeClaimState.id, payload);
      setNotice(`Appended selected fields to ${thesis.slug}.`);
      setMergeClaimState(null);
      await refreshInbox();
      onOpenThesis(thesis.slug);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Merge failed");
    } finally {
      setBusy(false);
    }
  }

  async function discard(claim: InboxClaim) {
    setBusy(true);
    setError(null);
    try {
      await discardClaim(claim.id);
      await refreshInbox();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Discard failed");
    } finally {
      setBusy(false);
    }
  }

  const pending = claims.filter((claim) => claim.triage_status === "pending");
  const archived = claims.filter((claim) => claim.triage_status !== "pending");
  const visible = triageTab === "pending" ? pending : archived;
  const selected = visible.find((claim) => claim.id === selectedId) ?? visible[0] ?? null;

  return (
    <div>
      <p className="max-w-2xl text-sm text-muted">
        Paste a transcript, letter, or post. The analyst agent extracts candidate theses with tickers and entry/exit
        observables. You decide whether to open a private thesis or append fields to a running thesis.
      </p>

      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <label className="text-sm">
          Title
          <input
            className={`mt-1 ${field}`}
            value={title}
            onChange={(event) => setTitle(event.target.value)}
          />
        </label>
        <label className="text-sm">
          Author
          <input
            className={`mt-1 ${field}`}
            value={author}
            onChange={(event) => setAuthor(event.target.value)}
          />
        </label>
        <label className="text-sm">
          Source type
          <select
            className={`mt-1 ${field}`}
            value={sourceType}
            onChange={(event) => setSourceType(event.target.value as SourceType)}
          >
            <option value="letter">letter</option>
            <option value="podcast">podcast</option>
            <option value="post">post</option>
            <option value="research">research</option>
          </select>
        </label>
        <label className="text-sm">
          Source
          <input
            className={`mt-1 ${field}`}
            value={source}
            placeholder="URL or citation"
            onChange={(event) => setSource(event.target.value)}
          />
        </label>
      </div>

      <textarea
        className={`mt-3 h-40 ${textarea}`}
        placeholder="Paste raw source text"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <AgentCallButton
        hint="Use the Analyst agent to extract theses."
        className={`mt-3 ${btnPrimary}`}
        disabled={busy}
        onClick={() => {
          void extractTheses();
        }}
      >
        Extract theses
        {extracting ? <Loader2 size={16} className="animate-spin" aria-hidden="true" /> : null}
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
          onClick={() => setTriageTab("pending")}
        >
          To triage
        </button>
        <button
          type="button"
          className={`border px-3 py-1 text-sm ${triageTab === "triaged" ? "border-slate text-slate" : "border-line text-muted"}`}
          onClick={() => setTriageTab("triaged")}
        >
          Already triaged
        </button>
      </div>

      <div className="mt-4">
        <ClaimTriageLayout
          items={visible.map((claim) => ({
            id: claim.id,
            title: claim.title,
            subtitle: claim.source_title,
          }))}
          selectedId={selected?.id ?? null}
          onSelect={setSelectedId}
          emptyLabel={
            triageTab === "pending" ? "No pending extracted theses." : "No triaged extracted theses."
          }
        >
          {selected ? (
            <MergeDiffCard
              claim={selected}
              busy={busy}
              onCreate={() => {
                if (triageTab === "pending") void createThesis(selected);
              }}
              onMerge={() => {
                if (triageTab === "pending") setMergeClaimState(selected);
              }}
              onDiscard={() => {
                if (triageTab === "pending") void discard(selected);
              }}
            />
          ) : null}
        </ClaimTriageLayout>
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
