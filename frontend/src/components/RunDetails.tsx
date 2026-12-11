import { fmtMs } from "../lib/format";
import type { EvaluateResponse } from "../types/api";

export function RunDetails({ run }: { run: EvaluateResponse }) {
  const c = run.run_conditions;
  const l = run.latency;

  const conditions: [string, string][] = [
    ["Run id", run.run_id === null ? "not saved" : String(run.run_id)],
    ["Embedding model", c.embedding_model],
    [
      "Queries",
      `${c.dataset_size} (${c.total_positives} should match, ${c.total_negatives} should not)`,
    ],
    ["Repetitions", String(c.repetitions)],
    ["Candidates per lookup (top k)", String(c.top_k)],
    [
      "Machine",
      `${c.platform}${c.processor ? `, ${c.processor}` : ""}${
        c.cpu_count !== null ? `, ${c.cpu_count} CPUs` : ""
      }`,
    ],
  ];

  const latency: [string, string, string][] = [
    ["Embedding the query", fmtMs(l.avg_embed_ms), fmtMs(l.p95_embed_ms)],
    ["Vector search", fmtMs(l.avg_query_ms), fmtMs(l.p95_query_ms)],
    ["Whole lookup", fmtMs(l.avg_total_ms), fmtMs(l.p95_total_ms)],
  ];

  return (
    <section aria-labelledby="details-heading">
      <h2 id="details-heading" className="font-display text-2xl font-medium">
        Run details
      </h2>
      <dl className="mt-3 grid max-w-3xl grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
        {conditions.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted">{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>

      <table className="mt-6 w-full max-w-xl border-collapse text-sm">
        <caption className="pb-2 text-left text-muted">
          Lookup latency over {l.samples} samples. This is retrieval only, with no Gemini
          call, and one measurement covers every threshold.
        </caption>
        <thead>
          <tr className="border-b border-rule">
            <th className="px-3 py-2 text-left font-medium text-muted">Stage</th>
            <th className="px-3 py-2 text-right font-medium text-muted">Average</th>
            <th className="px-3 py-2 text-right font-medium text-muted">p95</th>
          </tr>
        </thead>
        <tbody>
          {latency.map(([stage, avg, p95]) => (
            <tr key={stage} className="border-b border-rule/70">
              <td className="px-3 py-2">{stage}</td>
              <td className="px-3 py-2 text-right">{avg}</td>
              <td className="px-3 py-2 text-right">{p95}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
