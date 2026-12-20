import { useEffect, useRef, useState } from 'react';
import { ChevronDown } from 'lucide-react';

const POINTS = [
  'Investigate with AI-powered research.',
  'Explore evidence-backed findings and sources.',
  'Discover connections through knowledge graphs.',
  'Go deeper with follow-up questions.',
];

export function AboutDropdown() {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const handleDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        !triggerRef.current?.contains(target) &&
        !panelRef.current?.contains(target)
      ) {
        setOpen(false);
      }
    };
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', handleDown);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handleDown);
      document.removeEventListener('keydown', handleKey);
    };
  }, [open]);

  return (
    <div className="relative flex flex-col items-end gap-2">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-controls="about-aurix-panel"
        className="aurix-focus inline-flex items-center gap-1.5 rounded-md border border-[#26313A] bg-[#161D23]/90 px-2.5 py-1.5 text-[11.5px] font-medium tracking-wide text-[#A9B3BC] shadow-sm backdrop-blur-sm transition-colors hover:border-[#3FBFA8]/40 hover:text-[#EDEAE2] whitespace-nowrap"
      >
        About AURIX
        <ChevronDown
          className={`h-3.5 w-3.5 text-[#5E6A73] transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open && (
        <div
          ref={panelRef}
          id="about-aurix-panel"
          role="dialog"
          aria-label="About AURIX"
          className="absolute right-0 top-full z-50 mt-2 w-[22rem] max-w-[calc(100vw-2rem)] overflow-hidden rounded-xl border border-[#2A353D] bg-[#12181D] p-5 shadow-[0_24px_60px_-20px_rgba(0,0,0,0.95)]"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#3FBFA8]/50 to-transparent"
          />

          <div className="relative">
            <h3 className="font-display text-[15px] font-semibold text-[#EDEAE2]">
              What is AURIX?
            </h3>
            <p className="mt-2 text-[12.5px] leading-relaxed text-[#A9B3BC]">
              AURIX investigates complex questions using evidence-backed AI research. It retrieves
              relevant information, surfaces supporting evidence, connects entities and claims
              through a knowledge graph, and helps you explore the relationships behind the answer.
            </p>

            <div className="mt-4 border-t border-[#202A31] pt-4">
              <div className="font-mono text-[10px] tracking-[0.2em] text-[#3FBFA8] uppercase">
                From questions to intelligence.
              </div>
              <ul className="mt-3 space-y-2">
                {POINTS.map((point) => (
                  <li
                    key={point}
                    className="flex items-start gap-2 text-[12px] leading-relaxed text-[#A9B3BC]"
                  >
                    <span
                      className="mt-1.5 h-1 w-1 shrink-0 rotate-45 bg-[#3FBFA8]/80"
                      aria-hidden="true"
                    />
                    <span>{point}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}