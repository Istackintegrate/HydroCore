export interface NavItem {
  href: string;
  label: string;
  /** The user needs at least one of these permissions to see the item. An empty list means everyone sees it. */
  any: string[];
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

export const NAV: NavGroup[] = [
  { title: "Platform", items: [{ href: "/platform/applications", label: "Applications", any: ["platform:manage"] }, { href: "/platform", label: "Companies", any: ["platform:manage"] }, { href: "/platform/money", label: "Money requests", any: ["platform:manage"] }, { href: "/platform/subscriptions", label: "Subscriptions", any: ["platform:manage"] }] },
  { title: "Overview", items: [{ href: "/dashboard", label: "Dashboard", any: ["dashboard:read"] }, { href: "/assistant", label: "AI assistant", any: ["assistant:use"] }] },
  {
    title: "Stock",
    items: [
      { href: "/materials", label: "Raw materials", any: ["materials:read"] },
      { href: "/suppliers", label: "Suppliers", any: ["suppliers:read"] },
      { href: "/purchase-orders", label: "Purchase orders", any: ["procurement:read"] },
      { href: "/finished-goods", label: "Finished goods", any: ["inventory:read"] },
    ],
  },
  {
    title: "Production",
    items: [
      { href: "/production", label: "Batches and quality", any: ["production:read"] },
      { href: "/products", label: "Products", any: ["products:read"] },
      { href: "/equipment", label: "Equipment", any: ["equipment:read"] },
    ],
  },
  {
    title: "Sales",
    items: [
      { href: "/sell", label: "Sell now", any: ["sales:write"] },
      { href: "/customers", label: "Customers", any: ["customers:read"] },
      { href: "/sales-orders", label: "Sales orders", any: ["sales:read"] },
      { href: "/invoices", label: "Invoices", any: ["sales:read"] },
      { href: "/deliveries", label: "Deliveries", any: ["distribution:read"] },
    ],
  },
  {
    title: "Finance",
    items: [
      { href: "/finance", label: "Summary and debtors", any: ["finance:read"] },
      { href: "/expenses", label: "Expenses", any: ["expenses:read"] },
      { href: "/wallet", label: "Wallet", any: ["wallet:view"] },
      { href: "/payroll", label: "Staff pay", any: ["payroll:view"] },
    ],
  },
  {
    title: "Administration",
    items: [
      { href: "/security", label: "Security centre", any: ["security:read"] },
      { href: "/users", label: "Staff", any: ["users:read"] },
      { href: "/audit", label: "Audit log", any: ["audit:read"] },
      { href: "/subscription", label: "Subscription", any: ["subscription:manage"] },
    ],
  },
  { title: "Account", items: [{ href: "/settings", label: "Settings", any: [] }] },
];

export function visibleNav(can: (p: string) => boolean): NavGroup[] {
  return NAV.map((g) => ({ ...g, items: g.items.filter((i) => i.any.length === 0 || i.any.some(can)) })).filter((g) => g.items.length > 0);
}

/**
 * Whether the person may open a page. A page that belongs to a menu item needs that item's permission, so typing
 * an address by hand gets no further than clicking would. The longest matching item decides
 * (/platform/money is judged by its own rule, not by /platform). Pages outside the menu are open to everyone signed in.
 */
export function canOpen(pathname: string, can: (p: string) => boolean): boolean {
  let best: NavItem | null = null;
  for (const g of NAV) {
    for (const i of g.items) {
      if ((pathname === i.href || pathname.startsWith(`${i.href}/`)) && (!best || i.href.length > best.href.length)) best = i;
    }
  }
  return !best || best.any.length === 0 || best.any.some(can);
}
