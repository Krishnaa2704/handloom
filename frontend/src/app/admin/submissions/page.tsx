"use client";

import Link from "next/link";

import { ProductTable } from "@/components/admin/ProductTable";
import { PageTitle } from "@/components/admin/ui";

export default function Submissions() {
  return (
    <>
      <PageTitle title="My submissions">
        <Link href="/admin/submissions/new" className="rounded-md bg-ink px-4 py-2 text-sm font-semibold text-white hover:bg-neel">New submission</Link>
      </PageTitle>
      <p className="-mt-3 mb-5 text-muted">Add a saree as a draft, upload photos, then submit it. An admin reviews it before it goes on the store.</p>
      <ProductTable mode="worker" emptyText="You haven't added any sarees yet" />
    </>
  );
}
