// Homepage: a live demo of the real lookup pipeline (not a mock), real
// server numbers, and links into the other three tools.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { PipelineRail } from "../components/PipelineRail";
import { SimilarityGauge } from "../components/SimilarityGauge";
import { StatCard } from "../components/StatCard";
import { fmtMs, fmtPctOrNA } from "../lib/format";
import {
  describeError,
  getAnalyticsSummary,
  getCacheStats,
  getFaqEntries,
  lookupCache,
} from "../services/api";
import { MAX_QUERY_CHARS } from "../types/api";
import type {
  AnalyticsSummaryResponse,
  CacheStatsResponse,
  LookupResponse,
} from "../types/api";

const EXPLORE = [
  {
    to: "/chat",
    title: "Chat playground",
    body: "Hold a conversation against the cache. Gemini is only called when you confirm it.",
  },
  {
    to: "/cache",
    title: "Cache explorer",
    body: "Every FAQ and generated answer the cache holds, searchable, with generated entries removable.",
  },
  {
    to: "/analytics",
    title: "Analytics",
    body: "Traffic, latency and token cost across the real chat requests this server has logged.",
  },
  {
    to: "/evaluate",
    title: "Evaluation lab",
    body: "Sweep thresholds against a labelled test set to see the precision/recall trade-off.",
  },
];

export function Home() {
  const [query, setQuery] = useState("");
  const [examples, setExamples] = useState<string[]>([]);
  const [result, setResult] = useState<LookupResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [summary, setSummary] = useState<AnalyticsSummaryResponse | null>(null);
  const [cacheStats, setCacheStats] = useState<CacheStatsResponse | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getFaqEntries()
      .then((r) => {
        const seen = new Set<string>();
        const picks: string[] = [];
        for (const e of r.entries) {
          if (e.question.length > 60 || seen.has(e.question)) continue;
          seen.add(e.question);
          picks.push(e.question);
          if (picks.length === 4) break;
        }
        setExamples(picks);
      })
      .catch(() => setExamples([]));
    getAnalyticsSummary().then(setSummary).catch(() => setSummary(null));
    getCacheStats().then(setCacheStats).catch(() => setCacheStats(null));
  }, []);

  async function check(text: string) {
    const trimmed = text.trim();
    if (!trimmed) return;
    setError(null);
    setLoading(true);
    try {
      const res = await lookupCache(trimmed);
      setResult(res);
      requestAnimationFrame(() =>
        resultRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }),
      );
    } catch (err) {
      setError(describeError(err));
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  const inputClass =
    "w-full rounded-md border border-rule bg-surface px-3 py-2.5 text-base text-ink placeholder:text-muted";

  return (
    <div className="space-y-20">
      <section>
        <h1 className="max-w-2xl font-display text-5xl font-medium tracking-tight">
          Most questions have already been answered.
        </h1>
        <p className="mt-4 max-w-xl text-lg text-muted">
          This cache embeds each question, checks it against a labelled FAQ set through four
          gates, and only spends a Gemini call on the ones it hasn&apos;t genuinely seen before.
          Ask it something below - this checks the real cache running on your backend.
        </p>

        <form
          className="mt-8 max-w-xl"
          onSubmit={(e) => {
            e.preventDefault();
            void check(query);
          }}
        >
          <div className="flex gap-3">
            <input
              className={inputClass}
              value={query}
              maxLength={MAX_QUERY_CHARS}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. How can I track my order?"
              disabled={loading}
            />
            <button
              type="submit"
              disabled={loading || !query.trim()}
              className="cursor-pointer rounded-md bg-ink px-5 py-2.5 font-medium whitespace-nowrap text-paper hover:bg-ink/90 disabled:cursor-wait disabled:opacity-60"
            >
              {loading ? "Checking" : "Check the cache"}
            </button>
          </div>
        </form>

        {examples.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-2">
            <span className="text-sm text-muted">Try:</span>
            {examples.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => {
                  setQuery(q);
                  void check(q);
                }}
                disabled={loading}
                className="cursor-pointer rounded-full border border-rule px-3 py-1 text-sm text-muted hover:border-ink hover:text-ink disabled:cursor-wait"
              >
                {q}
              </button>
            ))}
          </div>
        )}

        {error && (
          <p role="alert" className="mt-4 max-w-xl font-medium text-bad">
            {error}
          </p>
        )}

        {result && (
          <div
            ref={resultRef}
            className="animate-rise-in mt-8 max-w-2xl space-y-4 rounded-2xl border border-rule bg-surface p-5"
          >
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span
                className={`font-display text-xl font-medium ${
                  result.cache_hit ? "text-good" : "text-bad"
                }`}
              >
                {result.cache_hit ? "Cache hit" : "Cache miss"}
              </span>
              <span className="text-xs text-muted">{fmtMs(result.lookup_latency_ms)} lookup</span>
            </div>
            <PipelineRail lookup={result} />
            <SimilarityGauge threshold={result.threshold} topSimilarity={result.top_similarity} />
            {result.cache_hit ? (
              <p className="rounded-md border border-rule bg-paper p-4 text-base">
                {result.answer}
              </p>
            ) : (
              <p className="text-sm text-muted">
                No cached answer cleared every gate.{" "}
                <Link
                  to="/chat"
                  state={{ prefillQuery: result.query }}
                  className="font-medium text-ink underline"
                >
                  Open this in the chat playground
                </Link>{" "}
                to ask Gemini for real.
              </p>
            )}
          </div>
        )}
      </section>

      <section aria-labelledby="numbers-heading">
        <h2 id="numbers-heading" className="font-display text-2xl font-medium">
          What this server has actually done
        </h2>
        {summary && summary.total_requests > 0 ? (
          <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Chat requests" value={summary.total_requests.toLocaleString()} />
            <StatCard label="Hit rate" value={fmtPctOrNA(summary.hit_rate)} />
            <StatCard
              label="Gemini calls avoided"
              value={summary.llm_calls_avoided.toLocaleString()}
            />
            <StatCard label="Gemini calls made" value={summary.llm_calls_made.toLocaleString()} />
          </dl>
        ) : (
          <p className="mt-2 max-w-xl text-muted">
            No chat traffic has been logged yet - these numbers fill in once someone asks Gemini
            a question from the chat playground.
          </p>
        )}

        {cacheStats && (
          <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="FAQ entries" value={cacheStats.faq_entries.toLocaleString()} />
            <StatCard
              label="Generated entries"
              value={cacheStats.generated_entries.toLocaleString()}
            />
            <StatCard
              label="Similarity threshold"
              value={cacheStats.similarity_threshold.toFixed(2)}
            />
            <StatCard
              label="Cache TTL"
              value={`${cacheStats.cache_ttl_seconds.toLocaleString()} s`}
            />
          </dl>
        )}
      </section>

      <section aria-labelledby="explore-heading">
        <h2 id="explore-heading" className="font-display text-2xl font-medium">
          Explore
        </h2>
        <div className="mt-4 divide-y divide-rule border-t border-b border-rule">
          {EXPLORE.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className="group flex flex-col gap-1 py-5 transition-colors hover:bg-surface sm:flex-row sm:items-baseline sm:gap-8"
            >
              <span className="font-display text-lg font-medium text-ink sm:w-48 sm:flex-none">
                {item.title}
              </span>
              <span className="text-muted group-hover:text-ink">{item.body}</span>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
