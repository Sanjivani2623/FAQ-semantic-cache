// A simplified, sequential view of the four signals that decide a lookup's
// outcome. The backend doesn't expose an explicit gate order - this mirrors
// the priority ChatPlayground's lookupReason already uses, not a literal
// request-handling pipeline.
import { fmtScore } from "../lib/format";
import type { LookupResponse } from "../types/api";

type GateStatus = "pass" | "fail" | "skip";

function computeGates(r: LookupResponse) {
  const retrieved: GateStatus = r.candidates.length > 0 ? "pass" : "fail";
  const threshold: GateStatus =
    retrieved !== "pass"
      ? "skip"
      : r.top_similarity !== null && r.top_similarity >= r.threshold
        ? "pass"
        : "fail";
  const negation: GateStatus =
    threshold !== "pass" ? "skip" : r.negation_blocked ? "fail" : "pass";
  const margin: GateStatus =
    negation !== "pass" ? "skip" : r.margin_blocked ? "fail" : "pass";
  return { retrieved, threshold, negation, margin };
}

const BAR_CLASS: Record<GateStatus, string> = {
  pass: "bg-good",
  fail: "bg-bad",
  skip: "bg-rule",
};

const WORD: Record<GateStatus, string> = {
  pass: "passed",
  fail: "blocked",
  skip: "not reached",
};

interface Props {
  lookup: LookupResponse;
}

export function PipelineRail({ lookup }: Props) {
  const gates = computeGates(lookup);

  const stages = [
    {
      key: "retrieved",
      label: "Retrieve",
      status: gates.retrieved,
      note: lookup.candidates.length > 0 ? `${lookup.candidates.length} found` : "none found",
    },
    {
      key: "threshold",
      label: "Threshold",
      status: gates.threshold,
      note: lookup.top_similarity !== null ? fmtScore(lookup.top_similarity) : "n/a",
    },
    {
      key: "negation",
      label: "Negation",
      status: gates.negation,
      note: WORD[gates.negation],
    },
    {
      key: "margin",
      label: "Margin",
      status: gates.margin,
      note: WORD[gates.margin],
    },
  ] as const;

  return (
    <div
      role="img"
      aria-label={`Pipeline: ${stages
        .map((s) => `${s.label} ${WORD[s.status]}`)
        .join(", ")}, result ${lookup.cache_hit ? "hit" : "miss"}.`}
      className="flex items-end gap-1.5"
    >
      {stages.map((s, i) => (
        <div
          key={s.key}
          className="animate-gate-pop min-w-0 flex-1"
          style={{ animationDelay: `${i * 90}ms` }}
        >
          <div className={`h-2 rounded-full ${BAR_CLASS[s.status]}`} aria-hidden />
          <p className="mt-1.5 truncate text-xs font-medium text-ink">{s.label}</p>
          <p className="truncate text-[11px] text-muted">{s.note}</p>
        </div>
      ))}
      <div
        className="animate-gate-pop flex-none rounded-md border-2 px-3 py-1.5 text-center text-sm font-semibold"
        style={{
          animationDelay: `${stages.length * 90}ms`,
          borderColor: lookup.cache_hit ? "var(--color-good)" : "var(--color-bad)",
          color: lookup.cache_hit ? "var(--color-good)" : "var(--color-bad)",
        }}
      >
        {lookup.cache_hit ? "Hit" : "Miss"}
      </div>
    </div>
  );
}
