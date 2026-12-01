export type Page<T> = { items: T[]; total: number; page: number; page_size: number; pages: number };

export type Category = {
  id: number; name: string; slug: string; description: string | null; region: string | null;
  sort_order: number; is_active: boolean; product_count?: number; cover_url?: string | null;
};
export type Material = { id: number; name: string; slug: string; description: string | null; is_active: boolean };
export type Color = { id: number; name: string; slug: string; hex: string; is_active: boolean };
export type Tag = { id: number; name: string; slug: string };

export type ImagePublic = {
  id: number; url: string; thumb_url: string; kind: string; is_ai: boolean;
  alt_text: string | null; width: number; height: number;
};

export type ProductCard = {
  id: number; name: string; slug: string; price: number; compare_at_price: number | null; currency: string;
  availability: Availability; is_featured: boolean; weave_type: string | null;
  category: Category | null; material: Material | null; primary_color: Color | null;
  image: ImagePublic | null; hover_image: ImagePublic | null; has_ai_preview: boolean; published_at: string | null;
  media_published_at?: string | null;
  /** Derived from stock; never a count. */
  availability_state?: AvailabilityState;
};

export type Variant = {
  id: number; name: string; sku: string; color: Color | null; price: number; availability: Availability; image_id: number | null;
  availability_state?: AvailabilityState;
};

export type ProductDetail = ProductCard & {
  sku: string; short_description: string | null; description: string | null; pattern: string | null;
  occasion: string | null; region: string | null; border_type: string | null; pallu_details: string | null;
  zari_details: string | null; length_m: number | null; width_m: number | null; has_blouse_piece: boolean;
  blouse_description: string | null; care_instructions: string | null; handloom_verified: boolean;
  artisan_info: string | null; limited_availability: boolean; secondary_colors: Color[]; tags: Tag[];
  images: ImagePublic[]; variants: Variant[];
};

export type Availability = "in_stock" | "made_to_order" | "out_of_stock";
export type AvailabilityState = "available" | "limited" | "confirm" | "sold_out";

export type FacetItem = { slug: string; name: string; count: number; hex?: string | null };
export type Facets = {
  categories: FacetItem[]; materials: FacetItem[]; colors: FacetItem[]; occasions: FacetItem[];
  price_min: number; price_max: number;
};
export type Suggestion = { name: string; slug: string; price: number; thumb_url: string | null; category: string | null };
export type SiteInfo = {
  whatsapp_number: string; store_email: string; store_phone: string; store_address: string;
  // Admin-edited business settings ("" / null when not set).
  store_name?: string; opening_hours?: string | null; instagram_url?: string | null;
  facebook_url?: string | null; youtube_url?: string | null; announcement_text?: string | null;
};

// ---------- staff ----------
export type Me = {
  id: number; email: string; full_name: string; roles: string[];
  is_admin: boolean; is_worker: boolean; mfa_passed: boolean; mfa_required: boolean;
  mfa_enrolled: boolean; email_verified: boolean;
};
export type UserRef = { id: number; full_name: string; email: string };

export type ProductStatus =
  | "draft" | "submitted" | "under_review" | "changes_requested"
  | "approved" | "published" | "rejected" | "archived";

export type ImageStaff = {
  id: number; url: string; thumb_url: string; kind: "original" | "ai_generated"; status: "pending" | "approved" | "rejected";
  alt_text: string | null; sort_order: number; width: number; height: number; file_size: number;
  original_filename: string | null; uploaded_by_id: number | null; created_at: string;
};
export type VariantStaff = {
  id: number | null; name: string; sku: string; color_id: number | null; price_override: number | null;
  availability: Availability; image_id: number | null;
};
export type ReviewEntry = {
  id: number; action: string; from_status: string | null; to_status: string | null;
  comment: string | null; author: UserRef | null; created_at: string;
};
export type ProductStaffListItem = {
  id: number; sku: string; name: string; slug: string; status: ProductStatus; price: number; availability: Availability;
  category: string | null; thumb_url: string | null; image_count: number; created_by: UserRef | null;
  submitted_by: UserRef | null; submitted_at: string | null; updated_at: string; rejection_reason: string | null;
};
export type ProductStaff = {
  id: number; sku: string; name: string; slug: string; status: ProductStatus;
  short_description: string | null; description: string | null; price: number; compare_at_price: number | null;
  currency: string; availability: Availability; stock_quantity: number | null; is_featured: boolean;
  category_id: number | null; material_id: number | null; primary_color_id: number | null;
  secondary_color_ids: number[]; tags: string[]; pattern: string | null; occasion: string | null;
  region: string | null; search_keywords: string | null; weave_type: string | null; border_type: string | null;
  pallu_details: string | null; zari_details: string | null; length_m: number | null; width_m: number | null;
  has_blouse_piece: boolean; blouse_description: string | null; care_instructions: string | null;
  handloom_verified: boolean; artisan_info: string | null; images: ImageStaff[]; variants: VariantStaff[];
  created_by: UserRef | null; submitted_by: UserRef | null; submitted_at: string | null; reviewed_at: string | null;
  approved_at: string | null; rejection_reason: string | null; published_at: string | null; archived_at: string | null;
  created_at: string; updated_at: string; reviews: ReviewEntry[]; allowed_actions: string[]; can_edit: boolean;
};
export type AssistIssue = { field: string; severity: "error" | "warning" | "info"; message: string };
export type AssistResult = {
  ready_to_submit: boolean; issues: AssistIssue[]; note: string;
  suggestions: {
    short_description: string | null; description: string | null; tags: string[];
    search_keywords: string | null; alt_texts: Record<string, string>;
  };
};
export type AIOutput = {
  id: number; review_status: "pending" | "approved" | "rejected"; rejection_reason: string | null;
  reviewed_at: string | null; image: ImageStaff | null; metadata: Record<string, unknown>;
};
export type AIJob = {
  id: number; product_id: number; product_name: string; product_status: ProductStatus; source_image: ImageStaff | null;
  requested_by: UserRef | null; provider: string; status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  prompt: string; params: Record<string, string | null>; attempts: number; error_message: string | null;
  started_at: string | null; finished_at: string | null; created_at: string; outputs: AIOutput[]; can_retry: boolean;
};
export type EnquiryItem = {
  product_id: number | null; product_name: string; product_sku: string; product_slug: string;
  variant_name: string | null; quantity: number; price_at_enquiry: string;
};
export const ENQUIRY_STATUSES = ["initiated", "new", "contacted", "quoted", "converted", "closed", "spam"] as const;
export type EnquiryStatus = (typeof ENQUIRY_STATUSES)[number];
export type Enquiry = {
  id: number; reference: string; enquiry_type: "retail" | "wholesale"; business_name: string | null;
  quoted_amount: string | null; quote_valid_until: string | null;
  name: string | null; email: string | null; phone: string | null; city: string | null;
  message: string | null; channel: "form" | "whatsapp"; status: EnquiryStatus;
  staff_notes: string | null; handled_by: UserRef | null; items: EnquiryItem[]; created_at: string; updated_at: string;
};
export type Staff = {
  id: number; email: string; full_name: string; phone: string | null; roles: string[]; is_active: boolean;
  has_login: boolean; last_login_at: string | null; created_at: string;
};
export type AuditEntry = {
  id: number; action: string; entity_type: string; entity_id: string | null; details: Record<string, unknown>;
  ip_address: string | null; actor: { id: number; full_name: string } | null; created_at: string;
};
export type Dashboard = {
  products_by_status: Record<ProductStatus, number>; awaiting_review: number; ai_pending_review: number;
  ai_failed: number; new_enquiries: number; enquiries_last_7_days: number; subscribers: number;
  incomplete_published: number; recent_activity: AuditEntry[];
};
