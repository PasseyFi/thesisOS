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
import { MergeDiffCard } from "../components/MergeDiffCard";
import { MergeThesisModal } from "../components/MergeThesisModal";
import { RunBadge } from "../components/RunBadge";
import { requireHostedSignIn } from "../session";
import type { ExecutionMeta, InboxClaim, MergeAppendRequest, SourceType, Thesis } from "../types";

interface InboxViewProps {
  onOpenThesis: (slug: string) => void;
}

export function InboxView({ onOpenThesis }: InboxViewProps) {
  const [text, setText] = useState("");
  const [title, setTitle] = useState("Untitled source");
  const [author, setAuthor] = useState("CIO");
  const [sourceType, setSourceType] = useState<SourceType>("letter");
  const [claims, setClaims] = useState<InboxClaim[]>([]);
  const [theses, setTheses] = useState<Thesis[]>([]);
  const [busy, setBusy] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [execution, setExecution] = useState<ExecutionMeta | null>(null);
  const [mergeClaimState, setMergeClaimState] = useState<InboxClaim | null>(null);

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

  return (
    <div>
      <p className="max-w-2xl text-sm text-muted">
        Paste a transcript, letter, or post. The Analyst Desk extracts candidate theses with tickers and entry/exit
        observables. You decide whether to open a new workspace or append fields to a running thesis.
      </p>

      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <label className="text-sm">
          Title
          <input
            className="mt-1 w-full border border-line bg-surface px-2 py-1"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
          />
        </label>
        <label className="text-sm">
          Author
          <input
            className="mt-1 w-full border border-line bg-surface px-2 py-1"
            value={author}
            onChange={(event) => setAuthor(event.target.value)}
          />
        </label>
        <label className="text-sm">
          Source type
          <select
            className="mt-1 w-full border border-line bg-surface px-2 py-1"
            value={sourceType}
            onChange={(event) => setSourceType(event.target.value as SourceType)}
          >
            <option value="letter">letter</option>
            <option value="podcast">podcast</option>
            <option value="post">post</option>
            <option value="research">research</option>
          </select>
        </label>
      </div>

      <textarea
        className="mt-3 h-40 w-full border border-line bg-surface px-3 py-2 text-sm"
        placeholder="Paste raw source text"
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <button
        type="button"
        className="mt-3 inline-flex items-center gap-2 border border-slate bg-slate px-4 py-2 text-sm text-white disabled:opacity-50"
        disabled={busy}
        onClick={() => {
          void extractTheses();
        }}
      >
        Extract theses
        {extracting ? <Loader2 size={16} className="animate-spin" aria-hidden="true" /> : null}
      </button>
      <div className="mt-3">
        <RunBadge execution={execution} />
      </div>

      {error ? <p className="mt-3 text-sm text-crimson">{error}</p> : null}
      {notice ? <p className="mt-3 text-sm text-forest">{notice}</p> : null}

      <div className="mt-6 space-y-4">
        {pending.map((claim) => (
          <MergeDiffCard
            key={claim.id}
            claim={claim}
            busy={busy}
            onCreate={() => {
              void createThesis(claim);
            }}
            onMerge={() => setMergeClaimState(claim)}
            onDiscard={() => {
              void discard(claim);
            }}
          />
        ))}
        {pending.length === 0 ? <p className="text-sm text-muted">No pending extracted theses.</p> : null}
      </div>

      {archived.length > 0 ? (
        <div className="mt-8">
          <h3 className="serif text-2xl">Triaged</h3>
          <div className="mt-3 space-y-3">
            {archived.map((claim) => (
              <MergeDiffCard
                key={claim.id}
                claim={claim}
                busy={busy}
                onCreate={() => undefined}
                onMerge={() => undefined}
                onDiscard={() => undefined}
              />
            ))}
          </div>
        </div>
      ) : null}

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
