interface AurixLogoProps {
  showDescriptor?: boolean;
  size?: 'sm' | 'md' | 'lg';
  variant?: 'teal' | 'copper' | 'monochrome';
}

export function AurixSymbol({
  size = 24,
  variant = 'teal',
}: {
  size?: number;
  variant?: 'teal' | 'copper' | 'monochrome';
}) {
  const lineStroke = variant === 'teal' ? '#5FD8C4' : variant === 'copper' ? '#A7AFB0' : 'currentColor';
  const primaryAccent = variant === 'teal' ? '#3FBFA8' : variant === 'copper' ? '#D88A55' : 'currentColor';
  const nexusHighlight = variant === 'teal' ? '#8FE9DC' : variant === 'copper' ? '#E7A77C' : 'currentColor';
  const baseNode = variant === 'teal' ? '#EDEAE2' : variant === 'copper' ? '#E9E7E2' : 'currentColor';
  const coreFill = variant === 'teal' ? '#0E1216' : '#141719';

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      {/* Fine structural connections representing relationships */}
      <path
        d="M16 5.5L6.5 24.5M16 5.5L25.5 24.5M9.5 19H22.5M6.5 24.5L16 19L25.5 24.5"
        stroke={lineStroke}
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* Individual information nodes */}
      <circle cx="6.5" cy="24.5" r="2.2" fill={baseNode} />
      <circle cx="25.5" cy="24.5" r="2.2" fill={baseNode} />
      <circle cx="9.5" cy="19" r="1.75" fill={primaryAccent} />
      <circle cx="22.5" cy="19" r="1.75" fill={primaryAccent} />

      {/* Apex intelligence node & central nexus intersection */}
      <circle cx="16" cy="5.5" r="2.5" fill={nexusHighlight} />
      <circle
        cx="16"
        cy="19"
        r="2.4"
        fill={coreFill}
        stroke={primaryAccent}
        strokeWidth="1.6"
      />
    </svg>
  );
}

export function AurixLogo({
  showDescriptor = false,
  size = 'md',
  variant = 'copper',
}: AurixLogoProps) {
  const iconSize = size === 'lg' ? 32 : size === 'sm' ? 20 : 24;
  const wordmarkClass =
    size === 'lg'
      ? 'text-[22px] tracking-[0.22em]'
      : size === 'sm'
      ? 'text-[14px] tracking-[0.18em]'
      : 'text-[15.5px] tracking-[0.2em]';

  return (
    <div className="inline-flex items-center gap-3 select-none">
      <AurixSymbol size={iconSize} variant={variant} />
      <div className="flex flex-col">
        <span
          className={`font-display font-semibold leading-none text-[#E9E7E2] ${wordmarkClass}`}
        >
          AURIX
        </span>
        {showDescriptor && (
          <span className="mt-1 font-mono text-[10px] tracking-[0.24em] text-[#D88A55] uppercase leading-none">
            Next Intelligence
          </span>
        )}
      </div>
    </div>
  );
}
