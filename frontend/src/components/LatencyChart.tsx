// Small bar chart of average (and p95 total) latency, reusing the Recharts pattern
// and colors already used in ThresholdChart.tsx. Stages with a null average
// (nothing logged yet for that stage) are simply omitted from the chart -
// the raw numbers table next to this chart still lists them as "n/a".
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { COLORS } from "../lib/colors";
import { fmtMs } from "../lib/format";

export interface LatencyDatum {
  name: string;
  ms: number | null;
}

interface Props {
  data: LatencyDatum[];
}

export function LatencyChart({ data }: Props) {
  const chartData = data
    .filter((d): d is { name: string; ms: number } => d.ms !== null)
    .map((d) => ({ name: d.name, ms: d.ms }));

  if (chartData.length === 0) {
    return <p className="text-muted">No latency has been logged yet.</p>;
  }

  return (
    <div
      role="img"
      aria-label="Average and p95 latency in milliseconds. The same numbers are listed below."
      className="h-64 w-full"
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartData} margin={{ top: 8, right: 16, bottom: 24, left: 0 }}>
          <CartesianGrid stroke={COLORS.rule} strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="name"
            stroke={COLORS.muted}
            tick={{ fill: COLORS.muted, fontSize: 12 }}
            interval={0}
            angle={-20}
            textAnchor="end"
            height={54}
          />
          <YAxis
            stroke={COLORS.muted}
            tick={{ fill: COLORS.muted, fontSize: 12 }}
            width={48}
            tickFormatter={(v: number) => v.toFixed(0)}
          />
          <Tooltip formatter={(v: unknown) => (typeof v === "number" ? fmtMs(v) : "n/a")} />
          <Bar
            dataKey="ms"
            name="Latency"
            fill={COLORS.precision}
            radius={[3, 3, 0, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
