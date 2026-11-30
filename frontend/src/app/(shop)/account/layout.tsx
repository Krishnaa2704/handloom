import type { Metadata } from "next";

import { AccountNav } from "@/components/shop/AccountUI";

export const metadata: Metadata = {
  title: "Your account",
  robots: { index: false, follow: false },
};

export default function AccountLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-5xl px-4 pb-16 pt-12">
      <h1 className="text-5xl">Your account</h1>
      <AccountNav />
      {children}
    </div>
  );
}
