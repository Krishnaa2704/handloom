"use client";

import { useParams } from "next/navigation";

import { ProductEditor } from "@/components/admin/ProductEditor";

export default function EditSubmission() {
  const { id } = useParams<{ id: string }>();
  return <ProductEditor key={id} mode="worker" productId={Number(id)} />;
}
