"use client";

import { useParams } from "next/navigation";

import { WorkerEditor } from "@/components/worker/WorkerEditor";

export default function EditSubmission() {
  const { id } = useParams<{ id: string }>();
  return <WorkerEditor key={id} productId={Number(id)} />;
}
