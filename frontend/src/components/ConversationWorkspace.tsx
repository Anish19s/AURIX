import { FormEvent, KeyboardEvent, useEffect, useRef } from 'react';
import { ArrowRight, Search, Sparkles } from 'lucide-react';
import { ResearchBriefing } from './ResearchBriefing';
import { SynthesisLoader } from './SynthesisLoader';
import {
  ConversationExchange,
  ConversationError,
  ResearchReference,
} from '../types/aurix';

interface ConversationWorkspaceProps {
  exchanges: ConversationExchange[];
  pendingQuery: string | null;
  pendingError: ConversationError | null;
  queryInput: string;
  onQueryInputChange: (value: string) => void;
  onSubmitQuery: (query: string) => void;
  showInlineClaims: boolean;
  onToggleInlineClaims: () => void;
  onExploreKnowledgeGraph: (reportId: string) => void;
  onInspectReference: (reference: ResearchReference) => void;
  onNewInvestigation: () => void;
}

export function ConversationWorkspace({
  exchanges,
  pendingQuery,
  pendingError,
  queryInput,
  onQueryInputChange,
  onSubmitQuery,
  showInlineClaims,
  onToggleInlineClaims,
  onExploreKnowledgeGraph,
  onInspectReference,
  onNewInvestigation,
}: ConversationWorkspaceProps) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const shouldAutoScroll = useRef(true);

  const isBusy = pendingQuery !== null;

  useEffect(() => {
    const el = scrollRef.current;
    if (!el || !shouldAutoScroll.current) return;
    el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
  }, [exchanges.length, pendingQuery, pendingError]);

  useEffect(() => {
    composerRef.current?.focus({ preventScroll: true });
  }, []);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!queryInput.trim() || isBusy) return;
    onSubmitQuery(queryInput);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!queryInput.trim() || isBusy) return;
      onSubmitQuery(queryInput);
    }
  };

  const renderUserBubble = (query: string) => (
    <div className="flex justify-end">
      <div className="max-w-[88%] rounded-xl rounded-br-sm border border-[#26313A] bg-gradient-to-br from-[#1E2A33] to-[#182129] px-4 py-3 shadow-[0_12px_30px_-20px_rgba(0,0,0,0.9)] sm:max-w-[78%]">
        <div className="mb-1 font-mono text-[10.5px] tracking-[0.14em] text-[#5E6A73] uppercase">
          <span className="text-[#8A9BE0]">You</span>
        </div>
        <p className="whitespace-pre-wrap break-words text-[14.5px] leading-relaxed text-[#EDEAE2] sm:text-[15px]">
          {query}
        </p>
      </div>
    </div>
  );

  const renderAssistantHeader = () => (
    <div className="mb-2 flex items-center gap-2 font-mono text-[10.5px] tracking-[0.14em] text-[#5E6A73] uppercase">
      <span className="text-[#3FBFA8]">AURIX</span>
      <span aria-hidden="true" className="h-px flex-1 bg-[#1E2830]" />
    </div>
  );

  return (
    <div className="flex h-screen min-h-0 flex-col lg:h-full">
      {/* Conversation header */}
      <div className="flex items-center justify-between gap-3 border-b border-[#1E2830] px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-2 font-mono text-[11px] tracking-[0.16em] text-[#7F8B95] uppercase">
          <Sparkles className="h-3.5 w-3.5 text-[#3FBFA8]" />
          <span>Research conversation</span>
          <span aria-hidden="true" className="h-px w-4 bg-[#26313A]" />
          <span>
            {exchanges.length} exchange{exchanges.length === 1 ? '' : 's'}
            {isBusy ? ' · investigating' : ''}
          </span>
        </div>
        <button
          type="button"
          onClick={onNewInvestigation}
          className="aurix-focus rounded-md border border-[#26313A] bg-[#161D23] px-2.5 py-1.5 text-[12px] font-medium text-[#A9B3BC] hover:border-[#3FBFA8]/50 hover:text-[#EDEAE2] transition-colors whitespace-nowrap"
        >
          New investigation
        </button>
      </div>

      {/* Scrollable conversation thread */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto">
        <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 px-4 py-6 sm:px-6 sm:py-8">
          {exchanges.map((exchange) => (
            <article key={exchange.id} className="space-y-4">
              {renderUserBubble(exchange.query)}
              <div className="flex justify-start">
                <div className="w-full">
                  {renderAssistantHeader()}
                  <ResearchBriefing
                    report={exchange.report}
                    queryInput=""
                    onQueryInputChange={() => {}}
                    onSubmitQuery={() => {}}
                    showInlineClaims={showInlineClaims}
                    onExploreKnowledgeGraph={() => onExploreKnowledgeGraph(exchange.report.id)}
                    onInspectReference={onInspectReference}
                    embedded
                  />
                </div>
              </div>
            </article>
          ))}

          {pendingError && (
            <article className="space-y-4">
              {renderUserBubble(pendingError.query)}
              <div
                role="alert"
                className="rounded-xl border border-red-400/30 bg-red-950/40 px-4 py-3.5 text-[13.5px] text-red-100"
              >
                <div className="font-mono text-[11px] uppercase tracking-wider text-red-300">
                  {pendingError.title}
                </div>
                <p className="mt-1 leading-relaxed text-red-100/90">{pendingError.message}</p>
              </div>
            </article>
          )}

          {pendingQuery && (
            <article className="space-y-4">
              {renderUserBubble(pendingQuery)}
              <SynthesisLoader query={pendingQuery} />
            </article>
          )}
        </div>
      </div>

      {/* Persistent composer */}
      <div className="border-t border-[#1E2830] bg-[#0E1216]/95 px-3 py-3 sm:px-6 sm:py-4">
        <form onSubmit={handleSubmit} className="mx-auto w-full max-w-4xl">
          <div
            className={`flex items-end gap-2 rounded-xl border bg-gradient-to-b from-[#1A2229] to-[#161D23] px-3 py-2.5 shadow-[0_18px_40px_-24px_rgba(0,0,0,0.9)] transition-colors duration-200 sm:px-4 ${
              isBusy ? 'border-[#3FBFA8]/40' : 'focus-within:border-[#3FBFA8]/70'
            }`}
          >
            <Search className="mb-1.5 h-4 w-4 shrink-0 text-[#5E6A73]" />
            <label htmlFor="conversation-composer" className="sr-only">
              Ask AURIX a research question
            </label>
            <textarea
              id="conversation-composer"
              ref={composerRef}
              rows={1}
              value={queryInput}
              onChange={(e) => onQueryInputChange(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={
                isBusy
                  ? 'AURIX is investigating…'
                  : 'Ask a follow-up question or a new investigation…'
              }
              className="max-h-40 flex-1 resize-none bg-transparent py-1.5 text-[14.5px] leading-relaxed text-[#EDEAE2] placeholder:text-[#5E6A73] focus:outline-none sm:text-[15px]"
            />
            <button
              type="submit"
              disabled={!queryInput.trim() || isBusy}
              className="aurix-focus mb-0.5 inline-flex shrink-0 items-center gap-1.5 rounded-md bg-[#3FBFA8] px-3.5 py-2 text-[13px] font-semibold text-[#0B0E11] shadow-[0_10px_24px_-14px_rgba(63,191,168,0.8)] transition-all duration-150 hover:bg-[#5FD8C4] focus-visible:ring-2 focus-visible:ring-[#8FE9DC] disabled:cursor-not-allowed disabled:border disabled:border-[#26313A] disabled:bg-transparent disabled:text-[#5E6A73] disabled:shadow-none sm:px-4"
            >
              {isBusy ? '…' : 'Send'}
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="mt-2 flex items-center justify-between px-1 text-[11px] text-[#5E6A73]">
            <span className="hidden font-mono sm:inline">
              Enter to send · Shift+Enter for a newline
            </span>
            <button
              type="button"
              onClick={onToggleInlineClaims}
              aria-pressed={showInlineClaims}
              className="rounded px-1.5 py-0.5 transition-colors hover:text-[#A9B3BC]"
            >
              Inline evidence: {showInlineClaims ? 'on' : 'off'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}