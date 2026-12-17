/** Stokvia mark: three staggered stock bars that read as an S. The middle bar is the signal colour. */
export function LogoMark({ size = 32, light = false }: { size?: number; light?: boolean }) {
  const id = light ? "stk-g-light" : "stk-g";
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
      <defs>
        <linearGradient id={id} x1="4" y1="0" x2="28" y2="32" gradientUnits="userSpaceOnUse">
          <stop stopColor="#4a68ff" />
          <stop offset="1" stopColor="#1c37c0" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={light ? "#fff" : `url(#${id})`} />
      <rect x="10" y="7.5" width="15" height="4.6" rx="2.3" fill={light ? "#2445e8" : "#fff"} />
      <rect x="7" y="13.7" width="15" height="4.6" rx="2.3" fill="#ffb020" />
      <rect x="10" y="19.9" width="15" height="4.6" rx="2.3" fill={light ? "#2445e8" : "#fff"} />
    </svg>
  );
}

export function Logo({ light = false, size = 32 }: { light?: boolean; size?: number }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark light={light} size={size} />
      <span className={`font-display text-xl font-bold tracking-tight ${light ? "text-white" : "text-slate-900"}`}>stokvia</span>
    </span>
  );
}
