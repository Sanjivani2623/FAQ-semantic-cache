import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { COLORS } from "../lib/colors";
import { fmtScore, fmtThreshold } from "../lib/format";
import type { ThresholdResult } from "../types/api";

interface Props {
  results: ThresholdResult[];
  serverThreshold: number | null;
}

export function ThresholdChart({ results, serverThreshold }: Props) {
  const data = [...results]
    .sort((a, b) => a.threshold - b.threshold)
    .map((r) => ({
      threshold: r.threshold,
      precision: r.precision,
      recall: r.recall,
    }));

  const xs = data.map((d) => d.threshold);
  const allXs = serverThreshold === null ? xs : [...xs, serverThreshold];
  const lo = Math.floor((Math.min(...allXs) - 0.01) * 100) / 100;
  const hi = Math.ceil((Math.max(...allXs) + 0.01) * 100) / 100;

  return (
    <div
      role="img"
      aria-label="Precision and recall at each tested threshold. The same numbers are in the table below."
      className="h-80 w-full"
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 24, bottom: 8, left: 0 }}>
          <CartesianGrid stroke={COLORS.rule} strokeDasharray="3 3" vertical={false} />
          <XAxis
            type="number"
            dataKey="threshold"
            domain={[lo, hi]}
            ticks={xs}
            tickFormatter={(v: number) => fmtThreshold(v)}
            stroke={COLORS.muted}
            tick={{ fill: COLORS.muted, fontSize: 12 }}
          />
          <YAxis
            domain={[0, 1]}
            ticks={[0, 0.25, 0.5, 0.75, 1]}
            tickFormatter={(v: number) => v.toFixed(2)}
            stroke={COLORS.muted}
            tick={{ fill: COLORS.muted, fontSize: 12 }}
            width={44}
          />
          <Tooltip
            labelFormatter={(l: unknown) => `Threshold ${fmtThreshold(Number(l))}`}
            formatter={(v: unknown) => (typeof v === "number" ? fmtScore(v) : "n/a")}
          />
          <Legend verticalAlign="top" align="left" iconType="plainline" height={32} />
          {serverThreshold !== null && (
            <ReferenceLine
              x={serverThreshold}
              stroke={COLORS.ink}
              strokeDasharray="2 3"
              label={{
                value: `server ${fmtThreshold(serverThreshold)}`,
                position: "insideTopRight",
                fill: COLORS.ink,
                fontSize: 12,
              }}
            />
          )}
          <Line
            type="linear"
            dataKey="precision"
            name="Precision"
            stroke={COLORS.precision}
            strokeWidth={2.5}
            dot={{ r: 4, fill: COLORS.precision }}
            isAnimationActive={false}
          />
          <Line
            type="linear"
            dataKey="recall"
            name="Recall"
            stroke={COLORS.recall}
            strokeWidth={2.5}
            strokeDasharray="7 4"
            dot={{ r: 4, fill: COLORS.recall }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
