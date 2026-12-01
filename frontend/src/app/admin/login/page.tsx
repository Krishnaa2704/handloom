"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Button, Field } from "@/components/admin/ui";
import { TotpCodeForm } from "@/components/auth/TotpCodeForm";
import { WovenBorder } from "@/components/shop/WovenBorder";
import { friendlyAuthError, useAuth } from "@/lib/auth";
import { emulatorUrl } from "@/lib/firebase";
import type { MfaChallenge } from "@/lib/two-step";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const { status, me, signIn, resetPassword } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null);
  const [resetMode, setResetMode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");

  useEffect(() => {
    if (status === "ready" && me) {
      const next = params.get("next") ?? "";
      const home = me.is_admin ? "/admin" : "/admin/submissions";
      // Only follow ?next= if it belongs to this user's area (it may be left over from someone else's session).
      const workerPath = next.startsWith("/admin/submissions");
      const allowed = next.startsWith("/admin") && !next.startsWith("/admin/login") && (workerPath ? me.is_worker : me.is_admin);
      router.replace(allowed ? next : home);
    }
    if (status === "needs_mfa" || status === "needs_verification") router.replace("/admin/mfa");
  }, [status, me, params, router]);

  async function guard(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    setInfo("");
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
        <h1 className="mt-4 font-sans text-xl font-semibold">
          {challenge ? "Two-step login" : resetMode ? "Reset your password" : "Staff sign-in"}
        </h1>

        {challenge ? (
          <TotpCodeForm challenge={challenge} onCancel={() => setChallenge(null)} />
        ) : resetMode ? (
          <form
            className="mt-6 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void guard(async () => {
                await resetPassword(email);
                setInfo("If a staff account exists for this email, we've sent a link to reset the password. Your two-step login stays on.");
              });
            }}
          >
            <Field label="Email"><input className="field-input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            {error && <p role="alert" className="text-sm font-medium text-rani">{error}</p>}
            {info && <p role="status" className="text-sm">{info}</p>}
            <Button type="submit" disabled={busy} className="w-full py-2.5">{busy ? "Sending…" : "Send reset link"}</Button>
            <button type="button" className="text-sm text-muted underline" onClick={() => { setResetMode(false); setInfo(""); setError(""); }}>Back to sign in</button>
          </form>
        ) : (
          <form
            className="mt-6 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              void guard(async () => {
                const res = await signIn(email, password);
                if (res.mfa) setChallenge(res.mfa);
              });
            }}
          >
            <Field label="Email"><input className="field-input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <Field label="Password"><input className="field-input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
            {error && <p role="alert" className="text-sm font-medium text-rani">{error}</p>}
            <Button type="submit" disabled={busy} className="w-full py-2.5">{busy ? "Signing in…" : "Sign in"}</Button>
            <button type="button" className="text-sm text-muted underline" onClick={() => { setResetMode(true); setError(""); }}>Forgot password?</button>
          </form>
        )}

        {emulatorUrl && !challenge && !resetMode && (
          <div className="mt-8 rounded-md bg-mist p-4 text-sm">
            <p className="font-semibold">Local demo accounts</p>
            <p className="mt-1">Admin: admin@handlooms.local / Admin@12345</p>
            <p>Worker: weaver@handlooms.local / Worker@12345</p>
            <p className="mt-1 text-muted">Admins set up two-step login with an authenticator app on first sign-in. Emails (verification, password reset) appear in the emulator, not in an inbox.</p>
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
