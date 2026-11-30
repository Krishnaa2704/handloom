"use client";

import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import { Notice } from "@/components/admin/stock/shared";
import type { SiteSettings, SoldOutPolicy } from "@/components/admin/stock/types";
import { Button, Card, ErrorNote, Field, PageTitle, Spinner } from "@/components/admin/ui";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { dateTime } from "@/lib/format";

type Form = Record<Exclude<keyof SiteSettings, "updated_at" | "updated_by" | "sold_out_policy">, string> & { sold_out_policy: SoldOutPolicy };
const KEYS = ["store_name", "whatsapp_number", "phone", "email", "address", "opening_hours", "instagram_url", "facebook_url", "youtube_url", "announcement_text"] as const;

const POLICIES: [SoldOutPolicy, string, string][] = [
  ["show", "Show normally", "Sold-out sarees stay where they are in listings, marked Sold out. Customers can still enquire."],
  ["demote", "Show last", "Sold-out sarees stay visible, marked Sold out, but move to the end of listings."],
  ["hide", "Hide from listings", "Sold-out sarees are left out of listings and search. A saree's own page still opens from a direct link."],
];

function toForm(s: SiteSettings): Form {
  return { ...Object.fromEntries(KEYS.map((k) => [k, s[k] ?? ""])), sold_out_policy: s.sold_out_policy } as Form;
}

function SettingsForm({ initial, onSaved }: { initial: SiteSettings; onSaved: (s: SiteSettings) => void }) {
  const { call } = useAuth();
  const { busy, error, setError, run } = useAction();
  const [form, setForm] = useState<Form>(() => toForm(initial));
  const [saved, setSaved] = useState(false);
  const base = toForm(initial);
  const changed = (Object.keys(form) as (keyof Form)[]).filter((k) => form[k] !== base[k]);
  const fe: Record<string, string> = error instanceof ApiError
    ? Object.fromEntries(error.fieldErrors.map((d) => [d.field, d.message.replace(/^Value error, /, "")])) : {};
  const input = (k: (typeof KEYS)[number], props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <input className={`field-input ${fe[k] ? "!border-rani" : ""}`} value={form[k]} aria-invalid={!!fe[k] || undefined}
      onChange={(e) => { setForm({ ...form, [k]: e.target.value }); setSaved(false); }} {...props} />
  );
  const area = (k: "address" | "opening_hours") => (
    <textarea className={`field-input h-24 ${fe[k] ? "!border-rani" : ""}`} maxLength={300} value={form[k]}
      onChange={(e) => { setForm({ ...form, [k]: e.target.value }); setSaved(false); }} />
  );
  return (
    <form className="space-y-6" onSubmit={(e) => {
      e.preventDefault();
      // Send only what changed; "" clears an optional field.
      const body = Object.fromEntries(changed.map((k) => [k, form[k]]));
      void run(async () => {
        const s = await call<SiteSettings>("/admin/settings", { method: "PATCH", body });
        setForm(toForm(s)); // the server normalises some values (links, phone, email)
        setSaved(true);
        onSaved(s);
      });
    }}>
      <Card title="Business details">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Shop name" error={fe.store_name}>{input("store_name", { required: true, maxLength: 80 })}</Field>
          <Field label="WhatsApp number" hint="Digits with country code, no + or spaces, e.g. 919876543210" error={fe.whatsapp_number}>{input("whatsapp_number", { required: true, inputMode: "numeric", maxLength: 20 })}</Field>
          <Field label="Phone (optional)" hint="Shown to customers, e.g. +91 98765 43210" error={fe.phone}>{input("phone", { type: "tel", maxLength: 32 })}</Field>
          <Field label="Email (optional)" error={fe.email}>{input("email", { type: "email" })}</Field>
          <Field label="Address (optional)" error={fe.address}>{area("address")}</Field>
          <Field label="Opening hours (optional)" error={fe.opening_hours}>{area("opening_hours")}</Field>
        </div>
      </Card>
      <Card title="Social links">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Instagram" hint="https://instagram.com/…" error={fe.instagram_url}>{input("instagram_url", { type: "url", maxLength: 300 })}</Field>
          <Field label="Facebook" hint="https://facebook.com/…" error={fe.facebook_url}>{input("facebook_url", { type: "url", maxLength: 300 })}</Field>
          <Field label="YouTube" hint="https://youtube.com/…" error={fe.youtube_url}>{input("youtube_url", { type: "url", maxLength: 300 })}</Field>
        </div>
      </Card>
      <Card title="Announcement bar">
        <Field label="Message at the top of every page (optional)" hint={`${form.announcement_text.length}/160. Plain text, one line. Leave empty to hide the bar.`} error={fe.announcement_text}>
          {input("announcement_text", { maxLength: 160 })}
        </Field>
      </Card>
      <Card title="Sold-out sarees">
        <fieldset>
          <legend className="sr-only">What customers see when a saree is sold out</legend>
          <div className="space-y-2">
            {POLICIES.map(([v, label, help]) => (
              <label key={v} className={`flex cursor-pointer gap-3 rounded border p-3 ${form.sold_out_policy === v ? "border-ink bg-mist" : "border-line"}`}>
                <input type="radio" name="sold_out_policy" className="mt-1" checked={form.sold_out_policy === v}
                  onChange={() => { setForm({ ...form, sold_out_policy: v }); setSaved(false); }} />
                <span><span className="font-semibold">{label}</span><span className="block text-sm text-muted">{help}</span></span>
              </label>
            ))}
          </div>
          {fe.sold_out_policy && <p className="mt-1 text-xs font-medium text-rani">{fe.sold_out_policy}</p>}
        </fieldset>
      </Card>
      <div className="sticky bottom-0 -mx-4 space-y-2 border-t border-line bg-mist/95 px-4 py-3 sm:mx-0">
        <ErrorNote error={error} />
        {saved && changed.length === 0 && <Notice>Settings saved.</Notice>}
        <div className="flex items-center gap-3">
          <Button type="submit" disabled={busy || changed.length === 0}>{busy ? "Saving…" : `Save ${changed.length || ""} change${changed.length === 1 ? "" : "s"}`}</Button>
          {changed.length > 0 && <Button variant="ghost" onClick={() => { setForm(base); setError(null); }}>Undo changes</Button>}
        </div>
      </div>
    </form>
  );
}

export default function SettingsPage() {
  const { data, setData, error, loading } = useStaffData<SiteSettings>("/admin/settings");
  return (
    <>
      <PageTitle title="Website settings" />
      {data?.updated_at && <p className="-mt-4 mb-4 text-sm text-muted">Last changed {dateTime(data.updated_at)}{data.updated_by ? ` by ${data.updated_by.full_name}` : ""}</p>}
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && <SettingsForm initial={data} onSaved={setData} />}
    </>
  );
}
