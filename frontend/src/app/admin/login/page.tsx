"use client";

import type { MultiFactorResolver } from "firebase/auth";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Button, Field } from "@/components/admin/ui";
import { WovenBorder } from "@/components/shop/WovenBorder";
import { friendlyAuthError, useAuth } from "@/lib/auth";
import { emulatorUrl, emulatorCode } from "@/lib/firebase";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const { status, me, signIn, sendSignInCode, finishSignInCode } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [resolver, setResolver] = useState<MultiFactorResolver | null>(null);
  const [verificationId, setVerificationId] = useState("");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (status === "ready" && me) {
      const next = params.get("next") ?? "";
      const home = me.is_admin ? "/admin" : "/admin/submissions";
      // Only follow ?next= if it belongs to this user's area (it may be left over from someone else's session).
      const workerPath = next.startsWith("/admin/submissions");
      const allowed = next.startsWith("/admin") && !next.startsWith("/admin/login") && (workerPath ? me.is_worker : me.is_admin);
      router.replace(allowed ? next : home);
    }
    if (status === "needs_mfa") router.replace("/admin/mfa");
  }, [status, me, params, router]);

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

  return (
    <div className="w-full max-w-md overflow-hidden rounded-lg bg-white shadow-xl">
      <WovenBorder />
      <div className="p-8">
        <Link href="/" className="display text-3xl">Handlooms</Link>
        <h1 className="mt-4 font-sans text-xl font-semibold">{resolver ? "Enter your verification code" : "Staff sign-in"}</h1>

        {!resolver ? (
          <form
            className="mt-6 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void guard(async () => {
                const res = await signIn(email, password);
                if (res.resolver) {
                  const sent = await sendSignInCode(res.resolver, "mfa-send");
                  setVerificationId(sent.verificationId);
                  setPhone(sent.phone);
                  setResolver(res.resolver);
                }
              });
            }}
          >
            <Field label="Email"><input className="field-input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <Field label="Password"><input className="field-input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
            {error && <p role="alert" className="text-sm font-medium text-rani">{error}</p>}
            <Button id="mfa-send" type="submit" disabled={busy} className="w-full py-2.5">{busy ? "Signing in…" : "Sign in"}</Button>
          </form>
        ) : (
          <form
            className="mt-6 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void guard(() => finishSignInCode(resolver, verificationId, code));
            }}
          >
            <p className="text-muted">We sent a 6-digit code to {phone || "your phone"}.</p>
            <Field label="Code">
              <input className="field-input tracking-[0.4em]" inputMode="numeric" autoComplete="one-time-code" maxLength={6} required value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            </Field>
            {emulatorUrl && (
              <button type="button" className="text-sm text-neel underline" onClick={async () => setCode((await emulatorCode(verificationId)) ?? "")}>
                Development: fill in the code from the Firebase emulator
              </button>
            )}
            {error && <p role="alert" className="text-sm font-medium text-rani">{error}</p>}
            <Button type="submit" disabled={busy || code.length < 6} className="w-full py-2.5">{busy ? "Verifying…" : "Verify and continue"}</Button>
            <button type="button" className="text-sm text-muted underline" onClick={() => { setResolver(null); setCode(""); }}>Use a different account</button>
          </form>
        )}

        {emulatorUrl && !resolver && (
          <div className="mt-8 rounded-md bg-mist p-4 text-sm">
            <p className="font-semibold">Local demo accounts</p>
            <p className="mt-1">Admin: admin@handlooms.local / Admin@12345</p>
            <p>Worker: weaver@handlooms.local / Worker@12345</p>
            <p className="mt-1 text-muted">Admins set up two-step verification on first sign-in. Codes appear in the emulator log.</p>
          </div>
        )}
      </div>
    </div>
  );
}

export default function LoginPage() {
  return (
    <main className="grid min-h-screen place-items-center bg-ink px-4 py-10">
      <Suspense>
        <LoginForm />
      </Suspense>
    </main>
  );
}
