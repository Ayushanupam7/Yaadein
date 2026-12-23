import { useEffect, useState } from 'react';
import { Calendar, MapPin, Trash2, Users, Volume2, X, Sparkles } from 'lucide-react';
import { resolveMediaUrl } from '../api';
import type { Memory } from '../types';
import { BeforeAfterSlider } from './BeforeAfterSlider';

interface MemoryModalProps {
  memory: Memory | null;
  onClose: () => void;
  onDelete?: (id: number) => Promise<void>;
}

export function MemoryModal({ memory, onClose, onDelete }: MemoryModalProps) {
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    if (memory) {
      window.addEventListener('keydown', onKey);
    }
    return () => window.removeEventListener('keydown', onKey);
  }, [memory, onClose]);

  if (!memory) return null;

  const beforeUrl = resolveMediaUrl(memory.image_url);
  const afterUrl = resolveMediaUrl(memory.restored_image_url);
  const audioUrl = resolveMediaUrl(memory.audio_url);

  const handleDelete = async () => {
    if (!onDelete) return;
    setDeleting(true);
    try {
      await onDelete(memory.id);
      onClose();
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slateink-900/55 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={`Memory #${memory.id}`}
      onClick={onClose}
    >
      <div
        className="relative max-h-[92vh] w-full max-w-3xl overflow-y-auto rounded-3xl border border-stonewarm-200 bg-cream-50 p-5 shadow-soft sm:p-7"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top bar */}
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <div className="mb-1.5 flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-terracotta-100 px-3 py-0.5 text-xs font-medium text-terracotta-700">
                {memory.occasion}
              </span>
              <span className="text-xs font-medium text-stonewarm-500">
                Memory #{memory.id}
              </span>
            </div>
            <h2 className="font-display text-2xl font-semibold text-slateink-900">
              {memory.place ? `${memory.place}` : 'Family Memory'}
              {memory.approx_year ? `, ${memory.approx_year}` : ''}
            </h2>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-full border border-stonewarm-200 bg-cream-100 p-2 text-stonewarm-600 transition hover:bg-cream-200 hover:text-slateink-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Before / After OpenCV Slider */}
        <BeforeAfterSlider
          beforeUrl={beforeUrl}
          afterUrl={afterUrl}
          alt={`Memory #${memory.id}`}
        />

        {/* Metadata chips */}
        <div className="mt-5 flex flex-wrap gap-2">
          {memory.approx_year && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-stonewarm-200 bg-cream-100 px-3 py-1 text-xs text-stonewarm-700">
              <Calendar className="h-3.5 w-3.5 text-terracotta-600" />
              {memory.approx_year}
            </span>
          )}
          {memory.place && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-stonewarm-200 bg-cream-100 px-3 py-1 text-xs text-stonewarm-700">
              <MapPin className="h-3.5 w-3.5 text-terracotta-600" />
              {memory.place}
            </span>
          )}
          {memory.people_tags.length > 0 && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-stonewarm-200 bg-cream-100 px-3 py-1 text-xs text-stonewarm-700">
              <Users className="h-3.5 w-3.5 text-terracotta-600" />
              {memory.people_tags.join(', ')}
            </span>
          )}
        </div>

        {/* Voice Note Audio Player */}
        {audioUrl && (
          <div className="mt-5 rounded-2xl border border-stonewarm-200 bg-cream-100/80 p-4">
            <div className="mb-2 flex items-center gap-2 text-xs font-medium text-slateink-800">
              <Volume2 className="h-4 w-4 text-terracotta-600" />
              Original Family Voice Note
            </div>
            <audio controls src={audioUrl} className="w-full" />
          </div>
        )}

        {/* Story Transcript */}
        <div className="mt-5 rounded-2xl border border-stonewarm-200 bg-cream-100/60 p-4 sm:p-5">
          <h3 className="mb-2 font-display text-sm font-semibold uppercase tracking-wider text-stonewarm-500">
            Voice Story / Transcript
          </h3>
          <p className="font-display text-base leading-relaxed text-slateink-800 italic">
            &ldquo;{memory.transcript || 'No voice story recorded yet for this photograph.'}&rdquo;
          </p>
        </div>

        {/* Gemini Visual Description */}
        {memory.ai_description && (
          <div className="mt-4 flex gap-3 rounded-2xl border border-stonewarm-200/80 bg-cream-50 p-4">
            <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-terracotta-600" />
            <div>
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-stonewarm-500">
                Archivist Visual Description
              </p>
              <p className="text-sm leading-relaxed text-stonewarm-700">
                {memory.ai_description}
              </p>
            </div>
          </div>
        )}

        {/* Footer actions */}
        {onDelete && (
          <div className="mt-6 flex justify-end border-t border-stonewarm-200 pt-4">
            <button
              type="button"
              disabled={deleting}
              onClick={handleDelete}
              className="inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-medium text-red-700 transition hover:bg-red-50 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              {deleting ? 'Removing...' : 'Delete Memory'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
