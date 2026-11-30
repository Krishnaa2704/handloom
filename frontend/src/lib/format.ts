const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });

export const money = (v: number | null | undefined) => (v == null ? "" : inr.format(v));

export const availabilityLabel: Record<string, string> = {
  in_stock: "Ready to ship",
  made_to_order: "Woven to order",
  out_of_stock: "Sold out",
};

/** Public availability, derived from stock. Text labels, so colour is never the only cue. */
export const availabilityStateLabel: Record<string, string> = {
  available: "Available",
  limited: "Limited availability",
  confirm: "Confirm availability",
  sold_out: "Sold out",
};

export const statusLabel: Record<string, string> = {
  initiated: "WhatsApp opened",
  quoted: "Quoted",
  converted: "Converted",
  spam: "Spam",
  draft: "Draft",
  submitted: "Submitted",
  under_review: "In review",
  changes_requested: "Changes requested",
  approved: "Approved",
  published: "Published",
  rejected: "Rejected",
  archived: "Archived",
};

export const actionLabel: Record<string, string> = {
  submit: "Submit for review",
  start_review: "Start review",
  approve: "Approve",
  request_changes: "Request changes",
  reject: "Reject",
  publish: "Publish",
  unpublish: "Unpublish",
  archive: "Archive",
  restore: "Restore as draft",
  reopen: "Reopen as draft",
  comment: "Add comment",
};

export function dateTime(v: string | null | undefined) {
  if (!v) return "";
  return new Date(v).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function discount(price: number, compare: number | null) {
  if (!compare || compare <= price) return null;
  return Math.round(((compare - price) / compare) * 100);
}

export function whatsappLink(number: string, text: string) {
  return `https://wa.me/${number}?text=${encodeURIComponent(text)}`;
}
