"use client";

import { useState } from "react";

import { CONSENT_TEXT, Notice, RequireCustomer } from "@/components/shop/AccountUI";
import { ApiError } from "@/lib/api";
import { friendlyCustomerError, useCustomer } from "@/lib/customer-auth";
import type { CustomerProfile } from "@/lib/customer-types";
import { dateTime } from "@/lib/format";

function ProfileForm({ profile }: { profile: CustomerProfile }) {
  const { call, setProfile, sendVerification } = useCustomer();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  return (
    <form
      className="mt-8 max-w-lg space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        setBusy(true);
        setError("");
        setSaved("");
        try {
          const next = await call<CustomerProfile>("/me/profile", {
            method: "PATCH",
            body: {
              full_name: String(f.get("full_name") ?? ""), phone: String(f.get("phone") ?? ""),
              city: String(f.get("city") ?? ""), marketing_consent: f.get("consent") === "on",
            },
          });
          setProfile(next);
          setSaved("Profile saved.");
        } catch (err) {
          const fields = err instanceof ApiError ? err.fieldErrors.map((d) => d.message.replace(/^Value error, /, "")) : [];
          setError(fields[0] ?? friendlyCustomerError(err));
        } finally {
          setBusy(false);
        }
      }}
    >
      <div>
        <p className="text-sm font-medium">Email</p>
        <p>{profile.email} {profile.email_verified ? <span className="text-sm text-parrot">(verified)</span> : <span className="text-sm text-muted">(not verified)</span>}</p>
        {!profile.email_verified && (
          <button type="button" className="text-sm text-neel underline" onClick={() => sendVerification().then(() => setSaved("Verification email sent."), (err) => setError(friendlyCustomerError(err)))}>
            Send verification email
          </button>
        )}
      </div>
      <label className="block">
        <span className="text-sm font-medium">Full name</span>
        <input name="full_name" defaultValue={profile.full_name ?? ""} maxLength={120} autoComplete="name" className="field-input mt-1" />
      </label>
      <label className="block">
        <span className="text-sm font-medium">Phone (optional)</span>
        <input name="phone" type="tel" defaultValue={profile.phone ?? ""} maxLength={32} autoComplete="tel" className="field-input mt-1" />
      </label>
      <label className="block">
        <span className="text-sm font-medium">City (optional)</span>
        <input name="city" defaultValue={profile.city ?? ""} maxLength={120} autoComplete="address-level2" className="field-input mt-1" />
      </label>
      <fieldset className="rounded-md border border-line p-4">
        <legend className="px-1 text-sm font-medium">Marketing messages</legend>
        <label className="flex items-start gap-3 text-sm">
          <input name="consent" type="checkbox" defaultChecked={profile.marketing_consent} className="mt-1 h-4 w-4" />
          <span>{CONSENT_TEXT}</span>
        </label>
        {profile.marketing_consent_at && (
          <p className="mt-2 text-xs text-muted">
            {profile.marketing_consent ? "You agreed on " : "You said no on "}{dateTime(profile.marketing_consent_at)}.
          </p>
        )}
      </fieldset>
      <p className="text-sm text-muted">We use these details only to reply to your enquiries and, if you agree above, to send occasional news.</p>
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="ok">{saved}</Notice>}
      <button disabled={busy} className="rounded-md bg-ink px-6 py-3 font-semibold text-white hover:bg-neel disabled:opacity-60">
        {busy ? "Saving…" : "Save profile"}
      </button>
    </form>
  );
}

function Profile() {
  const { profile } = useCustomer();
  if (!profile) return <p className="mt-8 text-muted" role="status">Loading your profile… If this doesn&rsquo;t finish, reload the page.</p>;
  return <ProfileForm key={profile.joined_at} profile={profile} />;
}

export default function ProfilePage() {
  return (
    <RequireCustomer>
      <Profile />
    </RequireCustomer>
  );
}
