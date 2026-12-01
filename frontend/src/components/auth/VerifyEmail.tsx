"use client";

import { useEffect, useState } from "react";

import { markVerificationSent, secondsUntilResend, shouldAutoSend } from "@/lib/verify-email";

import { ErrorText, PrimaryButton } from "./bits";

/**
 * "Verify your email" state: sends the email once automatically (throttled), offers a resend
 * after a short wait, and checks again when the person says they've clicked the link.
 */
export function VerifyEmail({ uid, email, send, check, compact = false }: {
  uid: string;
  email: string | null;
  send: () => Promise<void>;
  /** Reload the account; resolves true once the email is verified. */
  check: () => Promise<boolean>;
  compact?: boolean;
}) {
  const [wait, setWait] = useState(() => secondsUntilResend(uid));
  const [info, setInfo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function sendNow(automatic: boolean) {
    setError("");
    try {
      await send();
      markVerificationSent(uid);
      setWait(secondsUntilResend(uid));
      setInfo(`We sent a verification link to ${email ?? "your email"}. Check your inbox and spam folder.`);
    } catch (err) {
      const code = (err as { code?: string })?.code;
      if (code === "auth/too-many-requests") {
        markVerificationSent(uid);
        setWait(secondsUntilResend(uid));
        setError("We've sent several emails already. Wait a few minutes, then try again.");
      } else if (!automatic) {
        setError((err as Error)?.message || "Couldn't send the email. Try again.");
      }
    }
  }

  useEffect(() => {
    // Short delay: a sign-up that just sent the email records it first, so nothing is sent twice.
    const t = setTimeout(() => {
      if (shouldAutoSend(uid)) void sendNow(true);
    }, 1500);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uid]);

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait(secondsUntilResend(uid)), 1000);
    return () => clearTimeout(t);
  }, [wait, uid]);

  return (
    <div className={compact ? "space-y-3" : "mt-6 space-y-4"}>
      {!compact && (
        <p className="text-muted">
          Before you continue, confirm that <strong className="text-ink">{email}</strong> is your email address. Open the link
          we emailed you, then come back here.
        </p>
      )}
      {info && <p role="status" className="text-sm">{info}</p>}
      <ErrorText error={error} />
      <div className={compact ? "flex flex-wrap gap-3" : "space-y-3"}>
        <PrimaryButton
          type="button"
          className={compact ? "w-auto" : ""}
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            setError("");
            try {
              if (!(await check())) setError("Your email isn't verified yet. Open the link in the email, then try again.");
            } catch (err) {
              setError((err as Error)?.message || "Couldn't check. Try again.");
            } finally {
              setBusy(false);
            }
          }}
        >
          {busy ? "Checking…" : "I've verified my email"}
        </PrimaryButton>
        <button
          type="button"
          className="text-sm text-neel underline disabled:text-muted disabled:no-underline"
          disabled={wait > 0}
          onClick={() => void sendNow(false)}
        >
          {wait > 0 ? `Resend the email in ${wait}s` : "Resend the email"}
        </button>
      </div>
    </div>
  );
}
