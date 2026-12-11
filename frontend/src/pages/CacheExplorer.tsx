import { useCallback, useEffect, useMemo, useState } from "react";
import { StatCard } from "../components/StatCard";
import { fmtTimestampOrNA } from "../lib/format";
import {
  clearCache,
  deleteCacheEntry,
  describeError,
  getCacheEntries,
  getCacheStats,
} from "../services/api";
import type { CacheEntry, CacheSourceFilter, CacheStatsResponse } from "../types/api";

const FILTERS: { value: CacheSourceFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "cache", label: "Generated" },
  { value: "faq", label: "FAQ" },
];

/** Answers longer than this get a "Show full answer" toggle. */
const ANSWER_PREVIEW_CHARS = 140;

function sourceLabel(source: string | null): string {
  if (source === "faq") return "FAQ";
  if (source === "cache") return "Generated";
  return "Unknown";
}

function matchesSearch(entry: CacheEntry, needle: string): boolean {
  return [entry.id, entry.question, entry.answer ?? "", entry.category ?? ""].some((field) =>
    field.toLowerCase().includes(needle),
  );
}

export function CacheExplorer() {
  const [entries, setEntries] = useState<CacheEntry[]>([]);
  const [stats, setStats] = useState<CacheStatsResponse | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [filter, setFilter] = useState<CacheSourceFilter>("all");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const [confirmingDeleteId, setConfirmingDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [confirmingClear, setConfirmingClear] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [list, s] = await Promise.all([getCacheEntries("all"), getCacheStats()]);
      setEntries(list.entries);
      setStats(s);
      setLoaded(true);
    } catch (err) {
      setLoadError(describeError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const visible = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return entries.filter((e) => {
      if (filter !== "all" && e.source !== filter) return false;
      return needle === "" || matchesSearch(e, needle);
    });
  }, [entries, filter, search]);

  function toggleExpanded(id: string) {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function onConfirmDelete(id: string) {
    setDeletingId(id);
    setActionError(null);
    setNotice(null);
    try {
      await deleteCacheEntry(id);
      setNotice(`Deleted ${id}.`);
      setConfirmingDeleteId(null);
      await load();
    } catch (err) {
      setActionError(describeError(err));
    } finally {
      setDeletingId(null);
    }
  }

  async function onConfirmClear() {
    setClearing(true);
    setActionError(null);
    setNotice(null);
    try {
      const res = await clearCache();
      setNotice(
        `Removed ${res.deleted.toLocaleString()} generated ${
          res.deleted === 1 ? "entry" : "entries"
        }. FAQ entries were kept.`,
      );
      setConfirmingClear(false);
      await load();
    } catch (err) {
      setActionError(describeError(err));
    } finally {
      setClearing(false);
    }
  }

  const generatedCount = stats?.generated_entries ?? 0;
  const busy = loading || clearing || deletingId !== null;
  const inputClass =
    "rounded-md border border-rule bg-surface px-3 py-2 text-base text-ink placeholder:text-muted";

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-xl">
          <h1 className="font-display text-4xl font-medium tracking-tight">Cache explorer</h1>
          <p className="mt-2 text-muted">
            Everything the cache holds: the FAQ corpus and the answers Gemini generated. Only
            generated entries can be deleted.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={busy}
          className="cursor-pointer rounded-md bg-ink px-5 py-2.5 font-medium text-paper hover:bg-ink/90 disabled:cursor-wait disabled:opacity-60"
        >
          {loading ? "Refreshing" : "Refresh"}
        </button>
      </div>

      {loadError && (
        <p role="alert" className="mt-6 max-w-2xl font-medium text-bad">
          {loadError}
        </p>
      )}

      {loading && !loaded && !loadError && <p className="mt-10 text-muted">Loading...</p>}

      {loaded && stats && (
        <div aria-busy={loading} className={`mt-8 space-y-6 ${loading ? "opacity-60" : ""}`}>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Total entries" value={stats.total_entries.toLocaleString()} />
            <StatCard label="FAQ entries" value={stats.faq_entries.toLocaleString()} />
            <StatCard label="Generated entries" value={stats.generated_entries.toLocaleString()} />
            <StatCard label="Expired entries" value={stats.expired_entries.toLocaleString()} />
          </dl>

          <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
            <fieldset>
              <legend className="text-sm font-medium">Show</legend>
              <div className="mt-1 flex overflow-hidden rounded-md border border-rule">
                {FILTERS.map((f) => (
                  <button
                    key={f.value}
                    type="button"
                    aria-pressed={filter === f.value}
                    onClick={() => setFilter(f.value)}
                    className={`cursor-pointer px-4 py-2 text-sm ${
                      filter === f.value
                        ? "bg-ink font-medium text-paper"
                        : "bg-surface text-muted hover:text-ink"
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
            </fieldset>

            <div className="min-w-[14rem] flex-1 sm:max-w-sm">
              <label htmlFor="cache-search" className="text-sm font-medium">
                Search
              </label>
              <input
                id="cache-search"
                type="search"
                className={`mt-1 w-full ${inputClass}`}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="ID, question, answer or category"
              />
            </div>

            <div className="sm:ml-auto">
              {!confirmingClear ? (
                <button
                  type="button"
                  onClick={() => {
                    setConfirmingClear(true);
                    setNotice(null);
                    setActionError(null);
                  }}
                  disabled={busy || generatedCount === 0}
                  className="cursor-pointer rounded-md border border-bad px-4 py-2 font-medium text-bad hover:bg-bad hover:text-paper disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-transparent disabled:hover:text-bad"
                >
                  Clear generated entries
                </button>
              ) : (
                <div className="max-w-sm rounded-md border border-rule bg-surface p-4">
                  <p className="text-sm">
                    Remove all {generatedCount.toLocaleString()} generated{" "}
                    {generatedCount === 1 ? "entry" : "entries"}? FAQ entries are kept. Removed
                    answers will cost a new Gemini call if asked again.
                  </p>
                  <div className="mt-3 flex gap-3">
                    <button
                      type="button"
                      onClick={() => void onConfirmClear()}
                      disabled={clearing}
                      className="cursor-pointer rounded-md bg-bad px-4 py-2 font-medium text-paper hover:bg-bad/90 disabled:cursor-wait disabled:opacity-60"
                    >
                      {clearing ? "Removing" : "Confirm and remove"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirmingClear(false)}
                      disabled={clearing}
                      className="cursor-pointer rounded-md px-4 py-2 font-medium text-muted hover:text-ink"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>

          {notice && (
            <p role="status" className="font-medium text-good">
              {notice}
            </p>
          )}
          {actionError && (
            <p role="alert" className="font-medium text-bad">
              {actionError}
            </p>
          )}

          <p className="text-sm text-muted">
            Showing {visible.length.toLocaleString()} of {entries.length.toLocaleString()}{" "}
            {entries.length === 1 ? "entry" : "entries"}. Search filters the loaded list in your
            browser.
          </p>

          {visible.length === 0 ? (
            <p className="max-w-xl py-6 text-lg text-muted">
              {entries.length === 0
                ? "The cache is empty."
                : "No entries match. Clear the search or switch the source filter."}
            </p>
          ) : (
            <div className="overflow-x-auto rounded-md border border-rule bg-surface">
              <table className="w-full min-w-[56rem] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-rule text-muted">
                    <th scope="col" className="px-4 py-3 font-medium">
                      ID
                    </th>
                    <th scope="col" className="px-4 py-3 font-medium">
                      Question and answer
                    </th>
                    <th scope="col" className="px-4 py-3 font-medium">
                      Source
                    </th>
                    <th scope="col" className="px-4 py-3 font-medium">
                      Created
                    </th>
                    <th scope="col" className="px-4 py-3 font-medium">
                      Expires
                    </th>
                    <th scope="col" className="px-4 py-3 font-medium">
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule/70">
                  {visible.map((e) => {
                    const answer = e.answer ?? "";
                    const isLong = answer.length > ANSWER_PREVIEW_CHARS;
                    const isOpen = expanded.has(e.id);
                    const isGenerated = e.source === "cache";
                    return (
                      <tr key={e.id} className="align-top">
                        <td className="px-4 py-3 font-semibold whitespace-nowrap">{e.id}</td>
                        <td className="max-w-md px-4 py-3">
                          <p className="font-medium">{e.question}</p>
                          <p className="mt-1 text-muted">
                            {answer === ""
                              ? "No answer stored."
                              : isLong && !isOpen
                                ? `${answer.slice(0, ANSWER_PREVIEW_CHARS).trimEnd()}...`
                                : answer}
                          </p>
                          {isLong && (
                            <button
                              type="button"
                              aria-expanded={isOpen}
                              onClick={() => toggleExpanded(e.id)}
                              className="mt-1 cursor-pointer text-precision underline hover:text-ink"
                            >
                              {isOpen ? "Show less" : "Show full answer"}
                            </button>
                          )}
                          {e.category && (
                            <p className="mt-1 text-xs text-muted">Category: {e.category}</p>
                          )}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          <span
                            className={`rounded-full border px-2.5 py-0.5 text-xs ${
                              isGenerated ? "border-ink text-ink" : "border-rule text-muted"
                            }`}
                          >
                            {sourceLabel(e.source)}
                          </span>
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {fmtTimestampOrNA(e.created_at)}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {e.expires_at === null ? (
                            <span className="text-muted">Never</span>
                          ) : (
                            <>
                              {fmtTimestampOrNA(e.expires_at)}
                              {e.expired && (
                                <span className="ml-2 font-medium text-bad">Expired</span>
                              )}
                            </>
                          )}
                        </td>
                        <td className="px-4 py-3 whitespace-nowrap">
                          {!isGenerated ? (
                            <span className="text-muted">Protected</span>
                          ) : confirmingDeleteId === e.id ? (
                            <span className="flex items-center gap-3">
                              <button
                                type="button"
                                onClick={() => void onConfirmDelete(e.id)}
                                disabled={deletingId !== null}
                                className="cursor-pointer font-medium text-bad underline disabled:cursor-wait disabled:opacity-60"
                              >
                                {deletingId === e.id ? "Deleting" : `Delete ${e.id}`}
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmingDeleteId(null)}
                                disabled={deletingId !== null}
                                className="cursor-pointer text-muted hover:text-ink"
                              >
                                Cancel
                              </button>
                            </span>
                          ) : (
                            <button
                              type="button"
                              onClick={() => {
                                setConfirmingDeleteId(e.id);
                                setNotice(null);
                                setActionError(null);
                              }}
                              disabled={busy}
                              className="cursor-pointer rounded-md border border-rule px-3 py-1 text-ink hover:border-bad hover:text-bad disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              Delete
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
