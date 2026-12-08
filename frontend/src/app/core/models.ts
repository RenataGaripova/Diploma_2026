/**
 * Типы ответов API (Django REST). Поля в snake_case, как их отдаёт сервер,
 * количества — строки с тремя знаками ("120.000"): так не теряется точность.
 */

export type UserRole = 'platform_admin' | 'admin' | 'warehouse_manager' | 'seller';

export interface WarehouseBrief {
  id: number;
  name: string;
  city: string;
}

export interface CurrentUser {
  id: number;
  phone: string;
  first_name: string;
  last_name: string;
  job_title: string;
  role: UserRole;
  company: number | null;
  company_name: string | null;
  warehouse: number | null;
  warehouse_detail: WarehouseBrief | null;
  has_multiple_warehouses: boolean;
}

export interface LoginResponse {
  access: string;
  user: CurrentUser;
}

export interface Page<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface ProductBrief {
  id: number;
  sku: string;
  name: string;
  unit: string;
  unit_display: string;
}

export interface EmployeeShort {
  id: number;
  full_name: string;
}

export interface ProductStock {
  warehouse: { id: number; name: string };
  quantity: string;
  reserved_quantity: string;
  available_quantity: string;
}

export interface Product {
  id: number;
  sku: string;
  name: string;
  unit: string;
  is_active: boolean;
  total_quantity: string;
  total_reserved: string;
  total_available: string;
  stocks: ProductStock[];
}

export interface StockRow {
  product: ProductBrief;
  warehouse: WarehouseBrief;
  quantity: string;
  reserved_quantity: string;
  available_quantity: string;
  min_quantity: string | null;
  is_low: boolean;
  updated_at: string;
}

export type ReservationStatus = 'pending' | 'approved' | 'rejected' | 'cancelled' | 'written_off';
export type DeliveryStatus = 'not_needed' | 'pending' | 'in_transit' | 'delivered';
export type ReservationAction =
  | 'approve'
  | 'reject'
  | 'ship'
  | 'receive'
  | 'release'
  | 'write_off'
  | 'answer';

export interface Reservation {
  id: number;
  status: ReservationStatus;
  delivery_status: DeliveryStatus;
  quantity: string;
  comment: string;
  review_comment: string;
  product: ProductBrief;
  source_warehouse: WarehouseBrief;
  destination_warehouse: WarehouseBrief;
  requested_by: EmployeeShort;
  reviewed_by: EmployeeShort | null;
  needs_delivery: boolean;
  is_awaiting_answer: boolean;
  source_available: string;
  created_at: string;
  reviewed_at: string | null;
  shipped_at: string | null;
  delivered_at: string | null;
  closed_at: string | null;
  next_reminder_at: string | null;
  last_reminder_at: string | null;
  actions: ReservationAction[];
}

export type PurchaseStatus = 'pending' | 'approved' | 'rejected' | 'ordered' | 'received' | 'cancelled';

export interface Purchase {
  id: number;
  status: PurchaseStatus;
  product: ProductBrief | null;
  product_name: string;
  display_name: string;
  quantity: string;
  comment: string;
  review_comment: string;
  destination_warehouse: WarehouseBrief;
  requested_by: EmployeeShort;
  reviewed_by: EmployeeShort | null;
  created_at: string;
  updated_at: string;
  next_statuses: PurchaseStatus[];
}

export type MovementType =
  | 'receipt'
  | 'adjustment'
  | 'reservation_write_off'
  | 'write_off'
  | 'transfer_out'
  | 'transfer_in';

export interface Movement {
  id: number;
  type: MovementType;
  quantity: string;
  product: ProductBrief;
  warehouse: WarehouseBrief;
  reservation: number | null;
  comment: string;
  created_by: EmployeeShort;
  created_at: string;
}

export interface Notification {
  id: number;
  type: string;
  message: string;
  is_read: boolean;
  reservation: number | null;
  purchase_request: number | null;
  created_at: string;
}

export interface Warehouse extends WarehouseBrief {
  address: string;
  is_active: boolean;
  employees_count: number;
  created_at: string;
}

export interface Employee {
  id: number;
  phone: string;
  first_name: string;
  last_name: string;
  full_name: string;
  job_title: string;
  role: UserRole;
  warehouse: WarehouseBrief | null;
  is_active: boolean;
  last_login: string | null;
  created_at: string;
}

export interface Invitation {
  id: number;
  phone: string;
  role: UserRole;
  warehouse: number | null;
  status: 'pending' | 'accepted' | 'cancelled';
  expires_at: string;
  created_at: string;
  invite_url?: string;
}

export interface InvitationPreview {
  company: string;
  phone: string;
  role: UserRole;
  warehouse: string | null;
  expires_at: string;
}

export interface Company {
  id: number;
  name: string;
  is_active: boolean;
  warehouses_count: number;
  employees_count: number;
  admins: EmployeeShort[];
  created_at: string;
}

export interface HistoryRecord {
  id: number;
  event: string;
  event_display: string;
  user: EmployeeShort | null;
  target: { kind: string; id: number; name: string } | null;
  comment: string;
  created_at: string;
}

export interface StockTotals {
  positions: number;
  quantity: string;
  reserved: string;
  available: string;
  low: number;
}

export interface ManagerDashboard {
  role: 'warehouse_manager';
  stock: StockTotals;
  pending_reservations: number;
  to_ship: number;
  to_receive: number;
  open_purchases: number;
}

export interface AdminDashboard {
  role: 'admin';
  stock: StockTotals;
  warehouses: (WarehouseBrief & StockTotals)[];
  pending_reservations: number;
  approved_reservations: number;
  in_transit: number;
  open_purchases: number;
  employees: number;
}

export interface SellerDashboard {
  role: 'seller';
  pending: number;
  approved: number;
  in_transit: number;
  awaiting_answer: number;
  open_purchases: number;
}

export interface LowStockItem {
  product: { id: number; name: string; sku: string; unit: string };
  warehouse: WarehouseBrief;
  available: string;
  min_quantity: string | null;
  outgoing_30_days: string;
  days_left: number | null;
  reason: 'below_min' | 'fast';
}

export interface AttentionItem {
  id: number;
  reason: 'awaiting_answer' | 'to_receive' | 'to_ship' | 'stale_pending' | 'delivered' | 'old_reserve';
  since: string | null;
  status: ReservationStatus;
  delivery_status: DeliveryStatus;
  product: { id: number; name: string; unit: string };
  quantity: string;
  source: string;
  destination: string;
  requested_by: string;
}

export interface StockSummary {
  warehouses: (WarehouseBrief & {
    positions: number;
    quantity: string;
    reserved: string;
    available: string;
    out_of_stock: number;
  })[];
  most_reserved: { id: number; name: string; unit: string; quantity: string; reserved: string; available: string; share_reserved: number }[];
  products: number;
}

export interface FoundProduct {
  product: string;
  sku: string;
  unit: string;
  city: string;
  warehouse: string;
  quantity: string;
  reserved: string;
  available: string;
}

export interface AssistantAnswer {
  reply: string;
  intent: 'low_stock' | 'attention' | 'stock_summary' | 'find_product' | 'help';
  data: unknown;
  source: 'rules' | 'gemini';
}
