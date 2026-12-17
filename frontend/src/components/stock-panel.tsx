/** Decorative, illustrative stock panel. Sample figures only; hidden from assistive tech. */
const ROWS = [
  { name: "Packaging film", qty: "412 rolls", pct: 82, low: false },
  { name: "Printed labels", qty: "9,800 pcs", pct: 64, low: false },
  { name: "Cartons, 20 pack", qty: "36 left", pct: 14, low: true },
  { name: "Finished goods", qty: "1,240 bags", pct: 71, low: false },
];

export function StockPanel({ dark = false }: { dark?: boolean }) {
  return (
    <div aria-hidden="true" className="relative">
      <div className={`rounded-2xl p-6 shadow-2xl sm:p-7 ${dark ? "bg-white/10 ring-1 ring-white/15 backdrop-blur" : "bg-white ring-1 ring-slate-200"}`}>
        <div className="flex items-center justify-between">
          <p className={`font-display text-lg font-semibold ${dark ? "text-white" : "text-slate-900"}`}>Stock levels</p>
          <span className={`text-xs ${dark ? "text-brand-200" : "text-slate-400"}`}>Sample data</span>
        </div>
        <ul className="mt-6 space-y-6">
          {ROWS.map((r, i) => (
            <li key={r.name}>
              <div className="mb-2 flex items-baseline justify-between text-[15px]">
                <span className={dark ? "text-white" : "text-slate-800"}>{r.name}</span>
                <span className={r.low ? "font-semibold text-signal-500" : dark ? "text-brand-200" : "text-slate-500"}>{r.qty}</span>
              </div>
              <div className={`h-3 overflow-hidden rounded-full ${dark ? "bg-white/15" : "bg-slate-100"}`}>
                <div
                  className={`stk-bar h-full rounded-full ${r.low ? "stk-low bg-signal-400" : dark ? "bg-white" : "bg-brand-600"}`}
                  style={{ width: `${r.pct}%`, animationDelay: `${0.25 + i * 0.12}s` }}
                />
              </div>
            </li>
          ))}
        </ul>
      </div>
      <div className="absolute -right-3 -top-4 flex items-center gap-2 rounded-xl bg-white px-3 py-2 text-xs font-medium text-slate-800 shadow-lg ring-1 ring-slate-200 sm:-right-6">
        <span className="h-2 w-2 rounded-full bg-signal-400" />
        Cartons are below reorder level
      </div>
    </div>
  );
}
