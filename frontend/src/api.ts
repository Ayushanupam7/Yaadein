import { DEMO_MEMORIES, DEMO_METRICS } from './demoData';
import type {
  Memory,
  MemoryUploadResponse,
  MetricsResponse,
  SearchResponse,
} from './types';

const API_BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') ?? '';

export function resolveMediaUrl(url: string | null | undefined): string {
  if (!url) return '';
  if (url.startsWith('http://') || url.startsWith('https://') || url.startsWith('data:') || url.startsWith('blob:')) {
    return url;
  }
  return API_BASE ? `${API_BASE}${url}` : url;
}

export interface ApiResult<T> {
  data: T;
  offlineDemo: boolean;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE}${path}`;
  const resp = await fetch(url, init);
  if (!resp.ok) {
    const body = await resp.text().catch(() => '');
    throw new Error(body || `Request failed with HTTP ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export async function listMemories(filters?: {
  occasion?: string;
  year?: number;
  place?: string;
}): Promise<ApiResult<Memory[]>> {
  const params = new URLSearchParams();
  if (filters?.occasion && filters.occasion !== 'All') {
    params.set('occasion', filters.occasion);
  }
  if (filters?.year) {
    params.set('year', String(filters.year));
  }
  if (filters?.place) {
    params.set('place', filters.place);
  }
  const qs = params.toString();
  try {
    const data = await fetchJson<Memory[]>(`/api/memories${qs ? `?${qs}` : ''}`);
    return { data, offlineDemo: false };
  } catch {
    const filtered = DEMO_MEMORIES.filter((m) => {
      if (filters?.occasion && filters.occasion !== 'All' && m.occasion !== filters.occasion) {
        return false;
      }
      if (filters?.year && m.approx_year !== filters.year) {
        return false;
      }
      if (filters?.place && !(m.place ?? '').toLowerCase().includes(filters.place.toLowerCase())) {
        return false;
      }
      return true;
    }).sort((a, b) => (b.approx_year ?? 0) - (a.approx_year ?? 0));
    return { data: filtered, offlineDemo: true };
  }
}

export async function deleteMemory(id: number): Promise<void> {
  const resp = await fetch(`${API_BASE}/api/memories/${id}`, { method: 'DELETE' });
  if (!resp.ok && resp.status !== 204) {
    throw new Error(`Failed to delete memory #${id}`);
  }
}

export async function uploadMemory(payload: {
  photo: File;
  audio?: Blob | null;
  caption?: string;
}): Promise<ApiResult<MemoryUploadResponse>> {
  const form = new FormData();
  form.append('photo', payload.photo);
  if (payload.audio) {
    form.append('audio', payload.audio, 'voice_note.webm');
  }
  if (payload.caption) {
    form.append('caption', payload.caption);
  }

  try {
    const data = await fetchJson<MemoryUploadResponse>('/api/memories/upload', {
      method: 'POST',
      body: form,
    });
    return { data, offlineDemo: false };
  } catch (err) {
    // Only fall back gracefully if backend is unreachable (network error)
    if (err instanceof TypeError) {
      const previewUrl = URL.createObjectURL(payload.photo);
      const audioUrl = payload.audio ? URL.createObjectURL(payload.audio) : null;
      const caption = payload.caption?.trim() || 'Uploaded in local browser preview mode.';
      const yearMatch = caption.match(/\b(19\d{2}|20\d{2})\b/);
      const nowIso = new Date().toISOString();
      const mockMemory: Memory = {
        id: Math.floor(100 + Math.random() * 900),
        family_id: 'demo-family',
        image_url: previewUrl,
        restored_image_url: previewUrl,
        audio_url: audioUrl,
        transcript: caption,
        ai_description: 'Captured locally while backend server is offline. Start FastAPI to run full OpenCV + AI pipeline.',
        occasion: 'Everyday',
        approx_year: yearMatch ? Number(yearMatch[1]) : new Date().getFullYear(),
        place: null,
        people_tags: [],
        created_at: nowIso,
      };
      return {
        offlineDemo: true,
        data: {
          memory: mockMemory,
          pipeline: {
            steps: ['restore', 'transcribe', 'extract', 'classify', 'describe', 'embed', 'store'],
            restoration_metrics: { cropped: false, skew_angle_deg: 0 },
            classifier_backend: 'offline-preview',
            classifier_confidence: 0.5,
            transcription_model: 'offline-preview',
            extraction_model: 'offline-preview',
            vision_model: 'offline-preview',
            embedding_model: 'offline-preview',
            latency_ms: 145,
          },
        },
      };
    }
    throw err;
  }
}

export interface SearchApiPayload {
  query: string;
  occasion?: string;
  year?: number;
  place?: string;
  top_k?: number;
}

export async function searchMemories(payloadOrQuery: string | SearchApiPayload): Promise<ApiResult<SearchResponse>> {
  const payload: SearchApiPayload =
    typeof payloadOrQuery === 'string'
      ? { query: payloadOrQuery, top_k: 5 }
      : { top_k: 5, ...payloadOrQuery };
  const query = payload.query;

  const requestBody: Record<string, string | number> = {
    query,
    top_k: payload.top_k ?? 5,
  };
  if (payload.occasion) requestBody.occasion = payload.occasion;
  if (payload.year) requestBody.year = payload.year;
  if (payload.place?.trim()) requestBody.place = payload.place.trim();

  try {
    const data = await fetchJson<SearchResponse>('/api/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(requestBody),
    });
    return { data, offlineDemo: false };
  } catch {
    // Client-side demo search mirroring backend grounding gate (threshold = 0.45)
    const lower = query.toLowerCase();
    const tokens = lower.split(/[^a-z0-9]+/).filter((t) => t.length > 2);
    const scored = DEMO_MEMORIES.map((m) => {
      const hay = `${m.occasion} ${m.place ?? ''} ${m.approx_year ?? ''} ${m.people_tags.join(' ')} ${m.transcript} ${m.ai_description}`.toLowerCase();
      const hits = tokens.filter((t) => hay.includes(t)).length;
      const sim = tokens.length === 0 ? 0 : Math.min(0.92, hits / Math.max(1, Math.min(tokens.length, 2)) * 0.72 + (hay.includes(lower) ? 0.2 : 0));
      return { memory: m, similarity: Number(sim.toFixed(4)), keyword_score: Number((hits / Math.max(1, tokens.length)).toFixed(4)), hybrid_score: Number(sim.toFixed(4)) };
    })
      .filter((x) => x.similarity >= 0.45)
      .sort((a, b) => b.similarity - a.similarity)
      .slice(0, 3);

    if (scored.length === 0) {
      return {
        offlineDemo: true,
        data: {
          query,
          answer: 'No matching family memory found in your archive yet.',
          grounded: false,
          top_similarity: 0.14,
          threshold: 0.45,
          cited_memory_ids: [],
          matches: [],
          filters_applied: {},
          model_used: 'grounding-gate',
          intent_model: 'offline-preview',
          latency_ms: 92,
          tokens_used: 0,
        },
      };
    }

    const answerLines = [
      'From your family archive, here is what surfaces:',
      ...scored.map(
        (s) =>
          `• [Memory #${s.memory.id}] (${s.memory.approx_year ?? 'Undated'}, ${s.memory.place ?? 'Unknown'}): "${s.memory.transcript.slice(0, 175)}..."`
      ),
    ];

    return {
      offlineDemo: true,
      data: {
        query,
        answer: answerLines.join('\n'),
        grounded: true,
        top_similarity: scored[0].similarity,
        threshold: 0.45,
        cited_memory_ids: scored.map((s) => s.memory.id),
        matches: scored,
        filters_applied: {},
        model_used: 'offline-preview',
        intent_model: 'offline-preview',
        latency_ms: 218,
        tokens_used: 0,
      },
    };
  }
}

export async function fetchMetrics(): Promise<ApiResult<MetricsResponse>> {
  try {
    const data = await fetchJson<MetricsResponse>('/api/metrics');
    return { data, offlineDemo: false };
  } catch {
    return { data: DEMO_METRICS, offlineDemo: true };
  }
}
