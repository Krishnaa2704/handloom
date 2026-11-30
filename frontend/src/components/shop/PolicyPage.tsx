import { type Policy, POLICIES_REVIEWED, POLICIES_UPDATED } from "@/content/policies";
import type { SiteInfo } from "@/lib/types";

export function fillPolicy(text: string, site: SiteInfo | null) {
  return text
    .replaceAll("{store}", site?.store_name || "Handlooms")
    .replaceAll("{email}", site?.store_email || "the email address on our contact page")
    .replaceAll("{phone}", site?.store_phone || "the phone number on our contact page")
    .replaceAll("{address}", site?.store_address?.replace(/\n/g, ", ") || "see our contact page");
}

export function PolicyPage({ policy, site }: { policy: Policy; site: SiteInfo | null }) {
  const f = (t: string) => fillPolicy(t, site);
  return (
    <article className="mx-auto max-w-3xl px-4 pt-12">
      <h1 className="text-5xl sm:text-6xl">{policy.title}</h1>
      <p className="mt-3 text-sm text-muted">Last updated {POLICIES_UPDATED}</p>
      {!POLICIES_REVIEWED && (
        <p className="mt-4 rounded-md border border-line bg-mist p-3 text-sm text-muted">
          This is a plain-language summary of how our website works. It is being reviewed and may be updated.
        </p>
      )}
      <p className="mt-6 text-xl text-muted">{f(policy.intro)}</p>
      {policy.sections.map((s) => (
        <section key={s.heading} className="mt-10 space-y-3 text-lg">
          <h2 className="text-3xl">{s.heading}</h2>
          {s.paragraphs.map((p, i) => <p key={i}>{f(p)}</p>)}
        </section>
      ))}
    </article>
  );
}
