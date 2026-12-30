import { useEffect, type ReactNode } from "react";
import { btnDanger, btnOutline, btnPrimary } from "../ui";

interface ConfirmDialogProps {
  title: string;
  confirmLabel: string;
  busy: boolean;
  tone?: "danger" | "primary";
  children?: ReactNode;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  title,
  confirmLabel,
  busy,
  tone = "danger",
  children,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onCancel();
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onCancel]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4" role="dialog" aria-modal="true" aria-labelledby="confirm-dialog-title">
      <div className="w-full max-w-md rounded-xl border border-line bg-surface p-5">
        <h3 id="confirm-dialog-title" className="text-base font-semibold tracking-tight">
          {title}
        </h3>
        {children}
        <div className="mt-4 flex gap-2">
          <button
            type="button"
            className={tone === "primary" ? btnPrimary : btnDanger}
            disabled={busy}
            onClick={onConfirm}
          >
            {confirmLabel}
          </button>
          <button type="button" className={btnOutline} disabled={busy} onClick={onCancel}>
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
