import { useCallback, useEffect, useMemo, useState } from 'react';
import { HistoryDrawer } from './components/HistoryDrawer';
import { KnowledgeGraphOverlay } from './components/KnowledgeGraphOverlay';
import { LandingWorkspace } from './components/LandingWorkspace';
import { ResearchBriefing } from './components/ResearchBriefing';
import { SourcePreviewModal } from './components/SourcePreviewModal';
import { SynthesisLoader } from './components/SynthesisLoader';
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
  QueryKnowledgeGraph,
  ResearchHistoryItem,
  ResearchReference,
  ResearchReport,
} from './types/aurix';

interface ErrorBannerState {
  title: string;
  message: string;
}

export default function App() {
  const [systemStatus, setSystemStatus] = useState(getInitialSystemStatus);
  const [queryInput, setQueryInput] = useState('');
  const [submittedQuery, setSubmittedQuery] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<ErrorBannerState | null>(null);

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

  const [historyIds, setHistoryIds] = useState<string[]>(() => {
    if (getInitialSystemStatus().mode !== 'mock') {
      return [];
    }
    return Object.values(PRESET_REPORTS)
      .slice(0, 3)
      .map((r) => r.id);
  });

  const [activeReportId, setActiveReportId] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [showInlineClaims, setShowInlineClaims] = useState(true);

  // Contextual Knowledge Graph overlay state
  const [graphOpen, setGraphOpen] = useState(false);
  const [activeGraph, setActiveGraph] = useState<QueryKnowledgeGraph | null>(null);

  // Source citation modal state
  const [activeReference, setActiveReference] = useState<ResearchReference | null>(null);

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

  const activeReport = activeReportId ? reportsById[activeReportId] ?? null : null;

  const historyItems: ResearchHistoryItem[] = useMemo(
    () =>
      historyIds
        .map((id) => reportsById[id])
        .filter((r): r is ResearchReport => Boolean(r))
        .map((r) => ({
          id: r.id,
          query: r.query,
          title: r.title,
          generatedAt: r.generatedAt,
          citationCount: r.references.length,
          entityCount: r.knowledgeGraph.nodes.length,
        })),
    [historyIds, reportsById]
  );

  const handleSubmitQuery = useCallback(
    async (query: string) => {
      const trimmed = query.trim();
      if (!trimmed || isLoading) return;

      setSubmittedQuery(trimmed);
      setIsLoading(true);
      setError(null);
      setGraphOpen(false);

      try {
        const report = await runResearchInvestigation(
          trimmed,
          systemStatus.mode === 'api' ? systemStatus.apiBaseUrl : undefined
        );
        setReportsById((prev) => ({ ...prev, [report.id]: report }));
        setHistoryIds((prev) => [
          report.id,
          ...prev.filter((existingId) => existingId !== report.id),
        ]);
        setActiveReportId(report.id);
        setQueryInput('');
      } catch (err) {
        if (err instanceof AurixApiError) {
          if (err.kind === 'network') {
            setError({
              title: 'Backend Connection Failure',
              message: err.message,
            });
          } else if (err.kind === 'validation') {
            setError({
              title: 'Invalid Research Query (HTTP 422)',
              message: err.message,
            });
          } else if (err.kind === 'llm_unavailable') {
            setError({
              title: `External Service Unavailable (HTTP ${err.statusCode ?? 503})`,
              message: err.message,
            });
          } else {
            setError({
              title: `Research Execution Failure (HTTP ${err.statusCode ?? 500})`,
              message: err.message,
            });
          }
        } else {
          setError({
            title: 'Unexpected Error',
            message:
              err instanceof Error
                ? err.message
                : 'An unexpected error occurred while running the investigation.',
          });
        }
      } finally {
        setIsLoading(false);
      }
    },
    [isLoading, systemStatus.apiBaseUrl, systemStatus.mode]
  );

  const handleNewInvestigation = useCallback(() => {
    setActiveReportId(null);
    setError(null);
    setGraphOpen(false);
  }, []);

  const handleSelectHistoryItem = useCallback((reportId: string) => {
    setActiveReportId(reportId);
    setError(null);
    setGraphOpen(false);
  }, []);

  const handleClearHistory = useCallback(() => {
    setHistoryIds([]);
  }, []);

  const handleExploreKnowledgeGraph = useCallback(async () => {
    if (!activeReport) return;
    const subgraph = await fetchQuerySubgraph(
      activeReport,
      systemStatus.mode === 'api' ? systemStatus.apiBaseUrl : undefined
    );
    setActiveGraph(subgraph);
    setGraphOpen(true);
  }, [activeReport, systemStatus.apiBaseUrl, systemStatus.mode]);

  const handleUpdateApiUrl = useCallback((url: string) => {
    const cleanUrl = url.trim();
    if (!cleanUrl) return;
    setSystemStatus((prev) => ({
      ...prev,
      mode: 'api',
      apiBaseUrl: cleanUrl,
      graphStatusLabel: 'Connecting to FastAPI + Neo4j…',
    }));
  }, []);

  return (
    <div className="min-h-screen flex flex-col text-[#E9E7E2]">
      <TopNav
        hasActiveReport={Boolean(activeReport) && !isLoading}
        historyCount={historyItems.length}
        systemStatus={systemStatus}
        showInlineClaims={showInlineClaims}
        onToggleInlineClaims={() => setShowInlineClaims((prev) => !prev)}
        onNewInvestigation={handleNewInvestigation}
        onOpenHistory={() => setHistoryOpen(true)}
        onUpdateApiUrl={handleUpdateApiUrl}
      />

      <main className="flex-1">
        {error && (
          <div className="mx-auto max-w-4xl px-4 pt-6 sm:px-6">
            <div
              role="alert"
              className="rounded-xl border border-red-400/35 bg-red-950/45 px-4 py-3.5 text-[13.5px] text-red-100 space-y-1"
            >
              <div className="font-mono text-[11px] uppercase tracking-wider text-red-300">
                {error.title}
              </div>
              <p className="leading-relaxed text-red-100/90">{error.message}</p>
            </div>
          </div>
        )}

        {isLoading ? (
          <SynthesisLoader query={submittedQuery} />
        ) : activeReport ? (
          <ResearchBriefing
            report={activeReport}
            queryInput={queryInput}
            onQueryInputChange={setQueryInput}
            onSubmitQuery={handleSubmitQuery}
            showInlineClaims={showInlineClaims}
            onExploreKnowledgeGraph={handleExploreKnowledgeGraph}
            onInspectReference={setActiveReference}
          />
        ) : (
          <LandingWorkspace
            queryInput={queryInput}
            onQueryInputChange={setQueryInput}
            onSubmitQuery={handleSubmitQuery}
            recentHistory={historyItems}
            onSelectHistoryItem={handleSelectHistoryItem}
            mode={systemStatus.mode}
          />
        )}
      </main>

      <HistoryDrawer
        open={historyOpen}
        items={historyItems}
        activeReportId={activeReportId}
        onClose={() => setHistoryOpen(false)}
        onSelectHistoryItem={handleSelectHistoryItem}
        onClearHistory={handleClearHistory}
      />

      {activeGraph && activeReport && (
        <KnowledgeGraphOverlay
          open={graphOpen}
          graph={activeGraph}
          references={activeReport.references}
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
