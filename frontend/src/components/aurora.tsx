/**
 * Slow, drifting colour behind a section: brand blues and the signal amber.
 * Purely decorative, so it is hidden from assistive tech and stops under reduced motion.
 */
export function Aurora() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden bg-gradient-to-br from-brand-100 via-brand-50 to-white">
      <div className="stk-blob stk-b1 absolute -left-20 -top-20 h-[30rem] w-[30rem] rounded-full bg-brand-500/45 blur-3xl" />
      <div className="stk-blob stk-b2 absolute right-0 top-0 h-[26rem] w-[26rem] rounded-full bg-brand-300/80 blur-3xl" />
      <div className="stk-blob stk-b3 absolute -bottom-40 -left-24 h-[26rem] w-[26rem] rounded-full bg-signal-300/70 blur-3xl" />
      <div className="stk-blob stk-b4 absolute -bottom-16 -right-16 h-80 w-80 rounded-full bg-brand-500/30 blur-3xl" />
      <svg className="stk-rise absolute inset-x-0 bottom-0 h-40 w-full text-brand-600/[0.07]" viewBox="0 0 800 160" preserveAspectRatio="xMidYMax slice">
        {[40, 90, 60, 120, 80, 140, 100, 70, 130, 50].map((h, i) => (
          <rect key={i} x={i * 80 + 14} y={160 - h} width="52" height={h} rx="26" fill="currentColor" />
        ))}
      </svg>
    </div>
  );
}
