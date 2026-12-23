import { useState } from 'react';
import {
  ChevronDown,
  ChevronUp,
  Loader2,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { resolveMediaUrl, searchMemories } from '../api';
import type { Memory, SearchResponse } from '../types';

interface AskMemoriesViewProps {
  onOpenMemory: (memory: Memory) => void;
}

const STARTER_CHIPS = [
  'Show me festival memories',
  'What stories mention travel?',
  'Memories from 1979',
  'Did our family visit Antarctica?',
];

export function AskMemoriesView({ onOpenMemory }: AskMemoriesViewProps) {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [showDebug, setShowDebug] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSearch = async (textQuery: string) => {
    const cleaned = textQuery.trim();
    if (!cleaned) return;
    setQuery(cleaned);
    setLoading(true);
    setError(null);
    try {
      const res = await searchMemories(cleaned);
      setResult(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Search failed.');
    } finally {
      setLoading(false);
    }
  };

  // Render inline [Memory #ID] references as clickable citation pills
  const renderCitedAnswer = (answer: string, matchMap: Map<number, Memory>) => {
    const parts = answer.split(/(\[Memory\s+#\d+\])/g);
    return parts.map((part, idx) => {
      const m = part.match(/^\[Memory\s+#(\d+)\]$/);
      if (!m) {
        return (
          <span key={idx} className="whitespace-pre-line">
            {part}
          </span>
        );
      }
      const id = Number(m[1]);
      const mem = matchMap.get(id);
      return (
        <button
          key={idx}
          type="button"
          disabled={!mem}
          onClick={() => mem && onOpenMemory(mem)}
          className="mx-0.5 inline-flex items-center rounded-full border border-terracotta-500/30 bg-terracotta-100 px-2.5 py-0.5 font-sans text-xs font-semibold text-terracotta-700 transition hover:bg-terracotta-600 hover:text-cream-50 disabled:opacity-60"
        >
          Memory #{id}
        </button>
      );
    });
  };

  const matchMap = new Map<number, Memory>(
    (result?.matches ?? []).map((m) => [m.memory.id, m.memory])
  );

  return (
    <section className="mx-auto max-w-4xl space-y-7">
      <div className="text-center">
        <p className="mb-1 text-xs font-medium uppercase tracking-[0.18em] text-terracotta-600">
          Hybrid RAG Storyteller
        </p>
        <h1 className="font-display text-3xl font-semibold text-slateink-900 sm:text-4xl">
          Ask your family archive anything.
        </h1>
        <p className="mx-auto mt-1.5 max-w-xl text-sm text-stonewarm-600">
          Every answer cites exact family memories and voice quotes. If nothing clears the{' '}
          <span className="font-medium text-slateink-800">0.45 similarity gate</span>, Yaadein
          honestly declines instead of hallucinating.
        </p>
      </div>

      {/* Search Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void runSearch(query);
        }}
        className="flex items-center gap-2 rounded-3xl border border-stonewarm-200 bg-cream-50 p-2 shadow-soft focus-within:border-terracotta-500"
      >
        <Search className="ml-3 h-5 w-5 shrink-0 text-stonewarm-500" />
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ask about festivals, trips, relatives, or a year..."
          className="w-full bg-transparent py-2.5 text-sm text-slateink-900 placeholder:text-stonewarm-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={loading || !query.trim()}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-2xl bg-slateink-800 px-5 py-2.5 text-sm font-medium text-cream-50 transition hover:bg-terracotta-600 disabled:opacity-50"
        >
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
          Ask
        </button>
      </form>

      {/* Starter Chips */}
      <div className="flex flex-wrap justify-center gap-2">
        {STARTER_CHIPS.map((chip) => (
          <button
            key={chip}
            type="button"
            onClick={() => void runSearch(chip)}
            className="rounded-full border border-stonewarm-200 bg-cream-50 px-3.5 py-1.5 text-xs font-medium text-stonewarm-700 transition hover:border-terracotta-500/50 hover:bg-terracotta-100/50 hover:text-terracotta-700"
          >
            {chip}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {/* Result Narrative Card */}
      {result && (
        <div className="space-y-6">
          <div
            className={`rounded-3xl border p-6 shadow-card ${
              result.grounded
                ? 'border-stonewarm-200 bg-cream-50'
                : 'border-amber-200 bg-amber-50/70'
            }`}
          >
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex items-center gap-2 text-xs font-semibold">
                {result.grounded ? (
                  <>
                    <ShieldCheck className="h-4 w-4 text-emerald-700" />
                    <span className="text-emerald-800">Grounded in Archive</span>
                  </>
                ) : (
                  <>
                    <ShieldAlert className="h-4 w-4 text-amber-700" />
                    <span className="text-amber-800">Anti-Hallucination Gate Triggered</span>
                  </>
                )}
              </div>

              <button
                type="button"
                onClick={() => setShowDebug((v) => !v)}
                className="inline-flex items-center gap-1 rounded-full border border-stonewarm-200 bg-cream-100 px-3 py-1 text-[11px] font-medium text-stonewarm-600 transition hover:text-slateink-900"
              >
                {result.model_used} · {result.top_similarity.toFixed(2)} sim ·{' '}
                {Math.round(result.latency_ms)} ms
                {showDebug ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
              </button>
            </div>

            <div className="font-display text-base leading-relaxed text-slateink-800 sm:text-lg">
              {renderCitedAnswer(result.answer, matchMap)}
            </div>

            {/* Expandable Debug Telemetry */}
            {showDebug && (
              <div className="mt-5 grid gap-2 rounded-2xl border border-stonewarm-200 bg-cream-100 p-4 font-mono text-[11px] text-stonewarm-700 sm:grid-cols-2">
                <div>
                  <span className="text-stonewarm-500">model_used:</span> {result.model_used}
                </div>
                <div>
                  <span className="text-stonewarm-500">intent_model:</span> {result.intent_model}
                </div>
                <div>
                  <span className="text-stonewarm-500">top_similarity:</span>{' '}
                  {result.top_similarity.toFixed(4)} (gate ≥ {result.threshold})
                </div>
                <div>
                  <span className="text-stonewarm-500">latency_ms:</span>{' '}
                  {result.latency_ms.toFixed(2)} ms
                </div>
                <div>
                  <span className="text-stonewarm-500">tokens_used:</span> {result.tokens_used}
                </div>
                <div>
                  <span className="text-stonewarm-500">filters_applied:</span>{' '}
                  {JSON.stringify(result.filters_applied)}
                </div>
              </div>
            )}
          </div>

          {/* Matched Memory Cards */}
          {result.matches.length > 0 && (
            <div className="space-y-3">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-stonewarm-500">
                Cited Source Memories ({result.matches.length})
              </h2>
              <div className="grid gap-4 sm:grid-cols-2">
                {result.matches.map(({ memory, similarity, hybrid_score }) => (
                  <button
                    key={memory.id}
                    type="button"
                    onClick={() => onOpenMemory(memory)}
                    className="group flex gap-3.5 rounded-2xl border border-stonewarm-200 bg-cream-50 p-3 text-left shadow-card transition hover:border-terracotta-500/40 hover:shadow-soft"
                  >
                    <img
                      src={resolveMediaUrl(memory.restored_image_url)}
                      alt={`Memory #${memory.id}`}
                      className="h-20 w-24 shrink-0 rounded-xl object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2 text-[11px] text-stonewarm-500">
                        <span className="font-semibold text-terracotta-700">
                          Memory #{memory.id}
                        </span>
                        <span className="rounded bg-cream-200 px-1.5 py-0.5 font-mono text-[10px] text-slateink-700">
                          sim {similarity.toFixed(2)} · hyb {hybrid_score.toFixed(2)}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs font-medium text-slateink-800">
                        {memory.place || 'Archive'}
                        {memory.approx_year ? `, ${memory.approx_year}` : ''} · {memory.occasion}
                      </p>
                      <p className="mt-1 line-clamp-2 text-xs text-stonewarm-600">
                        {memory.transcript}
                      </p>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
