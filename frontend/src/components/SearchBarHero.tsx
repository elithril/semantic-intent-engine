import { FormEvent, useCallback, useState } from 'react';

import type { SearchResponse } from '../lib/types';
import { useSearchMutation } from '../lib/useSearchQuery';

import { LoaderGlyph, SearchGlyph } from './icons';
import { SearchResultsModal } from './SearchResultsModal';

export type LoadingReason = 'search' | 'llm' | 'expansion' | null;

const EXAMPLE_QUERIES = [
  'décorer mon salon avec du design moderne',
  'un truc pour mon frigo',
  'cadeau pour ma mère',
  'quelque chose de carré pour Instagram',
  'vintage pour ma chambre',
  'album photo de mon voyage au Japon',
];

export function SearchBarHero() {
  const [query, setQuery] = useState('');
  const [lastQuery, setLastQuery] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [useLlm, setUseLlm] = useState(false);
  const [useLlmExpansion, setUseLlmExpansion] = useState(false);
  const [loadingReason, setLoadingReason] = useState<LoadingReason>(null);
  const [lastResponse, setLastResponse] = useState<SearchResponse | undefined>();

  const mutation = useSearchMutation();

  const runSearch = useCallback(
    (
      q: string,
      flags: { use_llm: boolean; use_llm_expansion: boolean },
      reason: Exclude<LoadingReason, null>,
    ) => {
      if (!q.trim()) return;
      setLastQuery(q);
      setLoadingReason(reason);
      if (reason === 'search') setLastResponse(undefined);
      mutation.mutate(
        { query: q, top_k: 9, use_llm: flags.use_llm, use_llm_expansion: flags.use_llm_expansion },
        {
          onSuccess: (response) => {
            setLastResponse(response);
            setModalOpen(true);
          },
          onError: () => setModalOpen(true),
          onSettled: () => {
            setTimeout(() => setLoadingReason(null), 220);
          },
        },
      );
    },
    [mutation],
  );

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    runSearch(query, { use_llm: useLlm, use_llm_expansion: useLlmExpansion }, 'search');
  };

  const handleExample = (q: string) => {
    setQuery(q);
    runSearch(q, { use_llm: useLlm, use_llm_expansion: useLlmExpansion }, 'search');
  };

  const handleToggleLlm = (next: boolean) => {
    setUseLlm(next);
    if (modalOpen && lastQuery) runSearch(lastQuery, { use_llm: next, use_llm_expansion: useLlmExpansion }, 'llm');
  };

  const handleToggleLlmExpansion = (next: boolean) => {
    setUseLlmExpansion(next);
    if (modalOpen && lastQuery) runSearch(lastQuery, { use_llm: useLlm, use_llm_expansion: next }, 'expansion');
  };

  return (
    <>
      <section className="relative w-full overflow-hidden bg-gradient-to-br from-indigo-50 via-white to-violet-50 px-4 py-16 md:py-24">
        <div className="mx-auto w-full max-w-3xl text-center">
          <div className="mb-3 text-[11px] font-semibold uppercase tracking-[0.2em] text-indigo-600">
            POC · Recherche sémantique RAG
          </div>
          <h1 className="text-3xl font-black leading-tight text-neutral-900 md:text-5xl">
            Tapez ce que vous cherchez,
            <br />
            <span className="bg-gradient-to-r from-indigo-600 to-violet-600 bg-clip-text text-transparent">
              pas ce que vous savez nommer.
            </span>
          </h1>
          <p className="mx-auto mt-4 w-full max-w-xl text-base text-neutral-600 md:text-lg">
            Une barre de recherche qui comprend l'intention plutôt que les mots-clés.
          </p>

          <form
            onSubmit={handleSubmit}
            className="mx-auto mt-8 flex w-full max-w-2xl items-stretch overflow-hidden rounded-2xl border border-neutral-200 bg-white shadow-lg focus-within:border-indigo-400 focus-within:shadow-xl"
          >
            <div className="flex items-center pl-5 text-neutral-400">
              <SearchGlyph width={22} height={22} />
            </div>
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Essayez : « décorer mon salon avec du design moderne »"
              className="flex-1 bg-transparent px-4 py-5 text-base text-neutral-900 placeholder:text-neutral-400 focus:outline-none"
              autoFocus
            />
            <button
              type="submit"
              disabled={!query.trim() || loadingReason !== null}
              className="m-2 flex min-w-[110px] cursor-pointer items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-neutral-300"
            >
              {loadingReason === 'search' ? (
                <><LoaderGlyph width={16} height={16} /><span>Recherche…</span></>
              ) : (
                <span>Chercher</span>
              )}
            </button>
          </form>

          <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
            <span className="text-xs text-neutral-500">Exemples :</span>
            {EXAMPLE_QUERIES.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => handleExample(q)}
                className="cursor-pointer rounded-full border border-neutral-200 bg-white px-3 py-1 text-xs text-neutral-600 transition hover:border-indigo-400 hover:bg-indigo-50 hover:text-indigo-700"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      </section>

      <SearchResultsModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        query={lastQuery}
        isLoading={mutation.isPending}
        loadingReason={loadingReason}
        error={mutation.error}
        data={lastResponse}
        useLlm={useLlm}
        useLlmExpansion={useLlmExpansion}
        onToggleLlm={handleToggleLlm}
        onToggleLlmExpansion={handleToggleLlmExpansion}
      />
    </>
  );
}
