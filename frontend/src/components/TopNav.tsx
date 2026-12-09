import { useEffect, useRef, useState } from 'react';
import { Clock, Plus, SlidersHorizontal, X } from 'lucide-react';
import { SystemStatus } from '../types/aurix';
import { AurixLogo } from './AurixLogo';

interface TopNavProps {
  hasActiveReport: boolean;
  historyCount: number;
  systemStatus: SystemStatus;
  showInlineClaims: boolean;
  onToggleInlineClaims: () => void;
  onNewInvestigation: () => void;
  onOpenHistory: () => void;
  onUpdateApiUrl: (url: string) => void;
}

export function TopNav({
  hasActiveReport,
  historyCount,
  systemStatus,
  showInlineClaims,
  onToggleInlineClaims,
  onNewInvestigation,
  onOpenHistory,
  onUpdateApiUrl,
}: TopNavProps) {
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [draftApiUrl, setDraftApiUrl] = useState(systemStatus.apiBaseUrl);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setDraftApiUrl(systemStatus.apiBaseUrl);
  }, [systemStatus.apiBaseUrl]);

  useEffect(() => {
    if (!settingsOpen) return;
    const handleClickOutside = (e: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setSettingsOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [settingsOpen]);

  return (
    <header className="sticky top-0 z-30 border-b border-[#394245] bg-[#141719]/95 backdrop-blur-sm">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        {/* Brand Lockup */}
        <button
          type="button"
          onClick={onNewInvestigation}
          className="flex items-center text-left rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-[#D88A55] whitespace-nowrap shrink-0"
          title="AURIX — Return to Investigation Workspace"
        >
          <AurixLogo size="sm" variant="copper" />
        </button>

        {/* Subtle System Status + Minimal Actions */}
        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          <div className="hidden md:flex items-center gap-2 px-2.5 py-1 text-[12px] text-[#A7AFB0]">
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 rounded-full ${
                systemStatus.engineConnected ? 'bg-[#D88A55]' : 'bg-red-400'
              }`}
            />
            <span className="whitespace-nowrap">{systemStatus.graphStatusLabel}</span>
          </div>

          {hasActiveReport && (
            <button
              type="button"
              onClick={onNewInvestigation}
              className="inline-flex items-center gap-1.5 rounded-md border border-[#394245] bg-[#202528] px-3 py-1.5 text-[12.5px] font-medium text-[#E9E7E2] hover:border-[#D88A55]/70 hover:bg-[#30383B] transition-colors duration-150 whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#D88A55]"
            >
              <Plus className="h-3.5 w-3.5 text-[#D88A55]" />
              <span>New Investigation</span>
            </button>
          )}

          <button
            type="button"
            onClick={onOpenHistory}
            className="inline-flex items-center gap-1.5 rounded-md border border-[#394245] bg-[#202528] px-3 py-1.5 text-[12.5px] font-medium text-[#E9E7E2] hover:border-[#737D80] hover:bg-[#30383B] transition-colors duration-150 whitespace-nowrap shrink-0 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#D88A55]"
          >
            <Clock className="h-3.5 w-3.5 text-[#A7AFB0]" />
            <span>History</span>
            <span className="font-mono text-[11px] text-[#737D80] tabular-nums">
              {historyCount}
            </span>
          </button>

          {/* Compact Settings Menu */}
          <div className="relative" ref={popoverRef}>
            <button
              type="button"
              onClick={() => setSettingsOpen((prev) => !prev)}
              aria-label="Workspace settings"
              aria-expanded={settingsOpen}
              className={`flex h-8 w-8 items-center justify-center rounded-md border transition-colors duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#D88A55] ${
                settingsOpen
                  ? 'border-[#D88A55] bg-[#30383B] text-[#E9E7E2]'
                  : 'border-[#394245] bg-[#202528] text-[#A7AFB0] hover:border-[#737D80] hover:text-[#E9E7E2]'
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
            </button>

            {settingsOpen && (
              <div
                role="dialog"
                aria-label="Workspace preferences"
                className="absolute right-0 mt-2 w-80 rounded-lg border border-[#394245] bg-[#202528] p-4 shadow-2xl shadow-black/70"
              >
                <div className="flex items-center justify-between border-b border-[#394245] pb-2.5">
                  <span className="font-display text-[13px] font-semibold text-[#E9E7E2]">
                    Intelligence Settings
                  </span>
                  <button
                    type="button"
                    onClick={() => setSettingsOpen(false)}
                    aria-label="Close settings"
                    className="rounded p-1 text-[#737D80] hover:text-[#E9E7E2]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="mt-3.5 space-y-4">
                  <label className="flex items-start justify-between gap-3 cursor-pointer">
                    <div>
                      <div className="text-[12.5px] font-medium text-[#E9E7E2]">
                        Supporting Evidence Blocks
                      </div>
                      <div className="text-[11.5px] text-[#737D80]">
                        Display inline evidence IDs and claim blocks inside briefings
                      </div>
                    </div>
                    <input
                      type="checkbox"
                      checked={showInlineClaims}
                      onChange={onToggleInlineClaims}
                      className="mt-1 h-4 w-4 rounded border-[#394245] bg-[#141719] accent-[#D88A55]"
                    />
                  </label>

                  <div className="border-t border-[#394245] pt-3">
                    <label
                      htmlFor="aurix-api-endpoint"
                      className="block text-[12px] font-medium text-[#A7AFB0]"
                    >
                      FastAPI Endpoint Target
                    </label>
                    <div className="mt-1.5 flex items-center gap-2">
                      <input
                        id="aurix-api-endpoint"
                        type="url"
                        value={draftApiUrl}
                        onChange={(e) => setDraftApiUrl(e.target.value)}
                        className="flex-1 rounded-md border border-[#394245] bg-[#141719] px-2.5 py-1.5 font-mono text-[11.5px] text-[#E9E7E2] focus:border-[#D88A55] focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          onUpdateApiUrl(draftApiUrl.trim());
                          setSettingsOpen(false);
                        }}
                        className="rounded-md border border-[#D88A55] bg-[#202528] px-2.5 py-1.5 text-[11.5px] font-medium text-[#E7A77C] hover:bg-[#30383B] transition-colors shrink-0"
                      >
                        Save
                      </button>
                    </div>
                    <p className="mt-1.5 font-mono text-[11px] text-[#737D80]">
                      {systemStatus.mode === 'mock'
                        ? 'Preview corpus active · Neo4j schema ready'
                        : 'Connected to live FastAPI backend'}
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
