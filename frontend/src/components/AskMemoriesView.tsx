import { useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Code2,
  Copy,
  ExternalLink,
  Loader2,
  Search,
  ShieldAlert,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import { resolveMediaUrl, searchMemories, type SearchApiPayload } from '../api';
import { OCCASIONS, type Memory, type SearchResponse } from '../types';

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
  const [occasion, setOccasion] = useState('');
  const [year, setYear] = useState('');
  const [place, setPlace] = useState('');
  const [topK, setTopK] = useState(5);
  const [showFilters, setShowFilters] = useState(false);

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [lastPayload, setLastPayload] = useState<Record<string, string | number> | null>(null);
  const [showDebug, setShowDebug] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runSearch = async (textQuery: string) => {
    const cleaned = textQuery.trim();
    if (!cleaned) return;
    setQuery(cleaned);
    setLoading(true);
    setError(null);
    setCopied(false);

    const parsedYear = year.trim() ? Number(year.trim()) : undefined;
    const payload: SearchApiPayload = {
      query: cleaned,
      top_k: topK,
      ...(occasion ? { occasion } : {}),
      ...(parsedYear && !Number.isNaN(parsedYear) ? { year: parsedYear } : {}),
      ...(place.trim() ? { place: place.trim() } : {}),
    };
    setLastPayload(payload as unknown as Record<string, string | number>);

    try {
      const res = await searchMemories(payload);
      setResult(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Search failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleCopyJson = async () => {
    if (!result) return;
    await navigator.clipboard.writeText(JSON.stringify(result, null, 2));
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  // Safely render inline bold (**text**), italic (*text*), and clickable [Memory #ID] pills
  const renderInline = (text: string, matchMap: Map<number, Memory>, keyPrefix: string) => {
    const tokenRe = /(\[Memory\s+#\d+\]|\*\*[^*]+\*\*|\*[^*]+\*)/g;
    return text.split(tokenRe).map((part, idx) => {
      const key = `${keyPrefix}-${idx}`;
      const memMatch = part.match(/^\[Memory\s+#(\d+)\]$/);
      if (memMatch) {
        const id = Number(memMatch[1]);
        const mem = matchMap.get(id);
        return (
          <button
            key={key}
            type="button"
            disabled={!mem}
            onClick={() => mem && onOpenMemory(mem)}
            className="mx-0.5 inline-flex items-center rounded-full border border-terracotta-500/30 bg-terracotta-100 px-2.5 py-0.5 align-middle font-sans text-[11px] font-semibold text-terracotta-700 transition hover:bg-terracotta-600 hover:text-cream-50 disabled:opacity-60"
          >
            Memory #{id}
          </button>
        );
      }
      if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
        return (
          <strong key={key} className="font-semibold text-slateink-900">
            {renderInline(part.slice(2, -2), matchMap, key)}
          </strong>
        );
      }
      if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
        return (
          <em key={key} className="italic text-slateink-700">
            {renderInline(part.slice(1, -1), matchMap, key)}
          </em>
        );
      }
      return <span key={key}>{part}</span>;
    });
  };

  // Format paragraphs, numbered items, and bullet lists cleanly without raw Markdown asterisks
  const renderCitedAnswer = (answer: string, matchMap: Map<number, Memory>) => {
    const lines = answer
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line.length > 0);

    return (
      <div className="space-y-3">
        {lines.map((line, idx) => {
          const ordered = line.match(/^(\d+)\.\s+(.*)$/);
          if (ordered) {
            return (
              <div
                key={`li-${idx}`}
                className="flex items-start gap-3 rounded-2xl border border-stonewarm-200/70 bg-cream-100/60 px-4 py-3"
              >
                <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-slateink-800 font-sans text-xs font-semibold text-cream-50">
                  {ordered[1]}
                </span>
                <p className="min-w-0 flex-1 leading-relaxed">
                  {renderInline(ordered[2], matchMap, `ord-${idx}`)}
                </p>
              </div>
            );
          }

          const bullet = line.match(/^[•*-]\s+(.*)$/);
          if (bullet) {
            return (
              <div key={`bl-${idx}`} className="flex items-start gap-2.5 pl-1">
                <span className="mt-2.5 h-1.5 w-1.5 shrink-0 rounded-full bg-terracotta-500" />
                <p className="min-w-0 flex-1 leading-relaxed">
                  {renderInline(bullet[1], matchMap, `bul-${idx}`)}
                </p>
              </div>
            );
          }

          return (
            <p key={`p-${idx}`} className="leading-relaxed">
              {renderInline(line, matchMap, `p-${idx}`)}
            </p>
          );
        })}
      </div>
    );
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
          type="button"
          onClick={() => setShowFilters((v) => !v)}
          title="API query filters (occasion, year, place, top_k)"
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-2xl border px-3 py-2.5 text-xs font-medium transition ${
            showFilters || occasion || year || place
              ? 'border-terracotta-500/40 bg-terracotta-100 text-terracotta-700'
              : 'border-stonewarm-200 bg-cream-100 text-stonewarm-600 hover:text-slateink-900'
          }`}
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Filters</span>
        </button>
        <button
          type="submit"
          disabled={loading || !query.trim()}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-2xl bg-slateink-800 px-5 py-2.5 text-sm font-medium text-cream-50 transition hover:bg-terracotta-600 disabled:opacity-50"
        >
          {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
          Ask
        </button>
      </form>

      {/* Optional POST /api/search Parameters */}
      {showFilters && (
        <div className="grid gap-3 rounded-2xl border border-stonewarm-200 bg-cream-50 p-4 sm:grid-cols-4">
          <div>
            <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-stonewarm-500">
              occasion
            </label>
            <select
              value={occasion}
              onChange={(e) => setOccasion(e.target.value)}
              className="w-full rounded-xl border border-stonewarm-200 bg-cream-100 px-3 py-2 text-xs text-slateink-800 focus:border-terracotta-500 focus:outline-none"
            >
              <option value="">Auto (LLM)</option>
              {OCCASIONS.map((occ) => (
                <option key={occ} value={occ}>
                  {occ}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-stonewarm-500">
              year
            </label>
            <input
              type="number"
              min={1880}
              max={2035}
              value={year}
              onChange={(e) => setYear(e.target.value)}
              placeholder="e.g. 1998"
              className="w-full rounded-xl border border-stonewarm-200 bg-cream-100 px-3 py-2 text-xs text-slateink-800 focus:border-terracotta-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-stonewarm-500">
              place
            </label>
            <input
              type="text"
              value={place}
              onChange={(e) => setPlace(e.target.value)}
              placeholder="e.g. Jaipur"
              className="w-full rounded-xl border border-stonewarm-200 bg-cream-100 px-3 py-2 text-xs text-slateink-800 focus:border-terracotta-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wider text-stonewarm-500">
              top_k
            </label>
            <input
              type="number"
              min={1}
              max={20}
              value={topK}
              onChange={(e) => setTopK(Math.max(1, Math.min(20, Number(e.target.value) || 5)))}
              className="w-full rounded-xl border border-stonewarm-200 bg-cream-100 px-3 py-2 text-xs text-slateink-800 focus:border-terracotta-500 focus:outline-none"
            />
          </div>
        </div>
      )}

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
                className="inline-flex items-center gap-1.5 rounded-full border border-stonewarm-200 bg-cream-100 px-3 py-1 text-[11px] font-medium text-stonewarm-600 transition hover:text-slateink-900"
              >
                <Code2 className="h-3 w-3 text-terracotta-600" />
                POST /api/search · {result.model_used} · {result.top_similarity.toFixed(2)} sim ·{' '}
                {Math.round(result.latency_ms)} ms
                {showDebug ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
              </button>
            </div>

            <div className="font-display text-base leading-relaxed text-slateink-800 sm:text-lg">
              {renderCitedAnswer(result.answer, matchMap)}
            </div>

            {/* Expandable API Request / Response Inspector */}
            {showDebug && (
              <div className="mt-5 space-y-3 rounded-2xl border border-stonewarm-200 bg-cream-100 p-4 font-mono text-[11px] text-stonewarm-700">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stonewarm-200 pb-2.5">
                  <span className="font-semibold text-slateink-900">
                    POST /api/search — API Inspector
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => void handleCopyJson()}
                      className="inline-flex items-center gap-1 rounded-lg border border-stonewarm-200 bg-cream-50 px-2.5 py-1 text-[10px] font-medium text-slateink-800 hover:bg-cream-200"
                    >
                      {copied ? (
                        <>
                          <Check className="h-3 w-3 text-emerald-700" />
                          Copied
                        </>
                      ) : (
                        <>
                          <Copy className="h-3 w-3" />
                          Copy JSON
                        </>
                      )}
                    </button>
                    <a
                      href="http://127.0.0.1:8080/docs#/Search/search_memories_api_search_post"
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 rounded-lg border border-stonewarm-200 bg-cream-50 px-2.5 py-1 text-[10px] font-medium text-terracotta-700 hover:bg-terracotta-100"
                    >
                      Swagger
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  </div>
                </div>

                <div className="grid gap-2 sm:grid-cols-2">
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

                {lastPayload && (
                  <div>
                    <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-stonewarm-500">
                      Request Body
                    </p>
                    <pre className="max-h-32 overflow-auto rounded-xl bg-slateink-900 p-3 text-[11px] text-cream-50">
                      {JSON.stringify(lastPayload, null, 2)}
                    </pre>
                  </div>
                )}

                <div>
                  <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-stonewarm-500">
                    Raw JSON Response
                  </p>
                  <pre className="max-h-72 overflow-auto rounded-xl bg-slateink-900 p-3 text-[11px] text-emerald-200">
                    {JSON.stringify(result, null, 2)}
                  </pre>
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
