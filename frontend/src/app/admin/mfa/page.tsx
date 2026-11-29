"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button, Field, Spinner } from "@/components/admin/ui";
import { WovenBorder } from "@/components/shop/WovenBorder";
import { friendlyAuthError, useAuth } from "@/lib/auth";
import { emulatorUrl, emulatorCode } from "@/lib/firebase";

export default function MfaPage() {
  const router = useRouter();
  const { status, me, sendEnrolCode, finishEnrolCode, signOut } = useAuth();
  const [phone, setPhone] = useState("+91");
  const [verificationId, setVerificationId] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (status === "signed_out") router.replace("/admin/login");
    if (status === "ready") router.replace("/admin");
  }, [status, router]);

  if (status !== "needs_mfa") return <div className="grid min-h-screen place-items-center"><Spinner /></div>;

  async function guard(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (err) {
      setError(friendlyAuthError(err));
    } finally {
      setBusy(false);
    }
  }
  const e164 = phone.replace(/[\s-]/g, "");

  return (
    <main className="grid min-h-screen place-items-center bg-ink px-4 py-10">
      <div className="w-full max-w-md overflow-hidden rounded-lg bg-white shadow-xl">
        <WovenBorder />
        <div className="p-8">
          <h1 className="text-3xl">Set up two-step verification</h1>
          <p className="mt-3 text-muted">
            Admin accounts need a code from your phone at every sign-in. Signed in as <strong className="text-ink">{me?.email}</strong>.
          </p>
          {!verificationId ? (
            <form
              className="mt-6 space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                void guard(async () => setVerificationId(await sendEnrolCode(e164, "enrol-send")));
              }}
            >
              <Field label="Mobile number" hint="Include the country code, for example +91 98765 43210">
                <input className="field-input" type="tel" autoComplete="tel" required value={phone} onChange={(e) => setPhone(e.target.value)} />
              </Field>
              {error && <p role="alert" className="text-sm font-medium text-rani">{error}</p>}
              <Button id="enrol-send" type="submit" disabled={busy || e164.length < 10} className="w-full py-2.5">
                {busy ? "Sending…" : "Send code"}
              </Button>
            </form>
          ) : (
            <form
              className="mt-6 space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                void guard(() => finishEnrolCode(verificationId, code));
              }}
            >
              <Field label={`Code sent to ${e164}`}>
                <input className="field-input tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" maxLength={6} required value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
              </Field>
              {emulatorUrl && (
                <button type="button" className="text-sm text-neel underline" onClick={async () => setCode((await emulatorCode(verificationId)) ?? "")}>
                  Development: fill in the code from the Firebase emulator
                </button>
              )}
              {error && <p role="alert" className="text-sm font-medium text-rani">{error}</p>}
              <Button type="submit" disabled={busy || code.length < 6} className="w-full py-2.5">{busy ? "Verifying…" : "Turn on two-step verification"}</Button>
              <button type="button" className="text-sm text-muted underline" onClick={() => { setVerificationId(""); setCode(""); }}>Change number</button>
            </form>
          )}
          <button onClick={() => signOut()} className="mt-6 text-sm text-muted underline">Sign out</button>
        </div>
      </div>
    </main>
  );
}
