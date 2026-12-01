"use client";

/* eslint-disable @next/next/no-img-element -- the QR code is a local data: URL, not an optimisable image */
import type { Auth, User } from "firebase/auth";
import { useState } from "react";

import {
  enrolledFactors,
  finishTotpEnrolment,
  type MfaChallenge,
  reauthenticate,
  startTotpEnrolment,
  type TotpEnrolment,
} from "@/lib/two-step";

import { CodeInput, ErrorText, PrimaryButton, errorText } from "./bits";
import { TotpCodeForm } from "./TotpCodeForm";

type Step = "idle" | "reauth" | "reauth_code" | "scan";

/**
 * Set up an authenticator app (Google Authenticator, Microsoft Authenticator, a password manager…):
 * scan a QR code or type the key, then confirm with a code. Lists the authenticators already added
 * and encourages a second one, because Firebase has no backup codes.
 */
export function TotpSetup({ auth, user, issuer = "Handlooms", onEnrolled, onNeedsVerification }: {
  auth: Auth;
  user: User;
  issuer?: string;
  onEnrolled?: () => void | Promise<void>;
  onNeedsVerification?: () => void;
}) {
  const [factors, setFactors] = useState(() => enrolledFactors(user));
  const [step, setStep] = useState<Step>("idle");
  const [enrolment, setEnrolment] = useState<TotpEnrolment | null>(null);
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null);
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  async function begin() {
    setBusy(true);
    setError("");
    setDone("");
    try {
      const e = await startTotpEnrolment(user, issuer);
      setEnrolment(e);
      setName(`Phone ${factors.length + 1}`);
      setCode("");
      setStep("scan");
    } catch (err) {
      const c = (err as { code?: string })?.code;
      if (c === "auth/requires-recent-login") {
        setStep("reauth");
        setPassword("");
      } else {
        if (c === "auth/unverified-email") onNeedsVerification?.();
        setError(errorText(err));
      }
    } finally {
      setBusy(false);
    }
  }

  async function finish() {
    if (!enrolment) return;
    setBusy(true);
    setError("");
    try {
      await finishTotpEnrolment(user, enrolment, code, name);
      setFactors(enrolledFactors(user));
      setEnrolment(null);
      setStep("idle");
      setDone(`${name.trim() || "Authenticator"} added. You'll enter a code from it each time you sign in.`);
      try {
        await onEnrolled?.();
      } catch {
        setError("Two-step login is on, but your session couldn't be refreshed. Sign out and sign in again.");
      }
    } catch (err) {
      if ((err as { code?: string })?.code === "auth/requires-recent-login") {
        setStep("reauth");
        setPassword("");
      }
      setError(errorText(err));
      setCode("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      {factors.length > 0 && (
        <div>
          <p className="text-sm font-medium">Authenticators on this account</p>
          <ul className="mt-1 list-disc pl-5 text-sm">
            {factors.map((f) => (
              <li key={f.uid}>
                {f.displayName || (f.factorId === "totp" ? "Authenticator app" : f.factorId)}
                {f.enrolledAt && <span className="text-muted"> (added {new Date(f.enrolledAt).toLocaleDateString()})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {done && <p role="status" className="rounded-md border border-parrot/40 bg-parrot/5 px-3 py-2 text-sm">{done}</p>}
      {factors.length === 1 && step === "idle" && (
        <p className="text-sm text-muted">
          There are no backup codes. Add a second authenticator (another phone, or a password manager) so losing one phone
          doesn&rsquo;t lock you out.
        </p>
      )}

      {step === "idle" && (
        <>
          <ErrorText error={error} />
          <PrimaryButton type="button" disabled={busy} onClick={() => void begin()}>
            {busy ? "Preparing…" : factors.length ? "Add another authenticator" : "Set up an authenticator app"}
          </PrimaryButton>
        </>
      )}

      {step === "reauth" && (
        <form
          className="space-y-4"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            try {
              const c = await reauthenticate(auth, user, password);
              setPassword("");
              if (c) {
                setChallenge(c);
                setStep("reauth_code");
              } else {
                setStep("idle");
                await begin();
              }
            } catch (err) {
              setError(errorText(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <p className="text-sm text-muted">For your security, confirm your password before changing two-step login.</p>
          <label className="block">
            <span className="text-sm font-medium">Password</span>
            <input className="field-input mt-1" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <ErrorText error={error} />
          <PrimaryButton type="submit" disabled={busy || !password}>{busy ? "Checking…" : "Confirm password"}</PrimaryButton>
          <button type="button" className="text-sm text-muted underline" onClick={() => { setStep("idle"); setError(""); }}>Cancel</button>
        </form>
      )}

      {step === "reauth_code" && challenge && (
        <TotpCodeForm
          challenge={challenge}
          cancelLabel="Cancel"
          onCancel={() => { setChallenge(null); setStep("idle"); }}
          onDone={() => { setChallenge(null); setStep("idle"); void begin(); }}
        />
      )}

      {step === "scan" && enrolment && (
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void finish(); }}>
          <ol className="list-decimal space-y-1 pl-5 text-sm">
            <li>Install an authenticator app on your phone (for example Google Authenticator or Microsoft Authenticator).</li>
            <li>In the app, add an account and scan this QR code.</li>
            <li>Enter the 6-digit code the app shows.</li>
          </ol>
          <img src={enrolment.qrDataUrl} alt="QR code for your authenticator app" width={220} height={220} className="mx-auto rounded border border-line bg-white p-2" />
          <details className="text-sm">
            <summary className="cursor-pointer text-neel underline">Can&rsquo;t scan? Enter the key instead</summary>
            <p className="mt-2">Account: {user.email}. Time-based key:</p>
            <code className="mt-1 block break-all rounded bg-mist px-3 py-2 font-mono text-base tracking-wider" aria-label="Setup key">
              {enrolment.secretKey.match(/.{1,4}/g)?.join(" ")}
            </code>
          </details>
          <label className="block">
            <span className="text-sm font-medium">Name for this authenticator</span>
            <input className="field-input mt-1" maxLength={40} required value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <CodeInput value={code} onChange={setCode} />
          <ErrorText error={error} />
          <PrimaryButton type="submit" disabled={busy || code.length < 6}>{busy ? "Checking…" : "Turn on two-step login"}</PrimaryButton>
          <button type="button" className="text-sm text-muted underline" onClick={() => { setEnrolment(null); setStep("idle"); setError(""); }}>Cancel</button>
        </form>
      )}
    </div>
  );
}
