import { CircleHelp } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";

interface HelpPopoverProps {
  label: string;
  text: string;
}

export function HelpPopover({ label, text }: HelpPopoverProps) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number } | null>(null);
  const rootRef = useRef<HTMLSpanElement>(null);
  const popoverRef = useRef<HTMLSpanElement>(null);
  const popoverId = useId();

  useEffect(() => {
    if (!open) return;
    function place() {
      const button = rootRef.current?.getBoundingClientRect();
      if (!button) return;
      const width = 256;
      const left = Math.min(Math.max(8, button.left), window.innerWidth - width - 8);
      setCoords({ top: button.bottom + 6, left });
    }
    place();
    function onPointerDown(event: MouseEvent) {
      const target = event.target as Node;
      if (rootRef.current?.contains(target) || popoverRef.current?.contains(target)) return;
      setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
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
      {open && coords
        ? createPortal(
            <span
              ref={popoverRef}
              id={popoverId}
              role="tooltip"
              style={{ top: coords.top, left: coords.left }}
              className="fixed z-50 w-64 rounded-md border border-line bg-surface p-3 text-left text-xs font-normal normal-case leading-5 tracking-normal text-ink shadow-xs"
            >
              {text}
            </span>,
            document.body,
          )
        : null}
    </span>
  );
}
