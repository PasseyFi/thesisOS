import type { ReactNode } from "react";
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
import { CHART_COLORS, ChartTooltip, chartTick } from "./ChartTooltip";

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

function ChartCard({ title, description, children }: { title?: string; description?: string; children: ReactNode }) {
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-surface">
      {title ? (
        <div className="px-4 py-4">
          <h4 className="text-base font-semibold tracking-tight">{title}</h4>
          {description ? <p className="mt-1 text-sm text-muted">{description}</p> : null}
        </div>
      ) : null}
      {children}
    </div>
  );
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
    return (
      <ChartCard title={title} description={thresholdLabel}>
        <p className="px-4 pb-4 text-sm text-muted">No chart data.</p>
      </ChartCard>
    );
  }
  return (
    <ChartCard title={title} description={thresholdLabel}>
      <div className="h-[280px] min-h-[280px] w-full px-2 pb-2">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid stroke="var(--color-line)" strokeDasharray="3 3" vertical={false} />
            <XAxis dataKey="date" tick={chartTick} tickLine={false} axisLine={false} minTickGap={28} />
            <YAxis tick={chartTick} tickLine={false} axisLine={false} width={44} domain={["auto", "auto"]} />
            <Tooltip content={<ChartTooltip />} />
            {seriesList.map((series, index) => (
              <Line
                key={series.ticker}
                type="monotone"
                dataKey={series.ticker}
                name={series.label}
                stroke={CHART_COLORS[index % CHART_COLORS.length]}
                dot={false}
                strokeWidth={2}
                connectNulls
              />
            ))}
            {threshold != null ? (
              <ReferenceLine
                y={threshold}
                stroke="var(--color-amber)"
                strokeDasharray="4 4"
                label={{ value: thresholdLabel || String(threshold), fill: "var(--color-amber)", fontSize: 10 }}
              />
            ) : null}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="flex flex-wrap gap-3 border-t border-line px-4 py-3">
        {seriesList.map((series, index) => (
          <p key={series.ticker} className="flex items-center gap-1.5 text-xs text-muted">
            <span
              className="h-2 w-2 rounded-[2px]"
              style={{ background: CHART_COLORS[index % CHART_COLORS.length] }}
            />
            <span className="mono">{series.label}</span>
            {series.last != null ? <span className="mono text-ink">{series.last.toFixed(2)}</span> : null}
          </p>
        ))}
      </div>
    </ChartCard>
  );
}

export function ThesisSupportChart({ charts, loading }: ChartPanelProps) {
  if (loading) {
    return (
      <ChartCard title="Thesis chart">
        <p className="px-4 pb-4 text-sm text-muted">Loading thesis chart…</p>
      </ChartCard>
    );
  }
  if (!charts?.context) {
    return (
      <ChartCard title="Thesis chart">
        <p className="px-4 pb-4 text-sm text-muted">No supporting chart for this thesis.</p>
      </ChartCard>
    );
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
    return (
      <ChartCard title="Legs, rebased to 100">
        <p className="px-4 pb-4 text-sm text-muted">Loading legs chart…</p>
      </ChartCard>
    );
  }
  if (!charts) {
    return (
      <ChartCard title="Legs, rebased to 100">
        <p className="px-4 pb-4 text-sm text-muted">Legs chart unavailable.</p>
      </ChartCard>
    );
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
