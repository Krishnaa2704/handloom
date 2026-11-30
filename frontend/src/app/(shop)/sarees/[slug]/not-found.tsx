import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-xl px-4 py-24 text-center">
      <h1 className="text-5xl">This saree is no longer available</h1>
      <p className="mt-4 text-muted">It may have been sold, taken down, or the link may be mistyped. Similar weaves are waiting in the catalogue.</p>
      <Link href="/sarees" className="mt-8 inline-block rounded-md bg-ink px-6 py-3 font-semibold text-white">Browse sarees</Link>
    </div>
  );
}
