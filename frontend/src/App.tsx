import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { KnowledgeGraphOverlay } from './components/KnowledgeGraphOverlay';
import { LandingWorkspace } from './components/LandingWorkspace';
import { ConversationWorkspace } from './components/ConversationWorkspace';
import { SourcePreviewModal } from './components/SourcePreviewModal';
import { TopNav } from './components/TopNav';
import { PRESET_REPORTS } from './data/mockIntelligence';
import {
  AurixApiError,
  checkBackendStatus,
  fetchQuerySubgraph,
  getInitialSystemStatus,
  runResearchInvestigation,
} from './services/aurixApi';
import {
  ConversationExchange,
  ConversationError,
  QueryKnowledgeGraph,
  ResearchReference,
  ResearchReport,
} from './types/aurix';

interface BannerError {
  title: string;
  message: string;
}

const createId = () =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;

export default function App() {
  const [systemStatus, setSystemStatus] = useState(getInitialSystemStatus);
  const [queryInput, setQueryInput] = useState('');
  const [exchanges, setExchanges] = useState<ConversationExchange[]>([]);
  const [pendingQuery, setPendingQuery] = useState<string | null>(null);
  const [pendingError, setPendingError] = useState<ConversationError | null>(null);
  const [bannerError, setBannerError] = useState<BannerError | null>(null);
  const inFlight = useRef(false);

  // Preload preset reports only in mock preview mode so live API mode never mixes mock data
  const [reportsById, setReportsById] = useState<Record<string, ResearchReport>>(() => {
    if (getInitialSystemStatus().mode !== 'mock') {
      return {};
    }
    const initial: Record<string, ResearchReport> = {};
    for (const report of Object.values(PRESET_REPORTS)) {
      initial[report.id] = report;
    }
    return initial;
  });

  // Contextual Knowledge Graph overlay state (scoped to a single exchange)
  const [graphOpen, setGraphOpen] = useState(false);
  const [activeGraph, setActiveGraph] = useState<QueryKnowledgeGraph | null>(null);
  const [activeGraphReportId, setActiveGraphReportId] = useState<string | null>(null);

  // Source citation modal state
  const [activeReference, setActiveReference] = useState<ResearchReference | null>(null);

  // Inline evidence visibility is a UI preference, kept in memory (not persisted)
  const [showInlineClaims, setShowInlineClaims] = useState(true);

  useEffect(() => {
    if (systemStatus.mode !== 'api') return;
    let cancelled = false;
    checkBackendStatus(systemStatus.apiBaseUrl).then((res) => {
      if (cancelled) return;
      setSystemStatus((prev) => ({
        ...prev,
        engineConnected: res.connected,
        graphStatusLabel: res.label,
      }));
    });
    return () => {
      cancelled = true;
    };
  }, [systemStatus.apiBaseUrl, systemStatus.mode]);

  const handleSubmitQuery = useCallback(
    async (rawQuery: string) => {
      const trimmed = rawQuery.trim();
      if (!trimmed || inFlight.current) return;

      inFlight.current = true;
      setPendingQuery(trimmed);
      setPendingError(null);
      setBannerError(null);
      setGraphOpen(false);

      try {
        const report = await runResearchInvestigation(
          trimmed,
          systemStatus.mode === 'api' ? systemStatus.apiBaseUrl : undefined
        );
        setReportsById((prev) => ({ ...prev, [report.id]: report }));
        setExchanges((prev) => [...prev, { id: createId(), query: trimmed, report, createdAt: new Date().toISOString() }]);
      } catch (err) {
        let title: string;
        let message: string;
        if (err instanceof AurixApiError) {
          if (err.kind === 'network') {
            title = 'Backend Connection Failure';
            message = err.message;
          } else if (err.kind === 'validation') {
            title = 'Invalid Research Query (HTTP 422)';
            message = err.message;
          } else if (err.kind === 'llm_unavailable') {
            title = `External Service Unavailable (HTTP ${err.statusCode ?? 503})`;
            message = err.message;
          } else {
            title = `Research Execution Failure (HTTP ${err.statusCode ?? 500})`;
            message = err.message;
          }
        } else {
          title = 'Unexpected Error';
          message =
            err instanceof Error
              ? err.message
              : 'An unexpected error occurred while running the investigation.';
        }
        setPendingError({ id: createId(), query: trimmed, title, message });
      } finally {
        inFlight.current = false;
        setPendingQuery(null);
      }
    },
    [systemStatus.apiBaseUrl, systemStatus.mode]
  );

  const handleNewInvestigation = useCallback(() => {
    setExchanges([]);
    setPendingQuery(null);
    setPendingError(null);
    setBannerError(null);
    setGraphOpen(false);
    setActiveGraph(null);
    setActiveGraphReportId(null);
  }, []);

  const handleExploreKnowledgeGraph = useCallback(
    async (reportId: string) => {
      const exchange = exchanges.find((e) => e.report.id === reportId);
      if (!exchange) return;
      const subgraph = await fetchQuerySubgraph(
        exchange.report,
        systemStatus.mode === 'api' ? systemStatus.apiBaseUrl : undefined
      );
      setActiveGraph(subgraph);
      setActiveGraphReportId(reportId);
      setGraphOpen(true);
    },
    [exchanges, systemStatus.apiBaseUrl, systemStatus.mode]
  );

  const activeGraphExchange = useMemo(
    () => exchanges.find((e) => e.report.id === activeGraphReportId) ?? null,
    [exchanges, activeGraphReportId]
  );

  return (
    <div className="flex min-h-screen flex-col text-[#EDEAE2]">
      <TopNav
        hasActiveReport={exchanges.length > 0}
        systemStatus={systemStatus}
        onNewInvestigation={handleNewInvestigation}
      />

      <main className="min-h-0 flex-1">
        {bannerError && (
          <div className="mx-auto max-w-4xl px-4 pt-6 sm:px-6">
            <div
              role="alert"
              className="rounded-xl border border-red-400/35 bg-red-950/45 px-4 py-3.5 text-[13.5px] text-red-100 space-y-1"
            >
              <div className="font-mono text-[11px] uppercase tracking-wider text-red-300">
                {bannerError.title}
              </div>
              <p className="leading-relaxed text-red-100/90">{bannerError.message}</p>
            </div>
          </div>
        )}

        {exchanges.length === 0 && !pendingQuery && !pendingError ? (
          <LandingWorkspace
            queryInput={queryInput}
            onQueryInputChange={setQueryInput}
            onSubmitQuery={handleSubmitQuery}
          />
        ) : (
          <ConversationWorkspace
            exchanges={exchanges}
            pendingQuery={pendingQuery}
            pendingError={pendingError}
            queryInput={queryInput}
            onQueryInputChange={setQueryInput}
            onSubmitQuery={handleSubmitQuery}
            showInlineClaims={showInlineClaims}
            onToggleInlineClaims={() => setShowInlineClaims((prev) => !prev)}
            onExploreKnowledgeGraph={handleExploreKnowledgeGraph}
            onInspectReference={setActiveReference}
            onNewInvestigation={handleNewInvestigation}
          />
        )}
      </main>

      {graphOpen && activeGraph && activeGraphExchange && (
        <KnowledgeGraphOverlay
          open={graphOpen}
          graph={activeGraph}
          references={activeGraphExchange.report.references}
          onClose={() => setGraphOpen(false)}
          onInspectReference={setActiveReference}
        />
      )}

      <SourcePreviewModal
        reference={activeReference}
        onClose={() => setActiveReference(null)}
      />
    </div>
  );
}