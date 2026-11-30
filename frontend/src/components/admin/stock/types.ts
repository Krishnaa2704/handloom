/** Staff-only inventory and website-settings types, mirroring backend/app/schemas/{inventory,site}.py. */
import type { UserRef } from "@/lib/types";

export type LocationRef = { id: number; code: string; name: string };
export type LocationKind = "shop" | "warehouse";
export type StockLocation = LocationRef & {
  kind: LocationKind; is_active: boolean; workers: UserRef[]; units_on_hand: number; units_in_transit: number;
};
export type WorkerLocation = LocationRef & { kind: LocationKind; is_current: boolean };

export type StockItemRef = {
  product_id: number; variant_id: number | null; sku: string; product_name: string;
  variant_name: string | null; product_status: string; thumb_url?: string | null;
};
export type BalanceLocation = { location_id: number; code: string; name: string; on_hand: number; in_transit: number };
export type BalanceItem = { item: StockItemRef; total_on_hand: number; total_in_transit: number; locations: BalanceLocation[] };
export type ItemLookup = { item: StockItemRef; locations: BalanceLocation[] };

export type Movement = {
  id: number; kind: string; quantity: number; balance_after: number; location: LocationRef; item: StockItemRef;
  actor: { id?: number; full_name?: string } | null; reason: string | null; reference: string | null;
  transfer_id: number | null; created_at: string;
};
export type RecordResult = { movements: Movement[]; replayed: boolean };

export type CountPreviewLine = {
  row: number; sku: string; item: StockItemRef | null; has_record: boolean; current_on_hand: number;
  counted: number; difference: number; error: string | null;
};
export type CountPreview = { location: LocationRef; lines: CountPreviewLine[]; ok: boolean };

export type ImportRow = {
  row: number; sku: string; location_code: string; quantity: number | null; item: StockItemRef | null;
  current_on_hand: number | null; new_on_hand: number | null; errors: string[];
};
export type ImportPreview = {
  mode: "count" | "receipt"; rows: ImportRow[]; total_rows: number; error_rows: number; ok: boolean; preview_token: string;
};
export type ImportResult = { applied_rows: number; replayed: boolean };

export type TransferStatus = "draft" | "dispatched" | "received" | "cancelled";
export type Transfer = {
  id: number; reference: string; status: TransferStatus; from_location: LocationRef; to_location: LocationRef;
  note: string | null; items: { id: number; item: StockItemRef; quantity: number }[]; total_units: number;
  created_by: UserRef | null; created_at: string; dispatched_by: UserRef | null; dispatched_at: string | null;
  received_by: UserRef | null; received_at: string | null; cancelled_by: UserRef | null; cancelled_at: string | null;
};

export type SoldOutPolicy = "show" | "demote" | "hide";
export type SiteSettings = {
  store_name: string; whatsapp_number: string; phone: string | null; email: string | null; address: string | null;
  opening_hours: string | null; instagram_url: string | null; facebook_url: string | null; youtube_url: string | null;
  announcement_text: string | null; sold_out_policy: SoldOutPolicy; updated_at: string | null; updated_by: UserRef | null;
};

export type HomeSection = { key: string; title: string | null; label: string; is_visible: boolean; position: number };
export type Banner = {
  id: number; title: string; subtitle: string | null; link_path: string | null; link_label: string | null;
  image_url: string | null; thumb_url: string | null; image_width: number | null; image_height: number | null;
  image_alt: string | null; starts_at: string | null; ends_at: string | null; is_active: boolean; position: number;
  status: "live" | "scheduled" | "ended" | "hidden"; created_at: string; updated_at: string;
};
export type InstagramPost = {
  id: number; url: string; caption: string | null; thumb_url: string | null; image_width: number | null;
  image_height: number | null; is_active: boolean; position: number; created_at: string; updated_at: string;
};
export type HomepageAdmin = { sections: HomeSection[]; banners: Banner[]; instagram: InstagramPost[] };
