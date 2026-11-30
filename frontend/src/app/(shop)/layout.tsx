import type { Metadata } from "next";

import { Footer } from "@/components/shop/Footer";
import { Header } from "@/components/shop/Header";
import { CustomerProvider } from "@/lib/customer-auth";
import { getCategories, getMaterials, getOccasions, getSite, safe } from "@/lib/server-data";

export async function generateMetadata(): Promise<Metadata> {
  const site = await safe(getSite(), null);
  const name = site?.store_name || "Handlooms";
  return {
    title: { default: `${name} | Handwoven sarees from India's weaving towns`, template: `%s | ${name}` },
    openGraph: { siteName: name, locale: "en_IN", type: "website" },
  };
}

export default async function ShopLayout({ children }: { children: React.ReactNode }) {
  const [categories, materials, occasions, site] = await Promise.all([
    safe(getCategories(), []),
    safe(getMaterials(), []),
    safe(getOccasions(), []),
    safe(getSite(), null),
  ]);
  return (
    <CustomerProvider>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-white focus:p-2">
        Skip to content
      </a>
      <Header categories={categories} materials={materials} occasions={occasions}
        announcement={site?.announcement_text} storeName={site?.store_name || undefined} />
      <main id="main">{children}</main>
      <Footer categories={categories} site={site} />
    </CustomerProvider>
  );
}
