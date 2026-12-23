import type { RangeGauge } from "../types";

interface RangeGaugeBarProps {
  gauge: RangeGauge | undefined;
}

export function RangeGaugeBar({ gauge }: RangeGaugeBarProps) {
  if (
    !gauge ||
    gauge.low_52w == null ||
    gauge.high_52w == null ||
    gauge.price == null ||
    gauge.high_52w <= gauge.low_52w
  ) {
    return <span className="text-xs text-muted">—</span>;
  }
  const pct = Math.max(0, Math.min(100, ((gauge.price - gauge.low_52w) / (gauge.high_52w - gauge.low_52w)) * 100));
  return (
    <div className="min-w-[9rem]">
      <div className="relative h-1.5 w-full bg-line">
        <span
          className="absolute top-[-3px] h-3 w-0.5 bg-ink"
          style={{ left: `${pct}%` }}
        />
      </div>
      <p className="mono mt-1 text-[10px] text-muted">
        {gauge.low_52w.toFixed(2)} — {gauge.price.toFixed(2)} — {gauge.high_52w.toFixed(2)}
      </p>
    </div>
  );
}
