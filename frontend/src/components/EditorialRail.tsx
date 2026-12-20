import { ArrowRight } from 'lucide-react';
import { AurixLogo } from './AurixLogo';

interface EditorialRailProps {
  hasActiveReport: boolean;
  onNewInvestigation: () => void;
}

const STEPS = [
  { id: '01', label: 'INVESTIGATE' },
  { id: '02', label: 'CONNECT' },
  { id: '03', label: 'DISCOVER' },
];

export function EditorialRail({
  hasActiveReport,
  onNewInvestigation,
}: EditorialRailProps) {
  return (
    <aside className="flex w-full flex-col gap-6 lg:w-[20rem] lg:shrink-0 lg:gap-8">
      {/* Brand — slightly down and left, larger presence, integrated (no full navbar) */}
      <div className="flex items-center gap-2.5 pl-1 lg:pl-2">
        <AurixLogo size="lg" variant="teal" />
      </div>

      {/* Floating editorial card — compact, complements the workspace */}
      <div className="relative mt-4 overflow-hidden rounded-2xl border border-[#26313A] bg-gradient-to-b from-[#1A2229] to-[#161D23] p-5 shadow-[0_24px_60px_-40px_rgba(0,0,0,0.95)] sm:mt-0 lg:mt-14">
        {/* Subtle green ambient glow inside the card */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-14 -top-16 h-44 w-44 bg-[radial-gradient(circle_at_center,rgba(95,216,196,0.14),transparent_70%)]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#3FBFA8]/50 to-transparent"
        />

        <div className="relative">
          <div className="font-mono text-[10px] tracking-[0.22em] text-[#3FBFA8] uppercase">
            The AURIX approach
          </div>
          <h2 className="mt-2.5 font-display text-[19px] font-semibold leading-[1.22] tracking-[-0.01em] text-[#EDEAE2]">
            Beyond the signal. Into the intelligence.
          </h2>
          <p className="mt-2.5 text-[12.5px] leading-relaxed text-[#A9B3BC]">
            Investigate evidence. Connect relationships. Discover what comes next.
          </p>

          <ol className="mt-5 space-y-2.5 border-t border-[#202A31] pt-4">
            {STEPS.map((step) => (
              <li key={step.id} className="flex items-center gap-3">
                <span className="font-mono text-[11px] tabular-nums text-[#5E6A73]">
                  {step.id}
                </span>
                <span className="h-px flex-1 bg-[#202A31]" aria-hidden="true" />
                <span className="font-mono text-[11px] tracking-[0.16em] text-[#A9B3BC]">
                  {step.label}
                </span>
              </li>
            ))}
          </ol>

          {hasActiveReport && (
            <button
              type="button"
              onClick={onNewInvestigation}
              className="aurix-focus group mt-5 inline-flex w-full items-center justify-between gap-2 rounded-lg border border-[#26313A] bg-[#1E2A33] px-3.5 py-2.5 text-[12.5px] font-medium text-[#A9B3BC] transition-colors hover:border-[#3FBFA8]/50 hover:text-[#EDEAE2]"
            >
              <span>New investigation</span>
              <ArrowRight className="h-3.5 w-3.5 text-[#3FBFA8] transition-transform group-hover:translate-x-0.5" />
            </button>
          )}
        </div>
      </div>
    </aside>
  );
}