import { Share2 } from "lucide-react";
import { useEffect, useState } from "react";
import { exportDossierUrl, forkThesis, getPublicTheses } from "../api";
import { requireHostedSignIn } from "../session";
import type { PublicThesisCard } from "../types";
import { btnOutline, btnPrimary, tabList, tabTrigger, tabTriggerActive } from "../ui";
import { AggregatedThesesView } from "./AggregatedThesesView";
import { InboxView } from "./InboxView";
import { PublicThesisView } from "./PublicThesisView";
import { WriteThesisView } from "./WriteThesisView";

export type AddThesisTab = "library" | "write" | "ingest" | "aggregate";

interface AddThesisViewProps {
  tab: AddThesisTab;
  librarySlug: string | null;
  onTabChange: (tab: AddThesisTab) => void;
  onOpenThesis: (slug: string) => void;
  onOpenPublicThesis: (slug: string) => void;
  onBackToLibrary: () => void;
}

const TABS: { id: AddThesisTab; label: string }[] = [
  { id: "library", label: "Thesis library" },
  { id: "write", label: "Write a thesis" },
  { id: "ingest", label: "Extract theses from external content" },
  { id: "aggregate", label: "Aggregated theses" },
];

export function AddThesisView({
  tab,
  librarySlug,
  onTabChange,
  onOpenThesis,
  onOpenPublicThesis,
  onBackToLibrary,
}: AddThesisViewProps) {
  const [cards, setCards] = useState<PublicThesisCard[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busySlug, setBusySlug] = useState<string | null>(null);
  const [loading, setLoading] = useState(tab === "library" && !librarySlug);

  useEffect(() => {
    if (tab !== "library" || librarySlug) return;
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
  }, [tab, librarySlug]);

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

  if (tab === "library" && librarySlug) {
    return (
      <PublicThesisView
        slug={librarySlug}
        embedded
        onBack={onBackToLibrary}
        onForked={onOpenThesis}
      />
    );
  }

  return (
    <div
      className={`mx-auto px-6 py-6 ${tab === "ingest" || tab === "aggregate" ? "max-w-6xl" : "max-w-5xl"}`}
    >
      <h2 className="text-2xl font-semibold tracking-tight">Add new thesis</h2>
      <p className="mt-1 max-w-2xl text-sm text-muted">
        Fork a public thesis, write one yourself, extract candidate theses from a letter, podcast, or post, or
        aggregate related extracts into a basket. New theses stay private until you share them.
      </p>

      <div className={`mt-5 ${tabList}`} role="tablist" aria-label="Add thesis">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            className={`${tabTrigger} ${tab === item.id ? tabTriggerActive : ""}`}
            onClick={() => onTabChange(item.id)}
          >
            {item.label}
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
            <article key={`${card.handle}-${card.slug}`} className="rounded-xl border border-line bg-surface p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-xs uppercase tracking-[0.16em] text-muted">{card.market}</p>
                  <button
                    type="button"
                    className="mt-1 text-left text-lg font-semibold tracking-tight hover:underline"
                    onClick={() => onOpenPublicThesis(card.slug)}
                  >
                    {card.title}
                  </button>
                  <p className="mt-1 text-sm text-muted">
                    {card.display_name} · <span className="mono">/p/{card.handle}</span> ·{" "}
                    <span className="mono">{card.updated_at.slice(0, 10)}</span>
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className={btnOutline} onClick={() => onOpenPublicThesis(card.slug)}>
                    Open
                  </button>
                  <button
                    type="button"
                    className={btnOutline}
                    onClick={() => window.open(exportDossierUrl(card.slug), "_blank", "noopener,noreferrer")}
                  >
                    <Share2 size={14} aria-hidden="true" />
                    Share
                  </button>
                  <button
                    type="button"
                    className={btnPrimary}
                    disabled={busySlug === card.slug}
                    onClick={() => {
                      void fork(card.slug);
                    }}
                  >
                    Fork to My Portfolio
                  </button>
                </div>
              </div>
              <p className="mt-3 text-sm text-muted">{card.core_thesis}</p>
            </article>
          ))}
        </div>
      ) : null}

      {tab === "write" ? <WriteThesisView onOpenThesis={onOpenThesis} /> : null}
      {tab === "ingest" ? (
        <div className="mt-5">
          <InboxView onOpenThesis={onOpenThesis} />
        </div>
      ) : null}
      {tab === "aggregate" ? (
        <div className="mt-5">
          <AggregatedThesesView onOpenThesis={onOpenThesis} />
        </div>
      ) : null}
    </div>
  );
}
