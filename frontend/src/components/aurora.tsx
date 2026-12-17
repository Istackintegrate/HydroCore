/**
 * Brand backdrop for the public pages: deep blue with slow-moving light and a row of stock bars that rise and fall.
 * Decorative only, so it is hidden from assistive tech. It always moves, gently, even for people who asked their
 * system for less motion (see globals.css, where it is slowed right down instead of switched off).
 */
const BARS = [46, 78, 58, 92, 66, 100, 74, 52, 88, 62, 96, 70];

export function Aurora() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden bg-gradient-to-br from-brand-900 via-brand-800 to-brand-600">
      <div className="stk-blob stk-b1 absolute -left-32 -top-32 h-[34rem] w-[34rem] rounded-full bg-brand-500/60 blur-3xl" />
      <div className="stk-blob stk-b2 absolute -right-24 top-10 h-[30rem] w-[30rem] rounded-full bg-brand-300/35 blur-3xl" />
      <div className="stk-blob stk-b3 absolute -bottom-40 left-10 h-[28rem] w-[28rem] rounded-full bg-brand-300/30 blur-3xl" />
      <div className="stk-blob stk-b4 absolute -bottom-24 -right-24 h-96 w-96 rounded-full bg-brand-400/40 blur-3xl" />
      <div className="stk-grid absolute inset-0" />
      <div className="absolute inset-x-0 bottom-0 flex h-56 items-end gap-3 px-4 sm:gap-5">
        {BARS.map((h, i) => (
          <div
            key={i}
            className="stk-col flex-1 rounded-t-full bg-gradient-to-t from-white/20 to-white/0"
            style={{ height: `${h}%`, animationDelay: `${-i * 0.9}s`, animationDuration: `${5 + (i % 4) * 1.3}s` }}
          />
        ))}
      </div>
    </div>
  );
}
