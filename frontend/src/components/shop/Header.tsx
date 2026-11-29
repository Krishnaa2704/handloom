"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import type { Category, Material } from "@/lib/types";
import { useWishlist } from "@/lib/wishlist";

import { SearchBox } from "./SearchBox";
import { WovenBorder } from "./WovenBorder";
import { Heart } from "./WishlistButton";

const OCCASIONS = ["Wedding", "Festive", "Office & day events", "Daily wear", "Evening"];

export function Header({ categories, materials }: { categories: Category[]; materials: Material[] }) {
  const pathname = usePathname();
  const { items } = useWishlist();
  const [menu, setMenu] = useState(false);
  const [mobile, setMobile] = useState(false);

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
    <header className="sticky top-0 z-30 bg-white/95 backdrop-blur" key={pathname}>
      <p className="bg-ink px-4 py-1.5 text-center text-sm text-white/90">
        Have a question about a saree? Ask us on WhatsApp before you decide.
      </p>
      <div className="mx-auto flex max-w-7xl items-center gap-4 px-4 py-3 lg:gap-8">
        <button
          className="grid h-10 w-10 place-items-center rounded-md lg:hidden"
          onClick={() => setMobile((v) => !v)}
          aria-expanded={mobile}
          aria-label="Menu"
        >
          <svg viewBox="0 0 24 24" className="h-6 w-6" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
        </button>
        <Link href="/" className="display text-[1.9rem] leading-none text-ink" onClick={closeAll}>
          Handlooms
        </Link>
        <nav className="hidden items-center gap-6 lg:flex" aria-label="Main">
          <div className="relative" onMouseLeave={() => setMenu(false)}>
            <button
              className="py-2 font-medium hover:text-rani"
              aria-expanded={menu}
              onClick={() => setMenu((v) => !v)}
              onMouseEnter={() => setMenu(true)}
            >
              Sarees
            </button>
            {menu && (
              <div className="absolute left-0 top-full z-40 grid w-[640px] grid-cols-3 gap-6 rounded-b-lg border border-line bg-white p-6 shadow-xl">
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
                      <li key={m.id}><Link onClick={closeAll} className="hover:text-rani" href={`/sarees?material=${m.slug}`}>{m.name}</Link></li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-2 text-sm font-semibold text-muted">By occasion</p>
                  <ul className="space-y-1.5">
                    {OCCASIONS.map((o) => (
                      <li key={o}><Link onClick={closeAll} className="hover:text-rani" href={`/sarees?occasion=${encodeURIComponent(o)}`}>{o}</Link></li>
                    ))}
                  </ul>
                  <Link onClick={closeAll} href="/sarees" className="mt-5 inline-block font-medium text-rani underline underline-offset-4">All sarees</Link>
                </div>
              </div>
            )}
          </div>
          <Link href="/collections" className="font-medium hover:text-rani">Weaves</Link>
          <Link href="/sarees?sort=newest" className="font-medium hover:text-rani">New arrivals</Link>
          <Link href="/about" className="font-medium hover:text-rani">How we work</Link>
          <Link href="/contact" className="font-medium hover:text-rani">Contact</Link>
        </nav>
        <div className="ml-auto hidden w-72 md:block">
          <SearchBox />
        </div>
        <Link href="/wishlist" className="relative ml-auto grid h-10 w-10 place-items-center md:ml-0" aria-label={`Wishlist, ${items.length} saved`}>
          <Heart filled={items.length > 0} />
          {items.length > 0 && (
            <span className="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-rani px-1 text-xs font-semibold text-white">
              {items.length}
            </span>
          )}
        </Link>
      </div>
      <WovenBorder className="!h-2.5" />
      {mobile && (
        <div className="max-h-[75vh] overflow-y-auto border-b border-line bg-white px-4 pb-6 pt-4 lg:hidden">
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
          </div>
        </div>
      )}
    </header>
  );
}
