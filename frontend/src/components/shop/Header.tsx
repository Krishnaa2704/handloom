"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { useCustomer } from "@/lib/customer-auth";
import type { Category, Material } from "@/lib/types";
import { slugify } from "@/lib/cms";
import { useWishlist } from "@/lib/wishlist";

import { SearchBox } from "./SearchBox";
import { WovenBorder } from "./WovenBorder";
import { Heart } from "./WishlistButton";

const OCCASIONS = ["Wedding", "Festive", "Office & day events", "Daily wear", "Evening"];

export function Header({
  categories, materials, occasions, announcement, storeName = "Handlooms",
}: {
  categories: Category[]; materials: Material[]; occasions?: { slug: string; name: string }[];
  announcement?: string | null; storeName?: string;
}) {
  const occasionLinks = occasions?.length ? occasions : OCCASIONS.map((o) => ({ slug: slugify(o), name: o }));
  const pathname = usePathname();
  const { items } = useWishlist();
  const customer = useCustomer();
  const [menu, setMenu] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  // On the homepage the header floats over the showroom until the visitor scrolls.
  const overlay = pathname === "/" && !scrolled && !mobile;

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 60);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    const close = (e: KeyboardEvent) => e.key === "Escape" && (setMenu(false), setMobile(false));
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);

  const closeAll = () => {
    setMenu(false);
    setMobile(false);
  };

  return (
    <header
      className={`${pathname === "/" ? "fixed inset-x-0" : "sticky"} top-0 z-40 text-white transition-colors duration-300 ${overlay ? "bg-transparent" : "bg-ink shadow-md"}`}
      key={pathname}
    >
      {announcement ? (
        <p className="bg-rani-dark px-4 py-1.5 text-center text-sm text-white/90">{announcement}</p>
      ) : !overlay && pathname !== "/" && (
        <p className="bg-rani-dark px-4 py-1.5 text-center text-sm text-white/90">
          Have a question about a saree? Ask us on WhatsApp before you decide.
        </p>
      )}
      <div className={`mx-auto flex max-w-7xl items-center gap-3 px-4 lg:gap-6 ${overlay ? "py-4" : "py-2.5"}`}>
        <button
          className={`grid h-10 w-10 place-items-center rounded-full lg:hidden ${overlay ? "bg-ink/50 ring-1 ring-zari/50 backdrop-blur" : ""}`}
          onClick={() => setMobile((v) => !v)}
          aria-expanded={mobile}
          aria-label="Menu"
        >
          <svg viewBox="0 0 24 24" className="h-6 w-6" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
        </button>
        <Link
          href="/"
          className="display rounded-md bg-ink/85 px-3 py-1.5 text-[1.7rem] leading-none text-zari-light ring-1 ring-zari/50"
          onClick={closeAll}
        >
          {storeName}
        </Link>
        <nav
          className={`hidden items-center gap-6 lg:flex ${overlay ? "rounded-full bg-ink/45 px-6 py-1 ring-1 ring-zari/40 backdrop-blur-md" : ""}`}
          aria-label="Main"
        >
          <div className="relative" onMouseLeave={() => setMenu(false)}>
            <button
              className="py-2 font-medium hover:text-zari-light"
              aria-expanded={menu}
              onClick={() => setMenu((v) => !v)}
              onMouseEnter={() => setMenu(true)}
            >
              Sarees
            </button>
            {menu && (
              <div className="absolute left-0 top-full z-40 grid w-[640px] grid-cols-3 gap-6 rounded-lg border border-line bg-paper p-6 text-ink shadow-xl">
                <div>
                  <p className="mb-2 text-sm font-semibold text-muted">By weave</p>
                  <ul className="space-y-1.5">
                    {categories.map((c) => (
                      <li key={c.id}><Link onClick={closeAll} className="hover:text-rani" href={`/collections/${c.slug}`}>{c.name}</Link></li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-2 text-sm font-semibold text-muted">By fabric</p>
                  <ul className="space-y-1.5">
                    {materials.map((m) => (
                      <li key={m.id}><Link onClick={closeAll} className="hover:text-rani" href={`/fabrics/${m.slug}`}>{m.name}</Link></li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-2 text-sm font-semibold text-muted">By occasion</p>
                  <ul className="space-y-1.5">
                    {occasionLinks.map((o) => (
                      <li key={o.slug}><Link onClick={closeAll} className="hover:text-rani" href={`/occasions/${o.slug}`}>{o.name}</Link></li>
                    ))}
                  </ul>
                  <Link onClick={closeAll} href="/sarees" className="mt-5 inline-block font-medium text-rani underline underline-offset-4">All sarees</Link>
                </div>
              </div>
            )}
          </div>
          <Link href="/collections" className="font-medium hover:text-zari-light">Weaves</Link>
          <Link href="/sarees?sort=newest" className="font-medium hover:text-zari-light">New arrivals</Link>
          <Link href="/about" className="font-medium hover:text-zari-light">How we work</Link>
          <Link href="/contact" className="font-medium hover:text-zari-light">Contact</Link>
        </nav>
        <div className={`ml-auto hidden w-72 text-ink md:block ${overlay ? "rounded-full ring-1 ring-zari/40" : ""}`}>
          <SearchBox />
        </div>
        <Link
          href="/account"
          className={`ml-auto grid h-10 w-10 place-items-center rounded-full md:ml-0 ${overlay ? "bg-ink/50 ring-1 ring-zari/50 backdrop-blur" : ""}`}
          aria-label={customer.status === "signed_in" ? "Your account" : "Sign in or create an account"}
        >
          <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden="true">
            <circle cx="12" cy="8" r="4" fill={customer.status === "signed_in" ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.8" />
            <path d="M4 20c1.5-4 4.5-6 8-6s6.5 2 8 6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
        </Link>
        <Link
          href="/wishlist"
          className={`relative grid h-10 w-10 place-items-center rounded-full ${overlay ? "bg-ink/50 ring-1 ring-zari/50 backdrop-blur" : ""}`}
          aria-label={`Wishlist and enquiry basket, ${items.length} saved`}
        >
          <Heart filled={items.length > 0} />
          {items.length > 0 && (
            <span className="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-zari px-1 text-xs font-semibold text-ink">
              {items.length}
            </span>
          )}
        </Link>
      </div>
      {!overlay && <WovenBorder className="!h-2.5" />}
      {mobile && (
        <div className="max-h-[75vh] overflow-y-auto border-b border-line bg-paper px-4 pb-6 pt-4 text-ink lg:hidden">
          <SearchBox onDone={closeAll} />
          <p className="mt-5 text-sm font-semibold text-muted">Weaves</p>
          <ul className="mt-2 grid grid-cols-2 gap-2">
            {categories.map((c) => (
              <li key={c.id}><Link onClick={closeAll} href={`/collections/${c.slug}`} className="block py-1">{c.name}</Link></li>
            ))}
          </ul>
          <div className="mt-4 flex flex-wrap gap-x-5 gap-y-2 border-t border-line pt-4 font-medium">
            <Link onClick={closeAll} href="/sarees">All sarees</Link>
            <Link onClick={closeAll} href="/about">How we work</Link>
            <Link onClick={closeAll} href="/contact">Contact</Link>
            <Link onClick={closeAll} href="/wishlist">Wishlist</Link>
            <Link onClick={closeAll} href="/account">Account</Link>
          </div>
        </div>
      )}
    </header>
  );
}
