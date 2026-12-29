import { useState } from "react";
import { btnOutline, btnPrimary } from "../ui";

interface HelpViewProps {
  onGoToLibrary: () => void;
  onGoToIngest: () => void;
  onGoToTheses: () => void;
  onGoToPortfolio: () => void;
}

const STAGES: { step: string; title: string; body: string }[] = [
  {
    step: "01",
    title: "Ideation",
    body: "Fork a public thesis from the library, ingest a transcript, letter, or thread in Add new thesis, or prompt the Copilot agent with a one-line spark.",
  },
  {
    step: "02",
    title: "Buildup",
    body: "Run Build investment thesis, or use Copilot to screen peers on live snapshots and financials. Pick a directional or long/short expression, attach a 12-month driver chart, and write Entry, Confirmation, and Invalidation observables.",
  },
  {
    step: "03",
    title: "Portfolio & discipline",
    body: "Activate the thesis, then size the book with Equal-Risk / Inverse-Vol or Scale Current. Read the correlation matrix, keep Watchtower routines on the observables, and record every sizing or exit decision in the changelog.",
  },
];

const AGENTS: { name: string; where: string; job: string }[] = [
  {
    name: "Analyst agent",
    where: "Add new thesis",
    job: "Extract candidate theses from a pasted source, then cluster related extracts into baskets.",
  },
  {
    name: "Research agent",
    where: "Build investment thesis",
    job: "Write the case: live web and ticker checks, expression, thesis invalidation, observables, and a driver chart.",
  },
  {
    name: "Copilot agent",
    where: "Copilot drawer",
    job: "Screen peers with web search, snapshots, financials, pair stats, and driver formulas. Proposal cards wait for your approval.",
  },
  {
    name: "Watchtower agent",
    where: "Thesis dossier and Routines",
    job: "Check observables. Price rules run in Python via yfinance. Qualitative checks use the research record.",
  },
];

const FORMULAS: { formula: string; meaning: string }[] = [
  { formula: "US10Y", meaning: "Macro alias for the 10-year Treasury yield" },
  { formula: "TLT, IEF, SHY", meaning: "Overlay up to four tickers on one chart" },
  { formula: "VRT / SMH", meaning: "Ratio of two tickers, rebased to 100" },
  { formula: "COPPER", meaning: "Macro alias for copper futures" },
];

async function copyText(value: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(value);
    return true;
  } catch {
    const area = document.createElement("textarea");
    area.value = value;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  }
}

function FormulaRow({ formula, meaning }: { formula: string; meaning: string }) {
  const [copied, setCopied] = useState(false);

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border border-line bg-paper px-3 py-2">
      <div>
        <p className="mono text-sm">{formula}</p>
        <p className="text-xs text-muted">{meaning}</p>
      </div>
      <button
        type="button"
        className={`${btnOutline} h-8 px-2.5 text-xs`}
        onClick={() => {
          void copyText(formula).then((ok) => {
            if (!ok) return;
            setCopied(true);
            window.setTimeout(() => setCopied(false), 1200);
          });
        }}
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

export function HelpView({ onGoToLibrary, onGoToIngest, onGoToTheses, onGoToPortfolio }: HelpViewProps) {
  return (
    <div className="mx-auto max-w-5xl px-6 py-6">
      <h2 className="text-2xl font-semibold tracking-tight">How PasseyFi works</h2>
      <p className="mt-1 max-w-3xl text-sm leading-6 text-muted">
        Turn a public thesis, a source, or a one-line spark into a falsifiable case, then size it on the book. Agents
        propose. You approve. Every mutation is appended to the changelog.
      </p>

      <div className="mt-5 flex flex-wrap gap-2">
        <button type="button" className={btnOutline} onClick={onGoToLibrary}>
          Open thesis library
        </button>
        <button type="button" className={btnOutline} onClick={onGoToIngest}>
          Extract from a source
        </button>
        <button type="button" className={btnOutline} onClick={onGoToTheses}>
          Open theses
        </button>
        <button type="button" className={btnPrimary} onClick={onGoToPortfolio}>
          Open overview
        </button>
      </div>

      <section className="mt-6">
        <h3 className="text-base font-semibold tracking-tight">The 3-stage process</h3>
        <ol className="mt-3 grid gap-3 md:grid-cols-3">
          {STAGES.map((stage, index) => (
            <li key={stage.step} className="border border-line bg-surface p-4">
              <p className="mono text-xs text-muted">
                {stage.step}
                {index < STAGES.length - 1 ? " →" : ""}
              </p>
              <h4 className="mt-1 text-base font-semibold tracking-tight">{stage.title}</h4>
              <p className="mt-2 text-sm leading-6 text-muted">{stage.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-6 border border-line bg-surface p-4">
        <h3 className="text-base font-semibold tracking-tight">How the agents help</h3>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
                <th className="pr-3 font-medium">Agent</th>
                <th className="pr-3 font-medium">Where</th>
                <th className="font-medium">Job</th>
              </tr>
            </thead>
            <tbody>
              {AGENTS.map((agent) => (
                <tr key={agent.name} className="border-b border-line align-top last:border-b-0">
                  <td className="pr-3 text-sm font-medium">{agent.name}</td>
                  <td className="pr-3 text-sm text-muted">{agent.where}</td>
                  <td className="text-sm leading-6 text-muted">{agent.job}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-3 text-sm leading-6 text-muted">
          Red team, Risk/PM, Interrogation, and Chat thread agents are listed on the Agents page with their prompts and
          allowed tools. None of them silently change portfolio weights.
        </p>
      </section>

      <section className="mt-6 grid gap-3 lg:grid-cols-3">
        <div className="border border-line bg-surface p-4 lg:col-span-1">
          <h3 className="text-base font-semibold tracking-tight">Driver formula syntax</h3>
          <p className="mt-2 text-sm leading-6 text-muted">
            Charts plot about 12 months. A formula is a yfinance ticker, a comma overlay of up to four tickers, or an
            A/B ratio. Macro aliases include US10Y, DXY, WTI, BRENT, GOLD, COPPER, and VIX.
          </p>
          <div className="mt-3 space-y-2">
            {FORMULAS.map((row) => (
              <FormulaRow key={row.formula} formula={row.formula} meaning={row.meaning} />
            ))}
          </div>
        </div>

        <div className="border border-line bg-surface p-4">
          <h3 className="text-base font-semibold tracking-tight">Observables</h3>
          <p className="mt-2 text-sm leading-6 text-muted">
            Entry, Confirmation, and Invalidation are the exit rules on the dossier. Watchtower checks them on demand
            and on scheduled routines. Price rules such as a close below a level for N sessions run in Python. A broken
            invalidation raises an alert on Overview.
          </p>
          <p className="mt-3 text-sm leading-6 text-muted">
            Activate places a watching thesis on the book. Close requires a post-mortem note and moves the thesis to the
            Closed ledger with its audit trail. A watching or candidate thesis that has not been run can be deleted.
          </p>
        </div>

        <div className="border border-line bg-surface p-4">
          <h3 className="text-base font-semibold tracking-tight">Sharing and forking</h3>
          <p className="mt-2 text-sm leading-6 text-muted">
            Set <span className="mono">visibility: public</span> on a dossier, then share{" "}
            <span className="mono">/t/&lt;slug&gt;</span>. Anyone can read a public dossier. Fork copies it into the
            reader&apos;s book as a private watching thesis with size reset to zero.
          </p>
          <p className="mt-3 text-sm leading-6 text-muted">
            On a hosted account, set a handle in Settings and make the portfolio public to share{" "}
            <span className="mono">/p/&lt;handle&gt;</span>. Public theses on that page can be forked the same way.
          </p>
        </div>
      </section>
    </div>
  );
}
