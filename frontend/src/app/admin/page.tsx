"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useStaffData } from "@/components/admin/hooks";
import { Card, ErrorNote, PageTitle, Spinner, StatusBadge } from "@/components/admin/ui";
import { useAuth } from "@/lib/auth";
import { dateTime, statusLabel } from "@/lib/format";
import type { Dashboard } from "@/lib/types";

export default function Overview() {
  const { me } = useAuth();
  const router = useRouter();
  const isAdmin = !!me?.is_admin;
  useEffect(() => {
    if (me && !me.is_admin) router.replace("/admin/submissions");
  }, [me, router]);
  const { data, error, loading } = useStaffData<Dashboard>(isAdmin ? "/admin/dashboard" : null);
  if (!isAdmin) return <Spinner />;

  const tiles: [string, number | undefined, string, boolean?][] = [
    ["Waiting for review", data?.awaiting_review, "/admin/reviews", (data?.awaiting_review ?? 0) > 0],
    ["AI previews to check", data?.ai_pending_review, "/admin/ai", (data?.ai_pending_review ?? 0) > 0],
    ["New enquiries", data?.new_enquiries, "/admin/enquiries", (data?.new_enquiries ?? 0) > 0],
    ["Live on the store", data?.products_by_status.published, "/admin/products"],
  ];

  return (
    <>
      <PageTitle title={`Hello, ${me?.full_name.split(" ")[0]}`} />
      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {tiles.map(([label, value, href, hot]) => (
              <Link key={label} href={href} className={`rounded-lg border p-5 transition hover:-translate-y-0.5 ${hot ? "border-rani bg-white" : "border-line bg-white"}`}>
                <p className="text-sm text-muted">{label}</p>
                <p className={`display mt-1 text-5xl ${hot ? "text-rani" : ""}`}>{value ?? 0}</p>
              </Link>
            ))}
          </div>
          {(data.ai_failed > 0 || data.incomplete_published > 0) && (
            <div className="rounded-lg border border-zari bg-zari-light/40 p-4 text-sm">
              {data.ai_failed > 0 && <p><Link className="font-semibold underline" href="/admin/ai?status=failed">{data.ai_failed} AI jobs failed</Link> and can be retried.</p>}
              {data.incomplete_published > 0 && <p>{data.incomplete_published} published products are missing required details or approved photos.</p>}
            </div>
          )}
          <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
            <Card title="Products by status">
              <ul className="divide-y divide-line">
                {Object.entries(data.products_by_status).map(([s, n]) => (
                  <li key={s} className="flex items-center justify-between py-2">
                    <Link href={`/admin/products?status=${s}`} className="hover:text-rani"><StatusBadge status={s} /></Link>
                    <span className="font-semibold">{n}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-4 text-sm text-muted">
                {data.enquiries_last_7_days} enquiries in the last 7 days, {data.subscribers} newsletter subscribers.
              </p>
            </Card>
            <Card title="Recent activity" actions={<Link href="/admin/activity" className="text-sm text-neel underline">All activity</Link>}>
              <ul className="space-y-2 text-sm">
                {data.recent_activity.map((a) => (
                  <li key={a.id} className="flex justify-between gap-3">
                    <span>
                      <strong>{a.actor?.full_name ?? "Customer / system"}</strong>{" "}
                      {a.action.replace(/[._]/g, " ")}{" "}
                      {a.entity_type === "product" && a.entity_id && <Link className="text-neel underline" href={`/admin/products/${a.entity_id}`}>#{a.entity_id}</Link>}
                      {typeof a.details?.to === "string" && <span className="text-muted"> ({statusLabel[a.details.to] ?? a.details.to})</span>}
                    </span>
                    <span className="shrink-0 text-muted">{dateTime(a.created_at)}</span>
                  </li>
                ))}
              </ul>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
