// A linear gauge over the fixed window where decisions actually happen:
// 0.70-1.00. Below 0.70 is real (irrelevant candidates score there often),
// so it gets its own off-scale indicator rather than a false position.
import { fmtScore } from "../lib/format";

const GAUGE_MIN = 0.7;
const GAUGE_MAX = 1.0;
const TICKS = [0.7, 0.8, 0.9, 1.0];

function pct(v: number): number {
  const clamped = Math.min(GAUGE_MAX, Math.max(GAUGE_MIN, v));
  return ((clamped - GAUGE_MIN) / (GAUGE_MAX - GAUGE_MIN)) * 100;
}

interface Props {
  threshold: number;
  topSimilarity: number | null;
}

export function SimilarityGauge({ threshold, topSimilarity }: Props) {
  const offScale = topSimilarity !== null && topSimilarity < GAUGE_MIN;
  const onTrack = topSimilarity !== null && !offScale;
  const aboveThreshold = topSimilarity !== null && topSimilarity >= threshold;

  return (
    <div>
      <div className="relative h-4 rounded-full bg-rule/50">
        <div
          className="absolute top-0 h-4 w-px bg-ink/70"
          style={{ left: `${pct(threshold)}%` }}
          aria-hidden
        />
        {onTrack && (
          <div
            className={`absolute -top-1 h-6 w-1.5 -translate-x-1/2 rounded-sm transition-[left] duration-500 ease-out ${
              aboveThreshold ? "bg-good" : "bg-bad"
            }`}
            style={{ left: `${pct(topSimilarity)}%` }}
            aria-hidden
          />
        )}
        {offScale && (
          <div
            className="absolute -top-1 left-0 h-6 w-6 -translate-x-1/2 text-bad"
            aria-hidden
            title={`Top similarity ${fmtScore(topSimilarity)} is below 0.70`}
          >
            ◄
          </div>
        )}
      </div>
      <div className="mt-1 flex justify-between text-xs text-muted">
        {TICKS.map((t) => (
          <span key={t}>{t.toFixed(2)}</span>
        ))}
      </div>
      <p className="mt-2 text-sm">
        Threshold <span className="font-medium">{fmtScore(threshold)}</span>
        {topSimilarity === null && (
          <span className="ml-2 text-muted">No candidates were retrieved.</span>
        )}
        {offScale && (
          <span className="ml-2 font-medium text-bad">
            Off-scale: top similarity {fmtScore(topSimilarity)} is below 0.70.
          </span>
        )}
        {onTrack && (
          <span className="ml-2 text-muted">
            Top similarity <span className="font-medium text-ink">{fmtScore(topSimilarity)}</span>
          </span>
        )}
      </p>
    </div>
  );
}
