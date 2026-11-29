import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "How we work" };

export default function AboutPage() {
  return (
    <article className="mx-auto max-w-3xl px-4 pt-12">
      <h1 className="text-5xl sm:text-6xl">How we work</h1>
      <p className="mt-5 text-xl text-muted">
        Handlooms lists sarees from weaving clusters across India. Nothing goes on the site until someone on our team has looked at it properly.
      </p>
      <section className="mt-12 space-y-4 text-lg">
        <h2 className="text-3xl">Every listing is reviewed</h2>
        <p>
          Our contributors photograph and describe each saree. An admin then checks the photos, fabric, measurements and price
          before approving it. If something doesn&rsquo;t look right, it goes back with a note instead of going live.
        </p>
        <h2 className="pt-6 text-3xl">Origin claims are verified</h2>
        <p>
          We only show a weaving region, or details about the weaver, when we have confirmed where the saree was made.
          Sarees without that check are still listed, just without the claim.
        </p>
        <h2 id="ai-previews" className="scroll-mt-32 pt-6 text-3xl">About AI model previews</h2>
        <p>
          Some sarees have an extra image that shows how the saree may look when worn. These are generated from our original
          photograph with an AI tool that is told to keep the colour, pattern, border, pallu and zari exactly as they are.
        </p>
        <p>
          A person reviews every preview before it appears. Previews are always marked <strong>AI</strong>, always come after the real
          photos, and are never used on their own. If a preview and a photo disagree, trust the photo, and ask us.
        </p>
        <h2 className="pt-6 text-3xl">No checkout, on purpose</h2>
        <p>
          Handwoven sarees vary, and many are woven to order. Instead of a cart, you send us an enquiry. We confirm availability,
          blouse options, delivery time and payment with you directly.
        </p>
      </section>
      <div className="mt-12 flex flex-wrap gap-3">
        <Link href="/sarees" className="rounded-md bg-ink px-6 py-3 font-semibold text-white">Browse sarees</Link>
        <Link href="/contact" className="rounded-md border border-ink/30 px-6 py-3 font-semibold">Contact us</Link>
      </div>
    </article>
  );
}
