/** Types for the optional customer account (`/me/...`) and the admin customer list. */
import type { ProductCard } from "./types";

export type CustomerProfile = {
  email: string | null; email_verified: boolean; full_name: string | null; phone: string | null; city: string | null;
  marketing_consent: boolean; marketing_consent_at: string | null; joined_at: string; deletion_requested_at: string | null;
};
export type CustomerWishlist = { product_ids: number[]; items: ProductCard[] };
export type MyEnquiryItem = {
  product_name: string; product_sku: string; product_slug: string; variant_name: string | null;
  quantity: number; price_at_enquiry: string; product_available: boolean;
};
export type MyEnquiry = {
  reference: string; enquiry_type: "retail" | "wholesale"; channel: "form" | "whatsapp"; status: string;
  message: string | null; created_at: string; items: MyEnquiryItem[];
};
export type DeletionRequest = { status: "pending" | "handled"; requested_at: string; handled_at: string | null };
export type AdminCustomer = {
  id: number; email: string | null; email_verified: boolean; full_name: string | null; phone: string | null;
  city: string | null; marketing_consent: boolean; marketing_consent_at: string | null; joined_at: string;
  last_seen_at: string | null; enquiry_count: number;
  pending_deletion_request: { id: number; requested_at: string; reason: string | null } | null;
};
