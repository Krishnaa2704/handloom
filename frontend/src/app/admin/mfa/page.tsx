"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Spinner } from "@/components/admin/ui";
import { TotpSetup } from "@/components/auth/TotpSetup";
import { VerifyEmail } from "@/components/auth/VerifyEmail";
import { WovenBorder } from "@/components/shop/WovenBorder";
import { useAuth } from "@/lib/auth";
import { firebaseAuth } from "@/lib/firebase";

/**
 * Account security for staff: verify the email address, then set up two-step login with an
 * authenticator app. Mandatory for admins (the API refuses admin routes without it),
 * recommended for workers, who reach this page from the console banner.
 */
export default function MfaPage() {
  const router = useRouter();
  const { status, me, user, sendVerification, checkVerified, afterEnrol, signOut } = useAuth();
  const [signInAgain, setSignInAgain] = useState(false);

  useEffect(() => {
    if (status === "signed_out") router.replace("/admin/login");
    if (status === "not_staff" || status === "offline") router.replace("/admin");
  }, [status, router]);

  if (!user || !["needs_verification", "needs_mfa", "ready"].includes(status)) {
    return <div className="grid min-h-screen place-items-center"><Spinner /></div>;
  }

  const required = status === "needs_mfa";
  const title = status === "needs_verification" ? "Verify your email" : required ? "Set up two-step login" : "Two-step login";

  return (
    <main className="grid min-h-screen place-items-center bg-ink px-4 py-10">
      <div className="w-full max-w-md overflow-hidden rounded-lg bg-white shadow-xl">
        <WovenBorder />
        <div className="p-8">
          <h1 className="text-3xl">{title}</h1>
          <p className="mt-2 text-sm text-muted">Signed in as <strong className="text-ink">{me?.email ?? user.email}</strong>.</p>

          {status === "needs_verification" ? (
            <VerifyEmail uid={user.uid} email={user.email} send={sendVerification} check={checkVerified} />
          ) : signInAgain ? (
            <div className="mt-6 space-y-4">
              <p>Two-step login is on. Sign in again with your password and a code from your app to open the console.</p>
              <button className="w-full rounded-md bg-ink px-5 py-2.5 font-semibold text-white" onClick={() => signOut()}>Sign in again</button>
            </div>
          ) : (
            <div className="mt-4 space-y-5">
              <p className="text-muted">
                {required
                  ? "Admin accounts need a code from an authenticator app on your phone at every sign-in. It's free and works offline."
                  : me?.mfa_enrolled
                    ? "Two-step login is on for this account."
                    : "Recommended: protect your account with a code from an authenticator app at every sign-in. It's free and works offline."}
              </p>
              <TotpSetup
                auth={firebaseAuth()}
                user={user}
                onEnrolled={async () => {
                  const ok = await afterEnrol();
                  if (!ok) setSignInAgain(true);
                }}
              />
              {status === "ready" && (
                <Link href={me?.is_admin ? "/admin" : "/admin/submissions"} className="block text-sm text-neel underline">Back to the console</Link>
              )}
            </div>
          )}
          <button onClick={() => signOut()} className="mt-6 text-sm text-muted underline">Sign out</button>
        </div>
      </div>
    </main>
  );
}
