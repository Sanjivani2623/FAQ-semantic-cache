// Types mirror backend/app/schemas/evaluate.py and cache.py 1:1.
// If a backend schema changes, change it here too - nothing is inferred.

export type ExampleReason = "no_match" | "wrong_faq" | "unexpected_hit";

export interface EvalExample {
  query_id: string;
  query_text: string;
  expected_faq_id: string | null;
  category: string;
  language: string;
  matched_id: string | null;
  similarity: number | null;
  reason: ExampleReason;
}

export interface ThresholdResult {
  threshold: number;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  true_negatives: number;
  wrong_match_hits: number;
  precision: number | null;
  recall: number | null;
  hit_rate: number;
  false_positive_examples: EvalExample[];
  false_negative_examples: EvalExample[];
}

export interface LatencyStats {
  avg_embed_ms: number;
  p95_embed_ms: number;
  avg_query_ms: number;
  p95_query_ms: number;
  avg_total_ms: number;
  p95_total_ms: number;
  samples: number;
}

export interface RunConditions {
  embedding_model: string;
  dataset_size: number;
  total_positives: number;
  total_negatives: number;
  thresholds: number[];
  repetitions: number;
  top_k: number;
  platform: string;
  processor: string;
  cpu_count: number | null;
}

export interface EvaluateRequest {
  thresholds: number[];
  repetitions: number;
}

export interface EvaluateResponse {
  run_id: number | null;
  run_conditions: RunConditions;
  latency: LatencyStats;
  thresholds: ThresholdResult[];
}

export interface CacheEntry {
  id: string;
  question: string;
  answer: string | null;
  category: string | null;
  language: string | null;
  source: string | null;
  created_at: number | null;
  expires_at: number | null;
  expired: boolean;
}

export interface CacheEntriesResponse {
  count: number;
  entries: CacheEntry[];
}

/** Mirrors schemas/cache.py DeleteEntryResponse. */
export interface DeleteEntryResponse {
  deleted: boolean;
  entry_id: string;
}

/** Mirrors schemas/cache.py ClearCacheResponse: generated entries only, never FAQs. */
export interface ClearCacheResponse {
  deleted: number;
}

/** Query param of GET /cache/entries. */
export type CacheSourceFilter = "all" | "cache" | "faq";

export interface CacheStatsResponse {
  total_entries: number;
  faq_entries: number;
  generated_entries: number;
  expired_entries: number;
  similarity_threshold: number;
  cache_ttl_seconds: number;
}

// --- Chat Playground (page 2) types ---
// Mirror backend/app/schemas/chat.py and cache.py's lookup additions 1:1.

/** Matches schemas/chat.py's ChatRequest.MAX_QUERY_CHARS. */
export const MAX_QUERY_CHARS = 500;

export interface LookupRequest {
  query: string;
}

export interface LookupCandidate {
  id: string;
  question: string;
  similarity: number;
  source: string | null;
  category: string | null;
}

export interface LookupResponse {
  query: string;
  cache_hit: boolean;
  answer: string | null;
  matched_id: string | null;
  top_similarity: number | null;
  threshold: number;
  min_top_margin: number;
  negation_blocked: boolean;
  margin_blocked: boolean;
  candidates: LookupCandidate[];
  lookup_latency_ms: number;
}

export interface ChatRequest {
  query: string;
}

export interface ChatResponse {
  query: string;
  cache_hit: boolean;
  answer: string | null;
  similarity: number | null;
  matched_id: string | null;
  category: string | null;
  used_near_miss_context: boolean;
  near_miss_id: string | null;
  error: string | null;
  stored_entry_id: string | null;
  not_stored_reason: string | null;
  lookup_latency_ms: number;
  llm_latency_ms: number | null;
  total_latency_ms: number;
}

// --- Analytics dashboard (page 3) types ---
// Mirrors backend/app/schemas/analytics.py's AnalyticsSummaryResponse 1:1.
// Every rate/average/percentile/token field is nullable - render null as
// "n/a", never as 0.

export interface AnalyticsSummaryResponse {
  total_requests: number;
  cache_hits: number;
  cache_misses: number;
  hit_rate: number | null;

  llm_calls_made: number;
  llm_calls_avoided: number;

  avg_total_latency_ms: number | null;
  p95_total_latency_ms: number | null;
  avg_lookup_latency_ms: number | null;
  avg_llm_latency_ms: number | null;
  avg_hit_latency_ms: number | null;
  avg_miss_latency_ms: number | null;

  total_prompt_tokens: number | null;
  total_completion_tokens: number | null;
  requests_with_token_data: number;
}
