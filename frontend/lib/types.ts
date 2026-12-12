export type Role = "customer" | "vendor" | "admin";
export type VendorStatus = "pending" | "approved" | "rejected" | "suspended";
export type OrderStatus =
  | "pending"
  | "confirmed"
  | "packed"
  | "shipped"
  | "delivered"
  | "cancelled"
  | "processing";

export interface VendorBrief {
  id: number;
  store_name: string;
  slug: string;
  status: VendorStatus;
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  created_at: string;
  vendor: VendorBrief | null;
}

export interface Category {
  id: number;
  name: string;
  slug: string;
  parent_id: number | null;
}

export interface Product {
  id: number;
  name: string;
  description: string | null;
  image_url: string | null;
  unit: string | null;
  price: number;
  mrp: number | null;
  discount_pct: number | null;
  is_active: boolean;
  stock: number;
  category: Category | null;
  vendor: VendorBrief;
  created_at: string;
  updated_at: string;
}

export interface ProductPage {
  total: number;
  page: number;
  page_size: number;
  items: Product[];
}

export interface OrderItem {
  id: number;
  product_id: number | null;
  product_name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
}

export interface VendorOrder {
  id: number;
  order_id: number;
  vendor: VendorBrief;
  status: OrderStatus;
  subtotal: number;
  commission_rate: number;
  commission_amount: number;
  vendor_payout: number;
  items: OrderItem[];
  created_at: string;
  updated_at: string;
  shipping_name?: string;
  shipping_phone?: string;
  shipping_address?: string;
}

export interface Payment {
  id: number;
  amount: number;
  method: string;
  provider: string;
  provider_ref: string | null;
  status: string;
  refunded_amount: number;
}

export interface Order {
  id: number;
  status: OrderStatus;
  subtotal: number;
  delivery_fee: number;
  total: number;
  shipping_name: string;
  shipping_phone: string;
  shipping_address: string;
  payment_method: string;
  created_at: string;
  vendor_orders: VendorOrder[];
  payments: Payment[];
  customer_email?: string;
}

export interface VendorProfile {
  id: number;
  store_name: string;
  slug: string;
  description: string | null;
  phone: string | null;
  gstin: string | null;
  status: VendorStatus;
  rejection_reason: string | null;
  commission_rate: number;
  approved_at: string | null;
  created_at: string;
  owner_email?: string | null;
  owner_name?: string | null;
  product_count?: number;
}

export interface Earnings {
  gross_sales: number;
  commission: number;
  net_earnings: number;
  settled: number;
  pending_settlement: number;
  orders_by_status: Record<string, number>;
  low_stock: { id: number; name: string; quantity: number }[];
}

export interface Settlement {
  id: number;
  vendor_id: number;
  vendor_name: string | null;
  period_start: string;
  period_end: string;
  orders_count: number;
  gross_amount: number;
  commission_amount: number;
  net_payout: number;
  status: "pending" | "paid";
  reference: string | null;
  created_at: string;
  paid_at: string | null;
}

export interface Commission {
  id: number;
  vendor_order_id: number;
  vendor_id: number;
  rate: number;
  gross_amount: number;
  amount: number;
  status: "accrued" | "settled" | "reversed";
  settlement_id: number | null;
  created_at: string;
}

// ---- price comparison
export interface Platform {
  id: number;
  name: string;
  slug: string;
  base_url: string;
  color: string;
}

export interface PlatformPrice {
  platform: Platform;
  external_title: string;
  url: string | null;
  price: number;
  mrp: number | null;
  discount_pct: number | null;
  in_stock: boolean;
  delivery_eta_minutes: number | null;
  scraped_at: string;
  is_lowest: boolean;
}

export interface CompareProduct {
  id: number;
  name: string;
  brand: string | null;
  quantity_label: string | null;
  category: string | null;
  image_url: string | null;
  prices: PlatformPrice[];
  lowest_price: number | null;
  lowest_platform: string | null;
  highest_price: number | null;
  savings: number | null;
  last_updated: string | null;
}

export interface CompareSearch {
  query: string;
  pincode: string;
  total: number;
  items: CompareProduct[];
}

export interface CartCompare {
  platforms: {
    platform: Platform;
    total: number;
    available_items: number;
    missing_items: string[];
    max_eta_minutes: number | null;
    complete: boolean;
  }[];
  best_complete_platform: string | null;
  best_split_total: number;
}

export interface ScrapeRun {
  id: number;
  platform_id: number;
  mode: string;
  status: string;
  query_count: number;
  items_found: number;
  items_matched: number;
  error: string | null;
  started_at: string;
  finished_at: string | null;
}
