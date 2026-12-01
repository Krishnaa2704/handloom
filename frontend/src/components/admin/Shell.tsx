"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "@/lib/auth";

import { Button, Spinner } from "./ui";

type NavGroup = [string | null, [string, string][]];

const ADMIN_NAV: NavGroup[] = [
  [null, [["/admin", "Overview"], ["/admin/reviews", "Review queue"], ["/admin/enquiries", "Enquiries"]]],
  ["Catalogue", [
    ["/admin/products", "Products"],
    ["/admin/ai", "AI previews"],
    ["/admin/catalog", "Weaves, fabrics, colours"],
  ]],
  ["Stock", [
    ["/admin/stock", "Stock overview"],
    ["/admin/stock/record", "Record movement"],
    ["/admin/stock/movements", "Movements"],
    ["/admin/stock/transfers", "Transfers"],
    ["/admin/stock/counts", "Opening counts"],
    ["/admin/stock/import", "CSV import"],
    ["/admin/stock/locations", "Locations"],
  ]],
  ["Website", [["/admin/settings", "Settings"], ["/admin/homepage", "Homepage"]]],
  ["People", [["/admin/customers", "Customers"], ["/admin/users", "Staff"], ["/admin/activity", "Activity log"]]],
];
const WORKER_NAV: NavGroup[] = [
  ["My work", [
    ["/admin/my-stock", "Stock"],
    ["/admin/submissions", "My submissions"],
    ["/admin/submissions/new", "New submission"],
  ]],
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
    if (status === "needs_mfa" || status === "needs_verification") router.replace("/admin/mfa");
  }, [status, open, pathname, router]);

  if (open) return <>{children}</>;
  if (status === "loading" || status === "signed_out" || status === "needs_mfa" || status === "needs_verification") {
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

  const groups = [...(me?.is_admin ? ADMIN_NAV : []), ...(me?.is_worker ? WORKER_NAV : [])];
  const nav = groups.flatMap(([, links]) => links);
  const active = (href: string) => (href === "/admin" ? pathname === "/admin" : pathname === href || (pathname.startsWith(href + "/") && !nav.some(([h]) => h !== href && h.startsWith(href) && pathname.startsWith(h))));

  return (
    <div className="min-h-screen bg-mist lg:grid lg:grid-cols-[240px_1fr]">
      <aside className="bg-ink text-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        <div className="flex items-center justify-between px-5 py-4 lg:block">
          <Link href="/admin" className="display text-2xl">Handlooms</Link>
          <p className="text-sm text-white/60 lg:mt-0.5">Staff console</p>
        </div>
        <nav className="scrollbar-none flex gap-1 overflow-x-auto px-3 pb-3 lg:min-h-0 lg:flex-1 lg:flex-col lg:overflow-y-auto" aria-label="Console">
          {groups.map(([heading, links], g) => (
            <div key={heading ?? g} className="flex gap-1 lg:mt-3 lg:flex-col lg:first:mt-0">
              {heading && <p className="hidden px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-white/45 lg:block">{heading}</p>}
              {links.map(([href, label]) => (
                <Link
                  key={href}
                  href={href}
                  aria-current={active(href) ? "page" : undefined}
                  className={`whitespace-nowrap rounded-md px-3 py-2 text-[0.95rem] ${active(href) ? "bg-white/15 font-semibold text-white" : "text-white/75 hover:bg-white/10"}`}
                >
                  {label}
                </Link>
              ))}
            </div>
          ))}
        </nav>
        <div className="hidden border-t border-white/15 px-5 py-4 text-sm lg:block">
          <p className="font-semibold">{me?.full_name}</p>
          <p className="text-white/60">{me?.roles.join(", ")}{me?.mfa_passed ? ", two-step on" : ""}</p>
          <Link href="/admin/mfa" className="text-zari-light hover:underline">Two-step login</Link>
          <div className="mt-2 flex gap-3">
            <Link href="/" className="text-zari-light hover:underline">View store</Link>
            <button onClick={() => signOut()} className="text-zari-light hover:underline">Sign out</button>
          </div>
        </div>
      </aside>
      <main className="min-w-0 px-4 py-8 sm:px-8">
        {me && !me.mfa_enrolled && <TwoStepBanner uid={me.id} />}
        {children}
        <div className="mt-10 flex gap-4 text-sm text-muted lg:hidden">
          <Link href="/admin/mfa" className="underline">Two-step login</Link>
          <button onClick={() => signOut()} className="underline">Sign out</button>
        </div>
      </main>
    </div>
  );
}

const BANNER_KEY = (id: number) => `handlooms.two-step-banner.${id}`;
const BANNER_SNOOZE_DAYS = 14;

/** Workers: two-step login is recommended, not required. Dismissing hides it for two weeks. */
function TwoStepBanner({ uid }: { uid: number }) {
  const [hidden, setHidden] = useState(true);
  useEffect(() => {
    let until = 0;
    try {
      until = Number(localStorage.getItem(BANNER_KEY(uid)) ?? 0) || 0;
    } catch {
      /* storage blocked: show the banner */
    }
    const t = setTimeout(() => setHidden(until > Date.now()), 0);
    return () => clearTimeout(t);
  }, [uid]);
  if (hidden) return null;
  return (
    <div role="status" className="mb-6 flex flex-wrap items-center gap-3 rounded-lg border border-zari/40 bg-white px-4 py-3 text-sm shadow-sm">
      <p className="min-w-0 flex-1">
        <strong>Protect your account:</strong> turn on two-step login with a free authenticator app, so a stolen password
        isn&rsquo;t enough to sign in.
      </p>
      <Link href="/admin/mfa" className="rounded-md bg-ink px-3 py-1.5 font-semibold text-white hover:bg-neel">Set up</Link>
      <button
        type="button"
        className="text-muted underline"
        onClick={() => {
          try {
            localStorage.setItem(BANNER_KEY(uid), String(Date.now() + BANNER_SNOOZE_DAYS * 86400_000));
          } catch {
            /* ignore */
          }
          setHidden(true);
        }}
      >
        Not now
      </button>
    </div>
  );
}
