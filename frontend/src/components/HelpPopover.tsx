import { CircleHelp } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

interface HelpPopoverProps {
  label: string;
  text: string;
}

export function HelpPopover({ label, text }: HelpPopoverProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLSpanElement>(null);
  const popoverId = useId();

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <span ref={rootRef} className="relative inline-flex">
      <button
        type="button"
        className="inline-flex h-5 w-5 items-center justify-center rounded-full text-muted hover:bg-hover hover:text-ink"
        aria-label={label}
        aria-expanded={open}
        aria-controls={popoverId}
        onClick={() => setOpen((value) => !value)}
      >
        <CircleHelp size={14} aria-hidden="true" />
      </button>
      {open ? (
        <span
          id={popoverId}
          role="tooltip"
          className="absolute left-0 top-6 z-20 w-64 rounded-md border border-line bg-surface p-3 text-left text-xs font-normal normal-case leading-5 tracking-normal text-ink shadow-xs"
        >
          {text}
        </span>
      ) : null}
    </span>
  );
}
