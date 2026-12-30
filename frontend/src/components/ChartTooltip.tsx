interface ChartTooltipPayload {
  name?: string;
  value?: number | string;
  color?: string;
  dataKey?: string | number;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: ChartTooltipPayload[];
  label?: string | number;
  valueFormatter?: (value: number | string) => string;
}

export function ChartTooltip({ active, payload, label, valueFormatter }: ChartTooltipProps) {
  if (!active || !payload?.length) return null;
  return (
    <div className="grid min-w-[8rem] gap-1.5 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-xs shadow-xl">
      {label != null && label !== "" ? <p className="font-medium text-ink">{String(label)}</p> : null}
      <div className="grid gap-1">
        {payload.map((item) => (
          <div key={`${item.dataKey ?? item.name}`} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-muted">
              <span className="h-2 w-2 rounded-[2px]" style={{ background: item.color ?? "var(--chart-1)" }} />
              {item.name}
            </span>
            <span className="mono font-medium text-ink">
              {item.value == null
                ? "—"
                : valueFormatter
                  ? valueFormatter(item.value)
                  : typeof item.value === "number"
                    ? item.value.toFixed(2)
                    : item.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export const CHART_COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
];

export const chartTick = { fontSize: 11, fill: "var(--color-muted)", fontFamily: "Geist Mono" };
