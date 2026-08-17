export function ClimaVexMark({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="climavex-grad" x1="2" y1="4" x2="30" y2="28" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1baf7a" />
          <stop offset="1" stopColor="#0c6d59" />
        </linearGradient>
      </defs>
      <path
        d="M25.5 8.5A11 11 0 1 0 27.8 21"
        stroke="url(#climavex-grad)"
        strokeWidth="3.4"
        strokeLinecap="round"
        fill="none"
      />
      <path
        d="M11 16c0-3.5 2.8-6 6-6"
        stroke="url(#climavex-grad)"
        strokeWidth="2.4"
        strokeLinecap="round"
        fill="none"
        opacity="0.55"
      />
      <circle cx="17" cy="16" r="2.3" fill="url(#climavex-grad)" />
    </svg>
  );
}

export function ClimaVexLogo({ size = 28 }: { size?: number }) {
  return (
    <div className="flex items-center gap-2">
      <ClimaVexMark size={size} />
      <span className="text-[15px] font-semibold tracking-tight text-ink">
        CLIMA<span className="text-brand-600">VEX</span>
      </span>
    </div>
  );
}
