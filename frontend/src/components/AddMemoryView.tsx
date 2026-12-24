import { useEffect, useRef, useState } from 'react';
import {
  Calendar,
  CheckCircle2,
  Cpu,
  ImagePlus,
  Loader2,
  MapPin,
  Mic,
  Square,
  Sparkles,
  Trash2,
  UploadCloud,
  Users,
} from 'lucide-react';
import { resolveMediaUrl, uploadMemory } from '../api';
import type { Memory, ProcessingPipelineMeta } from '../types';
import { BeforeAfterSlider } from './BeforeAfterSlider';

interface AddMemoryViewProps {
  onMemoryCreated: (memory: Memory, offlineDemo: boolean) => void;
  onViewMemory: (memory: Memory) => void;
}

const PIPELINE_STEPS = [
  { key: 'restore', label: 'OpenCV Restore', desc: 'Auto-crop, deskew, denoise & LAB CLAHE' },
  { key: 'transcribe', label: 'Groq Whisper', desc: 'Transcribe uploaded voice note' },
  { key: 'extract', label: 'JSON Extraction', desc: 'People, place, year & occasion' },
  { key: 'classify', label: 'Occasion ML', desc: 'PyTorch / HF or scikit-learn baseline' },
  { key: 'describe', label: 'Gemini Vision', desc: 'Warm visual description' },
  { key: 'embed', label: 'pgvector Embed', desc: '768-dim semantic vector indexing' },
  { key: 'store', label: 'Archive Save', desc: 'Persist memory & timeline entry' },
];

export function AddMemoryView({ onMemoryCreated, onViewMemory }: AddMemoryViewProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  const [photo, setPhoto] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [draggingOver, setDraggingOver] = useState(false);

  const [caption, setCaption] = useState('');

  // MediaRecorder state
  const [recording, setRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [micError, setMicError] = useState<string | null>(null);

  // Submission state
  const [submitting, setSubmitting] = useState(false);
  const [activeStepIdx, setActiveStepIdx] = useState<number>(-1);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{ memory: Memory; pipeline: ProcessingPipelineMeta } | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      if (timerRef.current) window.clearInterval(timerRef.current);
    };
  }, [previewUrl, audioUrl]);

  const handlePhotoFile = (file: File | undefined) => {
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      setError('Please select a JPEG, PNG, or WebP photograph.');
      return;
    }
    setError(null);
    setResult(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPhoto(file);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const startRecording = async () => {
    setMicError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setMicError('Voice recording is not supported in this browser. You can type a caption below instead.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' });
        setAudioBlob(blob);
        if (audioUrl) URL.revokeObjectURL(audioUrl);
        setAudioUrl(URL.createObjectURL(blob));
        stream.getTracks().forEach((t) => t.stop());
      };
      recorder.start();
      recorderRef.current = recorder;
      setRecording(true);
      setRecordSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecordSeconds((s) => s + 1);
      }, 1000);
    } catch {
      setMicError('Microphone access denied. Type a short memory note in the caption box below.');
    }
  };

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop();
    }
    setRecording(false);
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const clearAudio = () => {
    setAudioBlob(null);
    if (audioUrl) URL.revokeObjectURL(audioUrl);
    setAudioUrl(null);
    setRecordSeconds(0);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!photo) {
      setError('Please add a family photograph first.');
      return;
    }
    setError(null);
    setResult(null);
    setSubmitting(true);
    setActiveStepIdx(0);

    // Animate step-by-step indicator while backend runs the pipeline
    const progressTimer = window.setInterval(() => {
      setActiveStepIdx((prev) => (prev < PIPELINE_STEPS.length - 2 ? prev + 1 : prev));
    }, 450);

    try {
      const res = await uploadMemory({ photo, audio: audioBlob, caption });
      window.clearInterval(progressTimer);
      setActiveStepIdx(PIPELINE_STEPS.length);
      setResult(res.data);
      onMemoryCreated(res.data.memory, res.offlineDemo);
    } catch (err) {
      window.clearInterval(progressTimer);
      setActiveStepIdx(-1);
      setError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const resetForm = () => {
    setPhoto(null);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(null);
    clearAudio();
    setCaption('');
    setResult(null);
    setActiveStepIdx(-1);
    setError(null);
  };

  const formatMetric = (key: string) => {
    const val = result?.pipeline.restoration_metrics[key];
    return typeof val === 'number' ? val.toFixed(1) : val !== undefined ? String(val) : '—';
  };

  const getStepDetail = (stepKey: string): string | null => {
    if (!result) return null;
    const { memory, pipeline } = result;
    switch (stepKey) {
      case 'restore': {
        const cropped = pipeline.restoration_metrics.cropped ? 'Cropped border' : 'No crop needed';
        const skew = formatMetric('skew_angle_deg');
        const cBefore = formatMetric('contrast_before');
        const cAfter = formatMetric('contrast_after');
        return `${cropped} · Skew ${skew}° · Contrast ${cBefore} → ${cAfter}`;
      }
      case 'transcribe':
        return memory.transcript
          ? `${pipeline.transcription_model} · ${memory.transcript.split(/\s+/).length} words`
          : `${pipeline.transcription_model} (no voice note / speech)`;
      case 'extract': {
        const parts = [
          memory.approx_year ? String(memory.approx_year) : 'Undated',
          memory.place || 'No place',
          memory.people_tags.length ? memory.people_tags.join(', ') : 'No people tagged',
        ];
        return `${pipeline.extraction_model} · ${parts.join(' · ')}`;
      }
      case 'classify':
        return `${pipeline.classifier_backend} · ${memory.occasion} (${Math.round(
          pipeline.classifier_confidence * 100
        )}%)`;
      case 'describe':
        return `${pipeline.vision_model}`;
      case 'embed':
        return `${pipeline.embedding_model} (768-dim vector)`;
      case 'store':
        return `Saved as Memory #${memory.id} in ${Math.round(pipeline.latency_ms)} ms`;
      default:
        return null;
    }
  };

  return (
    <section className="mx-auto max-w-5xl space-y-8">
      <div>
        <p className="mb-1 text-xs font-medium uppercase tracking-[0.18em] text-terracotta-600">
          Add to the Archive
        </p>
        <h1 className="font-display text-3xl font-semibold text-slateink-900 sm:text-4xl">
          Preserve a photograph &amp; its voice.
        </h1>
        <p className="mt-1.5 text-sm text-stonewarm-600">
          Upload a faded or skewed print, optionally record a quick story in your own voice,
          and let Yaadein restore, tag, describe, and index it automatically.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        {/* Form Card */}
        <form
          onSubmit={handleSubmit}
          className="space-y-5 rounded-3xl border border-stonewarm-200 bg-cream-50 p-5 shadow-card sm:p-6 lg:col-span-3"
        >
          {/* Drag-and-Drop Photo Uploader */}
          <div>
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stonewarm-500">
              1. Family Photograph *
            </label>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDraggingOver(true);
              }}
              onDragLeave={() => setDraggingOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDraggingOver(false);
                handlePhotoFile(e.dataTransfer.files[0]);
              }}
              onClick={() => fileInputRef.current?.click()}
              className={`relative flex cursor-pointer flex-col items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed transition ${
                draggingOver
                  ? 'border-terracotta-500 bg-terracotta-100/40'
                  : 'border-stonewarm-300 bg-cream-100/70 hover:border-terracotta-500/70'
              } ${previewUrl ? 'aspect-[16/10]' : 'px-6 py-12'}`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => handlePhotoFile(e.target.files?.[0])}
              />
              {previewUrl ? (
                <>
                  <img
                    src={previewUrl}
                    alt="Selected preview"
                    className="h-full w-full object-cover"
                  />
                  <span className="absolute bottom-3 right-3 rounded-full bg-slateink-900/75 px-3 py-1 text-xs font-medium text-cream-50 backdrop-blur-sm">
                    Change photo
                  </span>
                </>
              ) : (
                <>
                  <span className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-cream-200 text-terracotta-600">
                    <ImagePlus className="h-6 w-6" />
                  </span>
                  <p className="text-sm font-medium text-slateink-800">
                    Drop a scanned photo here, or click to browse
                  </p>
                  <p className="mt-1 text-xs text-stonewarm-500">
                    JPEG, PNG, or WebP · Auto-cropped, deskewed &amp; denoised with OpenCV
                  </p>
                </>
              )}
            </div>
          </div>

          {/* Browser Voice Note Recorder */}
          <div>
            <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stonewarm-500">
              2. Record Voice Note (Optional)
            </label>
            <div className="rounded-2xl border border-stonewarm-200 bg-cream-100/70 p-4">
              {!audioUrl ? (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      onClick={recording ? stopRecording : startRecording}
                      className={`inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-medium transition ${
                        recording
                          ? 'bg-red-600 text-white hover:bg-red-700'
                          : 'bg-slateink-800 text-cream-50 hover:bg-terracotta-600'
                      }`}
                    >
                      {recording ? (
                        <>
                          <Square className="h-3.5 w-3.5 fill-current" />
                          Stop Recording
                        </>
                      ) : (
                        <>
                          <Mic className="h-4 w-4" />
                          Record Voice Note
                        </>
                      )}
                    </button>
                    {recording && (
                      <span className="inline-flex items-center gap-2 text-xs font-medium text-red-700">
                        <span className="h-2 w-2 animate-pulse rounded-full bg-red-600" />
                        Recording · {Math.floor(recordSeconds / 60)}:
                        {String(recordSeconds % 60).padStart(2, '0')}
                      </span>
                    )}
                  </div>
                  {!recording && (
                    <span className="text-xs text-stonewarm-500">Transcribed via Groq Whisper</span>
                  )}
                </div>
              ) : (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-xs font-medium text-slateink-800">
                    <span>Voice note recorded ({recordSeconds}s)</span>
                    <button
                      type="button"
                      onClick={clearAudio}
                      className="inline-flex items-center gap-1 text-red-700 hover:underline"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Discard
                    </button>
                  </div>
                  <audio controls src={audioUrl} className="w-full" />
                </div>
              )}
              {micError && <p className="mt-2 text-xs text-amber-800">{micError}</p>}
            </div>
          </div>

          {/* Optional Caption */}
          <div>
            <label
              htmlFor="memory-caption"
              className="mb-2 block text-xs font-semibold uppercase tracking-wider text-stonewarm-500"
            >
              3. Caption or Context Note (Optional)
            </label>
            <textarea
              id="memory-caption"
              rows={3}
              value={caption}
              onChange={(e) => setCaption(e.target.value)}
              placeholder="e.g., Diwali terrace celebration in Jaipur, 1998 with Dadi and Dada..."
              className="w-full rounded-2xl border border-stonewarm-200 bg-cream-100/60 px-4 py-3 text-sm text-slateink-800 placeholder:text-stonewarm-500/70 focus:border-terracotta-500 focus:bg-cream-50 focus:outline-none focus:ring-2 focus:ring-terracotta-500/20"
            />
          </div>

          {error && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
              {error}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="submit"
              disabled={submitting || !photo}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-2xl bg-terracotta-600 px-5 py-3 text-sm font-medium text-cream-50 shadow-card transition hover:bg-terracotta-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Restoring &amp; Indexing...
                </>
              ) : (
                <>
                  <UploadCloud className="h-4 w-4" />
                  Restore &amp; Save Memory
                </>
              )}
            </button>
            {(photo || audioUrl || caption) && !submitting && (
              <button
                type="button"
                onClick={resetForm}
                className="rounded-2xl border border-stonewarm-200 px-4 py-3 text-sm font-medium text-stonewarm-600 hover:bg-cream-200"
              >
                Reset
              </button>
            )}
          </div>
        </form>

        {/* Live Pipeline Status Column */}
        <div className="space-y-4 lg:col-span-2">
          <div className="rounded-3xl border border-stonewarm-200 bg-cream-50 p-5 shadow-card">
            <div className="mb-4 flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-terracotta-600" />
              <h2 className="font-display text-lg font-semibold text-slateink-900">
                Live Ingestion Pipeline
              </h2>
            </div>

            <ol className="space-y-3">
              {PIPELINE_STEPS.map((step, idx) => {
                const done = activeStepIdx >= PIPELINE_STEPS.length || (activeStepIdx > idx && activeStepIdx >= 0);
                const active = submitting && activeStepIdx === idx;
                return (
                  <li key={step.key} className="flex items-start gap-3">
                    <span
                      className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold transition ${
                        done
                          ? 'bg-emerald-600 text-white'
                          : active
                            ? 'bg-terracotta-600 text-white'
                            : 'border border-stonewarm-300 bg-cream-100 text-stonewarm-500'
                      }`}
                    >
                      {done ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : active ? (
                        <Loader2 className="h-3 w-3 animate-spin" />
                      ) : (
                        idx + 1
                      )}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p
                        className={`text-xs font-semibold ${
                          done || active ? 'text-slateink-900' : 'text-stonewarm-600'
                        }`}
                      >
                        {step.label}
                      </p>
                      <p className="text-[11px] text-stonewarm-500">{step.desc}</p>
                      {done && getStepDetail(step.key) && (
                        <p className="mt-0.5 break-words font-mono text-[10px] text-emerald-800">
                          {getStepDetail(step.key)}
                        </p>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
          </div>
        </div>
      </div>

      {/* Full Workflow Output Card after Import */}
      {result && (
        <div className="space-y-5 rounded-3xl border border-emerald-200 bg-cream-50 p-5 shadow-soft sm:p-7">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="mb-1.5 flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-emerald-100 px-3 py-0.5 text-xs font-semibold text-emerald-800">
                  Workflow Complete · {Math.round(result.pipeline.latency_ms)} ms
                </span>
                <span className="rounded-full bg-terracotta-100 px-3 py-0.5 text-xs font-medium text-terracotta-700">
                  {result.memory.occasion}
                </span>
                <span className="text-xs font-medium text-stonewarm-500">
                  Memory #{result.memory.id}
                </span>
              </div>
              <h2 className="font-display text-2xl font-semibold text-slateink-900">
                {result.memory.place || 'Family Memory'}
                {result.memory.approx_year ? `, ${result.memory.approx_year}` : ' (Undated)'}
              </h2>
            </div>

            <button
              type="button"
              onClick={() => onViewMemory(result.memory)}
              className="rounded-xl bg-slateink-800 px-4 py-2 text-xs font-medium text-cream-50 transition hover:bg-terracotta-600"
            >
              View on Timeline
            </button>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* Inline Before / After OpenCV Restoration Preview */}
            <BeforeAfterSlider
              beforeUrl={resolveMediaUrl(result.memory.image_url)}
              afterUrl={resolveMediaUrl(result.memory.restored_image_url)}
              alt={`Memory #${result.memory.id}`}
            />

            {/* Extracted Details & Model Telemetry */}
            <div className="space-y-4">
              {/* Tags */}
              <div className="flex flex-wrap gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-stonewarm-200 bg-cream-100 px-3 py-1 text-xs text-stonewarm-700">
                  <Calendar className="h-3.5 w-3.5 text-terracotta-600" />
                  {result.memory.approx_year ?? 'Undated'}
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-stonewarm-200 bg-cream-100 px-3 py-1 text-xs text-stonewarm-700">
                  <MapPin className="h-3.5 w-3.5 text-terracotta-600" />
                  {result.memory.place || 'No place detected'}
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-stonewarm-200 bg-cream-100 px-3 py-1 text-xs text-stonewarm-700">
                  <Users className="h-3.5 w-3.5 text-terracotta-600" />
                  {result.memory.people_tags.length > 0
                    ? result.memory.people_tags.join(', ')
                    : 'No people tagged'}
                </span>
              </div>

              {/* Transcript */}
              <div className="rounded-2xl border border-stonewarm-200 bg-cream-100/70 p-4">
                <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-stonewarm-500">
                  Voice Transcript / Caption
                </p>
                <p className="font-display text-sm leading-relaxed text-slateink-800 italic">
                  {result.memory.transcript
                    ? `"${result.memory.transcript}"`
                    : 'No spoken text or caption provided.'}
                </p>
              </div>

              {/* Gemini Visual Description */}
              <div className="rounded-2xl border border-stonewarm-200 bg-cream-100/70 p-4">
                <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-stonewarm-500">
                  AI Visual Description ({result.pipeline.vision_model})
                </p>
                <p className="text-sm leading-relaxed text-stonewarm-700">
                  {result.memory.ai_description}
                </p>
              </div>

              {/* Models & Restoration Stats Grid */}
              <div className="rounded-2xl border border-stonewarm-200 bg-cream-100 p-4">
                <div className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-stonewarm-500">
                  <Cpu className="h-3.5 w-3.5 text-terracotta-600" />
                  Pipeline Telemetry &amp; Restoration Metrics
                </div>
                <div className="grid gap-1.5 font-mono text-[11px] text-stonewarm-700 sm:grid-cols-2">
                  <div>
                    <span className="text-stonewarm-500">transcribe:</span>{' '}
                    {result.pipeline.transcription_model}
                  </div>
                  <div>
                    <span className="text-stonewarm-500">extract:</span>{' '}
                    {result.pipeline.extraction_model}
                  </div>
                  <div>
                    <span className="text-stonewarm-500">classifier:</span>{' '}
                    {result.pipeline.classifier_backend} (
                    {Math.round(result.pipeline.classifier_confidence * 100)}%)
                  </div>
                  <div>
                    <span className="text-stonewarm-500">embedding:</span>{' '}
                    {result.pipeline.embedding_model}
                  </div>
                  <div>
                    <span className="text-stonewarm-500">size:</span>{' '}
                    {formatMetric('width')}×{formatMetric('height')} px
                  </div>
                  <div>
                    <span className="text-stonewarm-500">cropped/skew:</span>{' '}
                    {result.pipeline.restoration_metrics.cropped ? 'yes' : 'no'} /{' '}
                    {formatMetric('skew_angle_deg')}°
                  </div>
                  <div>
                    <span className="text-stonewarm-500">brightness:</span>{' '}
                    {formatMetric('brightness_before')} → {formatMetric('brightness_after')}
                  </div>
                  <div>
                    <span className="text-stonewarm-500">contrast:</span>{' '}
                    {formatMetric('contrast_before')} → {formatMetric('contrast_after')}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
