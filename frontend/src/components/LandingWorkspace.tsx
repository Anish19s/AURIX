import { FormEvent, KeyboardEvent } from 'react';
import { ArrowRight, ArrowUpRight, Search, X } from 'lucide-react';
import { EXAMPLE_QUERIES } from '../data/mockIntelligence';
import { ExampleQuery, ResearchHistoryItem } from '../types/aurix';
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
  recentHistory: ResearchHistoryItem[];
  onSelectHistoryItem: (id: string) => void;
  mode?: 'mock' | 'api';
}

export function LandingWorkspace({
  queryInput,
  onQueryInputChange,
  onSubmitQuery,
  recentHistory,
  onSelectHistoryItem,
  mode = 'api',
}: LandingWorkspaceProps) {
  const exampleQueries = mode === 'api' ? API_CORPUS_QUERIES : EXAMPLE_QUERIES;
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
    <div className="mx-auto flex min-h-[calc(100vh-3.5rem)] max-w-4xl flex-col justify-center px-4 py-12 sm:px-6 sm:py-16">
      {/* Brand Lockup & Headline */}
      <div className="text-center max-w-2xl mx-auto">
        <div className="flex justify-center">
          <AurixLogo showDescriptor size="lg" variant="copper" />
        </div>

        <h1 className="mt-7 font-display text-3xl sm:text-[44px] font-semibold tracking-tight leading-[1.12] text-[#E9E7E2] text-balance">
          Understand what moves the world.
        </h1>

        <p className="mt-4 text-[15.5px] sm:text-[16.5px] leading-relaxed text-[#A7AFB0]">
          Connect the signals. Discover the relationships. Understand what comes next.
        </p>
      </div>

      {/* Primary Research Investigation Surface */}
      <form
        onSubmit={handleSubmit}
        className="mt-9 rounded-lg border border-[#394245] bg-[#202528] shadow-[0_18px_48px_-20px_rgba(0,0,0,0.85)] transition-colors duration-150 focus-within:border-[#D88A55]"
      >
        <div className="p-5 sm:p-6">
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
            className="w-full resize-none bg-transparent text-[15.5px] leading-relaxed text-[#E9E7E2] placeholder:text-[#737D80] focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#394245] bg-[#1A1E21] px-5 py-3.5 sm:px-6 rounded-b-lg">
          <div className="flex items-center gap-3 text-[12px] text-[#737D80]">
            <span className="hidden sm:inline font-mono">
              ⌘ / Ctrl + Enter
            </span>
            {queryInput.trim().length > 0 && (
              <button
                type="button"
                onClick={() => onQueryInputChange('')}
                className="inline-flex items-center gap-1 text-[#A7AFB0] hover:text-[#E9E7E2] transition-colors"
              >
                <X className="h-3.5 w-3.5" />
                <span>Clear</span>
              </button>
            )}
          </div>

          <button
            type="submit"
            disabled={!queryInput.trim()}
            className="ml-auto inline-flex items-center gap-2 rounded-md border border-[#D88A55] bg-[#30383B] px-4 py-2 text-[13.5px] font-medium text-[#E7A77C] hover:bg-[#D88A55] hover:text-[#141719] disabled:opacity-40 disabled:border-[#394245] disabled:text-[#737D80] disabled:hover:bg-[#30383B] disabled:cursor-not-allowed transition-colors duration-150 whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#E7A77C]"
          >
            <Search className="h-3.5 w-3.5" />
            <span>Start investigation</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </form>

      {/* Curated Example Investigations */}
      <section aria-label="Example investigations" className="mt-8">
        <div className="mb-3 flex items-center justify-between">
          <span className="font-mono text-[11.5px] tracking-wider text-[#737D80] uppercase">
            Signal Inquiries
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
              className="group flex items-start justify-between gap-3 rounded-lg border border-[#394245] bg-[#202528]/70 px-4 py-3.5 text-left transition-colors duration-150 hover:border-[#A9653D] hover:bg-[#202528] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#D88A55]"
            >
              <div className="min-w-0">
                <div className="font-display text-[13.5px] font-medium text-[#E9E7E2] group-hover:text-white">
                  {item.title}
                </div>
                <div className="mt-1 text-[12px] text-[#737D80]">
                  {item.category}
                </div>
              </div>
              <ArrowUpRight className="h-4 w-4 shrink-0 text-[#737D80] group-hover:text-[#D88A55] transition-colors mt-0.5" />
            </button>
          ))}
        </div>
      </section>

      {/* Subtle Recent Briefings Row */}
      {recentHistory.length > 0 && (
        <div className="mt-9 border-t border-[#394245]/70 pt-5 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 text-[12.5px] text-[#737D80]">
          <span>Recent briefings:</span>
          {recentHistory.slice(0, 3).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectHistoryItem(item.id)}
              className="text-[#A7AFB0] hover:text-[#E7A77C] underline decoration-[#394245] underline-offset-4 transition-colors truncate max-w-[230px]"
            >
              {item.title}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
