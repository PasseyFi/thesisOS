interface DeskActionBarProps {
  busy: boolean;
  closed: boolean;
  icCaseBuilt: boolean;
  status: string;
  buildStep: string | null;
  onBuildIcCase: () => void;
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
  onRiskCheck,
  onWatchtower,
  onExport,
  onClose,
}: DeskActionBarProps) {
  const buttonClass =
    "border border-line bg-paper px-3 py-1.5 text-sm text-ink hover:border-slate disabled:cursor-not-allowed disabled:opacity-50";
  const needsBuild = status === "candidate" || !icCaseBuilt;

  if (needsBuild) {
    return (
      <div className="flex flex-col items-end gap-2">
        <button
          type="button"
          className="border border-slate bg-slate px-3 py-1.5 text-sm text-paper disabled:cursor-not-allowed disabled:opacity-50"
          disabled={busy || closed}
          onClick={onBuildIcCase}
        >
          {busy ? "Building IC Case…" : "Build IC Case"}
        </button>
        {busy && buildStep ? <p className="text-xs text-muted">{buildStep}</p> : null}
      </div>
    );
  }

  return (
    <div className="flex flex-wrap justify-end gap-2">
      <button type="button" className={buttonClass} disabled={busy || closed} onClick={onRiskCheck}>
        Risk/PM Check
      </button>
      <button type="button" className={buttonClass} disabled={busy || closed} onClick={onWatchtower}>
        Run Watchtower
      </button>
      <button type="button" className={buttonClass} disabled={busy} onClick={onExport}>
        Export Dossier (HTML)
      </button>
      <button type="button" className={buttonClass} disabled={busy || closed} onClick={onBuildIcCase}>
        {busy ? "Rebuilding IC Case…" : "Rebuild IC Case"}
      </button>
      <button
        type="button"
        className="border border-crimson px-3 py-1.5 text-sm text-crimson disabled:cursor-not-allowed disabled:opacity-50"
        disabled={busy || closed}
        onClick={onClose}
      >
        Close
      </button>
      {busy && buildStep ? <p className="w-full text-right text-xs text-muted">{buildStep}</p> : null}
    </div>
  );
}
