import axios from "axios";
import type {
  CacheEntriesResponse,
  CacheStatsResponse,
  ChatResponse,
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
  const { data } = await http.get<CacheEntriesResponse>("/cache/entries", {
    params: { source: "faq" },
  });
  return data;
}

/** Read-only cache decision for the Chat Playground: no Gemini call, no
 * write-back, no request-log row. Safe to call freely. */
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
