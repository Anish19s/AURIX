import { FormEvent, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  Copy,
  ExternalLink,
  Network,
  Search,
} from 'lucide-react';
import {
  GraphNode,
  NarrativeSegment,
  ResearchReference,
  ResearchReport,
} from '../types/aurix';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface ResearchBriefingProps {
  report: ResearchReport;
  queryInput: string;
  onQueryInputChange: (value: string) => void;
  onSubmitQuery: (query: string) => void;
  showInlineClaims: boolean;
  onExploreKnowledgeGraph: () => void;
  onInspectReference: (reference: ResearchReference) => void;
}

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function ResearchBriefing({
  report,
  queryInput,
  onQueryInputChange,
  onSubmitQuery,
  showInlineClaims,
  onExploreKnowledgeGraph,
  onInspectReference,
}: ResearchBriefingProps) {
  const [copied, setCopied] = useState(false);

  const referencesByIndex = useMemo(
    () =>
      report.references.reduce<Record<number, ResearchReference>>((acc, ref) => {
        acc[ref.index] = ref;
        return acc;
      }, {}),
    [report.references]
  );

  const nodesById = useMemo(
    () =>
      report.knowledgeGraph.nodes.reduce<Record<string, GraphNode>>((acc, n) => {
        acc[n.id] = n;
        return acc;
      }, {}),
    [report.knowledgeGraph.nodes]
  );

  // Build deterministic, cleanly distinguishable Evidence IDs (EV-01, EV-02...) across subsections
  const evidenceCodeById = useMemo(() => {
    const map: Record<string, string> = {};
    let counter = 1;
    for (const sec of report.sections) {
      for (const sub of sec.subsections) {
        for (const cl of sub.claims) {
          map[cl.id] = `EV-${String(counter).padStart(2, '0')}`;
          counter += 1;
        }
      }
    }
    return map;
  }, [report.sections]);

  const handleCitationClick = (idx: number) => {
    const ref = referencesByIndex[idx];
    if (ref) {
      onInspectReference(ref);
    }
  };

  const renderSegments = (segments: NarrativeSegment[]) =>
    segments.map((seg, i) => (
      <span key={i}>
        {seg.text}
        {seg.citations && seg.citations.length > 0 && (
          <span className="inline-flex items-baseline gap-0.5 ml-1">
            {seg.citations.map((num) => (
              <button
                key={num}
                type="button"
                onClick={() => handleCitationClick(num)}
                title={referencesByIndex[num]?.title ?? `Source [${num}]`}
                className="inline-flex items-center justify-center rounded px-1 py-0.2 font-mono text-[11px] font-medium text-[#E7A77C] bg-[#D88A55]/12 border border-[#D88A55]/25 hover:bg-[#D88A55]/25 hover:text-[#E9E7E2] transition-colors align-baseline focus:outline-none focus-visible:ring-1 focus-visible:ring-[#D88A55]"
              >
                [{num}]
              </button>
            ))}
          </span>
        )}
      </span>
    ));

  const handleCopyMarkdown = async () => {
    const text = [
      `# ${report.title}`,
      `${report.coverageWindow} · ${formatDate(report.generatedAt)}`,
      '',
      '## Executive Summary',
      report.executiveSummary.map((s) => s.text).join(''),
      '',
      '## Key Findings',
      ...report.keyFindings.map((k, idx) => `${idx + 1}. **${k.title}**: ${k.detail}`),
      '',
      ...report.sections.flatMap((sec) => [
        `## ${sec.number}. ${sec.title}`,
        ...sec.subsections.flatMap((sub) => [
          `### ${sub.title}`,
          ...sub.paragraphs.map((p) => p.map((seg) => seg.text).join('')),
          '',
        ]),
      ]),
      '## References',
      ...report.references.map(
        (r) => `[${r.index}] ${r.title} — ${r.publisher} (${r.publishedAt}) ${r.url}`
      ),
    ].join('\n');

    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard blocked in restricted context
    }
  };

  const handleFollowUpSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!queryInput.trim()) return;
    onSubmitQuery(queryInput);
  };

  return (
    <div className="mx-auto max-w-4xl px-4 py-6 sm:px-6 sm:py-9 space-y-8">
      {/* Compact Follow-up Query Bar */}
      <form
        onSubmit={handleFollowUpSubmit}
        className="flex items-center gap-2 rounded-lg border border-[#394245] bg-[#202528] px-3.5 py-2 transition-colors focus-within:border-[#D88A55]"
      >
        <Search className="h-4 w-4 text-[#737D80] shrink-0" />
        <label htmlFor="briefing-query-bar" className="sr-only">
          Start another investigation
        </label>
        <input
          id="briefing-query-bar"
          type="text"
          value={queryInput}
          onChange={(e) => onQueryInputChange(e.target.value)}
          placeholder="Investigate another signal, entity, or relationship…"
          className="flex-1 min-w-0 bg-transparent py-1 text-[13.5px] text-[#E9E7E2] placeholder:text-[#737D80] focus:outline-none"
        />
        <button
          type="submit"
          disabled={!queryInput.trim()}
          className="inline-flex items-center gap-1.5 rounded-md border border-[#D88A55] bg-[#30383B] px-3.5 py-1.5 text-[12.5px] font-medium text-[#E7A77C] hover:bg-[#D88A55] hover:text-[#141719] disabled:opacity-40 disabled:border-[#394245] disabled:text-[#737D80] transition-colors whitespace-nowrap shrink-0"
        >
          <span>Investigate</span>
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </form>

      {/* Structured Intelligence Briefing */}
      <article className="space-y-9">
        {/* Report Header */}
        <header className="border-b border-[#394245] pb-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] font-mono text-[#A7AFB0] tabular-nums">
              <span className="text-[#D88A55] uppercase">{report.coverageWindow}</span>
              <span aria-hidden="true" className="text-[#737D80]">·</span>
              <span>{formatDate(report.generatedAt)}</span>
              <span aria-hidden="true" className="text-[#737D80]">·</span>
              <span>{report.references.length} Sources</span>
              <span aria-hidden="true" className="text-[#737D80]">·</span>
              <span>{report.knowledgeGraph.nodes.length} Entities</span>
            </div>

            <button
              type="button"
              onClick={handleCopyMarkdown}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#394245] bg-[#202528] px-3 py-1.5 text-[12px] font-medium text-[#E9E7E2] hover:border-[#737D80] hover:bg-[#30383B] transition-colors whitespace-nowrap shrink-0"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-[#D88A55]" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 text-[#A7AFB0]" />
                  <span>Copy Briefing</span>
                </>
              )}
            </button>
          </div>

          <h1 className="mt-3.5 font-display text-2xl sm:text-[32px] font-semibold tracking-tight leading-[1.18] text-[#E9E7E2] text-balance">
            {report.title}
          </h1>
          <p className="mt-2.5 text-[15px] leading-relaxed text-[#A7AFB0] max-w-3xl">
            {report.subtitle}
          </p>
        </header>

        {/* 01. Executive Summary */}
        <section
          aria-labelledby="exec-summary-heading"
          className="rounded-lg border border-[#394245] bg-[#202528] p-6 sm:p-7"
        >
          {!report.rawReport && (
            <h2
              id="exec-summary-heading"
              className="font-mono text-[11.5px] tracking-[0.14em] text-[#D88A55] uppercase"
            >
              Executive Summary
            </h2>
          )}
          {report.rawReport ? (
          <div className="mt-5 prose prose-invert max-w-none
            prose-headings:font-display prose-headings:text-[#E9E7E2]
            prose-h2:text-xl prose-h3:text-lg
            prose-p:text-[15px] prose-p:leading-[1.8] prose-p:text-[#C7CECE]
            prose-li:text-[#C7CECE]
            prose-strong:text-[#E9E7E2]
            prose-a:text-[#D88A55]
            prose-hr:border-[#394245]
            prose-th:text-[#E9E7E2] prose-td:text-[#C7CECE]">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                h1: () => null,
              }}
            >
              {report.rawReport}
            </ReactMarkdown>
          </div>
        ) : (
          <p className="mt-3 text-[15.5px] leading-[1.75] text-[#E9E7E2]">
            {renderSegments(report.executiveSummary)}
          </p>
        )}
        </section>
        
        {!report.rawReport && (
          <>
          {/* 02. Key Findings */}
          <section aria-labelledby="key-findings-heading">
          <h2
            id="key-findings-heading"
            className="font-display text-[15px] font-semibold text-[#E9E7E2] mb-3.5"
          >
            Key Findings
          </h2>
          <div className="grid grid-cols-1 gap-3.5 md:grid-cols-3">
            {report.keyFindings.map((finding, idx) => (
              <div
                key={finding.id}
                className="rounded-lg border border-[#394245] bg-[#202528]/80 p-4 flex flex-col justify-between"
              >
                <div>
                  <div className="font-mono text-[11px] text-[#D88A55] tabular-nums">
                    KF-{String(idx + 1).padStart(2, '0')}
                  </div>
                  <h3 className="mt-1.5 font-display text-[14.5px] font-semibold text-[#E9E7E2] leading-snug">
                    {finding.title}
                  </h3>
                  <p className="mt-2 text-[13px] leading-relaxed text-[#A7AFB0]">
                    {finding.detail}
                  </p>
                </div>

                {finding.citationIndices.length > 0 && (
                  <div className="mt-3 pt-2.5 border-t border-[#394245] flex items-center gap-1.5">
                    <span className="font-mono text-[11px] text-[#737D80]">REF:</span>
                    {finding.citationIndices.map((num) => (
                      <button
                        key={num}
                        type="button"
                        onClick={() => handleCitationClick(num)}
                        className="font-mono text-[11px] text-[#E7A77C] hover:underline"
                      >
                        [{num}]
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>
          </>
        )}
        {/* 03. Analytical Sections & Supporting Evidence */}
        <div className="space-y-10">
          {report.sections.map((section) => (
            <section
              key={section.id}
              className="border-t border-[#394245] pt-8 space-y-6"
            >
              <div className="flex items-baseline gap-3">
                <span className="font-mono text-[13px] text-[#D88A55] tabular-nums shrink-0">
                  {section.number}.
                </span>
                <h2 className="font-display text-[19px] sm:text-[21px] font-semibold tracking-tight text-[#E9E7E2]">
                  {section.title}
                </h2>
              </div>

              {section.highlightedFinding && (
                <div className="rounded-lg border border-[#A9653D]/60 bg-[#202528] px-5 py-4">
                  <div className="font-mono text-[11px] tracking-[0.12em] text-[#E7A77C] uppercase">
                    {section.highlightedFinding.label}
                  </div>
                  <p className="mt-1.5 text-[14px] leading-relaxed text-[#E9E7E2]">
                    {section.highlightedFinding.text}
                    {section.highlightedFinding.citations?.map((num) => (
                      <button
                        key={num}
                        type="button"
                        onClick={() => handleCitationClick(num)}
                        className="ml-1.5 inline-flex items-center rounded px-1 font-mono text-[11px] font-medium text-[#E7A77C] bg-[#D88A55]/15 border border-[#D88A55]/30 hover:bg-[#D88A55]/30"
                      >
                        [{num}]
                      </button>
                    ))}
                  </p>
                </div>
              )}

              <div className="space-y-7">
                {section.subsections.map((sub) => (
                  <div key={sub.id} className="space-y-3.5">
                    <h3 className="font-display text-[15.5px] font-semibold text-[#E9E7E2]">
                      {sub.title}
                    </h3>

                    {sub.paragraphs.map((para, pIdx) => (
                      <p
                        key={pIdx}
                        className="text-[15px] leading-[1.75] text-[#A7AFB0] max-w-[74ch]"
                      >
                        {renderSegments(para)}
                      </p>
                    ))}

                    {showInlineClaims && sub.claims.length > 0 && (
                      <div className="mt-4 space-y-2">
                        <div className="font-mono text-[11px] tracking-wider text-[#737D80] uppercase">
                          Supporting Evidence
                        </div>
                        <div className="rounded-lg border border-[#394245] bg-[#191D20] divide-y divide-[#394245]">
                          {sub.claims.map((item) => {
                            const evCode = evidenceCodeById[item.id] ?? 'EV-00';
                            return (
                              <div key={item.id} className="px-4 py-3 space-y-1.5">
                                <div className="flex items-start justify-between gap-3">
                                  <div className="flex items-baseline gap-2.5">
                                    <span className="font-mono text-[11px] font-medium text-[#D88A55] shrink-0">
                                      {evCode}
                                    </span>
                                    <p className="text-[13.5px] font-medium text-[#E9E7E2]">
                                      {item.claim}
                                    </p>
                                  </div>
                                  <div className="flex items-center gap-1 shrink-0">
                                    {item.citationIndices.map((num) => (
                                      <button
                                        key={num}
                                        type="button"
                                        onClick={() => handleCitationClick(num)}
                                        className="rounded border border-[#394245] bg-[#202528] px-1.5 py-0.5 font-mono text-[11px] text-[#E7A77C] hover:border-[#D88A55]"
                                      >
                                        [{num}]
                                      </button>
                                    ))}
                                  </div>
                                </div>
                                <p className="pl-12 text-[12.5px] leading-relaxed text-[#A7AFB0]">
                                  {item.evidence}
                                </p>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          ))}
        </div>

        {!report.rawReport && (
        <>
          {/* 04. Company and Technology Relationships */}
          <section
          aria-labelledby="relationships-heading"
          className="border-t border-[#394245] pt-8"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <h2
              id="relationships-heading"
              className="font-display text-[17px] font-semibold text-[#E9E7E2]"
            >
              Company &amp; Technology Relationships
            </h2>
            <span className="font-mono text-[11.5px] text-[#737D80] tabular-nums">
              {report.knowledgeGraph.edges.length} VERIFIED LINKS
            </span>
          </div>

          <div className="rounded-lg border border-[#394245] bg-[#202528]/70 divide-y divide-[#394245]">
            {report.knowledgeGraph.edges.slice(0, 6).map((edge) => {
              const srcLabel = nodesById[edge.source]?.label ?? edge.source;
              const tgtLabel = nodesById[edge.target]?.label ?? edge.target;
              const firstClaim = edge.claims[0];
              return (
                <div
                  key={edge.id}
                  className="px-4 py-3.5 flex flex-col gap-1.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2 text-[13.5px]">
                      <span className="font-medium text-[#E9E7E2]">{srcLabel}</span>
                      <span className="font-mono text-[11px] text-[#D88A55] border border-[#394245] bg-[#141719] px-1.5 py-0.5 rounded">
                        {edge.relationship}
                      </span>
                      <span className="font-medium text-[#E9E7E2]">{tgtLabel}</span>
                    </div>
                    <p className="mt-1 text-[12.5px] text-[#A7AFB0]">
                      {edge.summary}
                    </p>
                  </div>

                  {firstClaim && (
                    <button
                      type="button"
                      onClick={() => handleCitationClick(firstClaim.citationIndex)}
                      className="self-start sm:self-center font-mono text-[11px] text-[#E7A77C] hover:underline whitespace-nowrap shrink-0"
                    >
                      Source [{firstClaim.citationIndex}]
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </section>
          </>
        )}
        {/* 05. Research Gaps & Unresolved Questions */}
        {report.researchGaps.length > 0 && (
          <section
            aria-labelledby="research-gaps-heading"
            className="border-t border-[#394245] pt-8"
          >
            <div className="flex items-center gap-2 mb-3.5">
              <AlertTriangle className="h-4 w-4 text-[#D88A55]" />
              <h2
                id="research-gaps-heading"
                className="font-display text-[17px] font-semibold text-[#E9E7E2]"
              >
                Research Gaps &amp; Unresolved Questions
              </h2>
            </div>

            <div className="space-y-2.5">
              {report.researchGaps.map((gap, idx) => (
                <div
                  key={gap.id}
                  className="rounded-lg border border-[#394245] bg-[#202528]/60 px-4 py-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="font-mono text-[11px] text-[#A9653D]">
                        GAP-{String(idx + 1).padStart(2, '0')}
                      </span>
                      <span className="font-display text-[13.5px] font-semibold text-[#E9E7E2]">
                        {gap.topic}
                      </span>
                    </div>
                    <span className="font-mono text-[11px] text-[#A7AFB0]">
                      Required: {gap.missingEvidenceType}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-[#A7AFB0]">
                    {gap.detail}
                  </p>
                </div>
              ))}
            </div>
          </section>
        )}

        {!report.rawReport && (
        <>
        {/* 06. References & Citations */}
        <section
          id="references-section"
          aria-labelledby="references-heading"
          className="border-t border-[#394245] pt-8"
        >
          <h2
            id="references-heading"
            className="font-display text-[17px] font-semibold text-[#E9E7E2] mb-4"
          >
            References &amp; Citations
          </h2>

          <ol className="divide-y divide-[#394245] rounded-lg border border-[#394245] bg-[#202528]/70">
            {report.references.map((ref) => (
              <li key={ref.id} id={`ref-${ref.index}`}>
                <button
                  type="button"
                  onClick={() => onInspectReference(ref)}
                  className="group flex w-full items-start justify-between gap-4 px-4 py-3.5 text-left hover:bg-[#30383B]/50 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#D88A55]"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <span className="font-mono text-[12px] font-semibold text-[#D88A55] tabular-nums mt-0.5 shrink-0">
                      [{ref.index}]
                    </span>
                    <div className="min-w-0">
                      <div className="text-[13.5px] font-medium text-[#E9E7E2] group-hover:text-white">
                        {ref.title}
                      </div>
                      <div className="mt-1 text-[12px] font-mono text-[#737D80] tabular-nums">
                        {ref.publisher} · {ref.sourceType} · {ref.publishedAt}
                      </div>
                    </div>
                  </div>
                  <ExternalLink className="h-3.5 w-3.5 shrink-0 text-[#737D80] group-hover:text-[#D88A55] mt-1" />
                </button>
              </li>
            ))}
          </ol>
        </section>
          </>
        )}
        {!report.rawReport && (
        <>
        {/* Explore Knowledge Graph Action Below Completed Briefing */}
        <section
          aria-label="Explore connected knowledge graph"
          className="rounded-lg border border-[#394245] bg-[#202528] p-6 sm:p-7"
        >
          <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="max-w-xl">
              <div className="font-mono text-[11px] tracking-[0.14em] text-[#D88A55] uppercase">
                Connected Signal Network
              </div>
              <h2 className="mt-1.5 font-display text-[18px] font-semibold text-[#E9E7E2]">
                Explore the entities and relationships behind this investigation
              </h2>
              <p className="mt-1 text-[13.5px] text-[#A7AFB0]">
                Inspect{' '}
                <span className="font-mono text-[#E9E7E2] tabular-nums">
                  {report.knowledgeGraph.nodes.length}
                </span>{' '}
                nodes and{' '}
                <span className="font-mono text-[#E9E7E2] tabular-nums">
                  {report.knowledgeGraph.edges.length}
                </span>{' '}
                evidence-backed connections in the interactive graph.
              </p>
            </div>

            <button
              type="button"
              onClick={onExploreKnowledgeGraph}
              className="inline-flex items-center justify-center gap-2 rounded-md border border-[#D88A55] bg-[#30383B] px-5 py-3 text-[13.5px] font-medium text-[#E7A77C] hover:bg-[#D88A55] hover:text-[#141719] transition-colors duration-150 whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#E7A77C]"
            >
              <Network className="h-4 w-4" />
              <span>Explore Knowledge Graph</span>
            </button>
          </div>
        </section>
         </>
        )}
      </article>
    </div>
  );
}
