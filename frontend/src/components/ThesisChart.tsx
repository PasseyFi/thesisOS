import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MarketHistory } from "../types";
import { AlertBanner } from "./AlertBanner";
import { ChartTooltip, chartTick } from "./ChartTooltip";

interface ThesisChartProps {
  history: MarketHistory | null;
  entryPrice: number | null;
  invalidationPrice: number | null;
  loading: boolean;
}

export function ThesisChart({
  history,
  entryPrice,
  invalidationPrice,
  loading,
}: ThesisChartProps) {
  if (loading) {
    return <p className="text-sm text-muted">Loading 12-month price history…</p>;
  }
  if (!history || history.bars.length === 0) {
    return <p className="text-sm text-muted">No price history available for this ticker.</p>;
  }

  const closes = history.bars.map((bar) => bar.close);
  if (entryPrice !== null) closes.push(entryPrice);
  if (invalidationPrice !== null) closes.push(invalidationPrice);
  const minClose = Math.min(...closes);
  const maxClose = Math.max(...closes);
  const pad = Math.max((maxClose - minClose) * 0.06, 1);
  const domainMin = Math.floor(minClose - pad);
  const domainMax = Math.ceil(maxClose + pad);

  return (
    <div className="overflow-hidden rounded-xl border border-line bg-surface">
      <div className="flex flex-wrap items-start justify-between gap-2 px-4 py-4">
        <div>
          <h3 className="text-base font-semibold tracking-tight">
            <span className="mono">{history.ticker}</span> · 12-month close
          </h3>
          <p className="mt-1 text-sm text-muted">
            Last {history.last_close?.toFixed(2) ?? "—"} · {history.as_of ?? "—"} · {history.source}
          </p>
        </div>
      </div>
      {history.error ? (
        <div className="px-4 pb-3">
          <AlertBanner tone="warning">{history.error}</AlertBanner>
        </div>
      ) : null}
      <div className="h-64 w-full px-2 pb-3">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={history.bars} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="thesis-close-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="var(--chart-2)" stopOpacity={0.28} />
                <stop offset="95%" stopColor="var(--chart-2)" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="var(--color-line)" strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="date" tick={chartTick} tickLine={false} axisLine={false} minTickGap={28} />
            <YAxis
              domain={[domainMin, domainMax]}
              tick={chartTick}
              tickLine={false}
              axisLine={false}
              tickFormatter={(value: number) => value.toFixed(0)}
              width={48}
            />
            <Tooltip content={<ChartTooltip />} />
            <Area
              type="monotone"
              dataKey="close"
              name="Close"
              stroke="var(--chart-2)"
              fill="url(#thesis-close-fill)"
              strokeWidth={2}
              dot={false}
            />
            {entryPrice !== null ? (
              <ReferenceLine
                y={entryPrice}
                stroke="var(--color-forest)"
                strokeDasharray="4 4"
                label={{ value: "Entry", fill: "var(--color-forest)", fontSize: 11 }}
              />
            ) : null}
            {invalidationPrice !== null ? (
              <ReferenceLine
                y={invalidationPrice}
                stroke="var(--color-crimson)"
                strokeDasharray="4 4"
                label={{ value: "Invalidation", fill: "var(--color-crimson)", fontSize: 11 }}
              />
            ) : null}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
