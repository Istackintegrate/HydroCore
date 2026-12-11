export interface Supplier {
  id: number;
  name: string;
  contact_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  is_active: boolean;
  balance_kobo: number;
}

export const SUPPLIER_FIELDS = [
  { name: "name", label: "Supplier name", type: "text" as const, required: true },
  { name: "contact_name", label: "Contact person", type: "text" as const },
  { name: "phone", label: "Phone", type: "text" as const },
  { name: "email", label: "Email", type: "email" as const },
  { name: "address", label: "Address", type: "textarea" as const },
];
