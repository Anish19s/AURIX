import { parseCitationSegments, stripUrls, stripTrailingReferencesSection } from '../lib/citationSegments';

import React, { FormEvent, ReactNode, useCallback, useMemo, useState } from 'react';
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
  embedded?: boolean;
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

/**
 * Recursively walk React children and render citation tokens (`[N]`, evidence
 * ids such as `tavily_<hash>`/`[evidence_001]`, bare URLs) as clickable
 * numbered references, preserving markdown structure.
 */
function renderRichChildren(
  children: React.ReactNode,
  refsByIndex: Record<number, ResearchReference>,
  evidenceByCitationIndex: (ev: EvidenceRecord) => number | null,
  evidenceById: Record<string, EvidenceRecord>,
  onInspectReference: (ref: ResearchReference, excerpt?: string) => void,
): React.ReactNode {
  const citationButton = (num: number, excerpt?: string) => {
    const ref = refsByIndex[num];
    if (!ref) return `[${num}]`;
    return (
      <button
        key={`cite-${num}-${Math.random().toString(36).slice(2, 8)}`}
        type="button"
        onClick={() => onInspectReference(ref, excerpt)}
        title={ref.title ?? `Source [${num}]`}
        className="inline-flex items-center justify-center rounded px-1 py-0.2 font-mono text-[11px] font-medium text-[#8FE9DC] bg-[#3FBFA8]/12 border border-[#3FBFA8]/25 hover:bg-[#3FBFA8]/30 hover:text-[#EDEAE2] transition-colors align-baseline focus:outline-none focus-visible:ring-1 focus-visible:ring-[#3FBFA8]"
      >
        [{num}]
      </button>
    );
  };

  const walk = (node: React.ReactNode): React.ReactNode => {
    if (node == null || typeof node === "boolean") return node;
    if (typeof node === "string") {
      const segments = parseCitationSegments(node);
      if (!segments.some((s) => s.kind === "citation")) {
        return stripUrls(node);
      }
      return segments.map((seg, i) => {
        if (seg.kind === "text") return stripUrls(seg.value);
        if (seg.number != null) return citationButton(seg.number);
        const ev = evidenceById[seg.raw.replace(/^\[|\]$/g, "")];
        if (ev) {
          const num = evidenceByCitationIndex(ev);
          if (num) return citationButton(num, ev.text);
        }
        // Unresolvable internal citation identifiers must never be rendered
        // as raw text in user-facing output. Strip them silently.
        return null;
      });
    }
    if (Array.isArray(node)) return <>{node.map((n, i) => <span key={i}>{walk(n)}</span>)}</>;
    if (React.isValidElement(node)) {
      const el = node as React.ReactElement<{ children?: React.ReactNode }>;
      const rich = walk(el.props?.children);
      if (rich === el.props?.children) return node;
      return React.cloneElement(el, {}, rich);
    }
    return node;
  };

  return walk(children);
}

/**
 * Render report prose (plain text, not markdown) with citations as clickable
 * numbered references, resolving raw evidence ids and stripping bare URLs.
 */
function renderProseWithCitations(
  text: string,
  refsByIndex: Record<number, ResearchReference>,
  evidenceByCitationIndex: (ev: EvidenceRecord) => number | null,
  evidenceById: Record<string, EvidenceRecord>,
  onInspectReference: (ref: ResearchReference, excerpt?: string) => void,
): React.ReactNode {
  if (!text) return null;
  const renderNode = (num: number, excerpt?: string) => {
    const ref = refsByIndex[num];
    if (!ref) return `[${num}]`;
    return (
      <button
        key={`cite-${num}-${Math.random().toString(36).slice(2, 8)}`}
        type="button"
        onClick={() => onInspectReference(ref, excerpt)}
        title={ref.title ?? `Source [${num}]`}
        className="inline-flex items-center justify-center rounded px-1 py-0.2 font-mono text-[11px] font-medium text-[#8FE9DC] bg-[#3FBFA8]/12 border border-[#3FBFA8]/25 hover:bg-[#3FBFA8]/30 hover:text-[#EDEAE2] transition-colors align-baseline focus:outline-none focus-visible:ring-1 focus-visible:ring-[#3FBFA8]"
      >
        [{num}]
      </button>
    );
  };
  const segments = parseCitationSegments(text);
  if (!segments.some((s) => s.kind === "citation")) return stripUrls(text);
  return (
    <>
      {segments.map((seg, i) => {
        if (seg.kind === "text") return stripUrls(seg.value);
        if (seg.number != null) return renderNode(seg.number);
        const ev = evidenceById[seg.raw.replace(/^\[|\]$/g, "")];
        if (ev) {
          const num = evidenceByCitationIndex(ev);
          if (num) return renderNode(num, ev.text);
        }
        // Unresolvable internal citation identifiers must never be rendered
        // as raw text in user-facing output. Strip them silently.
        return null;
      })}
    </>
  );
}

export function ResearchBriefing({
  report,
  queryInput,
  onQueryInputChange,
  onSubmitQuery,
  showInlineClaims,
  onExploreKnowledgeGraph,
  onInspectReference,
  embedded = false,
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

  const displayedReferences = report.displayedReferences ?? report.references;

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

  // Resolve an evidence record to its numbered citation index (for rendering
  // raw evidence-id citations in the executive summary as clickable [N]).
  const evidenceByCitationIndex = useCallback(
    (ev: EvidenceRecord): number | null => ev.citationIndex ?? null,
    []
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
    // Citations are rendered as clickable [N] buttons by renderRichChildren in
    // the markdown block renderers, so we do not pre-linkify raw evidence ids
    // here (that produced dead #aurix-cite anchors instead of source links).
    return report.rawReport ?? '';
  }, [report.rawReport]);

  // The executive summary renders the report body.  The component also renders
  // a dedicated, cited-only "Sources & References" section, so strip any
  // trailing "## References" block from the summary text to avoid rendering a
  // duplicate bibliography.
  const formattedExecutiveSummary = useMemo(() => {
    // Strip the trailing References block; the component renders the single,
    // cited-only Sources & References section instead (no duplicate).
    return stripTrailingReferencesSection(report.rawReport ?? '');
  }, [report.rawReport]);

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
                className="inline-flex items-center justify-center rounded px-1 py-0.2 font-mono text-[11px] font-medium text-[#8FE9DC] bg-[#3FBFA8]/12 border border-[#3FBFA8]/25 hover:bg-[#3FBFA8]/25 hover:text-[#EDEAE2] transition-colors align-baseline focus:outline-none focus-visible:ring-1 focus-visible:ring-[#3FBFA8]"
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
      ...displayedReferences.map(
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
    <div className={embedded ? '' : 'mx-auto max-w-4xl px-4 py-6 sm:px-6 sm:py-9 space-y-8'}>
      {!embedded && (
        <>
          {/* Compact Follow-up Query Bar */}
          <form
            onSubmit={handleFollowUpSubmit}
            className="flex items-center gap-2 rounded-lg border border-[#26313A] bg-[#1A2229] px-3.5 py-2 transition-colors focus-within:border-[#3FBFA8]"
          >
            <Search className="h-4 w-4 text-[#5E6A73] shrink-0" />
            <label htmlFor="briefing-query-bar" className="sr-only">
              Start another investigation
            </label>
            <input
              id="briefing-query-bar"
              type="text"
              value={queryInput}
              onChange={(e) => onQueryInputChange(e.target.value)}
              placeholder="Investigate another signal, entity, or relationship…"
              className="flex-1 min-w-0 bg-transparent py-1 text-[13.5px] text-[#EDEAE2] placeholder:text-[#5E6A73] focus:outline-none"
            />
            <button
              type="submit"
              disabled={!queryInput.trim()}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#3FBFA8] bg-[#212B33] px-3.5 py-1.5 text-[12.5px] font-medium text-[#8FE9DC] hover:bg-[#3FBFA8] hover:text-[#0B0E11] disabled:opacity-40 disabled:border-[#26313A] disabled:text-[#5E6A73] transition-colors whitespace-nowrap shrink-0"
            >
              <span>Investigate</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </form>
        </>
      )}

      {/* Intelligence Briefing */}
      <article className={embedded ? 'space-y-8' : 'space-y-10'}>
        {/* Briefing Header */}
        <header className="border-b border-[#26313A] pb-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px] font-mono text-[#A9B3BC] tabular-nums">
              <span className="text-[#3FBFA8] uppercase">{report.coverageWindow}</span>
              <span aria-hidden="true" className="text-[#7F8B95]">·</span>
              <span>{formatDate(report.generatedAt)}</span>
              <span aria-hidden="true" className="text-[#7F8B95]">·</span>
              <span>{displayedReferences.length} Sources</span>
              <span aria-hidden="true" className="text-[#7F8B95]">·</span>
              <span>{report.knowledgeGraph.nodes.length} Entities</span>
            </div>

            <button
              type="button"
              onClick={handleCopyMarkdown}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#26313A] bg-[#1A2229] px-3 py-1.5 text-[12px] font-medium text-[#EDEAE2] hover:border-[#7F8B95] hover:bg-[#212B33] transition-colors whitespace-nowrap shrink-0"
            >
              {copied ? (
                <>
                  <Check className="h-3.5 w-3.5 text-[#3FBFA8]" />
                  <span>Copied</span>
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5 text-[#A9B3BC]" />
                  <span>Copy Briefing</span>
                </>
              )}
            </button>
          </div>

          <h1 className="mt-3.5 font-display text-2xl sm:text-[32px] font-semibold tracking-tight leading-[1.18] text-[#EDEAE2] text-balance">
            {report.title}
          </h1>
          <p className="mt-2.5 text-[15px] leading-relaxed text-[#A9B3BC] max-w-3xl">
            {report.subtitle}
          </p>
        </header>

        {/* 1. Executive Summary */}
        <section
          aria-labelledby="exec-summary-heading"
          className="aurix-surface overflow-hidden"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#26313A] bg-[#1B2123] px-6 py-3.5 sm:px-7">
            <div className="flex items-center gap-2.5">
              <span className="font-mono text-[11px] text-[#7F8B95]">01</span>
              <h2
                id="exec-summary-heading"
                className="font-mono text-[11.5px] tracking-[0.14em] text-[#3FBFA8] uppercase"
              >
                Executive Summary
              </h2>
            </div>
            <span className="font-mono text-[11px] text-[#7F8B95]">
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
                      <h3 className="mt-7 mb-3 first:mt-0 border-b border-[#26313A]/75 pb-2 font-display text-[17.5px] font-semibold tracking-tight text-[#EDEAE2]">
                        {children}
                      </h3>
                    ),
                    h3: ({ children }) => (
                      <h4 className="mt-5 mb-2 font-display text-[14.5px] font-semibold tracking-tight text-[#8FE9DC]">
                        {renderRichChildren(children, referencesByIndex, evidenceByCitationIndex, evidenceById, onInspectReference)}
                      </h4>
                    ),
                    p: ({ children }) => {
                      const rich = renderRichChildren(children, referencesByIndex, evidenceByCitationIndex, evidenceById, onInspectReference);
                      if (isAnalyticalCalloutText(children)) {
                        return (
                          <div className="my-4 rounded-r-md border-l-2 border-[#3FBFA8] bg-[#0E1216]/70 px-4 py-3 text-[14.5px] leading-[1.72] text-[#EDEAE2]">
                            {rich}
                          </div>
                        );
                      }
                      return (
                        <p className="text-[15px] leading-[1.78] text-[#C2C8C2] max-w-[74ch]">
                          {rich}
                        </p>
                      );
                    },
                    ul: ({ children }) => (
                      <ul className="my-3 space-y-2 pl-5 list-disc marker:text-[#3FBFA8] text-[14.5px] leading-[1.72] text-[#C2C8C2]">
                        {children}
                      </ul>
                    ),
                    ol: ({ children }) => (
                      <ol className="my-3 space-y-2 pl-5 list-decimal marker:text-[#3FBFA8] marker:font-mono text-[14.5px] leading-[1.72] text-[#C2C8C2]">
                        {children}
                      </ol>
                    ),
                    li: ({ children }) => (
                      <li className="pl-1">
                        {renderRichChildren(children, referencesByIndex, evidenceByCitationIndex, evidenceById, onInspectReference)}
                      </li>
                    ),
                    strong: ({ children }) => (
                      <strong className="font-semibold text-[#EDEAE2]">{children}</strong>
                    ),
                    blockquote: ({ children }) => (
                      <blockquote className="my-4 rounded-md border border-[#2B8E7E]/50 bg-[#0E1216]/80 px-4 py-3 text-[14px] leading-relaxed text-[#EDEAE2]">
                        {renderRichChildren(children, referencesByIndex, evidenceByCitationIndex, evidenceById, onInspectReference)}
                      </blockquote>
                    ),
                    hr: () => <hr className="my-6 border-[#26313A]" />,
                    table: ({ children }) => (
                      <div className="my-5 overflow-x-auto rounded-lg border border-[#26313A]">
                        <table className="w-full border-collapse text-left text-[13.5px]">
                          {children}
                        </table>
                      </div>
                    ),
                    thead: ({ children }) => (
                      <thead className="bg-[#0E1216] font-mono text-[11.5px] uppercase tracking-wider text-[#A9B3BC]">
                        {children}
                      </thead>
                    ),
                    th: ({ children }) => (
                      <th className="border-b border-[#26313A] px-4 py-2.5 font-medium text-[#EDEAE2]">
                        {children}
                      </th>
                    ),
                    td: ({ children }) => (
                      <td className="border-b border-[#26313A]/60 px-4 py-2.5 text-[#C2C8C2]">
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
                            className="inline-flex items-center justify-center mx-0.5 rounded px-1.5 py-0.2 font-mono text-[11px] font-medium text-[#8FE9DC] bg-[#3FBFA8]/12 border border-[#3FBFA8]/30 hover:bg-[#3FBFA8]/25 hover:text-[#EDEAE2] transition-colors align-baseline focus:outline-none focus-visible:ring-1 focus-visible:ring-[#3FBFA8]"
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
                          className="text-[#8FE9DC] underline decoration-[#3FBFA8]/45 underline-offset-2 hover:text-[#EDEAE2]"
                        >
                          {children}
                        </a>
                      );
                    },
                  }}
                >
                  {formattedExecutiveSummary}
                </ReactMarkdown>
              </div>
            ) : (
              <p className="text-[15.5px] leading-[1.78] text-[#EDEAE2]">
                {renderSegments(report.executiveSummary)}
              </p>
            )}
          </div>
        </section>

        {/* 2. Key Findings */}
        {report.keyFindings.length > 0 && (
          <section
            aria-labelledby="key-findings-heading"
            className="border-t border-[#26313A] pt-8"
          >
            <div className="mb-4 flex flex-wrap items-end justify-between gap-2 border-b border-[#26313A] pb-3">
              <div className="flex items-center gap-3">
                <span className="font-mono text-[11px] text-[#3FBFA8] tabular-nums">02</span>
                <h2
                  id="key-findings-heading"
                  className="font-display text-[19px] font-semibold tracking-tight text-[#EDEAE2]"
                >
                  Key Findings
                </h2>
              </div>
              <span className="font-mono text-[11px] text-[#7F8B95] tabular-nums">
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
                    className="group rounded-lg border border-[#26313A] bg-[#212B33]/60 p-5 flex flex-col justify-between gap-4 transition-colors duration-200 hover:border-[#3A4447]"
                  >
                    <div>
                      <div className="flex items-center gap-2 font-mono text-[11px] tracking-wider text-[#7F8B95] tabular-nums">
                        <span className="text-[#3FBFA8]">
                          KF-{String(idx + 1).padStart(2, '0')}
                        </span>
                        <span aria-hidden="true" className="h-px flex-1 bg-[#26313A]" />
                        <span className="text-[#6E7A79]">Finding</span>
                      </div>
                      <h3 className="mt-2.5 font-display text-[15px] font-semibold text-[#EDEAE2] leading-snug">
                        {finding.title}
                      </h3>
                      <p className="mt-2.5 text-[13.5px] leading-relaxed text-[#A9B3BC]">
                        {finding.detail}
                      </p>
                    </div>

                    {(hasCitations || fallbackEvidenceId) && (
                      <div className="pt-3 border-t border-[#26313A]/80 flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[11px] text-[#7F8B95] mr-0.5">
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
                                className="inline-flex items-center rounded border border-[#3FBFA8]/30 bg-[#0E1216] px-1.5 py-0.5 font-mono text-[11px] text-[#8FE9DC] hover:border-[#3FBFA8] hover:bg-[#212B33] transition-colors"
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
                            className="inline-flex items-center rounded border border-[#26313A] bg-[#0E1216] px-2 py-0.5 font-mono text-[11px] text-[#8FE9DC] hover:border-[#3FBFA8] hover:bg-[#212B33] transition-colors"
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
                className="border-t border-[#26313A] pt-8 space-y-6"
              >
                <div className="flex items-baseline gap-3">
                  <span className="font-mono text-[13px] text-[#3FBFA8] tabular-nums shrink-0">
                    {section.number}.
                  </span>
                  <h2 className="font-display text-[19px] sm:text-[21px] font-semibold tracking-tight text-[#EDEAE2]">
                    {section.title}
                  </h2>
                </div>

                {section.highlightedFinding && (
                  <div className="rounded-lg border border-[#2B8E7E]/60 bg-[#1A2229] px-5 py-4">
                    <div className="font-mono text-[11px] tracking-[0.12em] text-[#8FE9DC] uppercase">
                      {section.highlightedFinding.label}
                    </div>
                    <p className="mt-1.5 text-[14px] leading-relaxed text-[#EDEAE2]">
                      {section.highlightedFinding.text}
                      {section.highlightedFinding.citations?.map((num) => (
                        <button
                          key={num}
                          type="button"
                          onClick={() => handleCitationClick(num)}
                          className="ml-1.5 inline-flex items-center rounded px-1 font-mono text-[11px] font-medium text-[#8FE9DC] bg-[#3FBFA8]/15 border border-[#3FBFA8]/30 hover:bg-[#3FBFA8]/30"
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
                      <h3 className="font-display text-[15.5px] font-semibold text-[#EDEAE2]">
                        {sub.title}
                      </h3>

                      {sub.paragraphs.map((para, pIdx) => (
                        <p
                          key={pIdx}
                          className="text-[15px] leading-[1.75] text-[#A9B3BC] max-w-[74ch]"
                        >
                          {renderSegments(para)}
                        </p>
                      ))}

                      {showInlineClaims && sub.claims.length > 0 && (
                        <div className="mt-4 space-y-2">
                          <div className="font-mono text-[11px] tracking-wider text-[#7F8B95] uppercase">
                            Supporting Evidence
                          </div>
                          <div className="rounded-lg border border-[#26313A] bg-[#141B21] divide-y divide-[#26313A]">
                            {sub.claims.map((item) => {
                              const evCode = evidenceCodeById[item.id] ?? 'EV-00';
                              return (
                                <div key={item.id} className="px-4 py-3 space-y-1.5">
                                  <div className="flex items-start justify-between gap-3">
                                    <div className="flex items-baseline gap-2.5">
                                      <span className="font-mono text-[11px] font-medium text-[#3FBFA8] shrink-0">
                                        {evCode}
                                      </span>
                                      <p className="text-[13.5px] font-medium text-[#EDEAE2]">
                                        {item.claim}
                                      </p>
                                    </div>
                                    <div className="flex items-center gap-1 shrink-0">
                                      {item.citationIndices.map((num) => (
                                        <button
                                          key={num}
                                          type="button"
                                          onClick={() => handleCitationClick(num)}
                                          className="rounded border border-[#26313A] bg-[#1A2229] px-1.5 py-0.5 font-mono text-[11px] text-[#8FE9DC] hover:border-[#3FBFA8]"
                                        >
                                          [{num}]
                                        </button>
                                      ))}
                                    </div>
                                  </div>
                                  <p className="pl-12 text-[12.5px] leading-relaxed text-[#A9B3BC]">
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
        {displayedReferences.length > 0 && (
          <section
            id="references-section"
            aria-labelledby="references-heading"
            className="border-t border-[#26313A] pt-8"
          >
            <div className="mb-4 flex flex-wrap items-end justify-between gap-2 border-b border-[#26313A] pb-3">
              <div className="flex items-center gap-3">
                <span className="font-mono text-[11px] text-[#3FBFA8] tabular-nums">03</span>
                <h2
                  id="references-heading"
                  className="font-display text-[19px] font-semibold tracking-tight text-[#EDEAE2]"
                >
                  Sources &amp; References
                </h2>
              </div>
              <span className="font-mono text-[11px] text-[#7F8B95] tabular-nums">
                {displayedReferences.length} CITED DOCUMENTS
              </span>
            </div>

            <ol className="divide-y divide-[#26313A] rounded-lg border border-[#26313A] bg-[#1A2229]/75">
              {displayedReferences.map((ref) => (
                <li
                  key={ref.id}
                  id={`ref-${ref.index}`}
                  className="px-4 py-4 sm:px-5 hover:bg-[#212B33]/35 transition-colors"
                >
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
                    <div className="flex items-start gap-3 min-w-0">
                      <span className="font-mono text-[12px] font-semibold text-[#3FBFA8] tabular-nums mt-0.5 shrink-0">
                        [{ref.index}]
                      </span>
                      <div className="min-w-0 space-y-1">
                        <button
                          type="button"
                          onClick={() => onInspectReference(ref)}
                          className="text-left text-[14px] font-medium text-[#EDEAE2] hover:text-[#8FE9DC] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[#3FBFA8] rounded"
                        >
                          {ref.title}
                        </button>
                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] font-mono text-[#7F8B95] tabular-nums">
                          <span className="text-[#A9B3BC]">{ref.publisher}</span>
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
                              className="inline-flex items-center gap-1.5 font-mono text-[11.5px] text-[#8FE9DC] hover:underline break-all"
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
                      className="self-start shrink-0 rounded border border-[#26313A] bg-[#0E1216] px-2.5 py-1 font-mono text-[11px] text-[#A9B3BC] hover:border-[#3FBFA8] hover:text-[#EDEAE2] transition-colors whitespace-nowrap"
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
          className="border-t border-[#26313A] pt-8"
        >
          <div className="mb-4 flex items-center gap-3 border-b border-[#26313A] pb-3">
            <span className="font-mono text-[11px] text-[#3FBFA8] tabular-nums">04</span>
            <h2
              id="knowledge-graph-heading"
              className="font-display text-[19px] font-semibold tracking-tight text-[#EDEAE2]"
            >
              Knowledge Graph
            </h2>
          </div>

          <div className="rounded-lg border border-[#26313A] bg-[#1A2229] p-6 sm:p-7">
            <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="max-w-xl">
                <div className="font-mono text-[11px] tracking-[0.14em] text-[#3FBFA8] uppercase">
                  Connected Signal Network
                </div>
                <h3 className="mt-1.5 font-display text-[18px] font-semibold text-[#EDEAE2]">
                  Explore the entities and relationships behind this investigation
                </h3>
                <p className="mt-1.5 text-[13.5px] leading-relaxed text-[#A9B3BC]">
                  Inspect{' '}
                  <span className="font-mono text-[#EDEAE2] tabular-nums">
                    {report.knowledgeGraph.nodes.length}
                  </span>{' '}
                  entities and{' '}
                  <span className="font-mono text-[#EDEAE2] tabular-nums">
                    {report.knowledgeGraph.edges.length}
                  </span>{' '}
                  evidence-backed connections in the interactive Neo4j graph.
                </p>
              </div>

              <button
                type="button"
                onClick={onExploreKnowledgeGraph}
                className="inline-flex items-center justify-center gap-2 rounded-md border border-[#3FBFA8] bg-[#212B33] px-5 py-3 text-[13.5px] font-medium text-[#8FE9DC] hover:bg-[#3FBFA8] hover:text-[#0B0E11] transition-colors duration-150 whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#8FE9DC]"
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
