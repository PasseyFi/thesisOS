import { btnDanger, btnOutline, btnPrimary } from "../ui";

interface DeskActionBarProps {
  busy: boolean;
  closed: boolean;
  icCaseBuilt: boolean;
  status: string;
  buildStep: string | null;
  onBuildIcCase: () => void;
  onActivate: () => void;
  onRiskCheck: () => void;
  onWatchtower: () => void;
  onExport: () => void;
  onClose: () => void;
}

export function DeskActionBar({
  busy,
  closed,
  icCaseBuilt,
  status,
  buildStep,
  onBuildIcCase,
  onActivate,
  onRiskCheck,
  onWatchtower,
  onExport,
  onClose,
}: DeskActionBarProps) {
  const buttonClass = btnOutline;
  const watching = status === "candidate" || status === "watching";
  const needsBuild = watching || !icCaseBuilt;

  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex flex-wrap justify-end gap-2">
        {watching ? (
          <button type="button" className={btnPrimary} disabled={busy || closed} onClick={onActivate}>
            Move to Active
          </button>
        ) : null}
        {needsBuild ? (
          <button
            type="button"
            className={watching ? btnOutline : btnPrimary}
            disabled={busy || closed}
            onClick={onBuildIcCase}
          >
            {busy && buildStep ? "Building investment case…" : "Build investment case"}
          </button>
        ) : (
          <>
            <button type="button" className={buttonClass} disabled={busy || closed} onClick={onRiskCheck}>
              Risk/PM Check
            </button>
            <button type="button" className={buttonClass} disabled={busy || closed} onClick={onWatchtower}>
              Run Watchtower
            </button>
            <button type="button" className={buttonClass} disabled={busy} onClick={onExport}>
              View / Share
            </button>
            <button type="button" className={buttonClass} disabled={busy || closed} onClick={onBuildIcCase}>
              {busy && buildStep ? "Rebuilding investment case…" : "Rebuild investment case"}
            </button>
            <button type="button" className={btnDanger} disabled={busy || closed} onClick={onClose}>
              Close
            </button>
          </>
        )}
      </div>
      {watching ? (
        <p className="max-w-xs text-right text-xs text-muted">
          Investment case is the research memo. Move to Active places the thesis on the book.
        </p>
      ) : needsBuild ? (
        <p className="max-w-xs text-right text-xs text-muted">Investment case is the research memo.</p>
      ) : null}
      {busy && buildStep ? <p className="text-xs text-muted">{buildStep}</p> : null}
    </div>
  );
}
