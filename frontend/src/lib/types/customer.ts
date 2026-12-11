import { titleCase } from "@/lib/format";

export interface Customer {
  id: number;
  name: string;
  business_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  customer_type: string;
  credit_limit_kobo: number;
  outstanding_kobo: number;
  is_active: boolean;
}

export const CUSTOMER_FIELDS = [
  { name: "name", label: "Contact name", type: "text" as const, required: true },
  { name: "business_name", label: "Business name", type: "text" as const },
  { name: "customer_type", label: "Customer type", type: "select" as const, required: true, options: ["retail", "wholesale", "distributor"].map((v) => ({ value: v, label: titleCase(v) })) },
  { name: "phone", label: "Phone", type: "text" as const, placeholder: "+234…" },
  { name: "email", label: "Email", type: "email" as const },
  { name: "address", label: "Address", type: "textarea" as const },
  { name: "credit_limit_kobo", label: "Credit limit", type: "kobo" as const, hint: "Amount in naira (₦). Leave empty for no credit." },
];
