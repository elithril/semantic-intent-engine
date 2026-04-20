export interface SearchRequest {
  query: string;
  top_k?: number;
  use_llm?: boolean;
  use_llm_expansion?: boolean;
}

export interface EnrichedFields {
  ideal_for?: string[];
  avoid_if?: string[];
  semantic_keywords?: string[];
  context_phrases?: string[];
  occasions?: string[];
  rooms_or_locations?: string[];
  photo_subjects?: string[];
  style_tags?: string[];
}

export interface SearchProduct {
  id: string;
  name: string;
  price_usd: number | null;
  image_url: string | null;
  specs: Record<string, unknown>;
  enriched: EnrichedFields;
  similarity: number;
  intent_boost: number;
  rerank_score: number | null;
  final_score: number | null;
}

export interface SearchTimings {
  embedding_ms: number;
  search_ms: number;
  rerank_ms: number | null;
  expansion_ms: number | null;
  llm_ms: number | null;
  total_ms: number;
}

export interface QueryIntent {
  wants_high_quality?: boolean;
  wants_budget?: boolean;
  wants_large?: boolean;
  wants_small?: boolean;
  wants_wall?: boolean;
  wants_fridge?: boolean;
  wants_desk?: boolean;
  wants_event?: boolean;
  wants_gift?: boolean;
}

export interface SearchResponse {
  products: SearchProduct[];
  llm_response: string | null;
  timings: SearchTimings;
  query_embedding_preview: number[];
  intent: QueryIntent | null;
  expanded_facets: string[] | null;
}
