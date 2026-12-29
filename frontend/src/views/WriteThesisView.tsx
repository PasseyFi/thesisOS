import { useState } from "react";
import { createThesisDraft } from "../api";
import { requireHostedSignIn } from "../session";
import type { ThesisStance } from "../types";
import { btnPrimary, field, textarea } from "../ui";

interface WriteThesisViewProps {
  onOpenThesis: (slug: string) => void;
}

export function WriteThesisView({ onOpenThesis }: WriteThesisViewProps) {
  const [title, setTitle] = useState("");
  const [market, setMarket] = useState("General");
  const [core, setCore] = useState("");
  const [contrarian, setContrarian] = useState("");
  const [tickers, setTickers] = useState("");
  const [timeframe, setTimeframe] = useState("6-12 months");
  const [tags, setTags] = useState("");
  const [stance, setStance] = useState<ThesisStance>("bull");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!requireHostedSignIn()) return;
    if (!title.trim() || !core.trim()) {
      setError("Title and core thesis are required.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const thesis = await createThesisDraft({
        title: title.trim(),
        market: market.trim() || "General",
        core_thesis: core.trim(),
        contrarian_view: contrarian.trim(),
        tickers: tickers
          .split(/[,;\s]+/)
          .map((item) => item.trim().toUpperCase())
          .filter(Boolean),
        timeframe: timeframe.trim() || "6-12 months",
        theme_tags: tags
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
        stance,
      });
      onOpenThesis(thesis.slug);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not create thesis");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-5">
      <p className="max-w-2xl text-sm text-muted">
        Write the idea yourself. It lands in Watching as a private thesis. Move it to Active when you want it on
        the book.
      </p>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <label className="text-sm">
          Title
          <input className={`mt-1 ${field}`} value={title} onChange={(event) => setTitle(event.target.value)} />
        </label>
        <label className="text-sm">
          Market
          <input className={`mt-1 ${field}`} value={market} onChange={(event) => setMarket(event.target.value)} />
        </label>
        <label className="text-sm">
          Tickers
          <input
            className={`mono mt-1 ${field}`}
            value={tickers}
            onChange={(event) => setTickers(event.target.value)}
            placeholder="TLT, IEF"
          />
        </label>
        <label className="text-sm">
          Timeframe
          <input
            className={`mt-1 ${field}`}
            value={timeframe}
            onChange={(event) => setTimeframe(event.target.value)}
          />
        </label>
        <label className="text-sm">
          Stance
          <select
            className={`mt-1 ${field}`}
            value={stance}
            onChange={(event) => setStance(event.target.value as ThesisStance)}
          >
            <option value="bull">bull</option>
            <option value="bear">bear</option>
            <option value="relative_value">relative value</option>
          </select>
        </label>
        <label className="text-sm">
          Tags
          <input
            className={`mt-1 ${field}`}
            value={tags}
            onChange={(event) => setTags(event.target.value)}
            placeholder="us-rates, duration"
          />
        </label>
      </div>
      <label className="mt-3 block text-sm">
        Core thesis
        <textarea
          className={`mt-1 h-28 ${textarea}`}
          value={core}
          onChange={(event) => setCore(event.target.value)}
        />
      </label>
      <label className="mt-3 block text-sm">
        Thesis invalidation
        <textarea
          className={`mt-1 h-24 ${textarea}`}
          value={contrarian}
          onChange={(event) => setContrarian(event.target.value)}
        />
      </label>
      {error ? <p className="mt-3 text-sm text-crimson">{error}</p> : null}
      <button
        type="button"
        className={`mt-3 ${btnPrimary}`}
        disabled={busy}
        onClick={() => {
          void submit();
        }}
      >
        {busy ? "Saving…" : "Save private thesis"}
      </button>
    </div>
  );
}
