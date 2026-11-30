"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef } from "react";

import { useAuth } from "@/lib/auth";

import { Button, Spinner } from "./ui";

const ADMIN_NAV = [
  ["/admin", "Overview"],
  ["/admin/reviews", "Review queue"],
  ["/admin/products", "Products"],
  ["/admin/ai", "AI previews"],
  ["/admin/enquiries", "Enquiries"],
  ["/admin/customers", "Customers"],
  ["/admin/catalog", "Weaves, fabrics, colours"],
  ["/admin/users", "Staff"],
  ["/admin/activity", "Activity log"],
];
const WORKER_NAV = [
  ["/admin/submissions", "My submissions"],
  ["/admin/submissions/new", "New submission"],
];

const OPEN_PAGES = ["/admin/login", "/admin/mfa"];

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { status, me, problem, signOut: rawSignOut } = useAuth();
  const leaving = useRef(false);
  const signOut = async () => {
    leaving.current = true;
    await rawSignOut();
  };
  const open = OPEN_PAGES.includes(pathname);

  useEffect(() => {
    if (open) return;
    if (status === "signed_out") {
      router.replace(leaving.current ? "/admin/login" : `/admin/login?next=${encodeURIComponent(pathname)}`);
      leaving.current = false;
    }
    if (status === "needs_mfa") router.replace("/admin/mfa");
  }, [status, open, pathname, router]);

  if (open) return <>{children}</>;
  if (status === "loading" || status === "signed_out" || status === "needs_mfa") {
    return <div className="grid min-h-screen place-items-center"><Spinner label="Checking your session" /></div>;
  }
  if (status === "not_staff" || status === "offline") {
    return (
      <div className="grid min-h-screen place-items-center bg-mist px-4">
        <div className="max-w-md rounded-lg bg-white p-8 text-center shadow">
          <h1 className="text-3xl">{status === "offline" ? "Can't reach the server" : "No staff access"}</h1>
          <p className="mt-3 text-muted">{problem}</p>
          <div className="mt-6 flex justify-center gap-2">
            {status === "offline" && <Button onClick={() => location.reload()}>Try again</Button>}
            <Button variant="secondary" onClick={() => signOut()}>Sign out</Button>
          </div>
        </div>
      </div>
    );
  }

  const nav = [...(me?.is_admin ? ADMIN_NAV : []), ...(me?.is_worker ? WORKER_NAV : [])];
  const active = (href: string) => (href === "/admin" ? pathname === "/admin" : pathname === href || (pathname.startsWith(href + "/") && !nav.some(([h]) => h !== href && h.startsWith(href) && pathname.startsWith(h))));

  return (
    <div className="min-h-screen bg-mist lg:grid lg:grid-cols-[240px_1fr]">
      <aside className="bg-ink text-white lg:sticky lg:top-0 lg:h-screen">
        <div className="flex items-center justify-between px-5 py-4 lg:block">
          <Link href="/admin" className="display text-2xl">Handlooms</Link>
          <p className="text-sm text-white/60 lg:mt-0.5">Staff console</p>
        </div>
        <nav className="scrollbar-none flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col lg:overflow-visible" aria-label="Console">
          {nav.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={active(href) ? "page" : undefined}
              className={`whitespace-nowrap rounded-md px-3 py-2 text-[0.95rem] ${active(href) ? "bg-white/15 font-semibold text-white" : "text-white/75 hover:bg-white/10"}`}
            >
              {label}
            </Link>
          ))}
        </nav>
        <div className="hidden border-t border-white/15 px-5 py-4 text-sm lg:absolute lg:bottom-0 lg:block lg:w-full">
          <p className="font-semibold">{me?.full_name}</p>
          <p className="text-white/60">{me?.roles.join(", ")}{me?.mfa_passed ? ", two-step on" : ""}</p>
          <div className="mt-2 flex gap-3">
            <Link href="/" className="text-zari-light hover:underline">View store</Link>
            <button onClick={() => signOut()} className="text-zari-light hover:underline">Sign out</button>
          </div>
        </div>
      </aside>
      <main className="min-w-0 px-4 py-8 sm:px-8">
        {children}
        <button onClick={() => signOut()} className="mt-10 text-sm text-muted underline lg:hidden">Sign out</button>
      </main>
    </div>
  );
}
