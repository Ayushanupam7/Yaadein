import { MapPin, Mic, Users, Plus } from 'lucide-react';
import { resolveMediaUrl } from '../api';
import { OCCASIONS, type Memory } from '../types';

interface TimelineViewProps {
  memories: Memory[];
  loading: boolean;
  selectedOccasion: string;
  onSelectOccasion: (occ: string) => void;
  onOpenMemory: (memory: Memory) => void;
  onGoAdd: () => void;
}

const FILTER_CHIPS = ['All', ...OCCASIONS];

export function TimelineView({
  memories,
  loading,
  selectedOccasion,
  onSelectOccasion,
  onOpenMemory,
  onGoAdd,
}: TimelineViewProps) {
  // Group memories chronologically by year
  const grouped = memories.reduce<Record<string, Memory[]>>((acc, mem) => {
    const key = mem.approx_year ? String(mem.approx_year) : 'Undated';
    if (!acc[key]) acc[key] = [];
    acc[key].push(mem);
    return acc;
  }, {});

  const sortedYears = Object.keys(grouped).sort((a, b) => {
    if (a === 'Undated') return 1;
    if (b === 'Undated') return -1;
    return Number(b) - Number(a);
  });

  return (
    <section className="space-y-8">
      {/* Warm Intro & Filter Bar */}
      <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <p className="mb-1 text-xs font-medium uppercase tracking-[0.18em] text-terracotta-600">
            Family Chronology
          </p>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-slateink-900 sm:text-4xl">
            Every fading photograph holds a voice.
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm text-stonewarm-600">
            Browse restored family moments grouped by year. Click any frame to drag the
            Before/After OpenCV restoration slider and read its original story.
          </p>
        </div>

        <button
          type="button"
          onClick={onGoAdd}
          className="inline-flex shrink-0 items-center justify-center gap-2 rounded-2xl bg-terracotta-600 px-5 py-2.5 text-sm font-medium text-cream-50 shadow-card transition hover:bg-terracotta-700"
        >
          <Plus className="h-4 w-4" />
          Preserve a Memory
        </button>
      </div>

      {/* Occasion filter chips */}
      <div className="flex flex-wrap gap-2">
        {FILTER_CHIPS.map((chip) => {
          const active = selectedOccasion === chip;
          return (
            <button
              key={chip}
              type="button"
              onClick={() => onSelectOccasion(chip)}
              className={`rounded-full border px-4 py-1.5 text-xs font-medium transition ${
                active
                  ? 'border-slateink-800 bg-slateink-800 text-cream-50 shadow-sm'
                  : 'border-stonewarm-200 bg-cream-50 text-stonewarm-600 hover:border-stonewarm-300 hover:text-slateink-900'
              }`}
            >
              {chip}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-80 animate-pulse rounded-3xl border border-stonewarm-200 bg-cream-50"
            />
          ))}
        </div>
      ) : memories.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-stonewarm-300 bg-cream-50 px-6 py-16 text-center">
          <p className="font-display text-xl text-slateink-800">
            No {selectedOccasion !== 'All' ? `${selectedOccasion.toLowerCase()} ` : ''}memories
            in this view yet.
          </p>
          <p className="mt-1 text-sm text-stonewarm-500">
            Upload a scanned photograph and record a short story to begin this chapter.
          </p>
        </div>
      ) : (
        <div className="space-y-10">
          {sortedYears.map((year) => (
            <div key={year} className="space-y-4">
              <div className="flex items-center gap-3">
                <h2 className="font-display text-2xl font-semibold text-slateink-900">{year}</h2>
                <div className="h-px flex-1 bg-stonewarm-200" />
                <span className="text-xs text-stonewarm-500">
                  {grouped[year].length} {grouped[year].length === 1 ? 'frame' : 'frames'}
                </span>
              </div>

              <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
                {grouped[year].map((mem) => (
                  <button
                    key={mem.id}
                    type="button"
                    onClick={() => onOpenMemory(mem)}
                    className="group flex h-full flex-col overflow-hidden rounded-3xl border border-stonewarm-200 bg-cream-50 text-left shadow-card transition duration-200 hover:-translate-y-0.5 hover:border-stonewarm-300 hover:shadow-soft focus:outline-none focus:ring-2 focus:ring-terracotta-500/40"
                  >
                    <div className="relative aspect-[16/11] w-full overflow-hidden bg-cream-200">
                      <img
                        src={resolveMediaUrl(mem.restored_image_url)}
                        alt={mem.place ? `${mem.place} ${mem.approx_year ?? ''}` : `Memory #${mem.id}`}
                        className="h-full w-full object-cover transition duration-500 group-hover:scale-[1.03]"
                        loading="lazy"
                      />
                      <span className="absolute left-3 top-3 rounded-full bg-cream-50/90 px-2.5 py-1 text-[11px] font-medium text-slateink-800 backdrop-blur-sm">
                        {mem.occasion}
                      </span>
                      {mem.audio_url && (
                        <span
                          className="absolute right-3 top-3 flex h-7 w-7 items-center justify-center rounded-full bg-slateink-900/70 text-cream-50 backdrop-blur-sm"
                          title="Includes voice note"
                        >
                          <Mic className="h-3.5 w-3.5" />
                        </span>
                      )}
                    </div>

                    <div className="flex flex-1 flex-col p-5">
                      <div className="mb-2 flex items-center justify-between text-xs text-stonewarm-500">
                        <span className="inline-flex items-center gap-1 font-medium text-stonewarm-700">
                          <MapPin className="h-3.5 w-3.5 text-terracotta-600" />
                          {mem.place || 'Home Archive'}
                        </span>
                        <span>#{mem.id}</span>
                      </div>

                      <p className="line-clamp-3 flex-1 font-display text-[15px] leading-relaxed text-slateink-800">
                        &ldquo;{mem.transcript || mem.ai_description}&rdquo;
                      </p>

                      {mem.people_tags.length > 0 && (
                        <div className="mt-4 flex items-center gap-1.5 border-t border-stonewarm-200/70 pt-3 text-[11px] text-stonewarm-600">
                          <Users className="h-3.5 w-3.5 shrink-0 text-stonewarm-500" />
                          <span className="truncate">{mem.people_tags.join(' · ')}</span>
                        </div>
                      )}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
