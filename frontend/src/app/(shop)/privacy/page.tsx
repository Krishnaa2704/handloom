import type { Metadata } from "next";

import { fillPolicy, PolicyPage } from "@/components/shop/PolicyPage";
import { PRIVACY } from "@/content/policies";
import { pageMetadata } from "@/lib/seo";
import { getSite, safe } from "@/lib/server-data";

export async function generateMetadata(): Promise<Metadata> {
  const site = await safe(getSite(), null);
  return pageMetadata({ title: PRIVACY.title, description: fillPolicy(PRIVACY.description, site), path: "/privacy", siteName: site?.store_name });
}

export default async function Page() {
  return <PolicyPage policy={PRIVACY} site={await safe(getSite(), null)} />;
}
