import { useEffect, useMemo, useRef, useState } from "react";
import { ExamplesPanel } from "../components/ExamplesPanel";
import { ResultsTable } from "../components/ResultsTable";
import { RunDetails } from "../components/RunDetails";
import { ThresholdChart } from "../components/ThresholdChart";
import { fmtThreshold, parseInputs } from "../lib/format";
import { describeError, getCacheStats, getFaqEntries, runEvaluation } from "../services/api";
import type { EvaluateResponse } from "../types/api";

// Default form values only. They are inputs, not results.
const DEFAULT_THRESHOLDS = "0.75, 0.80, 0.85, 0.90, 0.95";
const DEFAULT_REPETITIONS = "3";

export function EvaluationLab() {
  const [thresholdsText, setThresholdsText] = useState(DEFAULT_THRESHOLDS);
  const [repetitionsText, setRepetitionsText] = useState(DEFAULT_REPETITIONS);
  const [formError, setFormError] = useState<string | null>(null);

  const [run, setRun] = useState<EvaluateResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [runError, setRunError] = useState<string | null>(null);
  const [selected, setSelected] = useState<number | null>(null);

  const [serverThreshold, setServerThreshold] = useState<number | null>(null);
  const [statsError, setStatsError] = useState(false);
  const [faqText, setFaqText] = useState<Map<string, string>>(new Map());

  // Server threshold and FAQ text load once, independently of each other.
  useEffect(() => {
    getCacheStats()
      .then((s) => setServerThreshold(s.similarity_threshold))
      .catch(() => setStatsError(true));
    getFaqEntries()
      .then((r) => setFaqText(new Map(r.entries.map((e) => [e.id, e.question]))))
      .catch(() => setFaqText(new Map()));
  }, []);

  // Real elapsed time while a run is in flight.
  const startedAt = useRef(0);
  useEffect(() => {
    if (!running) return;
    const id = window.setInterval(() => setElapsedMs(Date.now() - startedAt.current), 100);
    return () => window.clearInterval(id);
  }, [running]);

  const results = useMemo(
    () => (run ? [...run.thresholds].sort((a, b) => a.threshold - b.threshold) : []),
    [run],
  );
  const selectedResult = results.find((r) => r.threshold === selected) ?? null;

  async function onRun() {
    const parsed = parseInputs(thresholdsText, repetitionsText);
    if ("error" in parsed) {
      setFormError(parsed.error);
      return;
    }
    setFormError(null);
    setRunError(null);
    setElapsedMs(0);
    startedAt.current = Date.now();
    setRunning(true);
    try {
      const res = await runEvaluation(parsed);
      setRun(res);
      const sorted = [...res.thresholds].sort((a, b) => a.threshold - b.threshold);
      // Open the examples for the tested threshold closest to the server setting.
      const target = serverThreshold ?? sorted[0]?.threshold ?? 0;
      const closest = sorted.reduce<number | null>(
        (best, r) =>
          best === null || Math.abs(r.threshold - target) < Math.abs(best - target)
            ? r.threshold
            : best,
        null,
      );
      setSelected(closest);
    } catch (err) {
      setRunError(describeError(err));
    } finally {
      setElapsedMs(Date.now() - startedAt.current);
      setRunning(false);
    }
  }

  const inputClass =
    "rounded-md border border-rule bg-surface px-3 py-2 text-base text-ink placeholder:text-muted";

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-xl">
          <h1 className="font-display text-4xl font-medium tracking-tight">Evaluation lab</h1>
          <p className="mt-2 text-muted">
            Runs the labelled evaluation set through FAQ-only retrieval at each threshold you
            choose. No Gemini calls are made.
          </p>
        </div>
        <p className="text-right text-sm text-muted">
          Server threshold
          <span className="ml-2 font-display text-3xl text-ink">
            {serverThreshold !== null ? fmtThreshold(serverThreshold) : "unavailable"}
          </span>
          {statsError && <span className="block">Could not read /cache/stats.</span>}
        </p>
      </div>

      <form
        className="mt-8 flex flex-wrap items-end gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          void onRun();
        }}
      >
        <label className="flex flex-col gap-1 text-sm font-medium">
          Thresholds, comma separated
          <input
            className={`${inputClass} w-72`}
            value={thresholdsText}
            onChange={(e) => setThresholdsText(e.target.value)}
            disabled={running}
            inputMode="decimal"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium">
          Repetitions
          <input
            className={`${inputClass} w-24`}
            value={repetitionsText}
            onChange={(e) => setRepetitionsText(e.target.value)}
            disabled={running}
            inputMode="numeric"
          />
        </label>
        <button
          type="submit"
          disabled={running}
          className="cursor-pointer rounded-md bg-ink px-5 py-2.5 font-medium text-paper hover:bg-ink/90 disabled:cursor-wait disabled:opacity-60"
        >
          {running ? "Running" : "Run evaluation"}
        </button>
        <p role="status" aria-live="polite" className="pb-2.5 text-sm text-muted">
          {running && `Running for ${(elapsedMs / 1000).toFixed(1)} s`}
          {!running && run && `Last run took ${(elapsedMs / 1000).toFixed(1)} s`}
        </p>
      </form>
      <p className="mt-2 max-w-2xl text-sm text-muted">
        Repetitions only add latency samples. Hit counts come from a single pass.
      </p>

      {formError && (
        <p role="alert" className="mt-4 font-medium text-bad">
          {formError}
        </p>
      )}
      {runError && (
        <p role="alert" className="mt-4 max-w-3xl font-medium text-bad">
          {runError}
        </p>
      )}

      {!run && !running && !runError && (
        <p className="mt-16 max-w-xl text-lg text-muted">
          No results yet. Past runs are not listed here, so results appear only for runs started
          from this page.
        </p>
      )}

      {run && (
        <div aria-busy={running} className={`mt-12 space-y-14 ${running ? "opacity-60" : ""}`}>
          <section aria-labelledby="curve-heading">
            <h2 id="curve-heading" className="font-display text-2xl font-medium">
              Precision and recall by threshold
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-muted">
              A hit needs similarity at or above the threshold, no negation mismatch, and a clear
              lead over the next-best FAQ (the server's margin gate).
            </p>
            <div className="mt-4">
              <ThresholdChart results={results} serverThreshold={serverThreshold} />
            </div>
            <div className="mt-6">
              <ResultsTable
                results={results}
                serverThreshold={serverThreshold}
                selected={selected}
                onSelect={setSelected}
              />
            </div>
          </section>

          {selectedResult && <ExamplesPanel result={selectedResult} faqText={faqText} />}

          <RunDetails run={run} />
        </div>
      )}
    </div>
  );
}
