import type { Metadata } from "next";
import Link from "next/link";

import { mediaUrl } from "@/lib/api";
import { getCategories } from "@/lib/server-data";

export const metadata: Metadata = { title: "Weaves" };

export default async function CollectionsPage() {
  const categories = await getCategories();
  return (
    <div className="mx-auto max-w-7xl px-4 pt-12">
      <h1 className="text-5xl sm:text-6xl">Weaves</h1>
      <p className="mt-3 max-w-2xl text-lg text-muted">Every region builds a saree differently. Start with the weave, then narrow by colour and fabric.</p>
      <ul className="mt-12 grid gap-x-6 gap-y-12 sm:grid-cols-2 lg:grid-cols-3">
        {categories.map((c) => (
          <li key={c.id}>
            <Link href={`/collections/${c.slug}`} className="group grid grid-cols-[120px_1fr] items-center gap-5">
              <div className="arch aspect-[3/4] bg-mist">
                {c.cover_url && (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img src={mediaUrl(c.cover_url)!} alt="" className="h-full w-full object-cover transition group-hover:scale-105" />
                )}
              </div>
              <div>
                <h2 className="text-3xl group-hover:text-rani">{c.name}</h2>
                <p className="text-sm font-medium text-zari">{c.region}</p>
                <p className="mt-1 text-muted">{c.description}</p>
                <p className="mt-2 text-sm">{c.product_count ? `${c.product_count} sarees` : "Coming soon"}</p>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
