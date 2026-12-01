"use client";

import Link from "next/link";

import { VerifyEmail } from "@/components/auth/VerifyEmail";
import { RequireCustomer } from "@/components/shop/AccountUI";
import { useCustomer } from "@/lib/customer-auth";
import { useWishlist } from "@/lib/wishlist";

function Overview() {
  const { email, uid, emailVerified, profile, sync, signOut, sendVerification, checkVerified } = useCustomer();
  const { items } = useWishlist();
  const syncText = {
    idle: "", syncing: "Saving to your account…", synced: "Saved to your account.",
    error: `Saved on this device only: ${sync.message ?? "couldn't reach your account"}. We'll try again.`,
  }[sync.state];
  return (
    <div className="mt-8 space-y-6">
      {uid && !emailVerified && (
        <div className="rounded-lg border border-zari/40 bg-mist p-5">
          <p className="font-semibold">Verify your email address</p>
          <p className="mb-3 text-sm text-muted">So we can reach you about your enquiries and you can turn on two-step login. Open the link we emailed you.</p>
          <VerifyEmail uid={uid} email={email} send={sendVerification} check={checkVerified} compact />
        </div>
      )}
      <p className="text-lg">Signed in as <strong>{profile?.full_name || email}</strong>{profile?.full_name && email ? ` (${email})` : ""}.</p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Link href="/wishlist" className="rounded-lg border border-line p-5 hover:border-ink">
          <p className="font-semibold">Wishlist</p>
          <p className="text-sm text-muted">{items.length} {items.length === 1 ? "saree" : "sarees"} saved. {syncText}</p>
        </Link>
        <Link href="/account/enquiries" className="rounded-lg border border-line p-5 hover:border-ink">
          <p className="font-semibold">My enquiries</p>
          <p className="text-sm text-muted">References and status of enquiries sent while signed in.</p>
        </Link>
        <Link href="/account/profile" className="rounded-lg border border-line p-5 hover:border-ink">
          <p className="font-semibold">Profile</p>
          <p className="text-sm text-muted">Name, phone, city and marketing choices.</p>
        </Link>
        <Link href="/account/security" className="rounded-lg border border-line p-5 hover:border-ink">
          <p className="font-semibold">Sign-in security</p>
          <p className="text-sm text-muted">Optional two-step login with an authenticator app.</p>
        </Link>
        <Link href="/account/privacy" className="rounded-lg border border-line p-5 hover:border-ink">
          <p className="font-semibold">Privacy</p>
          <p className="text-sm text-muted">Download your data or ask us to delete your account.</p>
        </Link>
      </div>
      <button onClick={() => void signOut()} className="rounded-md border border-line px-5 py-2.5 font-medium hover:border-ink">
        Sign out
      </button>
      <p className="text-sm text-muted">Signing out removes your saved sarees from this device; they stay in your account.</p>
    </div>
  );
}

export default function AccountPage() {
  return (
    <RequireCustomer>
      <Overview />
    </RequireCustomer>
  );
}
