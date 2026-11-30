import type { Metadata } from "next";

import { fillPolicy, PolicyPage } from "@/components/shop/PolicyPage";
import { ENQUIRY_POLICY } from "@/content/policies";
import { pageMetadata } from "@/lib/seo";
import { getSite, safe } from "@/lib/server-data";

export async function generateMetadata(): Promise<Metadata> {
  const site = await safe(getSite(), null);
  return pageMetadata({ title: ENQUIRY_POLICY.title, description: fillPolicy(ENQUIRY_POLICY.description, site), path: "/enquiry-policy", siteName: site?.store_name });
}

export default async function Page() {
  return <PolicyPage policy={ENQUIRY_POLICY} site={await safe(getSite(), null)} />;
}
