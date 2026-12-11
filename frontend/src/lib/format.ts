/** Precision/recall are null when undefined (nothing served, or no positives). */
export function fmtScore(v: number | null): string {
  return v === null ? "n/a" : v.toFixed(3);
}

export function fmtPct(v: number): string {
  return `${(v * 100).toFixed(1)}%`;
}

export function fmtMs(v: number): string {
  return `${v.toFixed(1)} ms`;
}

/** Nullable latency/rate/token fields (see schemas/analytics.py): null means
 * "nothing to average", not zero. */
export function fmtMsOrNA(v: number | null): string {
  return v === null ? "n/a" : fmtMs(v);
}

export function fmtPctOrNA(v: number | null): string {
  return v === null ? "n/a" : fmtPct(v);
}

export function fmtIntOrNA(v: number | null): string {
  return v === null ? "n/a" : v.toLocaleString();
}

/** Backend timestamps are Unix epoch seconds (float); shown in the viewer's
 * local time. null (FAQ entries have no created/expiry time) is "n/a". */
export function fmtTimestampOrNA(epochSeconds: number | null): string {
  if (epochSeconds === null) return "n/a";
  return new Date(epochSeconds * 1000).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

/** 0.8 -> "0.80", 0.875 -> "0.875". */
export function fmtThreshold(t: number): string {
  const three = t.toFixed(3);
  return three.endsWith("0") ? t.toFixed(2) : three;
}

export interface ParsedInputs {
  thresholds: number[];
  repetitions: number;
}

/** Validates the form the same way the backend does, so errors appear before the run. */
export function parseInputs(
  thresholdsText: string,
  repetitionsText: string,
): ParsedInputs | { error: string } {
  const parts = thresholdsText
    .split(/[\s,;]+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0) return { error: "Enter at least one threshold." };

  const values: number[] = [];
  for (const p of parts) {
    const n = Number(p);
    if (!Number.isFinite(n) || n <= 0 || n > 1) {
      return { error: `"${p}" is not a threshold. Use numbers above 0 and up to 1.` };
    }
    values.push(n);
  }
  const thresholds = [...new Set(values)].sort((a, b) => a - b);

  const repetitions = Number(repetitionsText);
  if (!Number.isInteger(repetitions) || repetitions < 1) {
    return { error: "Repetitions must be a whole number, 1 or more." };
  }
  return { thresholds, repetitions };
}
