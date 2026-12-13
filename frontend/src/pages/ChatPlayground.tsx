import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { useLocation } from "react-router-dom";
import { PipelineRail } from "../components/PipelineRail";
import { SimilarityGauge } from "../components/SimilarityGauge";
import { fmtMs, fmtScore } from "../lib/format";
import { askGemini, describeError, getFaqEntries, lookupCache } from "../services/api";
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

interface Turn {
  id: number;
  lookup: LookupResponse;
  confirming: boolean;
  chat: ChatResponse | null;
  chatLoading: boolean;
  chatError: string | null;
}

export function ChatPlayground() {
  const location = useLocation();
  const [query, setQuery] = useState("");
  const [examples, setExamples] = useState<string[]>([]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pendingQuery, setPendingQuery] = useState<string | null>(null);
  const [lookupLoading, setLookupLoading] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const nextId = useRef(0);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const state = location.state as { prefillQuery?: string } | null;
    if (state?.prefillQuery) setQuery(state.prefillQuery);
    // Only ever consumed once, on arrival - deliberately not in deps as a watcher.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length, pendingQuery]);

  function updateTurn(id: number, patch: Partial<Turn>) {
    setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, ...patch } : t)));
  }

  async function onCheckCache(text?: string) {
    const value = (text ?? query).trim();
    if (!value) {
      setFormError("Enter a question first.");
      return;
    }
    setFormError(null);
    setLookupLoading(true);
    setPendingQuery(value);
    try {
      const res = await lookupCache(value);
      const turn: Turn = {
        id: nextId.current++,
        lookup: res,
        confirming: false,
        chat: null,
        chatLoading: false,
        chatError: null,
      };
      setTurns((prev) => [...prev, turn]);
      setQuery("");
    } catch (err) {
      setFormError(describeError(err));
    } finally {
      setLookupLoading(false);
      setPendingQuery(null);
    }
  }

  async function onConfirmAskGemini(id: number) {
    const turn = turns.find((t) => t.id === id);
    if (!turn) return;
    updateTurn(id, { chatLoading: true, chatError: null });
    try {
      const res = await askGemini(turn.lookup.query);
      updateTurn(id, { chat: res, confirming: false });
    } catch (err) {
      updateTurn(id, { chatError: describeError(err) });
    } finally {
      updateTurn(id, { chatLoading: false });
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
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-xl">
          <h1 className="font-display text-4xl font-medium tracking-tight">Chat playground</h1>
          <p className="mt-2 text-muted">
            Checks the real cache lookup for each question. No Gemini call happens unless you ask
            for one.
          </p>
        </div>
        {turns.length > 0 && (
          <button
            type="button"
            onClick={() => {
              setTurns([]);
              setFormError(null);
            }}
            className="cursor-pointer text-sm text-muted hover:text-ink"
          >
            Clear conversation
          </button>
        )}
      </div>

      <div className="mt-10 space-y-8">
        {turns.length === 0 && !pendingQuery && (
          <p className="max-w-xl text-lg text-muted">
            Ask a question below to see whether it is already cached. Nothing is sent to Gemini
            from this check.
          </p>
        )}

        {turns.map((turn) => (
          <TurnBlock
            key={turn.id}
            turn={turn}
            onConfirming={(v) => updateTurn(turn.id, { confirming: v })}
            onAskGemini={() => void onConfirmAskGemini(turn.id)}
          />
        ))}

        {pendingQuery && (
          <div className="animate-rise-in space-y-3">
            <div className="flex justify-end">
              <p className="max-w-xl rounded-2xl rounded-br-sm bg-ink px-4 py-2.5 text-paper">
                {pendingQuery}
              </p>
            </div>
            <p className="text-sm text-muted">Checking the cache...</p>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form
        className="mt-8 max-w-2xl rounded-2xl border border-rule bg-surface p-4"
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
          rows={2}
          maxLength={MAX_QUERY_CHARS}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="e.g. How can I track my order?"
          disabled={lookupLoading}
        />
        <div className="mt-1 flex items-center justify-between gap-4">
          <span
            className={`text-sm ${
              query.length >= MAX_QUERY_CHARS ? "font-medium text-bad" : "text-muted"
            }`}
          >
            {query.length} / {MAX_QUERY_CHARS} &middot; Enter to send, Shift+Enter for a new line
          </span>
          <button
            type="submit"
            disabled={lookupLoading || !query.trim()}
            className="cursor-pointer rounded-md bg-ink px-5 py-2.5 font-medium whitespace-nowrap text-paper hover:bg-ink/90 disabled:cursor-wait disabled:opacity-60"
          >
            {lookupLoading ? "Checking" : "Check cache"}
          </button>
        </div>

        {examples.length > 0 && turns.length === 0 && (
          <div className="mt-3 flex flex-wrap gap-2">
            <span className="text-sm text-muted">Try:</span>
            {examples.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => void onCheckCache(q)}
                disabled={lookupLoading}
                className="cursor-pointer rounded-full border border-rule px-3 py-1 text-sm text-muted hover:border-ink hover:text-ink disabled:cursor-wait"
              >
                {q}
              </button>
            ))}
          </div>
        )}
        {formError && (
          <p role="alert" className="mt-3 font-medium text-bad">
            {formError}
          </p>
        )}
      </form>
    </div>
  );
}

function TurnBlock({
  turn,
  onConfirming,
  onAskGemini,
}: {
  turn: Turn;
  onConfirming: (v: boolean) => void;
  onAskGemini: () => void;
}) {
  const lk = turn.lookup;
  return (
    <div className="animate-rise-in space-y-3">
      <div className="flex justify-end">
        <p className="max-w-xl rounded-2xl rounded-br-sm bg-ink px-4 py-2.5 text-paper">
          {lk.query}
        </p>
      </div>
      <div className="max-w-2xl space-y-4 rounded-2xl rounded-tl-sm border border-rule bg-surface p-5">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <span
            className={`font-display text-xl font-medium ${
              lk.cache_hit ? "text-good" : "text-bad"
            }`}
          >
            {lk.cache_hit ? "Cache hit" : "Cache miss"}
          </span>
          <span className="text-xs text-muted">{fmtMs(lk.lookup_latency_ms)} lookup</span>
        </div>

        <PipelineRail lookup={lk} />
        <p className="text-sm text-muted">{lookupReason(lk)}</p>

        <SimilarityGauge threshold={lk.threshold} topSimilarity={lk.top_similarity} />

        {lk.candidates.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer font-medium text-ink">
              {lk.candidates.length} candidate{lk.candidates.length === 1 ? "" : "s"} retrieved
            </summary>
            <ul className="mt-2 divide-y divide-rule/70">
              {lk.candidates.map((c) => (
                <li key={c.id} className="py-2">
                  <span className="font-semibold">{c.id}</span>
                  <span className="text-muted"> ({c.source ?? "unknown"}) </span>
                  {c.question}
                  <span className="ml-2 text-muted">{fmtScore(c.similarity)}</span>
                </li>
              ))}
            </ul>
          </details>
        )}

        {lk.cache_hit ? (
          <p className="rounded-md border border-rule bg-paper p-4 text-base">{lk.answer}</p>
        ) : (
          <AskGeminiBlock turn={turn} onConfirming={onConfirming} onAskGemini={onAskGemini} />
        )}
      </div>
    </div>
  );
}

function AskGeminiBlock({
  turn,
  onConfirming,
  onAskGemini,
}: {
  turn: Turn;
  onConfirming: (v: boolean) => void;
  onAskGemini: () => void;
}) {
  if (turn.chat) {
    const chat = turn.chat;
    return (
      <div className="space-y-3">
        <p className="rounded-md border border-rule bg-paper p-4 text-base">{chat.answer}</p>
        <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
          <dt className="text-muted">Lookup</dt>
          <dd>{fmtMs(chat.lookup_latency_ms)}</dd>
          <dt className="text-muted">LLM</dt>
          <dd>{chat.llm_latency_ms !== null ? fmtMs(chat.llm_latency_ms) : "n/a"}</dd>
          <dt className="text-muted">Total</dt>
          <dd>{fmtMs(chat.total_latency_ms)}</dd>
          <dt className="text-muted">Used near-miss context</dt>
          <dd>{chat.used_near_miss_context ? `yes (${chat.near_miss_id})` : "no"}</dd>
          <dt className="text-muted">Stored</dt>
          <dd>
            {chat.stored_entry_id
              ? chat.stored_entry_id
              : `not stored${chat.not_stored_reason ? ` (${chat.not_stored_reason})` : ""}`}
          </dd>
        </dl>
        {chat.error && <p className="font-medium text-bad">Gemini error: {chat.error}</p>}
      </div>
    );
  }

  return (
    <div>
      {!turn.confirming ? (
        <button
          type="button"
          onClick={() => onConfirming(true)}
          className="cursor-pointer rounded-md border border-ink px-5 py-2.5 font-medium text-ink hover:bg-ink hover:text-paper"
        >
          Ask Gemini (real API call)
        </button>
      ) : (
        <div className="rounded-md border border-rule bg-paper p-4">
          <p className="text-sm">
            This sends the question to Gemini, may store the answer in the real cache and
            request log, and the free tier allows 15 requests per minute.
          </p>
          <div className="mt-3 flex gap-3">
            <button
              type="button"
              onClick={onAskGemini}
              disabled={turn.chatLoading}
              className="cursor-pointer rounded-md bg-ink px-4 py-2 font-medium text-paper hover:bg-ink/90 disabled:cursor-wait disabled:opacity-60"
            >
              {turn.chatLoading ? "Asking Gemini" : "Confirm and ask Gemini"}
            </button>
            <button
              type="button"
              onClick={() => onConfirming(false)}
              disabled={turn.chatLoading}
              className="cursor-pointer rounded-md px-4 py-2 font-medium text-muted hover:text-ink"
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      {turn.chatError && (
        <p role="alert" className="mt-3 font-medium text-bad">
          {turn.chatError}
        </p>
      )}
    </div>
  );
}
