import { btnOutline, btnPrimary } from "../ui";

interface HelpViewProps {
  onGoToLibrary: () => void;
  onGoToIngest: () => void;
  onGoToTheses: () => void;
  onGoToPortfolio: () => void;
}

const STEPS: { title: string; body: string }[] = [
  {
    title: "1. Find a thesis",
    body: "Start with an idea worth tracking. Fork a public thesis from the library, write one yourself, or paste a letter, podcast, or post and let the analyst agent extract candidate theses from the source.",
  },
  {
    title: "2. Open a thesis dossier",
    body: "Each accepted idea becomes a thesis dossier: core thesis, tickers, entry and invalidation observables, sources, and a changelog. Nothing is sized yet. The dossier is the research record.",
  },
  {
    title: "3. Stress-test the case",
    body: "Build the investment case with the research agent before it is sized. That memo is the investment-committee write-up: expression, bear case, and observables. Move to Active is a separate CIO action that places the thesis on the book. The watchtower agent checks locked observables. Price rules run in Python; qualitative checks use the research record.",
  },
  {
    title: "4. Integrate it into the portfolio",
    body: "Once the thesis is active, it can take a place in the book. Overview shows live prices, P&L, tag exposure, cash, and broken invalidations. You remain the CIO: agents propose, you approve size.",
  },
  {
    title: "5. Manage risk across the book",
    body: "Risk is book-level, not thesis-level. Overview measures realized vol, correlation, concentration, and stress tests, then suggests weights against a target vol. You review the suggested targets and set size yourself.",
  },
  {
    title: "6. Monitor and close",
    body: "Routines keep the watchtower agent running on a schedule. A broken invalidation raises an alert. A watching thesis that has not been run can be deleted. When an active thesis is validated, invalidated, or closed, it leaves the book and stays on the Closed ledger with its audit trail.",
  },
];

export function HelpView({ onGoToLibrary, onGoToIngest, onGoToTheses, onGoToPortfolio }: HelpViewProps) {
  return (
    <div className="mx-auto max-w-3xl px-6 py-6">
      <h2 className="text-2xl font-semibold tracking-tight">How PasseyFi works</h2>
      <p className="mt-1 text-sm leading-6 text-muted">
        PasseyFi is a portfolio and thesis lifecycle tool. The job is to find a thesis, keep a falsifiable record of
        it, then integrate it into a book with explicit risk limits. Research and sizing stay separate until you
        approve the move.
      </p>

      <div className="mt-5 flex flex-wrap gap-2">
        <button type="button" className={btnOutline} onClick={onGoToLibrary}>
          Open thesis library
        </button>
        <button type="button" className={btnOutline} onClick={onGoToIngest}>
          Extract theses from external content
        </button>
        <button type="button" className={btnOutline} onClick={onGoToTheses}>
          Open theses
        </button>
        <button type="button" className={btnPrimary} onClick={onGoToPortfolio}>
          Open overview
        </button>
      </div>

      <section className="mt-6 rounded-xl bg-surface p-4 ring-1 ring-ink/10">
        <h3 className="text-base">Four ways a thesis enters the book</h3>
        <ul className="mt-3 space-y-3 text-sm leading-6">
          <li>
            <span className="font-medium">Shared.</span> The thesis library lists public theses. Open one to read the
            dossier, or fork it into your book and adapt it.
          </li>
          <li>
            <span className="font-medium">Written by you.</span> Use Write a thesis when the idea is already yours.
            It stays private until you share it. You still lock observables and keep the changelog.
          </li>
          <li>
            <span className="font-medium">Extracted from content.</span> Paste a transcript, letter, or post and extract
            theses from external content. The analyst agent extracts candidate theses. You create a new private thesis,
            merge into a running thesis, or discard.
          </li>
          <li>
            <span className="font-medium">Aggregated from extracts.</span> After several related extracts exist, run
            Aggregated theses. The analyst agent clusters overlapping claims into baskets and writes an overview of the
            situation. You still create, merge, or discard each aggregated thesis.
          </li>
        </ul>
      </section>

      <ol className="mt-6 space-y-3">
        {STEPS.map((step) => (
          <li key={step.title} className="rounded-xl bg-surface p-4 ring-1 ring-ink/10">
            <h3 className="text-base">{step.title}</h3>
            <p className="mt-2 text-sm leading-6 text-muted">{step.body}</p>
          </li>
        ))}
      </ol>

      <section className="mt-6 rounded-xl bg-surface p-4 ring-1 ring-ink/10">
        <h3 className="text-base">What stays under your control</h3>
        <p className="mt-2 text-sm leading-6 text-muted">
          Agents write memos, risk reports, and watchtower checks. They do not silently change portfolio weights or
          overwrite a thesis. Merges, sizing, and closes are CIO actions, and each one is appended to the changelog.
        </p>
      </section>
    </div>
  );
}
