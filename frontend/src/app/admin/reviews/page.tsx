"use client";

import { ProductTable } from "@/components/admin/ProductTable";
import { PageTitle } from "@/components/admin/ui";

export default function ReviewQueue() {
  return (
    <>
      <PageTitle title="Review queue" />
      <p className="-mt-3 mb-5 text-muted">Oldest submissions first. Open one to approve, request changes or reject.</p>
      <ProductTable mode="admin" initialStatus="awaiting_review" sort="submitted" emptyText="Nothing waiting for review" />
    </>
  );
}
