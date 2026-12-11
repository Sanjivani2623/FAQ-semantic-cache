import { fmtPct, fmtScore, fmtThreshold } from "../lib/format";
import type { ThresholdResult } from "../types/api";

interface Props {
  results: ThresholdResult[];
  serverThreshold: number | null;
  selected: number | null;
  onSelect: (threshold: number) => void;
}

const HEAD = "px-3 py-2 text-left font-medium text-muted";
const NUM = "px-3 py-2 text-right";

export function ResultsTable({ results, serverThreshold, selected, onSelect }: Props) {
  const rows = [...results].sort((a, b) => a.threshold - b.threshold);

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="border-b border-rule">
            <th className={HEAD}>Threshold</th>
            <th className={`${HEAD} text-right`}>Precision</th>
            <th className={`${HEAD} text-right`}>Recall</th>
            <th className={`${HEAD} text-right`}>Hit rate</th>
            <th className={`${HEAD} text-right`}>True pos.</th>
            <th className={`${HEAD} text-right`}>False pos.</th>
            <th className={`${HEAD} text-right`}>Wrong-FAQ hits</th>
            <th className={`${HEAD} text-right`}>False neg.</th>
            <th className={`${HEAD} text-right`}>True neg.</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const isSelected = r.threshold === selected;
            const isServer = r.threshold === serverThreshold;
            return (
              <tr
                key={r.threshold}
                onClick={() => onSelect(r.threshold)}
                className={`cursor-pointer border-b border-rule/70 ${
                  isSelected ? "bg-surface" : "hover:bg-surface/60"
                }`}
              >
                <td className="px-3 py-2">
                  <button
                    type="button"
                    onClick={() => onSelect(r.threshold)}
                    aria-pressed={isSelected}
                    className={`cursor-pointer rounded-sm font-semibold underline-offset-4 ${
                      isSelected ? "underline" : "hover:underline"
                    }`}
                  >
                    {fmtThreshold(r.threshold)}
                  </button>
                  {isServer && <span className="ml-2 text-xs text-muted">server setting</span>}
                </td>
                <td className={NUM}>{fmtScore(r.precision)}</td>
                <td className={NUM}>{fmtScore(r.recall)}</td>
                <td className={NUM}>{fmtPct(r.hit_rate)}</td>
                <td className={NUM}>{r.true_positives}</td>
                <td className={NUM}>{r.false_positives}</td>
                <td className={NUM}>{r.wrong_match_hits}</td>
                <td className={NUM}>{r.false_negatives}</td>
                <td className={NUM}>{r.true_negatives}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mt-3 max-w-prose text-sm text-muted">
        A hit is a correct hit only when the matched FAQ is the expected one. Precision is
        true positives divided by all hits served (true positives, false positives and
        wrong-FAQ hits). False negatives include the wrong-FAQ hits. n/a means nothing was
        served as a hit.
      </p>
    </div>
  );
}
