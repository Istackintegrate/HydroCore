/** Stokvia mark: a stacked-box glyph on a brand tile. Decorative; the name is rendered as text beside it. */
export function LogoMark({ size = 32, light = false }: { size?: number; light?: boolean }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
      <rect width="32" height="32" rx="9" fill={light ? "#fff" : "#2445e8"} />
      <path d="M16 6.5 24.5 11v10L16 25.5 7.5 21V11z" fill="none" stroke={light ? "#2445e8" : "#fff"} strokeWidth="1.8" strokeLinejoin="round" />
      <path d="M7.8 11.2 16 16l8.2-4.8M16 16v9.2" fill="none" stroke={light ? "#2445e8" : "#fff"} strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark light={light} />
      <span className={`text-lg font-bold tracking-tight ${light ? "text-white" : "text-slate-900"}`}>Stokvia</span>
    </span>
  );
}
