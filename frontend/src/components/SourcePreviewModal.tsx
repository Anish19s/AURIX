import { ExternalLink, FileText, X } from 'lucide-react';
import { ResearchReference } from '../types/aurix';

interface SourcePreviewModalProps {
  reference: ResearchReference | null;
  onClose: () => void;
}

export function SourcePreviewModal({
  reference,
  onClose,
}: SourcePreviewModalProps) {
  if (!reference) return null;

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center p-4">
      <div
        className="fixed inset-0 bg-[#0A0C0D]/80 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="source-modal-title"
        className="relative z-10 w-full max-w-xl rounded-lg border border-[#394245] bg-[#202528] p-6 shadow-2xl shadow-black/80"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2 text-[11.5px] font-mono text-[#D88A55]">
              <span>SRC-{String(reference.index).padStart(2, '0')}</span>
              <span aria-hidden="true" className="text-[#737D80]">·</span>
              <span className="text-[#A7AFB0] uppercase">{reference.sourceType}</span>
            </div>
            <h3
              id="source-modal-title"
              className="mt-2 font-display text-[17px] font-semibold leading-snug text-[#E9E7E2]"
            >
              {reference.title}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close source preview"
            className="rounded-md p-1.5 text-[#737D80] hover:bg-[#30383B] hover:text-[#E9E7E2] transition-colors shrink-0"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <dl className="mt-4 grid grid-cols-2 gap-3 border-y border-[#394245] py-3.5 text-[12.5px]">
          <div>
            <dt className="text-[#737D80]">Publisher</dt>
            <dd className="mt-0.5 font-medium text-[#E9E7E2]">
              {reference.publisher}
            </dd>
          </div>
          <div>
            <dt className="text-[#737D80]">Published</dt>
            <dd className="mt-0.5 font-mono text-[#E9E7E2] tabular-nums">
              {reference.publishedAt}
            </dd>
          </div>
          <div>
            <dt className="text-[#737D80]">Author / Group</dt>
            <dd className="mt-0.5 text-[#A7AFB0]">{reference.author}</dd>
          </div>
          <div>
            <dt className="text-[#737D80]">Domain</dt>
            <dd className="mt-0.5 text-[#A7AFB0]">{reference.domain}</dd>
          </div>
        </dl>

        <div className="mt-4">
          <div className="flex items-center gap-1.5 text-[12px] font-medium text-[#A7AFB0]">
            <FileText className="h-3.5 w-3.5 text-[#D88A55]" />
            <span>Traceable Source Passage</span>
          </div>
          <blockquote className="mt-2 rounded-md border border-[#394245] bg-[#141719] p-4 text-[13.5px] leading-relaxed text-[#E9E7E2]">
            “{reference.excerpt}”
          </blockquote>
        </div>

        <div className="mt-5 flex items-center justify-between gap-3">
          <span className="font-mono text-[11px] text-[#737D80] truncate">
            {reference.url || 'Internal Neo4j Corpus Record'}
          </span>
          {reference.url && (
            <a
              href={reference.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-md border border-[#D88A55] bg-[#30383B] px-3.5 py-2 text-[12.5px] font-medium text-[#E7A77C] hover:bg-[#D88A55] hover:text-[#141719] transition-colors whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#E7A77C]"
            >
              <span>Open Document</span>
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
