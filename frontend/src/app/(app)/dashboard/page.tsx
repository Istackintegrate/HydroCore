"use client";

import Link from "next/link";

import { TrendChart, type TrendPoint } from "@/components/trend-chart";
import { Card, Empty, ErrorNote, PageHeader, Spinner, Stat, Table } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { formatKobo, formatNumber } from "@/lib/format";
import { useGet } from "@/lib/hooks";

interface Dashboard {
  date_from: string;
  date_to: string;
  production: {
    today_bags: number;
    period_bags: number;
    period_approved_bags: number;
    batches_awaiting_qc: number;
    rejected_batches: number;
    efficiency_pct: number | null;
    reject_rate_pct: number | null;
  };
  sales: {
    today_revenue_kobo: number;
    period_revenue_kobo: number;
    period_cash_received_kobo: number;
    draft_orders: number;
    pending_deliveries: number;
    top_products: Array<{ product_id: number; name: string; bags: number; revenue_kobo: number }>;
    top_customers: Array<{ customer_id: number; name: string; orders: number; revenue_kobo: number }>;
  };
  inventory: {
    raw_material_value_kobo: number;
    finished_goods_bags: number;
    finished_goods_value_kobo: number;
    damaged_bags_period: number;
    low_stock: Array<{ id: number; name: string; balance: number; unit: string; reorder_level: number }>;
  };
  finance: { receivables_kobo: number; payables_kobo: number; period_expenses_kobo: number } | null;
  open_security_alerts: number | null;
  trend: TrendPoint[];
}

const pct = (n: number | null) => (n === null ? "—" : `${n}%`);

export default function DashboardPage() {
  const { can } = useAuth();
  const { data, error, loading, reload } = useGet<Dashboard>("dashboard");

  if (loading && !data) return <Spinner label="Loading dashboard" />;
  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!data) return null;
  const { production: p, sales: s, inventory: i, finance: f } = data;

  return (
    <>
      <PageHeader title="Dashboard" subtitle={`Period ${data.date_from} to ${data.date_to} (month to date)`} />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Bags produced today" value={formatNumber(p.today_bags)} sub={`${formatNumber(p.period_bags)} this period`} />
        <Stat label="Awaiting QC approval" value={formatNumber(p.batches_awaiting_qc)} tone={p.batches_awaiting_qc > 0 ? "amber" : undefined} sub={`${p.rejected_batches} rejected batches`} />
        <Stat label="Revenue today" value={formatKobo(s.today_revenue_kobo)} sub={`${formatKobo(s.period_revenue_kobo)} this period`} />
        <Stat label="Cash received" value={formatKobo(s.period_cash_received_kobo)} sub="this period" />
        <Stat label="Finished goods" value={`${formatNumber(i.finished_goods_bags)} bags`} sub={formatKobo(i.finished_goods_value_kobo)} />
        <Stat label="Raw material value" value={formatKobo(i.raw_material_value_kobo)} />
        <Stat label="Production efficiency" value={pct(p.efficiency_pct)} sub={`Reject rate ${pct(p.reject_rate_pct)}`} />
        <Stat label="Open orders and deliveries" value={`${s.draft_orders} draft`} sub={`${s.pending_deliveries} deliveries pending`} />
        {f ? <Stat label="Receivables" value={formatKobo(f.receivables_kobo)} tone={f.receivables_kobo > 0 ? "amber" : undefined} sub="owed by customers" /> : null}
        {f ? <Stat label="Payables" value={formatKobo(f.payables_kobo)} sub="owed to suppliers" /> : null}
        {f ? <Stat label="Expenses" value={formatKobo(f.period_expenses_kobo)} sub="this period" /> : null}
        {data.open_security_alerts !== null ? (
          <Link href="/security" className="block">
            <Stat label="Open security alerts" value={data.open_security_alerts} tone={data.open_security_alerts > 0 ? "red" : undefined} sub="Open the security centre" />
          </Link>
        ) : null}
      </div>

      <Card title="Trend" className="mt-6">
        <TrendChart points={data.trend} showSales={can("sales:read")} />
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Low raw material stock">
          {i.low_stock.length === 0 ? (
            <Empty>Every material is above its reorder level.</Empty>
          ) : (
            <Table
              rows={i.low_stock}
              rowKey={(r) => r.id}
              columns={[
                { header: "Material", cell: (r) => r.name },
                { header: "Balance", align: "right", cell: (r) => `${formatNumber(r.balance)} ${r.unit}` },
                { header: "Reorder at", align: "right", cell: (r) => formatNumber(r.reorder_level) },
              ]}
            />
          )}
        </Card>
        <Card title="Top products this period">
          {s.top_products.length === 0 ? (
            <Empty>No sales yet this period.</Empty>
          ) : (
            <Table
              rows={s.top_products}
              rowKey={(r) => r.product_id}
              columns={[
                { header: "Product", cell: (r) => r.name },
                { header: "Bags", align: "right", cell: (r) => formatNumber(r.bags) },
                { header: "Revenue", align: "right", cell: (r) => formatKobo(r.revenue_kobo) },
              ]}
            />
          )}
        </Card>
        <Card title="Top customers this period">
          {s.top_customers.length === 0 ? (
            <Empty>No sales yet this period.</Empty>
          ) : (
            <Table
              rows={s.top_customers}
              rowKey={(r) => r.customer_id}
              columns={[
                { header: "Customer", cell: (r) => r.name },
                { header: "Orders", align: "right", cell: (r) => formatNumber(r.orders) },
                { header: "Revenue", align: "right", cell: (r) => formatKobo(r.revenue_kobo) },
              ]}
            />
          )}
        </Card>
      </div>
    </>
  );
}
