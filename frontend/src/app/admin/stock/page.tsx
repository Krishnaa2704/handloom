"use client";

import Link from "next/link";
import { useState } from "react";

import { useStaffData } from "@/components/admin/hooks";
import { KIND_LABEL, LocationSelect, itemLabel, signed, useLocations } from "@/components/admin/stock/shared";
import type { BalanceItem, Movement } from "@/components/admin/stock/types";
import { Button, Card, Empty, ErrorNote, PageTitle, Pager, Spinner, StatusBadge } from "@/components/admin/ui";
import { qs } from "@/lib/api";
import { dateTime } from "@/lib/format";
import type { Page } from "@/lib/types";

const LOW_STOCK = 2; // backend services/inventory.py LOW_STOCK

function ItemDetail({ b, onClose }: { b: BalanceItem; onClose: () => void }) {
  const { data, error, loading } = useStaffData<Page<Movement>>(
    `/admin/inventory/movements${qs({ product_id: b.item.product_id, page_size: 50 })}`,
  );
  // Movements are filtered by product; keep only this variant's rows.
  const rows = (data?.items ?? []).filter((m) => (m.item.variant_id ?? null) === (b.item.variant_id ?? null)).slice(0, 15);
  return (
    <Card title={<>{itemLabel(b.item)} <span className="font-mono font-normal text-muted">{b.item.sku}</span></>}
      actions={<div className="flex gap-2">
        <Link className="text-sm font-semibold text-neel underline" href={`/admin/products/${b.item.product_id}`}>Open saree</Link>
        <Button variant="ghost" onClick={onClose}>Close</Button>
      </div>}>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <div>
          <h3 className="mb-2 text-sm font-semibold">By location</h3>
          {b.locations.length === 0 ? <p className="text-sm text-muted">No stock recorded at any location.</p> : (
            <table className="w-full text-sm">
              <thead className="text-left text-muted"><tr><th className="py-1">Location</th><th className="py-1 text-right">On hand</th><th className="py-1 text-right">In transit</th></tr></thead>
              <tbody>
                {b.locations.map((l) => (
                  <tr key={l.location_id} className="border-t border-line">
                    <td className="py-1">{l.name} <span className="text-muted">({l.code})</span></td>
                    <td className="py-1 text-right font-semibold">{l.on_hand}</td>
                    <td className="py-1 text-right">{l.in_transit || ""}</td>
                  </tr>
                ))}
                <tr className="border-t border-line font-semibold"><td className="py-1">Total</td><td className="py-1 text-right">{b.total_on_hand}</td><td className="py-1 text-right">{b.total_in_transit || ""}</td></tr>
              </tbody>
            </table>
          )}
        </div>
        <div>
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold">Recent movements</h3>
            <Link className="text-sm text-neel underline" href={`/admin/stock/movements?q=${encodeURIComponent(b.item.sku)}`}>All movements</Link>
          </div>
          <ErrorNote error={error} />
          {loading ? <Spinner /> : rows.length === 0 ? <p className="text-sm text-muted">No movements yet.</p> : (
            <ul className="divide-y divide-line text-sm">
              {rows.map((m) => (
                <li key={m.id} className="flex flex-wrap justify-between gap-2 py-1.5">
                  <span>{KIND_LABEL[m.kind] ?? m.kind} at {m.location.code}{m.reference ? `, ${m.reference}` : ""}{m.reason ? ` (${m.reason})` : ""}</span>
                  <span className="text-muted"><strong className="text-ink">{signed(m.quantity)}</strong> → {m.balance_after}, {dateTime(m.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </Card>
  );
}

export default function StockPage() {
  const { locations } = useLocations();
  const [q, setQ] = useState("");
  const [location, setLocation] = useState<number | "">("");
  const [low, setLow] = useState(false);
  const [page, setPage] = useState(1);
  const [open, setOpen] = useState<BalanceItem | null>(null);
  const { data, error, loading } = useStaffData<Page<BalanceItem>>(
    `/admin/inventory/balances${qs({ q: q.trim(), location_id: location, low_stock: low || undefined, page })}`,
  );
  const active = locations.filter((l) => l.is_active);
  const pageOnHand = (data?.items ?? []).reduce((s, b) => s + b.total_on_hand, 0);
  return (
    <>
      <PageTitle title="Stock">
        <Link href="/admin/stock/record" className="rounded-md bg-ink px-3.5 py-2 text-sm font-semibold text-white">Record movement</Link>
        <Link href="/admin/stock/transfers" className="rounded-md border border-line bg-white px-3.5 py-2 text-sm font-semibold">Transfers</Link>
      </PageTitle>

      {active.length > 0 && (
        <div className="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {active.map((l) => (
            <div key={l.id} className="rounded-lg border border-line bg-white p-4">
              <p className="text-sm text-muted">{l.name} ({l.code}), {l.kind}</p>
              <p className="text-2xl font-semibold">{l.units_on_hand} <span className="text-sm font-normal text-muted">units on hand</span></p>
              {l.units_in_transit > 0 && <p className="text-sm text-muted">{l.units_in_transit} arriving</p>}
            </div>
          ))}
        </div>
      )}

      <div className="mb-4 flex flex-wrap gap-2">
        <input className="field-input w-64" type="search" placeholder="SKU or saree name" aria-label="Search stock"
          value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
        <LocationSelect className="w-auto" value={location} locations={locations} allowAll="All locations"
          onChange={(v) => { setLocation(v); setPage(1); }} />
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={low} onChange={(e) => { setLow(e.target.checked); setPage(1); }} />
          Low stock only ({LOW_STOCK} or fewer{location ? " here" : " at a location"})
        </label>
      </div>

      {open && <div className="mb-6"><ItemDetail key={open.item.sku} b={open} onClose={() => setOpen(null)} /></div>}

      <ErrorNote error={error} />
      {loading ? <Spinner /> : data && data.items.length === 0 ? (
        <Empty title={q || low || location ? "Nothing matches these filters" : "No stock recorded yet"}>
          Record receipts or an opening count to start tracking stock.
        </Empty>
      ) : data && (
        <>
          <p className="mb-2 text-sm text-muted">{data.total} item{data.total === 1 ? "" : "s"}; {pageOnHand} units on hand on this page.</p>
          <div className="overflow-x-auto rounded-lg border border-line bg-white">
            <table className="w-full text-sm">
              <thead className="bg-mist text-left text-muted">
                <tr><th className="px-3 py-2">Saree</th><th className="px-3 py-2">SKU</th><th className="px-3 py-2">By location</th><th className="px-3 py-2 text-right">On hand</th><th className="px-3 py-2 text-right">In transit</th><th className="px-3 py-2" /></tr>
              </thead>
              <tbody>
                {data.items.map((b) => (
                  <tr key={b.item.sku} className="border-t border-line align-top">
                    <td className="px-3 py-2">{itemLabel(b.item)} {b.item.product_status !== "published" && <StatusBadge status={b.item.product_status} />}</td>
                    <td className="px-3 py-2 font-mono">{b.item.sku}</td>
                    <td className="px-3 py-2 text-muted">{b.locations.map((l) => `${l.code} ${l.on_hand}`).join(", ")}</td>
                    <td className={`px-3 py-2 text-right font-semibold ${b.total_on_hand <= LOW_STOCK ? "text-rani" : ""}`}>{b.total_on_hand}</td>
                    <td className="px-3 py-2 text-right">{b.total_in_transit || ""}</td>
                    <td className="px-3 py-2 text-right"><Button variant="ghost" onClick={() => { setOpen(b); window.scrollTo({ top: 0, behavior: "smooth" }); }}>Details</Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager page={data.page} pages={data.pages} onPage={setPage} />
        </>
      )}
    </>
  );
}
