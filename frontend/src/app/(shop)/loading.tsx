import { ProductGridSkeleton } from "@/components/shop/Skeleton";

export default function Loading() {
  return (
    <div role="status" aria-live="polite" className="mx-auto max-w-7xl px-4 py-10">
      <span className="sr-only">Loading…</span>
      <div className="mb-8 h-10 w-56 rounded bg-mist motion-safe:animate-pulse" aria-hidden="true" />
      <ProductGridSkeleton />
    </div>
  );
}
