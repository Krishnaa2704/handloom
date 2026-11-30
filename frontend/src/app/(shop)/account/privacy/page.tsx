"use client";

import { useState } from "react";

import { Notice, RequireCustomer } from "@/components/shop/AccountUI";
import { friendlyCustomerError, useCustomer } from "@/lib/customer-auth";
import type { DeletionRequest } from "@/lib/customer-types";
import { dateTime } from "@/lib/format";

function Privacy() {
  const { call, profile, setProfile } = useCustomer();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const requestedAt = profile?.deletion_requested_at ?? null;

  async function download() {
    setBusy(true);
    setError("");
    try {
      const data = await call<unknown>("/me/export");
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "handlooms-my-data.json";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(friendlyCustomerError(err));
    } finally {
      setBusy(false);
    }
  }

  async function requestDeletion() {
    if (!confirm("Ask Handlooms to delete your account and personal data? Our team will process the request.")) return;
    setBusy(true);
    setError("");
    try {
      const r = await call<DeletionRequest>("/me/delete-request", { body: { reason: reason.trim() || null } });
      if (profile) setProfile({ ...profile, deletion_requested_at: r.requested_at });
    } catch (err) {
      setError(friendlyCustomerError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-8 max-w-2xl space-y-8">
      <section>
        <h2 className="text-3xl">What we keep</h2>
        <p className="mt-2 text-muted">
          Your sign-in email, the profile details you enter, your saved sarees, the enquiries you send while signed in and your
          marketing choice. Sign-in itself is handled by Google Firebase. We use these details to reply to you and, only if you
          agree, to send occasional news.
        </p>
      </section>
      <section>
        <h2 className="text-3xl">Download your data</h2>
        <p className="mt-2 text-muted">A file with everything your account holds about you.</p>
        <button disabled={busy} onClick={() => void download()} className="mt-3 rounded-md bg-ink px-5 py-2.5 font-semibold text-white hover:bg-neel disabled:opacity-60">
          Download my data
        </button>
      </section>
      <section>
        <h2 className="text-3xl">Delete your account</h2>
        {requestedAt ? (
          <div className="mt-3">
            <Notice tone="ok">
              You asked us to delete your account on {dateTime(requestedAt)}. Our team will process it and let you know when it is done.
            </Notice>
          </div>
        ) : (
          <>
            <p className="mt-2 text-muted">
              Our team will delete your account and personal data and let you know when it is done. Until then you can keep
              using your account.
            </p>
            <label className="mt-3 block">
              <span className="text-sm font-medium">Anything you&rsquo;d like to tell us? (optional)</span>
              <textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} rows={3} className="field-input mt-1" />
            </label>
            <button disabled={busy} onClick={() => void requestDeletion()} className="mt-3 rounded-md border border-rani px-5 py-2.5 font-semibold text-rani hover:bg-[#fdf0f4] disabled:opacity-60">
              Request account deletion
            </button>
          </>
        )}
      </section>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}

export default function PrivacyPage() {
  return (
    <RequireCustomer>
      <Privacy />
    </RequireCustomer>
  );
}
