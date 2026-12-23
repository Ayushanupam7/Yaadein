export type Occasion =
  | 'Festival'
  | 'Travel'
  | 'Childhood'
  | 'Portrait'
  | 'Milestone'
  | 'Everyday';

export const OCCASIONS: readonly Occasion[] = [
  'Festival',
  'Travel',
  'Childhood',
  'Portrait',
  'Milestone',
  'Everyday',
];

export type ActiveTab = 'timeline' | 'ask' | 'add' | 'metrics';

export interface Memory {
  id: number;
  family_id: string;
  uploaded_by?: number | null;
  image_url: string;
  restored_image_url: string;
  audio_url?: string | null;
  transcript: string;
  ai_description: string;
  occasion: Occasion | string;
  approx_year: number | null;
  place: string | null;
  people_tags: string[];
  created_at: string;
}

export interface ProcessingPipelineMeta {
  steps: string[];
  restoration_metrics: Record<string, number | boolean>;
  classifier_backend: string;
  classifier_confidence: number;
  transcription_model: string;
  extraction_model: string;
  vision_model: string;
  embedding_model: string;
  latency_ms: number;
}

export interface MemoryUploadResponse {
  memory: Memory;
  pipeline: ProcessingPipelineMeta;
}

export interface MatchedMemoryCard {
  memory: Memory;
  similarity: number;
  keyword_score: number;
  hybrid_score: number;
}

export interface SearchResponse {
  query: string;
  answer: string;
  grounded: boolean;
  top_similarity: number;
  threshold: number;
  cited_memory_ids: number[];
  matches: MatchedMemoryCard[];
  filters_applied: Record<string, string | number | null>;
  model_used: string;
  intent_model: string;
  latency_ms: number;
  tokens_used: number;
}

export interface ModelRoutingSplit {
  groq_calls: number;
  gemini_calls: number;
  fallback_calls: number;
}

export interface MetricsResponse {
  total_memories: number;
  total_searches: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  grounded_count: number;
  fallback_count: number;
  grounded_rate: number;
  fallback_rate: number;
  model_split: ModelRoutingSplit;
  memories_by_occasion: Record<string, number>;
}
