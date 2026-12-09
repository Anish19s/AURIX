import { FormEvent, ReactNode, useMemo, useState } from 'react';
import {
  ArrowRight,
  Check,
  Copy,
  ExternalLink,
  Network,
  Search,
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  EvidenceRecord,
  NarrativeSegment,
  ResearchReference,
  ResearchReport,
} from '../types/aurix';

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

function isAnalyticalCalloutText(node: ReactNode): boolean {
  const text = extractPlainText(node).trim().toLowerCase();
  return (
    text.startsWith('analytical note:') ||
    text.startsWith('strategic takeaway:') ||
    text.startsWith('conclusion:') ||
    text.startsWith('note:') ||
    text.includes('available evidence is insufficient') ||
    text.includes('evidence is insufficient')
  );
}

function extractPlainText(node: ReactNode): string {
  if (typeof node === 'string' || typeof node === 'number') {
    return String(node);
  }
  if (Array.isArray(node)) {
    return node.map(extractPlainText).join('');
  }
  if (node && typeof node === 'object' && 'props' in node) {
    const element = node as { props?: { children?: ReactNode } };
    return extractPlainText(element.props?.children);
  }
  return '';
}

function linkifyReportEvidenceIds(
  markdown: string,
  evidenceById: Record<string, EvidenceRecord>
): string {
  if (!markdown || Object.keys(evidenceById).length === 0) {
    return markdown;
  }

  return markdown.replace(/\[([^\]]+)\]/g, (fullMatch, inner: string) => {
    const tokens = inner
      .split(',')
      .map((part) => part.trim())
      .filter(Boolean);

    if (tokens.length === 0 || !tokens.every((token) => Boolean(evidenceById[token]))) {
      return fullMatch;
    }

    return tokens
      .map((token) => {
        const ev = evidenceById[token];
        const label = ev.citationIndex ? `[${ev.citationIndex}]` : '[EV]';
        return `[${label}](#aurix-cite-${encodeURIComponent(token)})`;
      })
      .join(' ');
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

  const evidenceById = useMemo(
    () =>
      (report.evidenceRecords ?? []).reduce<Record<string, EvidenceRecord>>(
        (acc, ev) => {
          acc[ev.evidenceId] = ev;
          return acc;
        },
        {}
      ),
    [report.evidenceRecords]
  );

  // Build deterministic, cleanly distinguishable Evidence IDs (EV-01, EV-02...) across mock subsections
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

  const formattedRawReport = useMemo(() => {
    if (!report.rawReport) return '';
    return linkifyReportEvidenceIds(report.rawReport, evidenceById);
  }, [report.rawReport, evidenceById]);

  const handleCitationClick = (idx: number, evidenceIds?: string[]) => {
    const ref = referencesByIndex[idx];
    if (!ref) return;

    const matchedEvidence = evidenceIds
      ?.map((id) => evidenceById[id])
      .find((ev) => Boolean(ev?.text));

    if (matchedEvidence) {
      onInspectReference({
        ...ref,
        excerpt: matchedEvidence.text,
      });
      return;
    }

    onInspectReference(ref);
  };

  const handleEvidenceCitationClick = (evidenceId: string) => {
    const ev = evidenceById[evidenceId];
    if (!ev) return;

    if (ev.citationIndex && referencesByIndex[ev.citationIndex]) {
      const ref = referencesByIndex[ev.citationIndex];
      onInspectReference({
        ...ref,
        excerpt: ev.text || ref.excerpt,
      });
      return;
    }

    onInspectReference({
      index: 0,
      id: ev.evidenceId,
      title: ev.section || 'Supporting Evidence Record',
      publisher: ev.sourceTitle || 'AURIX Knowledge Base',
      author: 'Extracted Evidence Passage',
      sourceType: ev.evidenceType || 'Evidence Record',
      publishedAt: formatDate(report.generatedAt),
      url: ev.sourceUrl || '',
      excerpt: ev.text,
      domain: 'Neo4j Corpus',
    });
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
    const bodyLines = report.rawReport
      ? [report.rawReport]
      : [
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
        ];

    const text = [
      `# ${report.title}`,
      `${report.coverageWindow} · ${formatDate(report.generatedAt)}`,
      '',
      ...bodyLines,
      '',
      '## Sources & References',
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

  const findingsGridClass =
    report.keyFindings.length === 2 || report.keyFindings.length === 4
      ? 'grid grid-cols-1 gap-4 md:grid-cols-2'
      : 'grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3';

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

      {/* Intelligence Briefing */}
      <article className="space-y-10">
        {/* Briefing Header */}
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

        {/* 1. Executive Summary */}
        <section
          aria-labelledby="exec-summary-heading"
          className="rounded-lg border border-[#394245] bg-[#202528] overflow-hidden"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#394245] bg-[#1A1E21] px-6 py-3.5 sm:px-7">
            <div className="flex items-center gap-2.5">
              <span className="font-mono text-[11px] text-[#737D80]">01</span>
              <h2
                id="exec-summary-heading"
                className="font-mono text-[11.5px] tracking-[0.14em] text-[#D88A55] uppercase"
              >
                Executive Summary
              </h2>
            </div>
            <span className="font-mono text-[11px] text-[#737D80]">
              Cited facts link to source passages · Highlighted blocks indicate analytical notes
            </span>
          </div>

          <div className="p-6 sm:p-8">
            {report.rawReport ? (
              <div className="space-y-4">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    h1: () => null,
                    h2: ({ children }) => (
                      <h3 className="mt-7 mb-3 first:mt-0 border-b border-[#394245]/75 pb-2 font-display text-[17.5px] font-semibold tracking-tight text-[#E9E7E2]">
                        {children}
                      </h3>
                    ),
                    h3: ({ children }) => (
                      <h4 className="mt-5 mb-2 font-display text-[14.5px] font-semibold tracking-tight text-[#E7A77C]">
                        {children}
                      </h4>
                    ),
                    p: ({ children }) => {
                      if (isAnalyticalCalloutText(children)) {
                        return (
                          <div className="my-4 rounded-r-md border-l-2 border-[#D88A55] bg-[#141719]/70 px-4 py-3 text-[14.5px] leading-[1.72] text-[#E9E7E2]">
                            {children}
                          </div>
                        );
                      }
                      return (
                        <p className="text-[15px] leading-[1.78] text-[#C7CECE] max-w-[74ch]">
                          {children}
                        </p>
                      );
                    },
                    ul: ({ children }) => (
                      <ul className="my-3 space-y-2 pl-5 list-disc marker:text-[#D88A55] text-[14.5px] leading-[1.72] text-[#C7CECE]">
                        {children}
                      </ul>
                    ),
                    ol: ({ children }) => (
                      <ol className="my-3 space-y-2 pl-5 list-decimal marker:text-[#D88A55] marker:font-mono text-[14.5px] leading-[1.72] text-[#C7CECE]">
                        {children}
                      </ol>
                    ),
                    li: ({ children }) => <li className="pl-1">{children}</li>,
                    strong: ({ children }) => (
                      <strong className="font-semibold text-[#E9E7E2]">{children}</strong>
                    ),
                    blockquote: ({ children }) => (
                      <blockquote className="my-4 rounded-md border border-[#A9653D]/50 bg-[#141719]/80 px-4 py-3 text-[14px] leading-relaxed text-[#E9E7E2]">
                        {children}
                      </blockquote>
                    ),
                    hr: () => <hr className="my-6 border-[#394245]" />,
                    table: ({ children }) => (
                      <div className="my-5 overflow-x-auto rounded-lg border border-[#394245]">
                        <table className="w-full border-collapse text-left text-[13.5px]">
                          {children}
                        </table>
                      </div>
                    ),
                    thead: ({ children }) => (
                      <thead className="bg-[#141719] font-mono text-[11.5px] uppercase tracking-wider text-[#A7AFB0]">
                        {children}
                      </thead>
                    ),
                    th: ({ children }) => (
                      <th className="border-b border-[#394245] px-4 py-2.5 font-medium text-[#E9E7E2]">
                        {children}
                      </th>
                    ),
                    td: ({ children }) => (
                      <td className="border-b border-[#394245]/60 px-4 py-2.5 text-[#C7CECE]">
                        {children}
                      </td>
                    ),
                    a: ({ href, children }) => {
                      if (href && href.startsWith('#aurix-cite-')) {
                        const evidenceId = decodeURIComponent(
                          href.slice('#aurix-cite-'.length)
                        );
                        const ev = evidenceById[evidenceId];
                        const sourceTitle = ev?.sourceTitle || 'Inspect supporting evidence';
                        return (
                          <button
                            type="button"
                            onClick={() => handleEvidenceCitationClick(evidenceId)}
                            title={sourceTitle}
                            className="inline-flex items-center justify-center mx-0.5 rounded px-1.5 py-0.2 font-mono text-[11px] font-medium text-[#E7A77C] bg-[#D88A55]/12 border border-[#D88A55]/30 hover:bg-[#D88A55]/25 hover:text-[#E9E7E2] transition-colors align-baseline focus:outline-none focus-visible:ring-1 focus-visible:ring-[#D88A55]"
                          >
                            {children}
                          </button>
                        );
                      }
                      return (
                        <a
                          href={href}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-[#E7A77C] underline decoration-[#D88A55]/45 underline-offset-2 hover:text-[#E9E7E2]"
                        >
                          {children}
                        </a>
                      );
                    },
                  }}
                >
                  {formattedRawReport}
                </ReactMarkdown>
              </div>
            ) : (
              <p className="text-[15.5px] leading-[1.78] text-[#E9E7E2]">
                {renderSegments(report.executiveSummary)}
              </p>
            )}
          </div>
        </section>

        {/* 2. Key Findings */}
        {report.keyFindings.length > 0 && (
          <section
            aria-labelledby="key-findings-heading"
            className="border-t border-[#394245] pt-8"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
              <div className="flex items-center gap-2.5">
                <span className="font-mono text-[11px] text-[#737D80]">02</span>
                <h2
                  id="key-findings-heading"
                  className="font-display text-[18px] font-semibold tracking-tight text-[#E9E7E2]"
                >
                  Key Findings
                </h2>
              </div>
              <span className="font-mono text-[11px] text-[#737D80] tabular-nums">
                {report.keyFindings.length} EVIDENCE-BACKED TAKEAWAYS
              </span>
            </div>

            <div className={findingsGridClass}>
              {report.keyFindings.map((finding, idx) => {
                const hasCitations = finding.citationIndices.some((num) =>
                  Boolean(referencesByIndex[num])
                );
                const fallbackEvidenceId = finding.evidenceIds?.find((id) =>
                  Boolean(evidenceById[id])
                );

                return (
                  <div
                    key={finding.id}
                    className="rounded-lg border border-[#394245] bg-[#202528]/85 p-5 flex flex-col justify-between gap-4"
                  >
                    <div>
                      <div className="font-mono text-[11px] tracking-wider text-[#D88A55] tabular-nums">
                        KF-{String(idx + 1).padStart(2, '0')}
                      </div>
                      <h3 className="mt-2 font-display text-[15px] font-semibold text-[#E9E7E2] leading-snug">
                        {finding.title}
                      </h3>
                      <p className="mt-2.5 text-[13.5px] leading-relaxed text-[#A7AFB0]">
                        {finding.detail}
                      </p>
                    </div>

                    {(hasCitations || fallbackEvidenceId) && (
                      <div className="pt-3 border-t border-[#394245]/80 flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[11px] text-[#737D80] mr-0.5">
                          Sources:
                        </span>
                        {hasCitations ? (
                          finding.citationIndices.map((num) => {
                            const ref = referencesByIndex[num];
                            if (!ref) return null;
                            return (
                              <button
                                key={num}
                                type="button"
                                onClick={() =>
                                  handleCitationClick(num, finding.evidenceIds)
                                }
                                title={ref.title}
                                className="inline-flex items-center rounded border border-[#D88A55]/30 bg-[#141719] px-1.5 py-0.5 font-mono text-[11px] text-[#E7A77C] hover:border-[#D88A55] hover:bg-[#30383B] transition-colors"
                              >
                                [{num}]
                              </button>
                            );
                          })
                        ) : (
                          <button
                            type="button"
                            onClick={() =>
                              fallbackEvidenceId &&
                              handleEvidenceCitationClick(fallbackEvidenceId)
                            }
                            className="inline-flex items-center rounded border border-[#394245] bg-[#141719] px-2 py-0.5 font-mono text-[11px] text-[#E7A77C] hover:border-[#D88A55] hover:bg-[#30383B] transition-colors"
                          >
                            View Evidence Passage
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* Structured Analytical Subsections (present only in structured preview reports) */}
        {report.sections.length > 0 && (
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
        )}

        {/* 3. Sources & References */}
        {report.references.length > 0 && (
          <section
            id="references-section"
            aria-labelledby="references-heading"
            className="border-t border-[#394245] pt-8"
          >
            <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
              <div className="flex items-center gap-2.5">
                <span className="font-mono text-[11px] text-[#737D80]">03</span>
                <h2
                  id="references-heading"
                  className="font-display text-[18px] font-semibold tracking-tight text-[#E9E7E2]"
                >
                  Sources &amp; References
                </h2>
              </div>
              <span className="font-mono text-[11px] text-[#737D80] tabular-nums">
                {report.references.length} CITED DOCUMENTS
              </span>
            </div>

            <ol className="divide-y divide-[#394245] rounded-lg border border-[#394245] bg-[#202528]/75">
              {report.references.map((ref) => (
                <li
                  key={ref.id}
                  id={`ref-${ref.index}`}
                  className="px-4 py-4 sm:px-5 hover:bg-[#30383B]/35 transition-colors"
                >
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
                    <div className="flex items-start gap-3 min-w-0">
                      <span className="font-mono text-[12px] font-semibold text-[#D88A55] tabular-nums mt-0.5 shrink-0">
                        [{ref.index}]
                      </span>
                      <div className="min-w-0 space-y-1">
                        <button
                          type="button"
                          onClick={() => onInspectReference(ref)}
                          className="text-left text-[14px] font-medium text-[#E9E7E2] hover:text-[#E7A77C] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#D88A55] rounded"
                        >
                          {ref.title}
                        </button>
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] font-mono text-[#737D80] tabular-nums">
                          <span className="text-[#A7AFB0]">{ref.publisher}</span>
                          <span aria-hidden="true">·</span>
                          <span>{ref.publishedAt}</span>
                          <span aria-hidden="true">·</span>
                          <span>{ref.sourceType}</span>
                        </div>
                        {ref.url && (
                          <div className="pt-0.5">
                            <a
                              href={ref.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1.5 font-mono text-[11.5px] text-[#E7A77C] hover:underline break-all"
                            >
                              <span className="truncate max-w-[460px]">{ref.url}</span>
                              <ExternalLink className="h-3 w-3 shrink-0" />
                            </a>
                          </div>
                        )}
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => onInspectReference(ref)}
                      className="self-start shrink-0 rounded border border-[#394245] bg-[#141719] px-2.5 py-1 font-mono text-[11px] text-[#A7AFB0] hover:border-[#D88A55] hover:text-[#E9E7E2] transition-colors whitespace-nowrap"
                    >
                      Inspect Source
                    </button>
                  </div>
                </li>
              ))}
            </ol>
          </section>
        )}

        {/* 4. Knowledge Graph */}
        <section
          aria-labelledby="knowledge-graph-heading"
          className="border-t border-[#394245] pt-8"
        >
          <div className="flex items-center gap-2.5 mb-4">
            <span className="font-mono text-[11px] text-[#737D80]">04</span>
            <h2
              id="knowledge-graph-heading"
              className="font-display text-[18px] font-semibold tracking-tight text-[#E9E7E2]"
            >
              Knowledge Graph
            </h2>
          </div>

          <div className="rounded-lg border border-[#394245] bg-[#202528] p-6 sm:p-7">
            <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="max-w-xl">
                <div className="font-mono text-[11px] tracking-[0.14em] text-[#D88A55] uppercase">
                  Connected Signal Network
                </div>
                <h3 className="mt-1.5 font-display text-[18px] font-semibold text-[#E9E7E2]">
                  Explore the entities and relationships behind this investigation
                </h3>
                <p className="mt-1.5 text-[13.5px] leading-relaxed text-[#A7AFB0]">
                  Inspect{' '}
                  <span className="font-mono text-[#E9E7E2] tabular-nums">
                    {report.knowledgeGraph.nodes.length}
                  </span>{' '}
                  entities and{' '}
                  <span className="font-mono text-[#E9E7E2] tabular-nums">
                    {report.knowledgeGraph.edges.length}
                  </span>{' '}
                  evidence-backed connections in the interactive Neo4j graph.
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
          </div>
        </section>
      </article>
    </div>
  );
}
