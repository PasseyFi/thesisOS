import { useId, type ButtonHTMLAttributes, type ReactNode } from "react";

interface AgentCallButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  hint: string;
  children: ReactNode;
  compact?: boolean;
}

export function AgentCallButton({
  hint,
  children,
  className = "",
  type = "button",
  compact = false,
  ...props
}: AgentCallButtonProps) {
  const hintId = useId();
  return (
    <button
      type={type}
      aria-describedby={hintId}
      title={hint}
      className={`group relative ${className}`}
      {...props}
    >
      <span className="inline-flex items-center gap-2">{children}</span>
      {compact ? null : (
        <span
          aria-hidden="true"
          className="inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full border border-current/40 text-[10px] font-semibold leading-none"
        >
          ?
        </span>
      )}
      <span id={hintId} className="sr-only">
        {hint}
      </span>
      <span
        role="tooltip"
        aria-hidden="true"
        className="pointer-events-none absolute bottom-full right-0 z-30 mb-1 hidden w-max max-w-56 rounded-md border border-line bg-surface px-2 py-1 text-left text-[11px] font-normal normal-case leading-4 tracking-normal text-ink shadow-xs group-hover:block group-focus-visible:block"
      >
        {hint}
      </span>
    </button>
  );
}
