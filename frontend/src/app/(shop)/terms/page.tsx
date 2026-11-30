import type { Metadata } from "next";

import { fillPolicy, PolicyPage } from "@/components/shop/PolicyPage";
import { TERMS } from "@/content/policies";
import { pageMetadata } from "@/lib/seo";
import { getSite, safe } from "@/lib/server-data";

export async function generateMetadata(): Promise<Metadata> {
  const site = await safe(getSite(), null);
  return pageMetadata({ title: TERMS.title, description: fillPolicy(TERMS.description, site), path: "/terms", siteName: site?.store_name });
}

export default async function Page() {
  return <PolicyPage policy={TERMS} site={await safe(getSite(), null)} />;
}
