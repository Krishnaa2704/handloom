"use client";

import { useState } from "react";

import type { MfaChallenge } from "@/lib/two-step";

import { CodeInput, ErrorText, PrimaryButton, errorText } from "./bits";

/** Second step of sign-in: a code from one of the person's authenticator apps. */
export function TotpCodeForm({ challenge, onCancel, onDone, cancelLabel = "Use a different account" }: {
  challenge: MfaChallenge;
  onCancel: () => void;
  onDone?: () => void;
  cancelLabel?: string;
}) {
  const [factor, setFactor] = useState(challenge.factors[0]?.uid ?? "");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!challenge.factors.length) {
    return (
      <div className="mt-6 space-y-4">
        <p role="alert" className="text-sm font-medium text-rani">
          This account uses a kind of two-step login this site no longer supports. Ask an admin to reset your two-step login,
          then sign in again and set up an authenticator app.
        </p>
        <button type="button" className="text-sm text-muted underline" onClick={onCancel}>{cancelLabel}</button>
      </div>
    );
  }

  return (
    <form
      className="mt-6 space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError("");
        try {
          await challenge.resolve(factor, code);
          onDone?.();
        } catch (err) {
          setError(errorText(err));
          setCode("");
        } finally {
          setBusy(false);
        }
      }}
    >
      <p className="text-muted">Open your authenticator app and enter the 6-digit code for Handlooms.</p>
      {challenge.factors.length > 1 && (
        <fieldset>
          <legend className="text-sm font-medium">Which authenticator?</legend>
          <div className="mt-1 space-y-1">
            {challenge.factors.map((f) => (
              <label key={f.uid} className="flex items-center gap-2 text-sm">
                <input type="radio" name="factor" value={f.uid} checked={factor === f.uid} onChange={() => setFactor(f.uid)} />
                {f.displayName || "Authenticator app"}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <CodeInput value={code} onChange={setCode} autoFocus />
      <ErrorText error={error} />
      <PrimaryButton type="submit" disabled={busy || code.length < 6}>{busy ? "Checking…" : "Verify and continue"}</PrimaryButton>
      <p className="text-sm text-muted">Lost your phone? Use another authenticator you added, or ask an admin to reset your two-step login.</p>
      <button type="button" className="text-sm text-muted underline" onClick={onCancel}>{cancelLabel}</button>
    </form>
  );
}
