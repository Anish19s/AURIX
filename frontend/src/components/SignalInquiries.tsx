import { ArrowUpRight } from 'lucide-react';
import { ExampleQuery } from '../types/aurix';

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

interface SignalInquiriesProps {
  onSelectQuery: (query: string) => void;
}

export function SignalInquiries({ onSelectQuery }: SignalInquiriesProps) {
  return (
    <section aria-label="Signal inquiries" className="flex w-full flex-col">
      <div className="mb-4 flex items-center justify-between gap-3 border-t border-[#202A31] pt-4">
        <div className="flex items-center gap-2.5">
          <span className="h-px w-6 bg-[#3FBFA8]/70" aria-hidden="true" />
          <span className="font-mono text-[11.5px] tracking-[0.18em] text-[#7F8B95] uppercase">
            Signal Inquiries
          </span>
        </div>
        <span className="hidden text-[11px] text-[#5E6A73] sm:inline">Select to launch</span>
      </div>

      <div className="flex flex-col gap-3">
        {API_CORPUS_QUERIES.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => onSelectQuery(item.query)}
            className="group flex flex-1 flex-col items-start justify-between gap-3 rounded-xl border border-[#26313A] bg-gradient-to-b from-[#1A2229] to-[#161D23] px-4 py-4 text-left transition-all duration-200 hover:-translate-y-px hover:border-[#3FBFA8]/55 hover:bg-[#1E2A33] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#3FBFA8] sm:px-5 sm:py-5"
          >
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    aria-hidden="true"
                    className="mt-1.5 h-1.5 w-1.5 shrink-0 rotate-45 bg-[#3FBFA8]/80 transition-colors group-hover:bg-[#5FD8C4]"
                  />
                  <div className="font-display text-[14.5px] font-medium leading-snug text-[#EDEAE2] transition-colors group-hover:text-[#F5F1E8]">
                    {item.title}
                  </div>
                </div>
                <div className="mt-2 pl-4 font-mono text-[10.5px] uppercase leading-relaxed tracking-[0.08em] text-[#7F8B95]">
                  {item.category}
                </div>
              </div>
              <ArrowUpRight className="mt-0.5 h-4 w-4 shrink-0 text-[#5E6A73] transition-colors group-hover:text-[#5FD8C4]" />
            </div>
            <p className="line-clamp-2 pl-4 text-[12px] leading-relaxed text-[#8B9694]">
              {item.query}
            </p>
          </button>
        ))}
      </div>
    </section>
  );
}