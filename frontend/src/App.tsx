import { useCallback, useMemo, useState } from 'react';
import { HistoryDrawer } from './components/HistoryDrawer';
import { KnowledgeGraphOverlay } from './components/KnowledgeGraphOverlay';
import { LandingWorkspace } from './components/LandingWorkspace';
import { ResearchBriefing } from './components/ResearchBriefing';
import { SourcePreviewModal } from './components/SourcePreviewModal';
import { SynthesisLoader } from './components/SynthesisLoader';
import { TopNav } from './components/TopNav';
import { PRESET_REPORTS } from './data/mockIntelligence';
import {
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

export default function App() {
  const [systemStatus, setSystemStatus] = useState(getInitialSystemStatus);
  const [queryInput, setQueryInput] = useState('');
  const [submittedQuery, setSubmittedQuery] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Store generated reports in memory keyed by report.id so history clicks restore instantly
  const [reportsById, setReportsById] = useState<Record<string, ResearchReport>>(() => {
    const initial: Record<string, ResearchReport> = {};
    for (const report of Object.values(PRESET_REPORTS)) {
      initial[report.id] = report;
    }
    return initial;
  });

  const [historyIds, setHistoryIds] = useState<string[]>(() =>
    Object.values(PRESET_REPORTS)
      .slice(0, 3)
      .map((r) => r.id)
  );

  const [activeReportId, setActiveReportId] = useState<string | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [showInlineClaims, setShowInlineClaims] = useState(true);

  // Contextual Knowledge Graph overlay state
  const [graphOpen, setGraphOpen] = useState(false);
  const [activeGraph, setActiveGraph] = useState<QueryKnowledgeGraph | null>(null);

  // Source citation modal state
  const [activeReference, setActiveReference] = useState<ResearchReference | null>(null);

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
      } catch {
        setError(
          'Unable to reach the research synthesis service. Verify your FastAPI endpoint in Settings or try again.'
        );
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
    setSystemStatus((prev) => ({
      ...prev,
      apiBaseUrl: url || prev.apiBaseUrl,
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
              className="rounded-xl border border-red-400/30 bg-red-950/40 px-4 py-3 text-[13.5px] text-red-200"
            >
              {error}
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
