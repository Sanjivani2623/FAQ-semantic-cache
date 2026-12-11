import { useState } from "react";
import type { KeyboardEvent } from "react";
import { SimilarityGauge } from "../components/SimilarityGauge";
import { fmtMs, fmtScore } from "../lib/format";
import { askGemini, describeError, lookupCache } from "../services/api";
import { MAX_QUERY_CHARS } from "../types/api";
import type { ChatResponse, LookupResponse } from "../types/api";

/** The reason line uses only flags the backend actually returned - no
 * similarity-gap arithmetic of our own. */
function lookupReason(r: LookupResponse): string {
  if (r.cache_hit) {
    return `Matched ${r.matched_id} at similarity ${fmtScore(r.top_similarity)}.`;
  }
  if (r.negation_blocked) {
    return "Blocked by the negation guard: a candidate cleared the threshold, but the query negates what it affirms.";
  }
  if (r.margin_blocked) {
    return `Blocked by the margin gate: the top match didn't lead the next-best FAQ by the required ${fmtScore(
      r.min_top_margin,
    )}.`;
  }
  if (r.top_similarity !== null) {
    return `Below the similarity threshold: top similarity ${fmtScore(
      r.top_similarity,
    )} is under ${fmtScore(r.threshold)}.`;
  }
  return "No candidates were retrieved.";
}

export function ChatPlayground() {
  const [query, setQuery] = useState("");
  const [lookup, setLookup] = useState<LookupResponse | null>(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [lookupError, setLookupError] = useState<string | null>(null);

  const [confirming, setConfirming] = useState(false);
  const [chat, setChat] = useState<ChatResponse | null>(null);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);

  async function onCheckCache() {
    if (!query.trim()) {
      setLookupError("Enter a question first.");
      return;
    }
    setLookupError(null);
    setLookupLoading(true);
    setLookup(null);
    setChat(null);
    setChatError(null);
    setConfirming(false);
    try {
      const res = await lookupCache(query);
      setLookup(res);
    } catch (err) {
      setLookupError(describeError(err));
    } finally {
      setLookupLoading(false);
    }
  }

  async function onConfirmAskGemini() {
    if (!lookup) return;
    setChatLoading(true);
    setChatError(null);
    try {
      const res = await askGemini(lookup.query);
      setChat(res);
      setConfirming(false);
    } catch (err) {
      setChatError(describeError(err));
    } finally {
      setChatLoading(false);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      e.currentTarget.form?.requestSubmit();
    }
  }

  const inputClass =
    "mt-1 w-full rounded-md border border-rule bg-surface px-3 py-2 text-base text-ink placeholder:text-muted";

  return (
    <div>
      <div className="max-w-xl">
        <h1 className="font-display text-4xl font-medium tracking-tight">Chat playground</h1>
        <p className="mt-2 text-muted">
          Checks the real cache lookup for one question. No Gemini call happens unless you ask
          for one.
        </p>
      </div>

      <form
        className="mt-8 max-w-2xl"
        onSubmit={(e) => {
          e.preventDefault();
          void onCheckCache();
        }}
      >
        <label htmlFor="playground-query" className="text-sm font-medium">
          Question
        </label>
        <textarea
          id="playground-query"
          className={inputClass}
          rows={3}
          maxLength={MAX_QUERY_CHARS}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="e.g. How can I track my order?"
          disabled={lookupLoading}
        />
        <div className="mt-1 flex items-center justify-between">
          <span
            className={`text-sm ${
              query.length >= MAX_QUERY_CHARS ? "font-medium text-bad" : "text-muted"
            }`}
          >
            {query.length} / {MAX_QUERY_CHARS}
          </span>
          <button
            type="submit"
            disabled={lookupLoading || !query.trim()}
            className="cursor-pointer rounded-md bg-ink px-5 py-2.5 font-medium text-paper hover:bg-ink/90 disabled:cursor-wait disabled:opacity-60"
          >
            {lookupLoading ? "Checking" : "Check cache"}
          </button>
        </div>
      </form>

      {lookupError && (
        <p role="alert" className="mt-4 max-w-2xl font-medium text-bad">
          {lookupError}
        </p>
      )}

      {lookupLoading && <p className="mt-10 text-muted">Checking the cache...</p>}

      {!lookup && !lookupLoading && !lookupError && (
        <p className="mt-16 max-w-xl text-lg text-muted">
          Ask a question above to see whether it is already cached. Nothing is sent to Gemini
          from this check.
        </p>
      )}

      {lookup && !lookupLoading && (
        <div className="mt-10 space-y-8">
          <section>
            <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
              <h2
                className={`font-display text-3xl font-medium ${
                  lookup.cache_hit ? "text-good" : "text-bad"
                }`}
              >
                {lookup.cache_hit ? "Cache hit" : "Cache miss"}
              </h2>
              <span className="text-sm text-muted">{fmtMs(lookup.lookup_latency_ms)} lookup</span>
            </div>
            <p className="mt-2 max-w-2xl text-sm text-muted">{lookupReason(lookup)}</p>
          </section>

          <section aria-labelledby="gauge-heading" className="max-w-md">
            <h3 id="gauge-heading" className="font-display text-xl font-medium">
              Similarity
            </h3>
            <div className="mt-3">
              <SimilarityGauge threshold={lookup.threshold} topSimilarity={lookup.top_similarity} />
            </div>
          </section>

          <section aria-labelledby="candidates-heading">
            <h3 id="candidates-heading" className="font-display text-xl font-medium">
              Candidates
            </h3>
            {lookup.candidates.length === 0 ? (
              <p className="mt-2 text-muted">No candidates were retrieved.</p>
            ) : (
              <ul className="mt-2 max-w-2xl divide-y divide-rule/70">
                {lookup.candidates.map((c) => (
                  <li key={c.id} className="py-2 text-sm">
                    <span className="font-semibold">{c.id}</span>
                    <span className="text-muted"> ({c.source ?? "unknown"}) </span>
                    {c.question}
                    <span className="ml-2 text-muted">{fmtScore(c.similarity)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {lookup.cache_hit && (
            <section aria-labelledby="answer-heading">
              <h3 id="answer-heading" className="font-display text-xl font-medium">
                Cached answer
              </h3>
              <p className="mt-2 max-w-2xl rounded-md border border-rule bg-surface p-4 text-base">
                {lookup.answer}
              </p>
            </section>
          )}

          {!lookup.cache_hit && (
            <section aria-labelledby="ask-heading">
              <h3 id="ask-heading" className="font-display text-xl font-medium">
                Ask Gemini
              </h3>

              {!chat && (
                <div className="mt-2 max-w-2xl">
                  {!confirming ? (
                    <button
                      type="button"
                      onClick={() => setConfirming(true)}
                      className="cursor-pointer rounded-md border border-ink px-5 py-2.5 font-medium text-ink hover:bg-ink hover:text-paper"
                    >
                      Ask Gemini (real API call)
                    </button>
                  ) : (
                    <div className="rounded-md border border-rule bg-surface p-4">
                      <p className="text-sm">
                        This sends the question to Gemini, may store the answer in the real cache
                        and request log, and the free tier allows 15 requests per minute.
                      </p>
                      <div className="mt-3 flex gap-3">
                        <button
                          type="button"
                          onClick={() => void onConfirmAskGemini()}
                          disabled={chatLoading}
                          className="cursor-pointer rounded-md bg-ink px-4 py-2 font-medium text-paper hover:bg-ink/90 disabled:cursor-wait disabled:opacity-60"
                        >
                          {chatLoading ? "Asking Gemini" : "Confirm and ask Gemini"}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirming(false)}
                          disabled={chatLoading}
                          className="cursor-pointer rounded-md px-4 py-2 font-medium text-muted hover:text-ink"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  )}
                  {chatError && (
                    <p role="alert" className="mt-3 font-medium text-bad">
                      {chatError}
                    </p>
                  )}
                </div>
              )}

              {chat && (
                <div className="mt-2 max-w-2xl space-y-3">
                  <p className="rounded-md border border-rule bg-surface p-4 text-base">
                    {chat.answer}
                  </p>
                  <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
                    <dt className="text-muted">Lookup</dt>
                    <dd>{fmtMs(chat.lookup_latency_ms)}</dd>
                    <dt className="text-muted">LLM</dt>
                    <dd>{chat.llm_latency_ms !== null ? fmtMs(chat.llm_latency_ms) : "n/a"}</dd>
                    <dt className="text-muted">Total</dt>
                    <dd>{fmtMs(chat.total_latency_ms)}</dd>
                    <dt className="text-muted">Used near-miss context</dt>
                    <dd>
                      {chat.used_near_miss_context ? `yes (${chat.near_miss_id})` : "no"}
                    </dd>
                    <dt className="text-muted">Stored</dt>
                    <dd>
                      {chat.stored_entry_id
                        ? chat.stored_entry_id
                        : `not stored${
                            chat.not_stored_reason ? ` (${chat.not_stored_reason})` : ""
                          }`}
                    </dd>
                  </dl>
                  {chat.error && (
                    <p className="font-medium text-bad">Gemini error: {chat.error}</p>
                  )}
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
