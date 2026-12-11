export const MATERIAL_CATEGORIES = ["packaging_film", "treatment_chemical", "filter", "cleaning_supply", "spare_part", "fuel", "other"] as const;

export interface Material {
  id: number;
  sku: string;
  name: string;
  category: string;
  unit: string;
  unit_cost_kobo: number;
  reorder_level: number;
  is_active: boolean;
  balance: number;
}

export interface Movement {
  id: number;
  movement_type: string;
  quantity: number;
  unit_cost_kobo: number;
  reason: string | null;
  expiry_date: string | null;
  created_at: string;
}
