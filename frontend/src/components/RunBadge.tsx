import type { ExecutionMeta } from "../types";

interface RunBadgeProps {
  execution: ExecutionMeta | null | undefined;
}

export function RunBadge({ execution }: RunBadgeProps) {
  if (!execution) return null;
  const live = execution.mode === "live";
  return (
    <p
      className={`mono inline-flex border px-2 py-0.5 text-[11px] ${
        live ? "border-forest text-forest" : "border-amber text-amber"
      }`}
    >
      {execution.mode} · {execution.model} · {execution.latency_ms} ms
    </p>
  );
}
