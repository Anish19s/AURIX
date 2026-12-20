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
    <aside className="flex w-full flex-col items-start gap-5 lg:w-auto lg:shrink-0 lg:gap-6">
      {/* Brand — left-aligned with the card, slightly lower */}
      <div className="flex items-center gap-2.5">
        <AurixLogo size="lg" variant="teal" />
      </div>

      {/* Floating editorial card — modestly taller, content proportionate */}
      <div className="relative flex w-full flex-col overflow-hidden rounded-2xl border border-[#26313A] bg-gradient-to-b from-[#1E2730] via-[#1B2329] to-[#161D23] p-6 shadow-[0_30px_70px_-30px_rgba(0,0,0,0.95)] sm:p-7 lg:min-h-[35rem]">
        {/* Subtle green ambient glow inside the card */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-16 -top-20 h-56 w-56 bg-[radial-gradient(circle_at_center,rgba(95,216,196,0.16),transparent_70%)]"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#3FBFA8]/60 to-transparent"
        />

        <div className="relative flex flex-1 flex-col justify-between">
          <div>
            <div className="font-mono text-[11px] tracking-[0.2em] text-[#3FBFA8] uppercase">
              The AURIX approach
            </div>
            <h2 className="mt-4 font-display text-[28px] font-semibold leading-[1.15] tracking-[-0.01em] text-[#EDEAE2]">
              Beyond the signal. Into the intelligence.
            </h2>
            <p className="mt-4 text-[15.5px] leading-relaxed text-[#B4BABA]">
              Investigate evidence. Connect relationships. Discover what comes next.
            </p>
          </div>

          <ol className="mt-8 space-y-4 border-t border-[#202A31] pt-6">
            {STEPS.map((step) => (
              <li key={step.id} className="flex items-center gap-3.5">
                <span className="font-mono text-[13px] tabular-nums text-[#77827F]">
                  {step.id}
                </span>
                <span className="h-px flex-1 bg-[#202A31]" aria-hidden="true" />
                <span className="font-mono text-[13px] tracking-[0.14em] text-[#D0D5CF]">
                  {step.label}
                </span>
              </li>
            ))}
          </ol>

          {/* Distribute remaining vertical space; no filler text */}
          <div className="pt-8">
            {hasActiveReport && (
              <button
                type="button"
                onClick={onNewInvestigation}
                className="aurix-focus group flex w-full items-center justify-between gap-2 rounded-lg border border-[#3FBFA8]/30 bg-[#1E2A33] px-4 py-3 text-[13.5px] font-medium text-[#A9B3BC] transition-colors hover:border-[#3FBFA8]/60 hover:text-[#EDEAE2]"
              >
                <span>New investigation</span>
                <ArrowRight className="h-4 w-4 text-[#3FBFA8] transition-transform group-hover:translate-x-0.5" />
              </button>
            )}
          </div>
        </div>
      </div>
    </aside>
  );
}