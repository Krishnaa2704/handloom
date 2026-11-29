/** Placeholder shapes shown while catalogue data loads. Motion respects prefers-reduced-motion. */
export function ProductGridSkeleton({ count = 8 }: { count?: number }) {
  return (
    <ul className="grid grid-cols-2 gap-x-4 gap-y-10 md:grid-cols-3 xl:grid-cols-4" aria-hidden="true">
      {Array.from({ length: count }, (_, i) => (
        <li key={i} className="motion-safe:animate-pulse">
          <div className="aspect-[3/4] rounded-t-[40%_12%] rounded-b-sm bg-mist" />
          <div className="mt-3 h-3 w-1/2 rounded bg-mist" />
          <div className="mt-2 h-4 w-4/5 rounded bg-mist" />
          <div className="mt-2 h-4 w-1/3 rounded bg-mist" />
        </li>
      ))}
    </ul>
  );
}

export function CatalogSkeleton({ title = "Loading sarees" }: { title?: string }) {
  return (
    <div role="status" aria-live="polite">
      <span className="sr-only">{title}…</span>
      <div className="mx-auto max-w-7xl px-4 pb-8 pt-12">
        <div className="h-12 w-64 rounded bg-mist motion-safe:animate-pulse" />
      </div>
      <div className="mx-auto grid max-w-7xl gap-10 px-4 lg:grid-cols-[250px_1fr]">
        <div className="hidden space-y-3 lg:block" aria-hidden="true">
          {Array.from({ length: 6 }, (_, i) => <div key={i} className="h-6 rounded bg-mist motion-safe:animate-pulse" />)}
        </div>
        <ProductGridSkeleton count={12} />
      </div>
    </div>
  );
}
