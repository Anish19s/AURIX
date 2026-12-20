import { Plus } from 'lucide-react';
import { SystemStatus } from '../types/aurix';
import { AurixLogo } from './AurixLogo';

interface TopNavProps {
  hasActiveReport: boolean;
  systemStatus: SystemStatus;
  onNewInvestigation: () => void;
}

export function TopNav({
  hasActiveReport,
  systemStatus,
  onNewInvestigation,
}: TopNavProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-[#1E2830] bg-[#0B0E11]/92 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        {/* Brand Lockup — aligned left */}
        <button
          type="button"
          onClick={onNewInvestigation}
          className="flex items-center gap-3 text-left rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-[#3FBFA8] whitespace-nowrap shrink-0 aurix-focus"
          title="AURIX — Return to Investigation Workspace"
        >
          <AurixLogo size="sm" variant="teal" />
        </button>

        {/* Minimal Actions — clean alignment, no decorative icons */}
        <div className="flex items-center gap-3 sm:gap-4 shrink-0">
          {!hasActiveReport && (
            <span className="hidden items-center gap-2 font-mono text-[10.5px] tracking-[0.18em] text-[#5E6A73] uppercase md:flex">
              <span className="h-px w-8 bg-[#3FBFA8]/50" aria-hidden="true" />
              <span>Research Terminal</span>
            </span>
          )}
          {hasActiveReport && (
            <button
              type="button"
              onClick={onNewInvestigation}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#26313A] bg-[#1A2229] px-3 py-2 text-[12.5px] font-medium text-[#A9B3BC] hover:border-[#3FBFA8]/60 hover:text-[#EDEAE2] transition-colors duration-150 whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#3FBFA8]"
            >
              <Plus className="h-3.5 w-3.5 text-[#3FBFA8]" />
              <span>New Investigation</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}