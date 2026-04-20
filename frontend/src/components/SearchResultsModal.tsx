import { AiReasoningSection } from './AiReasoningSection';
import { LoaderGlyph } from './icons';
import { PocModal } from './PocModal';
import { ProductResultCard } from './ProductResultCard';
import type { LoadingReason } from './SearchBarHero';
import type { SearchProduct, SearchResponse } from '../lib/types';

const MIN_SHOW_THRESHOLD = 0.05;
const STRONG_MATCH_THRESHOLD = 0.12;
const FALLBACK_VISIBLE = 3;

interface Props {
  open: boolean;
  onClose: () => void;
  query: string;
  isLoading: boolean;
  loadingReason: LoadingReason;
  error: Error | null;
  data: SearchResponse | undefined;
  useLlm: boolean;
  useLlmExpansion: boolean;
  onToggleLlm: (next: boolean) => void;
  onToggleLlmExpansion: (next: boolean) => void;
}

function filterProducts(products: SearchProduct[]) {
  const scoreOf = (p: SearchProduct) => p.final_score ?? p.similarity;
  const passing = products.filter((p) => scoreOf(p) >= MIN_SHOW_THRESHOLD);
  if (passing.length === 0) {
    return { shown: products.slice(0, FALLBACK_VISIBLE), hasLowConfidence: true };
  }
  return { shown: passing, hasLowConfidence: scoreOf(passing[0]) < STRONG_MATCH_THRESHOLD };
}

export function SearchResultsModal({
  open, onClose, query, isLoading, loadingReason, error, data,
  useLlm, useLlmExpansion, onToggleLlm, onToggleLlmExpansion,
}: Props) {
  const filtered = data ? filterProducts(data.products) : null;
  const bestScore = filtered?.shown.reduce((m, p) => Math.max(m, p.final_score ?? p.similarity), 0) ?? 0;
  const showFullLoader = isLoading && !data;
  const apiUrl = import.meta.env.VITE_RAG_API_URL ?? 'http://localhost:8000';

  return (
    <PocModal open={open} onClose={onClose} title={`Résultats pour ${query}`}>
      <div className="max-h-[90vh] overflow-y-auto p-6 md:p-8">
        <div className="mb-6 pr-12">
          <div className="text-[11px] font-semibold uppercase tracking-[0.2em] text-indigo-600">Recherche sémantique</div>
          <h2 className="mt-1 text-2xl font-black leading-tight text-neutral-900 md:text-3xl">
            &laquo; {query} &raquo;
          </h2>
          {filtered && (
            <div className="mt-2 text-sm text-neutral-500">
              {filtered.shown.length} résultat{filtered.shown.length > 1 ? 's' : ''} pertinent{filtered.shown.length > 1 ? 's' : ''}
              {data && ` · ${Math.round(data.timings.total_ms)} ms`}
            </div>
          )}
        </div>

        {showFullLoader && (
          <div className="flex flex-col items-center justify-center py-20 text-neutral-500">
            <LoaderGlyph width={32} height={32} className="text-indigo-600" />
            <div className="mt-4 text-sm font-medium">Recherche en cours…</div>
          </div>
        )}

        {error && !showFullLoader && (
          <div className="rounded-xl border border-red-200 bg-red-50 p-5 text-sm text-red-900">
            <div className="font-bold">Erreur backend</div>
            <div className="mt-1">{error.message}</div>
            <div className="mt-2 text-xs text-red-700">
              Vérifie que le backend tourne sur <code className="rounded bg-red-100 px-1 font-mono">{apiUrl}</code>
            </div>
          </div>
        )}

        {data && !showFullLoader && filtered && filtered.shown.length > 0 && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-3">
              {filtered.shown.map((p, i) => {
                const score = p.final_score ?? p.similarity;
                const relative = bestScore > 0 ? Math.round((score / bestScore) * 100) : 0;
                return <ProductResultCard key={p.id} product={p} rank={i + 1} relativeMatch={relative} />;
              })}
            </div>
            <AiReasoningSection
              response={data}
              loadingReason={loadingReason}
              bestScore={bestScore}
              hasLowConfidence={filtered.hasLowConfidence}
              useLlm={useLlm}
              useLlmExpansion={useLlmExpansion}
              onToggleLlm={onToggleLlm}
              onToggleLlmExpansion={onToggleLlmExpansion}
            />
          </>
        )}
      </div>
    </PocModal>
  );
}
