import { Activity, BookOpen, Cpu, ShieldCheck } from 'lucide-react';
import type { MetricsResponse } from '../types';

interface MetricsViewProps {
  metrics: MetricsResponse | null;
  loading: boolean;
}

export function MetricsView({ metrics, loading }: MetricsViewProps) {
  if (loading || !metrics) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[1, 2, 3, 4].map((n) => (
          <div
            key={n}
            className="h-32 animate-pulse rounded-3xl border border-stonewarm-200 bg-cream-50"
          />
        ))}
      </div>
    );
  }

  const totalCalls =
    metrics.model_split.groq_calls +
    metrics.model_split.gemini_calls +
    metrics.model_split.fallback_calls;
  const safeTotal = Math.max(1, totalCalls);
  const groqPct = Math.round((metrics.model_split.groq_calls / safeTotal) * 100);
  const geminiPct = Math.round((metrics.model_split.gemini_calls / safeTotal) * 100);
  const fallbackPct = Math.max(0, 100 - groqPct - geminiPct);

  const occasionEntries = Object.entries(metrics.memories_by_occasion).sort(
    (a, b) => b[1] - a[1]
  );
  const maxOcc = Math.max(1, ...occasionEntries.map(([, c]) => c));

  return (
    <section className="space-y-8">
      <div>
        <p className="mb-1 text-xs font-medium uppercase tracking-[0.18em] text-terracotta-600">
          System Telemetry
        </p>
        <h1 className="font-display text-3xl font-semibold text-slateink-900 sm:text-4xl">
          Pipeline Observability &amp; Grounding
        </h1>
        <p className="mt-1.5 text-sm text-stonewarm-600">
          Live metrics computed from <code className="rounded bg-cream-200 px-1.5 py-0.5 text-xs">search_logs</code>{' '}
          covering latency percentiles, dual-LLM routing split, and anti-hallucination fallbacks.
        </p>
      </div>

      {/* KPI Stat Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-3xl border border-stonewarm-200 bg-cream-50 p-5 shadow-card">
          <div className="flex items-center justify-between text-stonewarm-500">
            <span className="text-xs font-medium uppercase tracking-wider">Total Memories</span>
            <BookOpen className="h-4 w-4 text-terracotta-600" />
          </div>
          <p className="mt-3 font-display text-4xl font-semibold text-slateink-900">
            {metrics.total_memories}
          </p>
          <p className="mt-1 text-xs text-stonewarm-500">
            Indexed with 768-dim pgvector HNSW
          </p>
        </div>

        <div className="rounded-3xl border border-stonewarm-200 bg-cream-50 p-5 shadow-card">
          <div className="flex items-center justify-between text-stonewarm-500">
            <span className="text-xs font-medium uppercase tracking-wider">Mean / P95 Latency</span>
            <Activity className="h-4 w-4 text-terracotta-600" />
          </div>
          <p className="mt-3 font-display text-4xl font-semibold text-slateink-900">
            {Math.round(metrics.avg_latency_ms)}
            <span className="ml-1 text-lg font-normal text-stonewarm-500">ms</span>
          </p>
          <p className="mt-1 text-xs text-stonewarm-500">
            P95: <strong>{Math.round(metrics.p95_latency_ms)} ms</strong> across{' '}
            {metrics.total_searches} searches
          </p>
        </div>

        <div className="rounded-3xl border border-stonewarm-200 bg-cream-50 p-5 shadow-card">
          <div className="flex items-center justify-between text-stonewarm-500">
            <span className="text-xs font-medium uppercase tracking-wider">Grounded Rate</span>
            <ShieldCheck className="h-4 w-4 text-emerald-700" />
          </div>
          <p className="mt-3 font-display text-4xl font-semibold text-slateink-900">
            {Math.round(metrics.grounded_rate * 100)}%
          </p>
          <p className="mt-1 text-xs text-stonewarm-500">
            {metrics.grounded_count} grounded · <strong>{metrics.fallback_count}</strong>{' '}
            anti-hallucination fallbacks
          </p>
        </div>

        <div className="rounded-3xl border border-stonewarm-200 bg-cream-50 p-5 shadow-card">
          <div className="flex items-center justify-between text-stonewarm-500">
            <span className="text-xs font-medium uppercase tracking-wider">Routing Calls</span>
            <Cpu className="h-4 w-4 text-slateink-700" />
          </div>
          <p className="mt-3 font-display text-4xl font-semibold text-slateink-900">
            {totalCalls}
          </p>
          <p className="mt-1 text-xs text-stonewarm-500">
            Groq {metrics.model_split.groq_calls} · Gemini {metrics.model_split.gemini_calls}
          </p>
        </div>
      </div>

      {/* Routing Split & Occasion Distribution */}
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-3xl border border-stonewarm-200 bg-cream-50 p-6 shadow-card">
          <h2 className="font-display text-xl font-semibold text-slateink-900">
            Groq vs Gemini Routing Ratio
          </h2>
          <p className="mt-1 text-xs text-stonewarm-500">
            Fast intent parsing &amp; extraction routed to Groq; multimodal storytelling routed to
            Gemini.
          </p>

          <div className="mt-5 flex h-4 overflow-hidden rounded-full bg-cream-200">
            <div
              className="bg-terracotta-600 transition-all"
              style={{ width: `${groqPct}%` }}
              title={`Groq: ${groqPct}%`}
            />
            <div
              className="bg-slateink-800 transition-all"
              style={{ width: `${geminiPct}%` }}
              title={`Gemini: ${geminiPct}%`}
            />
            <div
              className="bg-stonewarm-300 transition-all"
              style={{ width: `${fallbackPct}%` }}
              title={`Gate/Fallback: ${fallbackPct}%`}
            />
          </div>

          <div className="mt-4 grid grid-cols-3 gap-3 text-xs">
            <div className="rounded-2xl bg-cream-100 p-3">
              <div className="flex items-center gap-1.5 font-medium text-slateink-800">
                <span className="h-2.5 w-2.5 rounded-full bg-terracotta-600" />
                Groq
              </div>
              <p className="mt-1 font-display text-2xl font-semibold text-slateink-900">
                {metrics.model_split.groq_calls}
              </p>
            </div>
            <div className="rounded-2xl bg-cream-100 p-3">
              <div className="flex items-center gap-1.5 font-medium text-slateink-800">
                <span className="h-2.5 w-2.5 rounded-full bg-slateink-800" />
                Gemini
              </div>
              <p className="mt-1 font-display text-2xl font-semibold text-slateink-900">
                {metrics.model_split.gemini_calls}
              </p>
            </div>
            <div className="rounded-2xl bg-cream-100 p-3">
              <div className="flex items-center gap-1.5 font-medium text-slateink-800">
                <span className="h-2.5 w-2.5 rounded-full bg-stonewarm-300" />
                Gate / Fallback
              </div>
              <p className="mt-1 font-display text-2xl font-semibold text-slateink-900">
                {metrics.model_split.fallback_calls}
              </p>
            </div>
          </div>
        </div>

        <div className="rounded-3xl border border-stonewarm-200 bg-cream-50 p-6 shadow-card">
          <h2 className="font-display text-xl font-semibold text-slateink-900">
            Archive by Occasion
          </h2>
          <p className="mt-1 text-xs text-stonewarm-500">
            Distribution of categorized memories across your family timeline.
          </p>

          <div className="mt-5 space-y-3">
            {occasionEntries.length === 0 ? (
              <p className="text-sm text-stonewarm-500">No memories recorded yet.</p>
            ) : (
              occasionEntries.map(([occ, count]) => (
                <div key={occ} className="space-y-1">
                  <div className="flex justify-between text-xs font-medium text-slateink-800">
                    <span>{occ}</span>
                    <span>{count}</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-cream-200">
                    <div
                      className="h-full rounded-full bg-terracotta-500"
                      style={{ width: `${Math.round((count / maxOcc) * 100)}%` }}
                    />
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
