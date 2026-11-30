"use client";

import { useState } from "react";

import { api, ApiError } from "@/lib/api";
import { useCustomer } from "@/lib/customer-auth";
import { type EnquiryCreated, type EnquiryItemIn, type EnquiryType, useIdempotencyKey } from "@/lib/enquiry";

export function EnquiryForm({
  items,
  intro,
  onSent,
  compact = false,
  enquiryType = "retail",
}: {
  items: EnquiryItemIn[];
  intro?: string;
  onSent?: () => void;
  compact?: boolean;
  enquiryType?: EnquiryType;
}) {
  const wholesale = enquiryType === "wholesale";
  const idem = useIdempotencyKey(JSON.stringify([enquiryType, items]));
  const [busy, setBusy] = useState(false);
  const customer = useCustomer();
  const profile = customer.profile;
  const [done, setDone] = useState<string | null>(null);
  const [linked, setLinked] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  if (done !== null) {
    return (
      <div role="status" className="rounded-lg border border-parrot/40 bg-parrot/5 p-5">
        <p className="font-semibold text-parrot">Enquiry sent</p>
        <p className="mt-1 text-muted">
          We&rsquo;ll reply within one working day{wholesale ? " with a quotation" : ""}. Your reference is{" "}
          <strong className="text-ink">{done}</strong>. Please mention it if you contact us again.
        </p>
        {linked && <p className="mt-1 text-muted">It&rsquo;s saved under <a href="/account/enquiries" className="underline">My enquiries</a>.</p>}
      </div>
    );
  }

  return (
    <form
      key={profile ? "account" : "guest"}
      className="space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        setBusy(true);
        setError(null);
        setFieldErrors({});
        try {
          const res = await api<EnquiryCreated>("/enquiries", {
            token: await customer.getToken(),
            body: {
              channel: "form",
              enquiry_type: enquiryType,
              business_name: f.get("business_name") || null,
              idempotency_key: idem.get(),
              name: f.get("name"),
              email: f.get("email") || null,
              phone: f.get("phone") || null,
              city: f.get("city") || null,
              message: f.get("message") || null,
              website: f.get("website") || null,
              items,
            },
          });
          setLinked(!!res.linked_to_account);
          setDone(res.reference ?? "");
          idem.renew();
          onSent?.();
        } catch (err) {
          if (err instanceof ApiError) {
            const fe: Record<string, string> = {};
            err.fieldErrors.forEach((d) => (fe[d.field || "form"] = d.message.replace(/^Value error, /, "")));
            setFieldErrors(fe);
            setError(fe.form ?? err.message);
          } else setError("Couldn't send your enquiry. Try again.");
        } finally {
          setBusy(false);
        }
      }}
    >
      {intro && <p className="text-muted">{intro}</p>}
      <div className={`grid gap-3 ${compact ? "" : "sm:grid-cols-2"}`}>
        <Input name="name" label="Your name" required error={fieldErrors.name} autoComplete="name" defaultValue={profile?.full_name ?? ""} />
        <Input name="city" label="City (optional)" autoComplete="address-level2" defaultValue={profile?.city ?? ""} />
        {wholesale && <Input name="business_name" label="Shop or business name (optional)" autoComplete="organization" />}
        <Input name="email" type="email" label="Email" error={fieldErrors.email} autoComplete="email" defaultValue={customer.email ?? ""} />
        <Input name="phone" type="tel" label="Phone" error={fieldErrors.phone} autoComplete="tel" defaultValue={profile?.phone ?? ""} />
      </div>
      <p className="text-sm text-muted">Add an email or a phone number, whichever you prefer.</p>
      <label className="block">
        <span className="text-sm font-medium">Message</span>
        <textarea name="message" rows={compact ? 3 : 4} maxLength={2000} className="field-input mt-1" placeholder={wholesale ? "Delivery city, required date, colour mix, GST details…" : "Blouse stitching, delivery date, colour questions…"} />
      </label>
      <input type="text" name="website" tabIndex={-1} autoComplete="off" className="hidden" aria-hidden="true" />
      {error && <p role="alert" className="text-sm text-rani">{error}</p>}
      <button disabled={busy} className="w-full rounded-md bg-ink px-6 py-3 font-semibold text-white hover:bg-neel disabled:opacity-60">
        {busy ? "Sending…" : wholesale ? "Request wholesale quotation" : "Send enquiry"}
      </button>
    </form>
  );
}

function Input({ label, error, ...props }: React.InputHTMLAttributes<HTMLInputElement> & { label: string; error?: string }) {
  return (
    <label className="block">
      <span className="text-sm font-medium">{label}</span>
      <input {...props} aria-invalid={!!error} className="field-input mt-1" />
      {error && <span className="text-sm text-rani">{error}</span>}
    </label>
  );
}
