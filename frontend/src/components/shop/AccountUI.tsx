"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { TotpCodeForm } from "@/components/auth/TotpCodeForm";
import { friendlyCustomerError, useCustomer } from "@/lib/customer-auth";
import type { MfaChallenge } from "@/lib/two-step";

export const CONSENT_TEXT =
  "Send me occasional news about new sarees and offers by email or WhatsApp. This is optional: we reply to your " +
  "enquiries either way, we never share your details, and you can change this at any time in your profile.";

const NAV = [
  ["/account", "Overview"],
  ["/account/profile", "Profile"],
  ["/account/enquiries", "My enquiries"],
  ["/account/security", "Sign-in security"],
  ["/account/privacy", "Privacy"],
] as const;

export function AccountNav() {
  const pathname = usePathname();
  const { status } = useCustomer();
  if (status !== "signed_in") return null;
  return (
    <nav aria-label="Account" className="mt-6 flex flex-wrap gap-2 border-b border-line pb-3">
      {NAV.map(([href, label]) => (
        <Link
          key={href}
          href={href}
          aria-current={pathname === href ? "page" : undefined}
          className={`rounded-md px-3 py-1.5 text-sm font-medium ${pathname === href ? "bg-ink text-white" : "hover:bg-mist"}`}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "error" | "ok"; children: React.ReactNode }) {
  const cls = { info: "bg-mist", error: "border border-rani/30 bg-[#fdf0f4] text-rani-dark", ok: "border border-parrot/40 bg-parrot/5" }[tone];
  return <p role={tone === "error" ? "alert" : "status"} className={`rounded-md px-4 py-3 text-sm ${cls}`}>{children}</p>;
}

/** Sign in, create an account or reset a password. Accounts are optional; guests can do everything else. */
export function SignInPanel() {
  const { signIn, register, resetPassword } = useCustomer();
  const [mode, setMode] = useState<"signin" | "register" | "reset">("signin");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [challenge, setChallenge] = useState<MfaChallenge | null>(null);

  async function guard(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    setInfo("");
    try {
      await fn();
    } catch (err) {
      setError(friendlyCustomerError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mt-8 grid gap-10 lg:grid-cols-[1fr_1fr]">
      <div className="max-w-md">
        <div className="mb-6 inline-flex rounded-md border border-line p-1" role="tablist">
          {(["signin", "register"] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="tab"
              aria-selected={mode === m}
              onClick={() => { setMode(m); setError(""); setInfo(""); }}
              className={`rounded px-4 py-2 text-sm font-medium ${mode === m ? "bg-ink text-white" : "hover:bg-mist"}`}
            >
              {m === "signin" ? "Sign in" : "Create account"}
            </button>
          ))}
        </div>
        {challenge ? (
          <TotpCodeForm challenge={challenge} cancelLabel="Back to sign in" onCancel={() => setChallenge(null)} onDone={() => setChallenge(null)} />
        ) : (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            const email = String(f.get("email") ?? "");
            const password = String(f.get("password") ?? "");
            if (mode === "reset") {
              void guard(async () => {
                await resetPassword(email);
                setInfo("If an account exists for this email, we've sent a link to reset the password.");
              });
            } else if (mode === "register") {
              if (password.length < 8) return setError("Choose a longer password (at least 8 characters).");
              void guard(() => register({ name: String(f.get("name") ?? ""), email, password, consent: f.get("consent") === "on" }));
            } else {
              void guard(async () => {
                const res = await signIn(email, password);
                if (res.mfa) setChallenge(res.mfa);
              });
            }
          }}
        >
          {mode === "register" && (
            <label className="block">
              <span className="text-sm font-medium">Your name</span>
              <input name="name" required minLength={2} maxLength={120} autoComplete="name" className="field-input mt-1" />
            </label>
          )}
          <label className="block">
            <span className="text-sm font-medium">Email</span>
            <input name="email" type="email" required autoComplete="email" className="field-input mt-1" />
          </label>
          {mode !== "reset" && (
            <label className="block">
              <span className="text-sm font-medium">Password</span>
              <input
                name="password" type="password" required minLength={mode === "register" ? 8 : undefined}
                autoComplete={mode === "register" ? "new-password" : "current-password"} className="field-input mt-1"
              />
            </label>
          )}
          {mode === "register" && (
            <label className="flex items-start gap-3 text-sm">
              <input name="consent" type="checkbox" className="mt-1 h-4 w-4" />
              <span>{CONSENT_TEXT}</span>
            </label>
          )}
          {error && <Notice tone="error">{error}</Notice>}
          {info && <Notice tone="ok">{info}</Notice>}
          <button disabled={busy} className="w-full rounded-md bg-ink px-6 py-3 font-semibold text-white hover:bg-neel disabled:opacity-60">
            {busy ? "Please wait…" : mode === "register" ? "Create account" : mode === "reset" ? "Send reset link" : "Sign in"}
          </button>
          {mode === "signin" && (
            <button type="button" className="text-sm text-muted underline" onClick={() => { setMode("reset"); setError(""); }}>Forgot your password?</button>
          )}
          {mode === "reset" && (
            <button type="button" className="text-sm text-muted underline" onClick={() => setMode("signin")}>Back to sign in</button>
          )}
        </form>
        )}
      </div>
      <div className="rounded-lg bg-mist p-6 text-muted">
        <p className="display text-2xl text-ink">An account is optional</p>
        <ul className="mt-3 list-disc space-y-1 pl-5">
          <li>Keep your wishlist on every phone and computer you use.</li>
          <li>See the enquiries you sent while signed in, with their reference and status.</li>
          <li>Download your data or ask us to delete your account at any time.</li>
        </ul>
        <p className="mt-3">You can browse, save sarees and send enquiries without one.</p>
      </div>
    </div>
  );
}

/** Account pages show the sign-in panel to guests instead of redirecting. */
export function RequireCustomer({ children }: { children: React.ReactNode }) {
  const { status } = useCustomer();
  if (status === "loading") return <p role="status" className="mt-8 text-muted">Checking your sign-in…</p>;
  if (status === "signed_out") return <SignInPanel />;
  return <>{children}</>;
}
