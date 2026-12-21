import { FormEvent, KeyboardEvent } from 'react';
import { ArrowRight, Search, Sparkles, X } from 'lucide-react';

interface LandingWorkspaceProps {
  queryInput: string;
  onQueryInputChange: (value: string) => void;
  onSubmitQuery: (query: string) => void;
}

export function LandingWorkspace({
  queryInput,
  onQueryInputChange,
  onSubmitQuery,
}: LandingWorkspaceProps) {
  const canSubmit = queryInput.trim().length > 0;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!queryInput.trim()) return;
    onSubmitQuery(queryInput);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (queryInput.trim()) {
        onSubmitQuery(queryInput);
      }
    }
  };

  return (
    <div className="relative flex min-h-[calc(100vh-4rem)] w-full flex-col px-4 py-8 sm:px-6 sm:py-12 lg:px-8">
      {/* Ambient motif */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 -top-24 left-1/2 h-[26rem] w-[min(90vw,44rem)] -translate-x-1/2 bg-[radial-gradient(ellipse_at_top,rgba(95,216,196,0.14),transparent_70%)]"
      />

      <div className="relative flex min-h-[calc(100vh-4rem)] flex-1 flex-col justify-center">
        {/* Headline — dominant, centrally composed */}
        <header className="mx-auto max-w-3xl text-center">
          <div className="flex flex-wrap items-center justify-center gap-2 font-mono text-[11px] uppercase tracking-[0.2em] text-[#7F8B95]">
            <Sparkles className="h-3.5 w-3.5 text-[#5FD8C4]" />
            <span>Technology Intelligence</span>
            <span aria-hidden="true" className="h-px w-6 bg-[#26313A]" />
            <span className="text-[#8A9BE0]">Evidence-backed</span>
          </div>

          <h1 className="mt-6 font-display text-[34px] font-semibold leading-[1.06] tracking-[-0.018em] text-[#EDEAE2] text-balance sm:text-[52px] lg:text-[64px]">
            Understand what moves the world.
          </h1>

          <div className="mx-auto mt-6 max-w-2xl">
            <p className="text-[16.5px] leading-relaxed text-[#B4BABA] sm:text-[19px]">
              Connect the signals. Discover the relationships.{' '}
              <br />
              Understand what comes next.
            </p>
          </div>
        </header>

        {/* Primary Research Investigation Surface — centred, prominent */}
        <form
          onSubmit={handleSubmit}
          className="group relative mx-auto mt-12 w-full max-w-3xl overflow-hidden rounded-2xl border border-[#26313A] bg-gradient-to-b from-[#1A2229] to-[#161D23] shadow-[0_30px_70px_-30px_rgba(0,0,0,0.95)] transition-colors duration-200 focus-within:border-[#3FBFA8]/70 sm:mt-16"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#3FBFA8]/60 to-transparent"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 top-12 h-28 bg-[radial-gradient(ellipse_at_top,rgba(95,216,196,0.12),transparent_70%)]"
          />

          <div className="relative px-5 pt-6 pb-2 sm:px-8 sm:pt-7">
            <label htmlFor="landing-query-input" className="sr-only">
              Technology intelligence inquiry
            </label>
            <textarea
              id="landing-query-input"
              rows={3}
              value={queryInput}
              onChange={(e) => onQueryInputChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Investigate a technology shift, supply-chain dependency, frontier lab strategy, or regulatory force…"
              className="w-full resize-none bg-transparent text-[16.5px] leading-relaxed text-[#EDEAE2] placeholder:text-[#5E6A73] focus:outline-none sm:text-[18px]"
            />
          </div>

          <div className="relative flex flex-wrap items-center justify-between gap-3 border-t border-[#202A31] bg-[#0E1216]/70 px-5 py-3.5 sm:px-8">
            <div className="flex items-center gap-3 text-[12.5px] text-[#5E6A73]">
              <span className="hidden font-mono sm:inline">Enter to investigate · Shift+Enter for a newline</span>
              {queryInput.trim().length > 0 && (
                <button
                  type="button"
                  onClick={() => onQueryInputChange('')}
                  className="inline-flex items-center gap-1.5 text-[#A9B3BC] transition-colors hover:text-[#EDEAE2]"
                >
                  <X className="h-3.5 w-3.5" />
                  <span>Clear</span>
                </button>
              )}
            </div>

            <button
              type="submit"
              disabled={!canSubmit}
              className="inline-flex items-center gap-2 rounded-lg bg-[#3FBFA8] px-5 py-3 text-[14.5px] font-semibold text-[#0B0E11] shadow-[0_12px_28px_-12px_rgba(95,216,196,0.8)] transition-all duration-150 whitespace-nowrap shrink-0 hover:bg-[#5FD8C4] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#8FE9DC] disabled:cursor-not-allowed disabled:border disabled:border-[#26313A] disabled:bg-transparent disabled:text-[#5E6A73] disabled:shadow-none"
            >
              <Search className="h-4 w-4" />
              <span>Start investigation</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}