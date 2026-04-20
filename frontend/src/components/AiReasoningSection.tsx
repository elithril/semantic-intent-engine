import { useEffect, useState } from 'react';

import type { LoadingReason } from './SearchBarHero';
import type { QueryIntent, SearchResponse } from '../lib/types';

import { ChevronDownGlyph, ChevronUpGlyph, LoaderGlyph, SparkGlyph } from './icons';

const INTENT_LABELS: Record<keyof QueryIntent, string> = {
  wants_high_quality: 'haute qualité',
  wants_budget: 'petit budget',
  wants_large: 'grand format',
  wants_small: 'petit format',
  wants_wall: 'mur / salon',
  wants_fridge: 'frigo',
  wants_desk: 'bureau',
  wants_event: 'événement',
  wants_gift: 'cadeau',
};

function getActiveIntents(intent: QueryIntent | null): string[] {
  if (!intent) return [];
  return (Object.entries(intent) as [keyof QueryIntent, boolean][])
    .filter(([, v]) => v)
    .map(([k]) => INTENT_LABELS[k]);
}

interface Props {
  response: SearchResponse;
  loadingReason: LoadingReason;
  bestScore: number;
  hasLowConfidence: boolean;
  useLlm: boolean;
  useLlmExpansion: boolean;
  onToggleLlm: (next: boolean) => void;
  onToggleLlmExpansion: (next: boolean) => void;
}

export function AiReasoningSection({
  response,
  loadingReason,
  bestScore,
  hasLowConfidence,
  useLlm,
  useLlmExpansion,
  onToggleLlm,
  onToggleLlmExpansion,
}: Props) {
  const [open, setOpen] = useState(false);
  const [showScoreTable, setShowScoreTable] = useState(false);
  const activeIntents = getActiveIntents(response.intent);
  const t = response.timings;
  const confidenceLabel = hasLowConfidence ? 'modérée' : 'élevée';
  const confidenceColor = hasLowConfidence
    ? 'text-amber-700 bg-amber-50'
    : 'text-emerald-700 bg-emerald-50';
  const isLoadingLlm = loadingReason === 'llm';
  const isLoadingExpansion = loadingReason === 'expansion';
  const anyPending = isLoadingLlm || isLoadingExpansion;

  useEffect(() => {
    if (loadingReason === 'llm' || loadingReason === 'expansion') setOpen(true);
  }, [loadingReason]);

  return (
    <div className="mt-8 overflow-hidden rounded-2xl border border-neutral-200 bg-neutral-50/60">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left transition hover:bg-neutral-100/60"
      >
        <div className="flex items-center gap-3">
          <div className="rounded-full bg-indigo-100 p-2 text-indigo-600">
            <SparkGlyph width={18} height={18} />
          </div>
          <div>
            <div className="text-sm font-bold text-neutral-900">Comprendre la recherche</div>
            <div className="text-xs text-neutral-500">
              Comment l'IA a choisi ces résultats · {Math.round(t.total_ms)} ms
            </div>
          </div>
        </div>
        {open ? (
          <ChevronUpGlyph width={18} height={18} className="text-neutral-500" />
        ) : (
          <ChevronDownGlyph width={18} height={18} className="text-neutral-500" />
        )}
      </button>

      {open && (
        <div className="space-y-6 border-t border-neutral-200 p-5 text-sm">
          {/* Confidence */}
          <div className="flex items-center justify-between gap-4 rounded-xl border border-neutral-200 bg-white p-3">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-neutral-600">Confiance</div>
              <div className="mt-0.5 text-xs text-neutral-500">
                {hasLowConfidence
                  ? 'Résultats pertinents mais pas de match très fort. Reformuler peut améliorer.'
                  : 'Au moins un produit correspond très bien.'}
              </div>
            </div>
            <div className="flex shrink-0 flex-col items-end gap-1">
              <span className={`rounded-full px-3 py-1 text-xs font-semibold ${confidenceColor}`}>{confidenceLabel}</span>
              <span className="text-[11px] tabular-nums text-neutral-500">top : {bestScore.toFixed(3)}</span>
            </div>
          </div>

          {/* Toggles */}
          <div>
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-neutral-600">Options IA (+1 s chacune)</div>
            <div className="grid gap-2 sm:grid-cols-2">
              <ToggleCard
                checked={useLlm}
                loading={isLoadingLlm}
                disabled={anyPending && !isLoadingLlm}
                onChange={onToggleLlm}
                title="Expliquer avec l'IA"
                description="Rédige 3-4 phrases en français pour expliquer pourquoi ces produits matchent."
                loadingLabel="Le modèle rédige…"
              />
              <ToggleCard
                checked={useLlmExpansion}
                loading={isLoadingExpansion}
                disabled={anyPending && !isLoadingExpansion}
                onChange={onToggleLlmExpansion}
                title="Décomposer la requête"
                description="Casse la requête en 3 sous-requêtes et fusionne les résultats."
                loadingLabel="Décomposition…"
              />
            </div>
          </div>

          {/* LLM response */}
          {response.llm_response && (
            <div>
              <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-indigo-700">
                <SparkGlyph width={12} height={12} /> Explication
              </div>
              <div className="whitespace-pre-wrap rounded-xl border border-indigo-200 bg-indigo-50/60 p-4 leading-relaxed text-neutral-800">
                {response.llm_response}
              </div>
            </div>
          )}

          {/* Facets */}
          {response.expanded_facets && response.expanded_facets.length > 1 && (
            <div>
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-neutral-600">Facettes LLM</div>
              <ul className="space-y-1 rounded-lg border border-neutral-200 bg-white p-3">
                {response.expanded_facets.map((f, i) => (
                  <li key={i} className="flex gap-2 text-sm text-neutral-700">
                    <span className="text-indigo-500">{'\u2192'}</span><span>{f}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Intent */}
          {activeIntents.length > 0 && (
            <div>
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-neutral-600">Signaux détectés</div>
              <div className="flex flex-wrap gap-2">
                {activeIntents.map((sig) => (
                  <span key={sig} className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800">{sig}</span>
                ))}
              </div>
            </div>
          )}

          {/* Timings */}
          <div>
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-neutral-600">Latence</div>
            <div className="space-y-1">
              <TimingBar label="Embedding (e5-base)" ms={t.embedding_ms} max={t.total_ms} />
              <TimingBar label="Vector search (sqlite-vec)" ms={t.search_ms} max={t.total_ms} />
              {t.expansion_ms != null && <TimingBar label="Expansion LLM" ms={t.expansion_ms} max={t.total_ms} />}
              {t.rerank_ms != null && <TimingBar label="Cross-encoder rerank" ms={t.rerank_ms} max={t.total_ms} />}
              {t.llm_ms != null && <TimingBar label="LLM generation" ms={t.llm_ms} max={t.total_ms} />}
            </div>
            <div className="mt-2 text-sm font-semibold text-neutral-900">Total · {Math.round(t.total_ms)} ms</div>
          </div>

          {/* Score table */}
          <div>
            <button
              type="button"
              onClick={() => setShowScoreTable(!showScoreTable)}
              className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wider text-neutral-600 hover:text-neutral-900"
            >
              {showScoreTable ? <ChevronUpGlyph width={12} height={12} /> : <ChevronDownGlyph width={12} height={12} />}
              <span>Scores par produit</span>
            </button>
            {showScoreTable && (
              <div className="mt-2 overflow-x-auto rounded-lg border border-neutral-200 bg-white">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-neutral-200 text-neutral-500">
                      <th className="px-2 py-2 font-medium">#</th>
                      <th className="px-2 py-2 font-medium">Produit</th>
                      <th className="px-2 py-2 text-right font-medium">Cosine</th>
                      <th className="px-2 py-2 text-right font-medium">Boost</th>
                      <th className="px-2 py-2 text-right font-medium">Rerank</th>
                      <th className="px-2 py-2 text-right font-medium">Final</th>
                    </tr>
                  </thead>
                  <tbody>
                    {response.products.map((p, i) => (
                      <tr key={p.id} className="border-b border-neutral-100">
                        <td className="px-2 py-1.5">{i + 1}</td>
                        <td className="px-2 py-1.5 font-mono text-[11px]">{p.id}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{p.similarity.toFixed(3)}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{p.intent_boost >= 0 ? '+' : ''}{p.intent_boost.toFixed(3)}</td>
                        <td className="px-2 py-1.5 text-right tabular-nums">{p.rerank_score?.toFixed(3) ?? '\u2014'}</td>
                        <td className="px-2 py-1.5 text-right font-semibold tabular-nums">{p.final_score?.toFixed(3) ?? '\u2014'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function ToggleCard({ checked, loading, disabled, onChange, title, description, loadingLabel }: {
  checked: boolean; loading: boolean; disabled: boolean;
  onChange: (next: boolean) => void;
  title: string; description: string; loadingLabel: string;
}) {
  const active = checked || loading;
  return (
    <label className={`flex cursor-pointer items-center gap-3 rounded-xl border p-3 transition ${
      active ? 'border-indigo-400 bg-indigo-50/60' : 'border-neutral-200 bg-white hover:border-indigo-300'
    } ${disabled ? 'pointer-events-none opacity-50' : ''}`}>
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} disabled={disabled} className="h-4 w-4 accent-indigo-600 disabled:cursor-not-allowed" />
      <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${active ? 'bg-indigo-600 text-white' : 'bg-neutral-100 text-neutral-500'}`}>
        {loading ? <LoaderGlyph width={14} height={14} /> : <SparkGlyph width={14} height={14} />}
      </div>
      <div className="flex-1">
        <div className="text-sm font-semibold text-neutral-900">{title}</div>
        <div className="text-xs text-neutral-600">{loading ? loadingLabel : description}</div>
      </div>
    </label>
  );
}

function TimingBar({ label, ms, max }: { label: string; ms: number; max: number }) {
  const pct = max > 0 ? (ms / max) * 100 : 0;
  return (
    <div className="flex items-center gap-3">
      <div className="w-[180px] shrink-0 text-xs text-neutral-600">{label}</div>
      <div className="relative h-[6px] flex-1 overflow-hidden rounded-full bg-neutral-200">
        <div className="absolute bottom-0 left-0 top-0 rounded-full bg-indigo-500" style={{ width: `${pct}%` }} />
      </div>
      <div className="w-[60px] text-right text-xs tabular-nums text-neutral-700">{Math.round(ms)} ms</div>
    </div>
  );
}
