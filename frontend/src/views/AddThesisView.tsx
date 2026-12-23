import { useEffect, useState } from "react";
import { forkThesis, getPublicTheses } from "../api";
import { requireHostedSignIn } from "../session";
import type { PublicThesisCard } from "../types";
import { InboxView } from "./InboxView";

interface AddThesisViewProps {
  tab: "library" | "ingest";
  onTabChange: (tab: "library" | "ingest") => void;
  onOpenThesis: (slug: string) => void;
  onOpenPublicThesis: (slug: string) => void;
}

export function AddThesisView({ tab, onTabChange, onOpenThesis, onOpenPublicThesis }: AddThesisViewProps) {
  const [cards, setCards] = useState<PublicThesisCard[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busySlug, setBusySlug] = useState<string | null>(null);
  const [loading, setLoading] = useState(tab === "library");

  useEffect(() => {
    if (tab !== "library") return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    getPublicTheses(12)
      .then((rows) => {
        if (!cancelled) setCards(rows);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load thesis library");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [tab]);

  async function fork(slug: string) {
    if (!requireHostedSignIn()) return;
    setBusySlug(slug);
    setError(null);
    try {
      const thesis = await forkThesis(slug);
      onOpenThesis(thesis.slug);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Fork failed");
    } finally {
      setBusySlug(null);
    }
  }

  return (
    <div className="mx-auto max-w-5xl px-6 py-6">
      <h2 className="serif text-4xl">Add new thesis</h2>
      <p className="mt-2 max-w-2xl text-sm text-muted">
        Fork a public thesis from the library, or ingest a source and open a new workspace.
      </p>

      <div className="mt-5 flex border-b border-line">
        {(
          [
            ["library", "Thesis library"],
            ["ingest", "Ingest"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={`border-b-2 px-3 py-2 text-sm ${
              tab === value ? "border-slate text-ink" : "border-transparent text-muted hover:text-ink"
            }`}
            onClick={() => onTabChange(value)}
          >
            {label}
          </button>
        ))}
      </div>

      {error ? <p className="mt-4 text-sm text-crimson">{error}</p> : null}

      {tab === "library" ? (
        <div className="mt-5 space-y-3">
          {loading ? <p className="text-sm text-muted">Loading public theses…</p> : null}
          {!loading && cards.length === 0 ? (
            <p className="text-sm text-muted">No public theses in the library yet.</p>
          ) : null}
          {cards.map((card) => (
            <article key={`${card.handle}-${card.slug}`} className="border border-line bg-surface p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs uppercase tracking-[0.16em] text-muted">{card.market}</p>
                  <h3 className="serif mt-1 text-2xl">{card.title}</h3>
                  <p className="mt-1 text-sm text-muted">
                    {card.display_name} · <span className="mono">/p/{card.handle}</span> ·{" "}
                    <span className="mono">{card.updated_at.slice(0, 10)}</span>
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className="border border-line px-3 py-1.5 text-sm hover:bg-hover"
                    onClick={() => onOpenPublicThesis(card.slug)}
                  >
                    Open
                  </button>
                  <button
                    type="button"
                    className="border border-slate bg-slate px-3 py-1.5 text-sm text-paper disabled:opacity-50"
                    disabled={busySlug === card.slug}
                    onClick={() => {
                      void fork(card.slug);
                    }}
                  >
                    Fork to My Book
                  </button>
                </div>
              </div>
              <p className="mt-3 text-sm text-muted">{card.core_thesis}</p>
            </article>
          ))}
        </div>
      ) : (
        <div className="mt-5">
          <InboxView onOpenThesis={onOpenThesis} />
        </div>
      )}
    </div>
  );
}
