import { useEffect, useState } from 'react';
import { Check, Loader2, Search, Sparkles } from 'lucide-react';

interface SynthesisLoaderProps {
  query: string;
}

const STAGES = [
  'Traversing Neo4j entity neighborhood and relationship paths',
  'Cross-referencing filings, technical briefs, and evidence IDs',
  'Evaluating unresolved gaps and compiling citation ledger',
];

export function SynthesisLoader({ query }: SynthesisLoaderProps) {
  const [stageIndex, setStageIndex] = useState(0);

  useEffect(() => {
    setStageIndex(0);
    const t1 = window.setTimeout(() => setStageIndex(1), 450);
    const t2 = window.setTimeout(() => setStageIndex(2), 950);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, [query]);

  return (
    <div
      aria-busy="true"
      aria-live="polite"
      className="relative mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-12 space-y-6"
    >
      {/* Ambient glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 mx-auto h-64 max-w-2xl bg-[radial-gradient(ellipse_at_top,rgba(193,141,104,0.10),transparent_70%)]"
      />

      <div className="aurix-surface relative overflow-hidden rounded-xl p-6 sm:p-8">
        <div className="flex items-center gap-2 font-mono text-[11.5px] tracking-[0.14em] text-[#3FBFA8] uppercase">
          <Search className="h-3.5 w-3.5" />
          <span>Active Investigation</span>
        </div>
        <p className="mt-3 font-display text-[17px] font-medium leading-snug text-[#EDEAE2] sm:text-[19px]">
          “{query}”
        </p>
        <p className="mt-2 flex items-center gap-1.5 text-[12.5px] text-[#7F8B95]">
          <Loader2 className="h-3 w-3 animate-spin" />
          The pipeline is running. Stages advance only as they are reached.
        </p>

        <div className="mt-6 space-y-3 border-t border-[#26313A] pt-5">
          {STAGES.map((label, idx) => {
            const done = idx < stageIndex;
            const active = idx === stageIndex;
            return (
              <div
                key={label}
                className={`flex items-center gap-3 text-[13.5px] transition-colors duration-200 ${
                  done
                    ? 'text-[#A9B3BC]'
                    : active
                    ? 'text-[#EDEAE2] font-medium'
                    : 'text-[#5E6A73]'
                }`}
              >
                {done ? (
                  <span className="flex h-4 w-4 items-center justify-center shrink-0">
                    <Check className="h-4 w-4 text-[#3FBFA8]" />
                  </span>
                ) : active ? (
                  <Loader2 className="h-4 w-4 text-[#8FE9DC] animate-spin shrink-0" />
                ) : (
                  <span className="h-1.5 w-1.5 rounded-full bg-[#26313A] shrink-0" />
                )}
                <span>{label}</span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Structural Briefing Skeleton */}
      <div className="aurix-surface relative space-y-6 rounded-xl p-6 sm:p-8">
        <div className="space-y-3">
          <div className="h-7 w-3/4 animate-pulse rounded bg-[#212B33]/80" />
          <div className="h-4 w-1/2 animate-pulse rounded bg-[#212B33]/60" />
        </div>
        <div className="space-y-2.5 pt-2">
          <div className="h-4 w-full animate-pulse rounded bg-[#212B33]/70" />
          <div className="h-4 w-11/12 animate-pulse rounded bg-[#212B33]/55" />
          <div className="h-4 w-4/5 animate-pulse rounded bg-[#212B33]/50" />
        </div>
        <div className="flex items-center gap-2 pt-2 text-[11.5px] text-[#5E6A73]">
          <Sparkles className="h-3.5 w-3.5 text-[#3FBFA8]/70" />
          Preparing structured sections and source citations
        </div>
      </div>
    </div>
  );
}