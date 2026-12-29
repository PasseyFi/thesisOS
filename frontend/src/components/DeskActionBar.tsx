import { Share2, Trash2 } from "lucide-react";
import { AgentCallButton } from "./AgentCallButton";
import { btnDanger, btnOutline, btnPrimary } from "../ui";
import type { ThesisVisibility } from "../types";

interface DeskActionBarProps {
  busy: boolean;
  closed: boolean;
  canMutate: boolean;
  icCaseBuilt: boolean;
  status: string;
  visibility: ThesisVisibility;
  buildStep: string | null;
  onBuildIcCase: () => void;
  onActivate: () => void;
  onInterrogate: () => void;
  onRiskCheck: () => void;
  onWatchtower: () => void;
  onToggleVisibility: () => void;
  onExport: () => void;
  onClose: () => void;
  onDelete: () => void;
}

export function DeskActionBar({
  busy,
  closed,
  canMutate,
  icCaseBuilt,
  status,
  visibility,
  buildStep,
  onBuildIcCase,
  onActivate,
  onInterrogate,
  onRiskCheck,
  onWatchtower,
  onToggleVisibility,
  onExport,
  onClose,
  onDelete,
}: DeskActionBarProps) {
  const watching = status === "candidate" || status === "watching";
  const needsBuild = watching || !icCaseBuilt;
  const locked = busy || closed || !canMutate;
  const buildLabel = busy && buildStep
    ? needsBuild
      ? "Building investment thesis…"
      : "Rebuilding investment thesis…"
    : needsBuild
      ? "Build investment thesis"
      : "Rebuild investment thesis";

  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" className={btnOutline} disabled={busy || !canMutate} onClick={onToggleVisibility}>
          visibility: {visibility}
        </button>
        <button type="button" className={btnOutline} disabled={busy} onClick={onExport}>
          <Share2 size={14} aria-hidden="true" />
          Share
        </button>
        {watching ? (
          <button
            type="button"
            className={`${btnDanger} px-2.5`}
            aria-label="Delete thesis"
            title="Delete"
            disabled={locked}
            onClick={onDelete}
          >
            <Trash2 size={16} aria-hidden="true" />
          </button>
        ) : null}
      </div>
      <div className="flex flex-wrap justify-end gap-2">
        {watching ? (
          <button type="button" className={btnPrimary} disabled={locked} onClick={onActivate}>
            Activate
          </button>
        ) : null}
        <button type="button" className={btnOutline} disabled={locked} onClick={onInterrogate}>
          Interrogate
        </button>
        <AgentCallButton
          hint="Use the Research agent to write the case."
          className={needsBuild && !watching ? btnPrimary : btnOutline}
          disabled={locked}
          onClick={onBuildIcCase}
        >
          {buildLabel}
        </AgentCallButton>
        {needsBuild ? null : (
          <>
            <AgentCallButton
              hint="Use the Risk/PM agent to check the book."
              className={btnOutline}
              disabled={locked}
              onClick={onRiskCheck}
            >
              Risk/PM Check
            </AgentCallButton>
            <AgentCallButton
              hint="Use the Watchtower agent to check observables."
              className={btnOutline}
              disabled={locked}
              onClick={onWatchtower}
            >
              Run Watchtower
            </AgentCallButton>
          </>
        )}
        {watching ? null : (
          <button type="button" className={btnDanger} disabled={locked} onClick={onClose}>
            Close
          </button>
        )}
      </div>
      {busy && buildStep ? <p className="text-xs text-muted">{buildStep}</p> : null}
    </div>
  );
}
