import { useMemo, useState } from 'react';
import { ArrowUpRight, Clock, Search, Trash2, X } from 'lucide-react';
import { ResearchHistoryItem } from '../types/aurix';

interface HistoryDrawerProps {
  open: boolean;
  items: ResearchHistoryItem[];
  activeReportId: string | null;
  onClose: () => void;
  onSelectHistoryItem: (id: string) => void;
  onClearHistory: () => void;
}

function formatRelativeTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function HistoryDrawer({
  open,
  items,
  activeReportId,
  onClose,
  onSelectHistoryItem,
  onClearHistory,
}: HistoryDrawerProps) {
  const [filterText, setFilterText] = useState('');

  const filtered = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.query.toLowerCase().includes(q)
    );
  }, [filterText, items]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="fixed inset-0 bg-[#0A0C0D]/75 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <aside
        aria-label="Investigation history"
        className="relative z-10 flex h-full w-full max-w-md flex-col border-l border-[#394245] bg-[#141719] shadow-2xl shadow-black/80"
      >
        <div className="flex items-center justify-between border-b border-[#394245] px-5 py-4">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-[#D88A55]" />
            <h2 className="font-display text-[15px] font-semibold text-[#E9E7E2]">
              Investigation History
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close history"
            className="rounded-md p-1.5 text-[#737D80] hover:bg-[#202528] hover:text-[#E9E7E2] transition-colors"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="border-b border-[#394245] px-5 py-3">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#737D80]" />
            <input
              type="text"
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Filter past investigations…"
              aria-label="Filter past investigations"
              className="w-full rounded-md border border-[#394245] bg-[#202528] py-2 pl-8.5 pr-3 text-[13px] text-[#E9E7E2] placeholder:text-[#737D80] focus:border-[#D88A55] focus:outline-none"
            />
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-4 py-4 space-y-2.5">
          {filtered.length === 0 ? (
            <div className="py-12 text-center">
              <p className="text-[13.5px] font-medium text-[#E9E7E2]">
                No investigations recorded
              </p>
              <p className="mt-1 text-[12.5px] text-[#737D80]">
                Completed intelligence briefings will be indexed here.
              </p>
            </div>
          ) : (
            filtered.map((item) => {
              const isActive = item.id === activeReportId;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    onSelectHistoryItem(item.id);
                    onClose();
                  }}
                  className={`group w-full rounded-lg border p-3.5 text-left transition-colors duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#D88A55] ${
                    isActive
                      ? 'border-[#D88A55] bg-[#202528]'
                      : 'border-[#394245] bg-[#202528]/60 hover:border-[#737D80] hover:bg-[#202528]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-display text-[13.5px] font-medium text-[#E9E7E2] line-clamp-2">
                      {item.title}
                    </div>
                    <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-[#737D80] group-hover:text-[#D88A55] mt-0.5" />
                  </div>
                  <p className="mt-1 text-[12px] text-[#A7AFB0] line-clamp-2">
                    {item.query}
                  </p>
                  <div className="mt-2.5 flex items-center gap-2 text-[11px] font-mono text-[#737D80] tabular-nums">
                    <span>{formatRelativeTime(item.generatedAt)}</span>
                    <span aria-hidden="true">·</span>
                    <span>{item.citationCount} sources</span>
                    <span aria-hidden="true">·</span>
                    <span>{item.entityCount} entities</span>
                  </div>
                </button>
              );
            })
          )}
        </div>

        {items.length > 0 && (
          <div className="border-t border-[#394245] px-5 py-3 flex justify-end">
            <button
              type="button"
              onClick={onClearHistory}
              className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[12px] font-medium text-[#A7AFB0] hover:bg-[#202528] hover:text-[#E7A77C] transition-colors"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Clear History</span>
            </button>
          </div>
        )}
      </aside>
    </div>
  );
}
