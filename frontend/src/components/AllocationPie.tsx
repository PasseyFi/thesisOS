import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { CHART_COLORS, ChartTooltip } from "./ChartTooltip";

export interface PieSlice {
  name: string;
  value: number;
}

interface AllocationPieProps {
  slices: PieSlice[];
  emptyLabel: string;
}

export function AllocationPie({ slices, emptyLabel }: AllocationPieProps) {
  const data = slices.filter((slice) => slice.value > 0);
  if (data.length === 0) {
    return <p className="text-sm text-muted">{emptyLabel}</p>;
  }

  return (
    <div>
      <div className="h-52 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              innerRadius={52}
              outerRadius={78}
              paddingAngle={2}
              stroke="var(--color-surface)"
              strokeWidth={2}
            >
              {data.map((slice, index) => (
                <Cell key={slice.name} fill={CHART_COLORS[index % CHART_COLORS.length]} />
              ))}
            </Pie>
            <Tooltip
              content={
                <ChartTooltip valueFormatter={(value) => `${Number(value).toFixed(1)}%`} />
              }
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-2 flex flex-wrap justify-center gap-3">
        {data.map((slice, index) => (
          <p key={slice.name} className="flex items-center gap-1.5 text-xs text-muted">
            <span
              className="h-2 w-2 rounded-[2px]"
              style={{ background: CHART_COLORS[index % CHART_COLORS.length] }}
            />
            {slice.name}
            <span className="mono text-ink">{slice.value.toFixed(1)}%</span>
          </p>
        ))}
      </div>
    </div>
  );
}
