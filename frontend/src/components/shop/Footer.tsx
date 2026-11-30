import Link from "next/link";

import type { Category, SiteInfo } from "@/lib/types";

import { NewsletterForm } from "./NewsletterForm";
import { WovenBorder } from "./WovenBorder";

export function Footer({ categories, site }: { categories: Category[]; site: SiteInfo | null }) {
  const name = site?.store_name || "Handlooms";
  const social = [
    ["Instagram", site?.instagram_url],
    ["Facebook", site?.facebook_url],
    ["YouTube", site?.youtube_url],
  ].filter(([, url]) => url) as [string, string][];
  return (
    <footer className="mt-24 bg-ink text-white">
      <WovenBorder ground="#2a0b0e" />
      <div className="mx-auto grid max-w-7xl gap-10 px-4 py-14 md:grid-cols-2 lg:grid-cols-4">
        <div className="lg:col-span-1">
          <p className="display text-3xl">{name}</p>
          <p className="mt-3 max-w-xs text-white/75">
            Sarees from India&rsquo;s weaving towns, each one checked by our team before it goes on the site.
          </p>
          {social.length > 0 && (
            <ul className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-white/80" aria-label="Social media">
              {social.map(([label, url]) => (
                <li key={label}><a className="underline underline-offset-4 hover:text-white" href={url} target="_blank" rel="noopener noreferrer">{label}</a></li>
              ))}
            </ul>
          )}
        </div>
        <div>
          <p className="font-semibold text-zari-light">Weaves</p>
          <ul className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-white/80 lg:grid-cols-1">
            {categories.slice(0, 9).map((c) => (
              <li key={c.id}><Link className="hover:text-white" href={`/collections/${c.slug}`}>{c.name}</Link></li>
            ))}
          </ul>
        </div>
        <div>
          <p className="font-semibold text-zari-light">Help</p>
          <ul className="mt-3 space-y-1.5 text-white/80">
            <li><Link className="hover:text-white" href="/about">How buying works</Link></li>
            <li><Link className="hover:text-white" href="/about#ai-previews">About AI model previews</Link></li>
            <li><Link className="hover:text-white" href="/contact">Contact us</Link></li>
            <li><Link className="hover:text-white" href="/wishlist">Your wishlist</Link></li>
            <li><Link className="hover:text-white" href="/enquiry-policy">Enquiries and availability</Link></li>
            <li><Link className="hover:text-white" href="/privacy">Privacy policy</Link></li>
            <li><Link className="hover:text-white" href="/terms">Terms of use</Link></li>
          </ul>
          {site && (
            <address className="mt-5 whitespace-pre-line not-italic text-white/80">
              {site.store_phone && <>{site.store_phone}<br /></>}
              {site.store_email && <><a className="hover:text-white" href={`mailto:${site.store_email}`}>{site.store_email}</a><br /></>}
              {site.store_address}
            </address>
          )}
        </div>
        <div>
          <p className="font-semibold text-zari-light">New weaves, once a month</p>
          <p className="mt-2 text-white/75">No offers spam. Just what came off the loom.</p>
          <div className="mt-4"><NewsletterForm dark /></div>
        </div>
      </div>
      <div className="border-t border-white/15">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-5 text-sm text-white/60">
          <p>© {new Date().getFullYear()} {name}. Sample catalogue photos are placeholders until our own photographs are added.</p>
          <Link href="/admin/login" className="hover:text-white">Staff sign-in</Link>
        </div>
      </div>
    </footer>
  );
}
