import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MarketHistory } from "../types";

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
    <div>
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="serif text-xl">
          <span className="mono">{history.ticker}</span> · 12-month close
        </h3>
        <p className="mono text-xs text-muted">
          Last {history.last_close?.toFixed(2) ?? "—"} · {history.as_of ?? "—"} · {history.source}
        </p>
      </div>
      {history.error ? <p className="mb-2 text-xs text-amber">{history.error}</p> : null}
      <div className="h-64 w-full rounded-xl bg-paper px-2 py-2 ring-1 ring-ink/10">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={history.bars} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid stroke="var(--color-line)" vertical={false} />
            <XAxis dataKey="date" tick={{ fontSize: 11, fontFamily: "Geist Mono" }} minTickGap={28} />
            <YAxis
              domain={[domainMin, domainMax]}
              tick={{ fontSize: 11, fontFamily: "Geist Mono" }}
              tickFormatter={(value: number) => value.toFixed(0)}
              width={48}
            />
            <Tooltip
              contentStyle={{
                background: "var(--color-surface)",
                border: "1px solid var(--color-line)",
                color: "var(--color-ink)",
                fontFamily: "Geist Mono",
                fontSize: 12,
              }}
            />
            <Line type="monotone" dataKey="close" stroke="var(--color-slate)" dot={false} strokeWidth={1.6} />
            {entryPrice !== null ? (
              <ReferenceLine
                y={entryPrice}
                stroke="#1D6A46"
                strokeDasharray="4 4"
                label={{ value: "Entry", fill: "#1D6A46", fontSize: 11 }}
              />
            ) : null}
            {invalidationPrice !== null ? (
              <ReferenceLine
                y={invalidationPrice}
                stroke="#B3261E"
                strokeDasharray="4 4"
                label={{ value: "Invalidation", fill: "#B3261E", fontSize: 11 }}
              />
            ) : null}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
