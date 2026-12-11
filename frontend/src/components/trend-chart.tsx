import { formatKobo } from "@/lib/format";

export interface TrendPoint {
  day: string;
  bags_produced: number;
  sales_revenue_kobo: number;
}

/** Two small bar charts (bags produced, sales revenue) over the last 14 days; no chart library needed. */
export function TrendChart({ points, showSales }: { points: TrendPoint[]; showSales: boolean }) {
  const series = [
    { key: "bags_produced" as const, label: "Bags produced", color: "#0891b2", fmt: (n: number) => `${n.toLocaleString("en-NG")} bags` },
    ...(showSales ? [{ key: "sales_revenue_kobo" as const, label: "Sales revenue", color: "#059669", fmt: (n: number) => formatKobo(n) }] : []),
  ];
  return (
    <div className={`grid gap-6 ${series.length > 1 ? "md:grid-cols-2" : ""}`}>
      {series.map((s) => {
        const max = Math.max(1, ...points.map((p) => p[s.key]));
        const total = points.reduce((a, p) => a + p[s.key], 0);
        return (
          <figure key={s.key}>
            <figcaption className="mb-2 flex items-baseline justify-between text-xs text-slate-500">
              <span className="font-medium text-slate-700">{s.label}, last 14 days</span>
              <span>Total {s.fmt(total)}</span>
            </figcaption>
            <div className="flex h-28 items-end gap-1" role="img" aria-label={`${s.label} per day for the last ${points.length} days, total ${s.fmt(total)}`}>
              {points.map((p) => (
                <div key={p.day} className="group relative flex h-full flex-1 items-end">
                  <div className="w-full rounded-t" style={{ height: `${Math.max((p[s.key] / max) * 100, p[s.key] > 0 ? 3 : 0)}%`, backgroundColor: s.color }} />
                  <span className="pointer-events-none absolute -top-6 left-1/2 hidden -translate-x-1/2 whitespace-nowrap rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-white group-hover:block">
                    {p.day.slice(5)}: {s.fmt(p[s.key])}
                  </span>
                </div>
              ))}
            </div>
            <div className="mt-1 flex justify-between text-[10px] text-slate-400">
              <span>{points[0]?.day.slice(5)}</span>
              <span>{points[points.length - 1]?.day.slice(5)}</span>
            </div>
          </figure>
        );
      })}
    </div>
  );
}
