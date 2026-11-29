import Link from "next/link";

/** Centred section title with a small woven-diamond ornament, used across the storefront. */
export function SectionHeading({
  id,
  title,
  sub,
  href,
  linkLabel,
  tone = "light",
}: {
  id?: string;
  title: string;
  sub?: string;
  href?: string;
  linkLabel?: string;
  tone?: "light" | "dark";
}) {
  const dark = tone === "dark";
  return (
    <div className="text-center">
      <Ornament className={dark ? "text-zari-light" : "text-zari"} />
      <h2 id={id} className={`mt-2 text-3xl sm:text-5xl ${dark ? "text-[#fdf3e2]" : "text-rani-dark"}`}>{title}</h2>
      {sub && <p className={`mx-auto mt-2 max-w-xl ${dark ? "text-white/75" : "text-muted"}`}>{sub}</p>}
      {href && (
        <Link href={href} className={`mt-3 inline-block font-medium underline underline-offset-4 ${dark ? "text-zari-light" : "text-rani"}`}>
          {linkLabel}
        </Link>
      )}
    </div>
  );
}

export function Ornament({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 120 20" className={`mx-auto h-5 w-28 ${className}`} aria-hidden="true">
      <path d="M0 10h44M76 10h44" stroke="currentColor" strokeWidth="1" />
      <path d="M60 2l8 8-8 8-8-8z" fill="none" stroke="currentColor" strokeWidth="1.4" />
      <path d="M60 6l4 4-4 4-4-4z" fill="currentColor" />
      <circle cx="46" cy="10" r="1.6" fill="currentColor" />
      <circle cx="74" cy="10" r="1.6" fill="currentColor" />
    </svg>
  );
}
