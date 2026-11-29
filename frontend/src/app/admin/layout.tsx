import type { Metadata } from "next";

import { Shell } from "@/components/admin/Shell";
import { AuthProvider } from "@/lib/auth";

export const metadata: Metadata = { title: "Staff console", robots: { index: false, follow: false } };

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider>
      <Shell>{children}</Shell>
    </AuthProvider>
  );
}
