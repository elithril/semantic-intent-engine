import { useState } from 'react';

import type { SearchProduct } from '../lib/types';

import { ChevronDownGlyph, ChevronUpGlyph } from './icons';

function DimensionRow({
  icon,
  label,
  items,
  chipClass,
}: {
  icon: string;
  label: string;
  items: string[] | undefined;
  chipClass: string;
}) {
  if (!items || items.length === 0) return null;
  return (
    <div>
      <div className="flex items-center gap-1.5 text-[10px] font-semibold text-neutral-700">
        <span className="text-sm">{icon}</span>
        <span>{label}</span>
      </div>
      <div className="mt-1 flex flex-wrap gap-1">
        {items.slice(0, 6).map((item) => (
          <span
            key={item}
            className={`rounded-full px-2 py-[2px] text-[10px] font-medium ${chipClass}`}
          >
            {item}
          </span>
        ))}
      </div>
    </div>
  );
}

function archetypeEmoji(pid: string): string {
  if (pid.startsWith('photobook_')) return '\u{1F4D6}';
  if (pid.includes('framed_canvas')) return '\u{1F5BC}\u{FE0F}';
  if (pid.startsWith('canvas_')) return '\u{1F3A8}';
  if (pid.includes('_panel_') || pid.startsWith('board_print')) return '\u{1FAB5}';
  if (pid.startsWith('poster_') || pid.startsWith('adhesive_poster')) return '\u{1F4DC}';
  if (pid.includes('_magnet_')) return '\u{1F9F2}';
  if (pid.startsWith('mouse_pad')) return '\u{1F5B1}\u{FE0F}';
  if (pid.startsWith('banner_') || pid.startsWith('adhesive_banner')) return '\u{1F38A}';
  if (pid.startsWith('retro_print')) return '\u{1F4F7}';
  if (pid.includes('card')) return '\u{1F48C}';
  return '\u{1F4F8}';
}

function archetypeGradient(pid: string): string {
  if (pid.startsWith('photobook_')) return 'from-rose-100 via-pink-50 to-purple-100';
  if (pid.includes('framed_canvas')) return 'from-amber-100 via-orange-50 to-rose-100';
  if (pid.startsWith('canvas_')) return 'from-indigo-100 via-blue-50 to-sky-100';
  if (pid.includes('_panel_') || pid.startsWith('board_print'))
    return 'from-yellow-100 via-amber-50 to-stone-100';
  if (pid.startsWith('poster_') || pid.startsWith('adhesive_poster'))
    return 'from-violet-100 via-fuchsia-50 to-pink-100';
  if (pid.includes('_magnet_')) return 'from-emerald-100 via-teal-50 to-cyan-100';
  if (pid.startsWith('mouse_pad')) return 'from-slate-100 via-gray-50 to-zinc-100';
  if (pid.startsWith('banner_') || pid.startsWith('adhesive_banner'))
    return 'from-pink-100 via-rose-50 to-red-100';
  if (pid.startsWith('retro_print')) return 'from-neutral-100 via-stone-50 to-amber-100';
  if (pid.includes('card')) return 'from-sky-100 via-cyan-50 to-emerald-100';
  return 'from-indigo-100 via-violet-50 to-fuchsia-100';
}

interface Props {
  product: SearchProduct;
  rank: number;
  relativeMatch: number;
}

export function ProductResultCard({ product, rank, relativeMatch }: Props) {
  const [expanded, setExpanded] = useState(false);
  const priceStr =
    product.price_usd != null ? `$${product.price_usd.toFixed(2)}` : '\u2014';
  const imageSrc = product.image_url ?? null;

  const primaryTags = [
    ...(product.enriched.style_tags ?? []).slice(0, 2),
    ...(product.enriched.occasions ?? []).slice(0, 1),
  ].slice(0, 3);

  return (
    <div className="group flex flex-col overflow-hidden rounded-2xl border border-neutral-200 bg-white shadow-sm transition-all hover:shadow-md">
      <div
        className={`relative flex aspect-square items-center justify-center overflow-hidden bg-gradient-to-br ${archetypeGradient(product.id)}`}
      >
        {imageSrc ? (
          <img
            src={imageSrc}
            alt={product.name}
            className="h-full w-full object-cover transition-transform group-hover:scale-105"
            loading="lazy"
          />
        ) : (
          <div className="text-6xl">{archetypeEmoji(product.id)}</div>
        )}
        <div className="absolute left-3 top-3 rounded-full bg-white/90 px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-neutral-700 shadow-sm backdrop-blur">
          #{rank}
        </div>
        <div className="absolute right-3 top-3 rounded-full bg-white/90 px-2.5 py-1 text-[11px] font-bold text-indigo-700 shadow-sm backdrop-blur">
          {relativeMatch}% match
        </div>
      </div>

      <div className="flex flex-1 flex-col p-4">
        <h3 className="text-base font-bold leading-tight text-neutral-900">
          {product.name}
        </h3>
        <div className="mt-1 text-sm font-semibold text-neutral-700">
          {priceStr}
        </div>

        {primaryTags.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1">
            {primaryTags.map((t) => (
              <span
                key={t}
                className="rounded-full bg-neutral-100 px-2 py-[2px] text-[10px] font-medium capitalize text-neutral-700"
              >
                {t}
              </span>
            ))}
          </div>
        )}

        <button
          type="button"
          onClick={() => setExpanded(!expanded)}
          className="mt-3 flex items-center gap-1 self-start text-[11px] font-semibold text-indigo-600 hover:text-indigo-800"
        >
          {expanded ? (
            <ChevronUpGlyph width={12} height={12} />
          ) : (
            <ChevronDownGlyph width={12} height={12} />
          )}
          <span>{expanded ? 'Moins' : 'Voir pourquoi'}</span>
        </button>

        {expanded && (
          <div className="mt-3 rounded-xl border border-indigo-100 bg-indigo-50/40 p-3">
            <div className="text-[10px] font-bold uppercase tracking-wider text-indigo-700">
              Pourquoi ce produit
            </div>
            <div className="mt-3 space-y-2.5">
              <DimensionRow icon="\u{1F3AF}" label="Pensé pour" items={product.enriched.ideal_for} chipClass="bg-indigo-100 text-indigo-800" />
              <DimensionRow icon="\u{1F4CD}" label="S'installe" items={product.enriched.rooms_or_locations} chipClass="bg-emerald-100 text-emerald-800" />
              <DimensionRow icon="\u{1F389}" label="Parfait pour" items={product.enriched.occasions} chipClass="bg-amber-100 text-amber-800" />
              <DimensionRow icon="\u{1F4F8}" label="Tes photos" items={product.enriched.photo_subjects} chipClass="bg-violet-100 text-violet-800" />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
