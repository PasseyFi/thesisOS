import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

export interface PieSlice {
  name: string;
  value: number;
}

const SLICE_COLORS = ["#171717", "#15803d", "#b45309", "#525252", "#0f766e", "#1d4ed8", "#7f1d1d", "#3f3f46"];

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
    <div className="h-56 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78} paddingAngle={2}>
            {data.map((slice, index) => (
              <Cell key={slice.name} fill={SLICE_COLORS[index % SLICE_COLORS.length]} />
            ))}
          </Pie>
          <Tooltip
            formatter={(value) => [`${Number(value).toFixed(1)}%`, "Allocation"]}
            contentStyle={{
              border: "1px solid var(--color-line)",
              background: "var(--color-surface)",
              color: "var(--color-ink)",
              fontSize: 12,
            }}
          />
        </PieChart>
      </ResponsiveContainer>
    </div>
  );
}
