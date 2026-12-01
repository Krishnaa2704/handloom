"use client";

import type { Auth, User } from "firebase/auth";
import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

import { Notice, RequireCustomer } from "@/components/shop/AccountUI";
import { useCustomer } from "@/lib/customer-auth";

// Loaded only here, so other pages never download the two-step code.
const TotpSetup = dynamic(() => import("@/components/auth/TotpSetup").then((m) => m.TotpSetup), {
  ssr: false,
  loading: () => <p role="status" className="text-muted">Loading…</p>,
});

function Security() {
  const { uid, emailVerified, firebaseUser } = useCustomer();
  const [fb, setFb] = useState<{ auth: Auth; user: User } | null>(null);

  useEffect(() => {
    let live = true;
    void firebaseUser().then((v) => live && setFb(v));
    return () => { live = false; };
  }, [firebaseUser, uid]);

  return (
    <div className="mt-8 max-w-lg space-y-5">
      <h2 className="text-3xl">Two-step login (optional)</h2>
      <p className="text-muted">
        Ask for a code from an authenticator app on your phone, as well as your password, each time you sign in. It&rsquo;s free
        and works offline. You don&rsquo;t need it to browse, save sarees or send enquiries.
      </p>
      <Notice>
        There are no backup codes. If you turn this on, add a second authenticator, or keep the setup key somewhere safe. If you
        lose every authenticator, contact us and we&rsquo;ll help you after confirming it&rsquo;s you.
      </Notice>
      {!emailVerified ? (
        <Notice tone="error">Verify your email address first (see your account overview), then come back here.</Notice>
      ) : fb ? (
        <TotpSetup auth={fb.auth} user={fb.user} />
      ) : (
        <p role="status" className="text-muted">Loading…</p>
      )}
    </div>
  );
}

export default function SecurityPage() {
  return (
    <RequireCustomer>
      <Security />
    </RequireCustomer>
  );
}
