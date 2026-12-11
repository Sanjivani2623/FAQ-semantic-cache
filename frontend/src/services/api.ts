import axios from "axios";
import type {
  AnalyticsSummaryResponse,
  CacheEntriesResponse,
  CacheSourceFilter,
  CacheStatsResponse,
  ChatResponse,
  ClearCacheResponse,
  DeleteEntryResponse,
  EvaluateRequest,
  EvaluateResponse,
  LookupResponse,
} from "../types/api";

export const API_BASE_URL: string =
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

const http = axios.create({ baseURL: `${API_BASE_URL}/api/v1` });

/** Runs the whole evaluation set. No timeout: a run takes as long as it takes. */
export async function runEvaluation(
  req: EvaluateRequest,
): Promise<EvaluateResponse> {
  const { data } = await http.post<EvaluateResponse>("/evaluate", req, {
    timeout: 0,
  });
  return data;
}

export async function getCacheStats(): Promise<CacheStatsResponse> {
  const { data } = await http.get<CacheStatsResponse>("/cache/stats");
  return data;
}

/** The FAQ corpus, used only to show question text next to FAQ ids. */
export async function getFaqEntries(): Promise<CacheEntriesResponse> {
  return getCacheEntries("faq");
}

/** Cache Explorer list: generated entries come first (newest first), then FAQs. */
export async function getCacheEntries(
  source: CacheSourceFilter = "all",
): Promise<CacheEntriesResponse> {
  const { data } = await http.get<CacheEntriesResponse>("/cache/entries", {
    params: { source },
  });
  return data;
}

/** Deletes one generated entry. The backend answers 403 for an FAQ id and
 * 404 for an unknown id; describeError turns both into a readable sentence. */
export async function deleteCacheEntry(id: string): Promise<DeleteEntryResponse> {
  const { data } = await http.delete<DeleteEntryResponse>(
    `/cache/entries/${encodeURIComponent(id)}`,
  );
  return data;
}

/** Removes every GENERATED entry. The FAQ corpus is never touched. */
export async function clearCache(): Promise<ClearCacheResponse> {
  const { data } = await http.post<ClearCacheResponse>("/cache/clear");
  return data;
}

/** Traffic/performance metrics for real chat requests only (origin="chat").
 * Evaluation/benchmark runs are always excluded server-side. */
export async function getAnalyticsSummary(): Promise<AnalyticsSummaryResponse> {
  const { data } = await http.get<AnalyticsSummaryResponse>("/analytics/summary");
  return data;
}

/** Cache decision for the Chat Playground: no Gemini call, no write-back.
 * A HIT is logged once as a real chat request (so Analytics counts it); a
 * miss is not logged here - "Ask Gemini" (POST /chat) logs that. Safe to
 * call freely. */
export async function lookupCache(query: string): Promise<LookupResponse> {
  const { data } = await http.post<LookupResponse>("/cache/lookup", { query });
  return data;
}

/** A REAL Gemini call on a cache miss: may call the LLM and write a new
 * cache entry. Only call this from an explicit, user-confirmed action -
 * never automatically. */
export async function askGemini(query: string): Promise<ChatResponse> {
  const { data } = await http.post<ChatResponse>(
    "/chat",
    { query },
    { timeout: 0 },
  );
  return data;
}

/** Turns any thrown value into one honest, readable sentence. */
export function describeError(err: unknown): string {
  if (axios.isAxiosError(err)) {
    if (err.response) {
      const status = err.response.status;
      const detail = (err.response.data as { detail?: unknown } | undefined)
        ?.detail;
      if (typeof detail === "string") return `${status}: ${detail}`;
      if (Array.isArray(detail)) {
        const msgs = detail.map((d) =>
          typeof d === "object" && d !== null && "msg" in d
            ? String((d as { msg: unknown }).msg)
            : JSON.stringify(d),
        );
        return `${status}: ${msgs.join("; ")}`;
      }
      return `The backend answered with status ${status}.`;
    }
    return `Backend not reachable at ${API_BASE_URL}. Start it from the backend folder with: python -m uvicorn app.main:app`;
  }
  return err instanceof Error ? err.message : "Unknown error.";
}
