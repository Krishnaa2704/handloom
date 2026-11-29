import type { Metadata } from "next";

import { EnquiryForm } from "@/components/shop/EnquiryForm";
import { getSite, safe } from "@/lib/server-data";
import { whatsappLink } from "@/lib/format";

export const metadata: Metadata = { title: "Contact" };

export default async function ContactPage() {
  const site = await safe(getSite(), null);
  return (
    <div className="mx-auto grid max-w-6xl gap-12 px-4 pt-12 lg:grid-cols-[0.9fr_1.1fr]">
      <div>
        <h1 className="text-5xl sm:text-6xl">Talk to us</h1>
        <p className="mt-4 text-lg text-muted">
          Looking for a colour we don&rsquo;t show, a blouse question, or a saree for a date? Write to us and a person will reply within one working day.
        </p>
        {site && (
          <dl className="mt-8 space-y-4">
            <div>
              <dt className="text-sm text-muted">WhatsApp</dt>
              <dd><a className="text-lg font-semibold text-parrot underline underline-offset-4" href={whatsappLink(site.whatsapp_number, "Hello Handlooms,")} target="_blank" rel="noopener noreferrer">Chat with us</a></dd>
            </div>
            <div><dt className="text-sm text-muted">Phone</dt><dd className="text-lg">{site.store_phone}</dd></div>
            <div><dt className="text-sm text-muted">Email</dt><dd className="text-lg"><a href={`mailto:${site.store_email}`} className="underline underline-offset-4">{site.store_email}</a></dd></div>
            <div><dt className="text-sm text-muted">Visit</dt><dd className="text-lg">{site.store_address}</dd></div>
          </dl>
        )}
      </div>
      <div className="rounded-lg border border-line p-6 sm:p-8">
        <EnquiryForm items={[]} />
      </div>
    </div>
  );
}
