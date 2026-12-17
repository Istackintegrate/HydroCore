/** Stokvia mark: three staggered stock bars that read as an S. No background tile. The middle bar is the signal colour. */
export function LogoMark({ size = 32, light = false }: { size?: number; light?: boolean }) {
  const bar = light ? "#ffffff" : "#2445e8";
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
      <rect x="9" y="4.5" width="18" height="5.8" rx="2.9" fill={bar} />
      <rect x="5" y="13.1" width="18" height="5.8" rx="2.9" fill="#ffb020" />
      <rect x="9" y="21.7" width="18" height="5.8" rx="2.9" fill={bar} />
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
