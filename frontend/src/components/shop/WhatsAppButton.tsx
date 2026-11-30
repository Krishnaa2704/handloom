"use client";

import { useState } from "react";

import { api } from "@/lib/api";
import { useCustomer } from "@/lib/customer-auth";
import { type EnquiryCreated, type EnquiryItemIn, type EnquiryType, useIdempotencyKey } from "@/lib/enquiry";

/**
 * Records the lead, then opens WhatsApp with the saree details prefilled.
 * Pressing it again for the same list reopens the same enquiry instead of creating another.
 */
export function WhatsAppButton({
  items,
  label = "Ask on WhatsApp",
  className = "",
  enquiryType = "retail",
}: {
  items: EnquiryItemIn[];
  label?: string;
  className?: string;
  enquiryType?: EnquiryType;
}) {
  const idem = useIdempotencyKey(JSON.stringify([enquiryType, items]));
  const customer = useCustomer();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className={className}>
      <button
        type="button"
        disabled={busy || items.length === 0}
        onClick={async () => {
          setBusy(true);
          setError(null);
          const win = window.open("about:blank", "_blank");
          try {
            const res = await api<EnquiryCreated>("/enquiries", {
              token: await customer.getToken(),
              body: {
                channel: "whatsapp", enquiry_type: enquiryType, items, idempotency_key: idem.get(),
              },
            });
            const url = res.whatsapp_url!;
            if (win) win.location.href = url;
            else window.location.href = url;
          } catch (err) {
            win?.close();
            setError((err as Error).message);
          } finally {
            setBusy(false);
          }
        }}
        className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-parrot px-6 py-3 font-semibold text-white hover:bg-[#256a42] disabled:opacity-60"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8s-.4-.1-.6.1-.7.8-.8 1-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3a.5.5 0 0 0 0-.5l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6a2.7 2.7 0 0 0 1.8-1.2 2.2 2.2 0 0 0 .1-1.3c0-.1-.2-.2-.5-.3z" /></svg>
        {busy ? "Opening WhatsApp…" : label}
      </button>
      {error && <p role="alert" className="mt-2 text-sm text-rani">{error}</p>}
    </div>
  );
}
