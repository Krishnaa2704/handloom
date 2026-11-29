"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { ProductTable } from "@/components/admin/ProductTable";
import { PageTitle } from "@/components/admin/ui";

function Products() {
  const status = useSearchParams().get("status") ?? "active";
  return <ProductTable key={status} mode="admin" initialStatus={status} />;
}

export default function ProductsPage() {
  return (
    <>
      <PageTitle title="Products">
        <Link href="/admin/products/new" className="rounded-md bg-ink px-4 py-2 text-sm font-semibold text-white hover:bg-neel">New product</Link>
      </PageTitle>
      <Suspense><Products /></Suspense>
    </>
  );
}
