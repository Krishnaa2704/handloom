"use client";

import { twoStepError } from "@/lib/two-step-errors";

export const errorText = twoStepError;

export function PrimaryButton({ className = "", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      {...props}
      className={`w-full rounded-md bg-ink px-5 py-2.5 font-semibold text-white hover:bg-neel disabled:opacity-60 ${className}`}
    />
  );
}

export function CodeInput({ value, onChange, autoFocus }: { value: string; onChange: (v: string) => void; autoFocus?: boolean }) {
  return (
    <label className="block">
      <span className="text-sm font-medium">6-digit code</span>
      <input
        className="field-input mt-1 tracking-[0.4em]"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]{6}"
        maxLength={6}
        required
        autoFocus={autoFocus}
        value={value}
        onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 6))}
      />
    </label>
  );
}

export function ErrorText({ error }: { error: string }) {
  return error ? <p role="alert" className="text-sm font-medium text-rani">{error}</p> : null;
}
