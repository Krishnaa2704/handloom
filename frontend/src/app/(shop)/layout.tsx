import { Footer } from "@/components/shop/Footer";
import { Header } from "@/components/shop/Header";
import { CustomerProvider } from "@/lib/customer-auth";
import { getCategories, getMaterials, getSite, safe } from "@/lib/server-data";

export default async function ShopLayout({ children }: { children: React.ReactNode }) {
  const [categories, materials, site] = await Promise.all([
    safe(getCategories(), []),
    safe(getMaterials(), []),
    safe(getSite(), null),
  ]);
  return (
    <CustomerProvider>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-white focus:p-2">
        Skip to content
      </a>
      <Header categories={categories} materials={materials} />
      <main id="main">{children}</main>
      <Footer categories={categories} site={site} />
    </CustomerProvider>
  );
}
