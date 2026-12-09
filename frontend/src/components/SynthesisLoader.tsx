import { useEffect, useState } from 'react';
import { Check, Loader2 } from 'lucide-react';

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
      className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-12 space-y-6"
    >
      <div className="rounded-lg border border-[#394245] bg-[#202528] p-6 sm:p-8">
        <div className="font-mono text-[11.5px] text-[#D88A55] tracking-wider uppercase">
          Active Investigation
        </div>
        <p className="mt-2 font-display text-[17px] sm:text-[19px] font-medium text-[#E9E7E2] leading-snug">
          “{query}”
        </p>

        <div className="mt-6 space-y-3 border-t border-[#394245] pt-5">
          {STAGES.map((label, idx) => {
            const done = idx < stageIndex;
            const active = idx === stageIndex;
            return (
              <div
                key={label}
                className={`flex items-center gap-3 text-[13.5px] transition-colors duration-200 ${
                  done
                    ? 'text-[#A7AFB0]'
                    : active
                    ? 'text-[#E9E7E2] font-medium'
                    : 'text-[#737D80]'
                }`}
              >
                {done ? (
                  <Check className="h-4 w-4 text-[#D88A55] shrink-0" />
                ) : active ? (
                  <Loader2 className="h-4 w-4 text-[#E7A77C] animate-spin shrink-0" />
                ) : (
                  <span className="h-4 w-4 flex items-center justify-center shrink-0">
                    <span className="h-1.5 w-1.5 rounded-full bg-[#394245]" />
                  </span>
                )}
                <span>{label}</span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Structural Briefing Skeleton */}
      <div className="rounded-lg border border-[#394245] bg-[#202528]/60 p-6 sm:p-8 space-y-6">
        <div className="space-y-3">
          <div className="h-7 w-3/4 rounded bg-[#30383B]/70 animate-pulse" />
          <div className="h-4 w-1/2 rounded bg-[#30383B]/45 animate-pulse" />
        </div>
        <div className="space-y-2.5 pt-2">
          <div className="h-4 w-full rounded bg-[#30383B]/55 animate-pulse" />
          <div className="h-4 w-11/12 rounded bg-[#30383B]/45 animate-pulse" />
          <div className="h-4 w-4/5 rounded bg-[#30383B]/40 animate-pulse" />
        </div>
      </div>
    </div>
  );
}
