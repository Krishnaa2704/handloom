"use client";

import { useParams } from "next/navigation";

import { ProductEditor } from "@/components/admin/ProductEditor";

export default function EditProductPage() {
  const { id } = useParams<{ id: string }>();
  return <ProductEditor key={id} mode="admin" productId={Number(id)} />;
}
