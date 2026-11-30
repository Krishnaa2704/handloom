/** Shared helpers for customer enquiries (form, WhatsApp, basket). */
import { useRef } from "react";

export type EnquiryType = "retail" | "wholesale";
export type EnquiryItemIn = { product_id: number; variant_id?: number | null; quantity?: number };
export type EnquiryCreated = {
  id: number; reference: string | null; whatsapp_url: string | null;
  /** True when the enquiry was saved to the signed-in customer's account. */
  linked_to_account?: boolean;
};

export const RETAIL_MAX_QTY = 10;
export const WHOLESALE_MAX_QTY = 5000;

function randomKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

/**
 * One idempotency key per distinct enquiry. Retries, double-taps and slow networks
 * reuse the key, so the server records the enquiry once. Changing the items or the
 * enquiry type, or calling `renew()` after success, starts a new enquiry.
 */
export function useIdempotencyKey(signature: string) {
  const ref = useRef<{ sig: string; key: string } | null>(null);
  return {
    get(): string {
      if (!ref.current || ref.current.sig !== signature) ref.current = { sig: signature, key: randomKey() };
      return ref.current.key;
    },
    renew() {
      ref.current = null;
    },
  };
}
