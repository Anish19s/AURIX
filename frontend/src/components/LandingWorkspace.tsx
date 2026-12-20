import { FormEvent, KeyboardEvent } from 'react';
import { ArrowRight, ArrowUpRight, Search, Sparkles, X } from 'lucide-react';
import { ExampleQuery } from '../types/aurix';
import { AurixLogo } from './AurixLogo';

const API_CORPUS_QUERIES: ExampleQuery[] = [
  {
    id: 'api-nvidia',
    title: "NVIDIA AI Chips, Vera Rubin & Blackwell",
    query:
      "Analyze NVIDIA's AI business, including Vera Rubin and Blackwell products, partnerships, competition, and financial performance.",
    category: 'Semiconductors & Financial Filings',
  },
  {
    id: 'api-anthropic',
    title: 'Anthropic Strategic Cloud & Chip Partnerships',
    query:
      'Examine Anthropic partnerships and investments across NVIDIA, Microsoft, and Amazon.',
    category: 'Frontier Labs & Strategic Alliances',
  },
  {
    id: 'api-openai',
    title: 'OpenAI Ecosystem & Cloud Distribution',
    query:
      'Analyze OpenAI partnerships with Microsoft, Google Cloud, and Amazon, and its competitive landscape.',
    category: 'Platform Strategy & Competition',
  },
  {
    id: 'api-rubin-blackwell',
    title: 'Vera Rubin NVL72 vs. Blackwell Ultra',
    query:
      'Compare Vera Rubin NVL72 performance and revenue momentum against Blackwell Ultra.',
    category: 'AI Accelerator Benchmarks',
  },
];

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
  const exampleQueries = API_CORPUS_QUERIES;
  const canSubmit = queryInput.trim().length > 0;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!queryInput.trim()) return;
    onSubmitQuery(queryInput);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault();
      if (queryInput.trim()) {
        onSubmitQuery(queryInput);
      }
    }
  };

  return (
    <div className="relative mx-auto flex w-full max-w-5xl flex-col px-4 py-10 sm:px-6 sm:py-14">
      {/* Ambient motif */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 -top-10 mx-auto h-72 max-w-3xl bg-[radial-gradient(ellipse_at_top,rgba(63,191,168,0.12),transparent_70%)]"
      />

      {/* Hero */}
      <header className="relative">
        <div className="flex items-center gap-3">
          <AurixLogo size="md" variant="teal" />
          <span className="font-mono text-[10.5px] tracking-[0.2em] text-[#5E6A73] uppercase">
            Research Platform
          </span>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-2 font-mono text-[11px] uppercase tracking-[0.2em] text-[#7F8B95]">
          <Sparkles className="h-3.5 w-3.5 text-[#3FBFA8]" />
          <span>Technology Intelligence</span>
          <span aria-hidden="true" className="h-px w-6 bg-[#26313A]" />
          <span className="text-[#8A9BE0]">Graph RAG</span>
        </div>

        <h1 className="mt-5 max-w-3xl font-display text-[34px] font-semibold leading-[1.08] tracking-[-0.015em] text-[#EDEAE2] text-balance sm:text-[48px] lg:text-[56px]">
          Understand what moves the world.
        </h1>

        <p className="mt-4 max-w-xl text-[15.5px] leading-relaxed text-[#A9B3BC] sm:text-[17px]">
          Connect the signals. Discover the relationships. Understand what comes next.
        </p>

        <p className="mt-3 max-w-xl text-[13px] leading-relaxed text-[#7F8B95]">
          AURIX investigates a question, surfaces the evidence, and maps the relationships —
          then you can go deeper with follow-ups.
        </p>
      </header>

      {/* Primary Research Investigation Surface */}
      <form
        onSubmit={handleSubmit}
        className="group relative mt-8 overflow-hidden rounded-xl border border-[#26313A] bg-gradient-to-b from-[#1A2229] to-[#161D23] shadow-[0_24px_60px_-30px_rgba(0,0,0,0.95)] transition-colors duration-200 focus-within:border-[#3FBFA8]/70"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#3FBFA8]/50 to-transparent"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-10 h-24 bg-[radial-gradient(ellipse_at_top,rgba(63,191,168,0.10),transparent_70%)]"
        />

        <div className="relative px-4 pt-5 pb-1.5 sm:px-6 sm:pt-6">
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
            className="w-full resize-none bg-transparent text-[15.5px] leading-relaxed text-[#EDEAE2] placeholder:text-[#5E6A73] focus:outline-none sm:text-[16.5px]"
          />
        </div>

        <div className="relative flex flex-wrap items-center justify-between gap-3 border-t border-[#202A31] bg-[#0E1216]/70 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3 text-[12px] text-[#5E6A73]">
            <span className="hidden font-mono sm:inline">⌘ / Ctrl + Enter to investigate</span>
            {queryInput.trim().length > 0 && (
              <button
                type="button"
                onClick={() => onQueryInputChange('')}
                className="inline-flex items-center gap-1 text-[#A9B3BC] transition-colors hover:text-[#EDEAE2]"
              >
                <X className="h-3.5 w-3.5" />
                <span>Clear</span>
              </button>
            )}
          </div>

          <button
            type="submit"
            disabled={!canSubmit}
            className="inline-flex items-center gap-2 rounded-md bg-[#3FBFA8] px-4 py-2.5 text-[13.5px] font-semibold text-[#0B0E11] shadow-[0_10px_24px_-12px_rgba(63,191,168,0.7)] transition-all duration-150 whitespace-nowrap shrink-0 hover:bg-[#5FD8C4] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#8FE9DC] disabled:cursor-not-allowed disabled:border disabled:border-[#26313A] disabled:bg-transparent disabled:text-[#5E6A73] disabled:shadow-none"
          >
            <Search className="h-3.5 w-3.5" />
            <span>Start investigation</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </form>

      {/* Curated Example Investigations */}
      <section aria-label="Signal inquiries" className="mt-9">
        <div className="mb-3 flex items-center justify-between">
          <span className="font-mono text-[11.5px] tracking-[0.18em] text-[#7F8B95] uppercase">
            Signal Inquiries
          </span>
          <span className="hidden text-[11.5px] text-[#5E6A73] sm:inline">
            Select a briefing to launch
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {exampleQueries.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onQueryInputChange(item.query);
                onSubmitQuery(item.query);
              }}
              className="group flex items-start justify-between gap-3 rounded-lg border border-[#26313A] bg-[#161D23]/80 px-4 py-4 text-left transition-all duration-200 hover:-translate-y-px hover:border-[#3FBFA8]/55 hover:bg-[#1A2229] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#3FBFA8]"
            >
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-1.5 shrink-0 rotate-45 bg-[#3FBFA8]/70 transition-colors group-hover:bg-[#5FD8C4]"
                  />
                  <div className="font-display text-[14px] font-medium leading-snug text-[#EDEAE2] transition-colors group-hover:text-[#F5F1E8]">
                    {item.title}
                  </div>
                </div>
                <div className="mt-1.5 pl-3.5 font-mono text-[11px] uppercase tracking-[0.08em] text-[#7F8B95]">
                  {item.category}
                </div>
              </div>
              <ArrowUpRight className="mt-1 h-4 w-4 shrink-0 text-[#5E6A73] transition-colors group-hover:text-[#5FD8C4]" />
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}