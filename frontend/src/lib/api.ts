import type { SearchRequest, SearchResponse } from './types';

const API_URL = import.meta.env.VITE_RAG_API_URL ?? 'http://localhost:8000';

export async function searchRag(req: SearchRequest): Promise<SearchResponse> {
  const res = await fetch(`${API_URL}/search`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  });
  if (!res.ok) {
    throw new Error(`RAG search failed (${res.status}): ${await res.text()}`);
  }
  return (await res.json()) as SearchResponse;
}
