import Link from "next/link";

export default function NotFound() {
  return (
    <main className="grid min-h-screen place-items-center bg-mist px-4 text-center">
      <div>
        <p className="display text-7xl text-rani">404</p>
        <h1 className="mt-2 text-4xl">This page isn&rsquo;t on the loom</h1>
        <p className="mt-3 text-muted">The link may be old or mistyped.</p>
        <Link href="/" className="mt-8 inline-block rounded-md bg-ink px-6 py-3 font-semibold text-white">Go to the home page</Link>
      </div>
    </main>
  );
}
