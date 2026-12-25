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
import type { ChartSeries, ThesisCharts } from "../types";

const SERIES_COLORS = ["#60A5FA", "#34D399", "#FBBF24", "#F87171", "#9AA3B2"];

interface ChartPanelProps {
  charts: ThesisCharts | null;
  loading: boolean;
}

function mergeSeries(seriesList: ChartSeries[]): Record<string, string | number>[] {
  const byDate = new Map<string, Record<string, string | number>>();
  for (const series of seriesList) {
    for (const point of series.points) {
      const row = byDate.get(point.date) ?? { date: point.date };
      row[series.ticker] = point.value;
      byDate.set(point.date, row);
    }
  }
  return [...byDate.values()].sort((left, right) => String(left.date).localeCompare(String(right.date)));
}

function SeriesChart({
  title,
  seriesList,
  threshold,
  thresholdLabel,
}: {
  title: string;
  seriesList: ChartSeries[];
  threshold?: number | null;
  thresholdLabel?: string;
}) {
  const data = mergeSeries(seriesList);
  if (data.length === 0) {
    return <p className="text-sm text-muted">No chart data.</p>;
  }
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="text-sm font-medium">{title}</h4>
        {thresholdLabel ? <p className="mono text-[11px] text-muted">{thresholdLabel}</p> : null}
      </div>
      <div className="h-[300px] min-h-[300px] w-full border border-line bg-paper px-2 py-2">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid stroke="var(--color-line)" vertical={false} />
            <XAxis dataKey="date" tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }} minTickGap={28} />
            <YAxis
              tick={{ fontSize: 10, fontFamily: "JetBrains Mono" }}
              width={44}
              domain={["auto", "auto"]}
            />
            <Tooltip
              contentStyle={{
                background: "var(--color-surface)",
                border: "1px solid var(--color-line)",
                color: "var(--color-ink)",
                fontFamily: "JetBrains Mono",
                fontSize: 12,
              }}
            />
            {seriesList.map((series, index) => (
              <Line
                key={series.ticker}
                type="monotone"
                dataKey={series.ticker}
                name={series.label}
                stroke={SERIES_COLORS[index % SERIES_COLORS.length]}
                dot={false}
                strokeWidth={1.6}
                connectNulls
              />
            ))}
            {threshold != null ? (
              <ReferenceLine
                y={threshold}
                stroke="#FBBF24"
                strokeDasharray="4 4"
                label={{ value: thresholdLabel || String(threshold), fill: "#FBBF24", fontSize: 10 }}
              />
            ) : null}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-2 flex flex-wrap gap-3">
        {seriesList.map((series, index) => (
          <p key={series.ticker} className="mono text-[11px] text-muted">
            <span style={{ color: SERIES_COLORS[index % SERIES_COLORS.length] }}>{series.label}</span>
            {series.last != null ? ` ${series.last.toFixed(2)}` : ""}
          </p>
        ))}
      </div>
    </div>
  );
}

export function ThesisSupportChart({ charts, loading }: ChartPanelProps) {
  if (loading) {
    return <p className="text-sm text-muted">Loading thesis chart…</p>;
  }
  if (!charts?.context) {
    return <p className="text-sm text-muted">No supporting chart for this thesis.</p>;
  }
  return (
    <div>
      <SeriesChart
        title={charts.context.title}
        seriesList={charts.context.series}
        threshold={charts.context.threshold}
        thresholdLabel={charts.context.threshold_label}
      />
      {charts.context.note ? <p className="mt-2 text-sm text-muted">{charts.context.note}</p> : null}
    </div>
  );
}

export function LegsChart({ charts, loading }: ChartPanelProps) {
  if (loading) {
    return <p className="text-sm text-muted">Loading legs chart…</p>;
  }
  if (!charts) {
    return <p className="text-sm text-muted">Legs chart unavailable.</p>;
  }
  return <SeriesChart title="Legs, rebased to 100" seriesList={charts.legs} />;
}

export function VisualBrief({ charts, loading }: ChartPanelProps) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <LegsChart charts={charts} loading={loading} />
      <ThesisSupportChart charts={charts} loading={loading} />
    </div>
  );
}
