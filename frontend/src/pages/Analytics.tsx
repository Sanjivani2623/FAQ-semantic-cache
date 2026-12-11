import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { LatencyChart } from "../components/LatencyChart";
import { StatCard } from "../components/StatCard";
import { fmtIntOrNA, fmtMsOrNA, fmtPctOrNA } from "../lib/format";
import { describeError, getAnalyticsSummary, getCacheStats } from "../services/api";
import type { AnalyticsSummaryResponse, CacheStatsResponse } from "../types/api";

export function Analytics() {
  const [summary, setSummary] = useState<AnalyticsSummaryResponse | null>(null);
  const [cacheStats, setCacheStats] = useState<CacheStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [s, c] = await Promise.all([getAnalyticsSummary(), getCacheStats()]);
      setSummary(s);
      setCacheStats(c);
    } catch (err) {
      setError(describeError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const latencyData = summary
    ? [
        { name: "Lookup", ms: summary.avg_lookup_latency_ms },
        { name: "LLM", ms: summary.avg_llm_latency_ms },
        { name: "Hit (total)", ms: summary.avg_hit_latency_ms },
        { name: "Miss (total)", ms: summary.avg_miss_latency_ms },
        { name: "Total (avg)", ms: summary.avg_total_latency_ms },
        { name: "Total (p95)", ms: summary.p95_total_latency_ms },
      ]
    : [];

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-xl">
          <h1 className="font-display text-4xl font-medium tracking-tight">Analytics</h1>
          <p className="mt-2 text-muted">
            Traffic and performance for real chat requests, plus what the cache currently holds.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="cursor-pointer rounded-md bg-ink px-5 py-2.5 font-medium text-paper hover:bg-ink/90 disabled:cursor-wait disabled:opacity-60"
        >
          {loading ? "Refreshing" : "Refresh"}
        </button>
      </div>

      {error && (
        <p role="alert" className="mt-6 max-w-2xl font-medium text-bad">
          {error}
        </p>
      )}

      {loading && !summary && !error && <p className="mt-10 text-muted">Loading...</p>}

      {summary && !error && (
        <div aria-busy={loading} className={`mt-10 space-y-14 ${loading ? "opacity-60" : ""}`}>
          {summary.total_requests === 0 ? (
            <section>
              <p className="max-w-xl text-lg text-muted">
                No chat traffic has been logged yet. Ask a question from the{" "}
                <Link to="/chat" className="font-medium text-ink underline">
                  Chat Playground
                </Link>
                's "Ask Gemini" action to generate the first real request, then refresh this
                page.
              </p>
            </section>
          ) : (
            <>
              <section aria-labelledby="traffic-heading">
                <h2 id="traffic-heading" className="font-display text-2xl font-medium">
                  Traffic
                </h2>
                <p className="mt-1 max-w-2xl text-sm text-muted">
                  Counts real chat traffic only (origin "chat") - Day 3's evaluation and
                  benchmark runs are never included here.
                </p>
                <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                  <StatCard label="Total requests" value={summary.total_requests.toLocaleString()} />
                  <StatCard label="Cache hits" value={summary.cache_hits.toLocaleString()} />
                  <StatCard label="Cache misses" value={summary.cache_misses.toLocaleString()} />
                  <StatCard label="Hit rate" value={fmtPctOrNA(summary.hit_rate)} />
                  <StatCard
                    label="LLM calls made"
                    value={summary.llm_calls_made.toLocaleString()}
                  />
                  <StatCard
                    label="LLM calls avoided"
                    value={summary.llm_calls_avoided.toLocaleString()}
                  />
                </dl>
              </section>

              <section aria-labelledby="latency-heading">
                <h2 id="latency-heading" className="font-display text-2xl font-medium">
                  Latency
                </h2>
                <p className="mt-1 max-w-2xl text-sm text-muted">
                  Averages (and the p95 of total latency) over logged chat requests.
                </p>
                <div className="mt-4">
                  <LatencyChart data={latencyData} />
                </div>
                <dl className="mt-6 grid max-w-2xl grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
                  {latencyData.map((d) => (
                    <div key={d.name}>
                      <dt className="text-muted">{d.name}</dt>
                      <dd>{fmtMsOrNA(d.ms)}</dd>
                    </div>
                  ))}
                </dl>
              </section>

              <section aria-labelledby="tokens-heading">
                <h2 id="tokens-heading" className="font-display text-2xl font-medium">
                  Token usage
                </h2>
                <p className="mt-1 max-w-2xl text-sm text-muted">
                  Provider-reported sums over only the {summary.requests_with_token_data}{" "}
                  request{summary.requests_with_token_data === 1 ? "" : "s"} that have token
                  data (cache hits and failed calls have none). Not an estimate of savings.
                </p>
                <dl className="mt-4 grid max-w-xl grid-cols-3 gap-3">
                  <StatCard
                    label="Prompt tokens"
                    value={fmtIntOrNA(summary.total_prompt_tokens)}
                  />
                  <StatCard
                    label="Completion tokens"
                    value={fmtIntOrNA(summary.total_completion_tokens)}
                  />
                  <StatCard
                    label="Requests with token data"
                    value={summary.requests_with_token_data.toLocaleString()}
                  />
                </dl>
              </section>
            </>
          )}

          {cacheStats && (
            <section aria-labelledby="cache-content-heading">
              <h2 id="cache-content-heading" className="font-display text-2xl font-medium">
                Cache content
              </h2>
              <p className="mt-1 max-w-2xl text-sm text-muted">
                What the cache currently holds. These counts do not depend on logged
                chat traffic.
              </p>
              <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                <StatCard
                  label="Total entries"
                  value={cacheStats.total_entries.toLocaleString()}
                />
                <StatCard label="FAQ entries" value={cacheStats.faq_entries.toLocaleString()} />
                <StatCard
                  label="Generated entries"
                  value={cacheStats.generated_entries.toLocaleString()}
                />
                <StatCard
                  label="Expired entries"
                  value={cacheStats.expired_entries.toLocaleString()}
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
            </section>
          )}
        </div>
      )}
    </div>
  );
}
