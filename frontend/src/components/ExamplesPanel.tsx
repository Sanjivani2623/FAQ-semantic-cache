import { useState } from "react";
import { fmtScore, fmtThreshold } from "../lib/format";
import type { EvalExample, ExampleReason, ThresholdResult } from "../types/api";

interface Props {
  result: ThresholdResult;
  /** FAQ id -> question text, from GET /cache/entries?source=faq. May be empty. */
  faqText: Map<string, string>;
}

const REASON_TEXT: Record<ExampleReason, string> = {
  unexpected_hit: "Served a hit for a query that should not match.",
  wrong_faq: "Matched a different FAQ than the expected one.",
  no_match: "No FAQ passed the checks, so nothing was served.",
};

type Tab = "fp" | "fn";

export function ExamplesPanel({ result, faqText }: Props) {
  const [tab, setTab] = useState<Tab>("fp");
  const fp = result.false_positive_examples;
  const fn = result.false_negative_examples;
  const items = tab === "fp" ? fp : fn;

  const tabClass = (active: boolean) =>
    `cursor-pointer border-b-2 px-1 pb-2 text-sm font-medium ${
      active ? "border-ink text-ink" : "border-transparent text-muted hover:text-ink"
    }`;

  return (
    <section aria-labelledby="examples-heading">
      <h2 id="examples-heading" className="font-display text-2xl font-medium">
        Examples at threshold {fmtThreshold(result.threshold)}
      </h2>
      <div role="tablist" className="mt-3 flex gap-6 border-b border-rule">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "fp"}
          onClick={() => setTab("fp")}
          className={tabClass(tab === "fp")}
        >
          False positives ({fp.length})
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "fn"}
          onClick={() => setTab("fn")}
          className={tabClass(tab === "fn")}
        >
          Missed or wrong-FAQ ({fn.length})
        </button>
      </div>

      {items.length === 0 ? (
        <p className="mt-4 text-muted">
          {tab === "fp"
            ? "No false positives at this threshold."
            : "No missed or wrong-FAQ queries at this threshold."}
        </p>
      ) : (
        <ul className="mt-2 divide-y divide-rule/70">
          {items.map((ex) => (
            <ExampleRow key={ex.query_id} ex={ex} faqText={faqText} />
          ))}
        </ul>
      )}
    </section>
  );
}

function FaqRef({ id, faqText }: { id: string; faqText: Map<string, string> }) {
  const text = faqText.get(id);
  return (
    <span>
      <span className="font-semibold">{id}</span>
      {text && <span className="text-muted"> {text}</span>}
    </span>
  );
}

function ExampleRow({ ex, faqText }: { ex: EvalExample; faqText: Map<string, string> }) {
  return (
    <li className="py-3">
      <p className="text-base">
        <span className="text-muted">{ex.query_id}, {ex.language}, {ex.category}: </span>
        {ex.query_text}
      </p>
      <p className="mt-1 text-sm">
        <span className="text-muted">Expected </span>
        {ex.expected_faq_id ? (
          <FaqRef id={ex.expected_faq_id} faqText={faqText} />
        ) : (
          <span>no matching FAQ</span>
        )}
      </p>
      <p className="text-sm">
        <span className="text-muted">Got </span>
        {ex.matched_id ? (
          <>
            <FaqRef id={ex.matched_id} faqText={faqText} />
            <span className="text-muted"> at similarity </span>
            {fmtScore(ex.similarity)}
          </>
        ) : (
          <span>no hit</span>
        )}
      </p>
      <p className="mt-1 text-sm font-medium text-bad">{REASON_TEXT[ex.reason]}</p>
    </li>
  );
}
