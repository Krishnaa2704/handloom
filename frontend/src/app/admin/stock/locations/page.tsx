"use client";

import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import type { LocationKind, StockLocation } from "@/components/admin/stock/types";
import { Button, Card, Empty, ErrorNote, Field, PageTitle, Spinner, StatusBadge } from "@/components/admin/ui";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Staff } from "@/lib/types";

function fieldErrors(error: unknown) {
  return error instanceof ApiError ? Object.fromEntries(error.fieldErrors.map((d) => [d.field, d.message.replace(/^Value error, /, "")])) : {};
}

function NewLocation({ onDone }: { onDone: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [kind, setKind] = useState<LocationKind>("shop");
  const f = fieldErrors(error);
  return (
    <Card title="Add location">
      <form className="grid gap-3 sm:grid-cols-[140px_1fr_160px_auto] sm:items-start" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await call("/admin/inventory/locations", { method: "POST", body: { code: code.trim(), name: name.trim(), kind } });
          setCode("");
          setName("");
          onDone();
        });
      }}>
        <Field label="Code" hint="Short, e.g. SHOP1" error={f.code}>
          <input className="field-input font-mono uppercase" required pattern="[A-Za-z0-9][A-Za-z0-9_\-]{1,31}" value={code} onChange={(e) => setCode(e.target.value)} />
        </Field>
        <Field label="Name" error={f.name}><input className="field-input" required minLength={2} maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Kind" error={f.kind}>
          <select className="field-input" value={kind} onChange={(e) => setKind(e.target.value as LocationKind)}>
            <option value="shop">Shop</option><option value="warehouse">Warehouse</option>
          </select>
        </Field>
        <Button type="submit" className="sm:mt-6" disabled={busy}>{busy ? "Adding…" : "Add"}</Button>
        <div className="sm:col-span-4"><ErrorNote error={error} /></div>
      </form>
    </Card>
  );
}

function LocationCard({ loc, workers, onDone }: { loc: StockLocation; workers: Staff[]; onDone: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(loc.name);
  const [kind, setKind] = useState<LocationKind>(loc.kind);
  const [assigning, setAssigning] = useState(false);
  const [picked, setPicked] = useState<number[]>(loc.workers.map((w) => w.id));
  const patch = (body: object) => run(async () => {
    await call(`/admin/inventory/locations/${loc.id}`, { method: "PATCH", body });
    setEditing(false);
    onDone();
  });
  return (
    <article className="rounded-lg border border-line bg-white p-4">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold">{loc.name} <span className="font-mono font-normal text-muted">{loc.code}</span></p>
          <p className="text-sm text-muted">{loc.kind === "shop" ? "Shop" : "Warehouse"}, {loc.units_on_hand} on hand{loc.units_in_transit ? `, ${loc.units_in_transit} arriving` : ""}</p>
        </div>
        {loc.is_active ? <StatusBadge status="published" label="Active" /> : <StatusBadge status="archived" label="Inactive" />}
      </header>
      <p className="mt-2 text-sm">Workers: {loc.workers.length ? loc.workers.map((w) => w.full_name).join(", ") : <span className="text-muted">none assigned</span>}</p>

      {editing && (
        <form className="mt-3 grid gap-2 sm:grid-cols-[1fr_160px_auto]" onSubmit={(e) => { e.preventDefault(); void patch({ name: name.trim(), kind }); }}>
          <input className="field-input" aria-label="Name" required minLength={2} maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
          <select className="field-input" aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value as LocationKind)}>
            <option value="shop">Shop</option><option value="warehouse">Warehouse</option>
          </select>
          <div className="flex gap-1"><Button type="submit" disabled={busy}>Save</Button><Button variant="ghost" onClick={() => setEditing(false)}>Cancel</Button></div>
        </form>
      )}

      {assigning && (
        <fieldset className="mt-3 rounded border border-line p-3">
          <legend className="px-1 text-sm font-semibold">Workers who can record stock here</legend>
          {workers.length === 0 ? <p className="text-sm text-muted">No active staff with the worker role. Add them under Staff.</p> : (
            <div className="grid gap-1 sm:grid-cols-2">
              {workers.map((w) => (
                <label key={w.id} className="flex min-h-11 items-center gap-2 text-sm">
                  <input type="checkbox" className="h-5 w-5" checked={picked.includes(w.id)}
                    onChange={(e) => setPicked(e.target.checked ? [...picked, w.id] : picked.filter((id) => id !== w.id))} />
                  {w.full_name} <span className="text-muted">{w.email}</span>
                </label>
              ))}
            </div>
          )}
          <div className="mt-2 flex gap-1">
            <Button disabled={busy} onClick={() => run(async () => {
              await call(`/admin/inventory/locations/${loc.id}/workers`, { method: "PUT", body: { user_ids: picked } });
              setAssigning(false);
              onDone();
            })}>Save workers</Button>
            <Button variant="ghost" onClick={() => { setPicked(loc.workers.map((w) => w.id)); setAssigning(false); }}>Cancel</Button>
          </div>
        </fieldset>
      )}

      {!editing && !assigning && (
        <div className="mt-3 flex flex-wrap gap-1">
          <Button variant="secondary" onClick={() => setEditing(true)}>Edit</Button>
          <Button variant="secondary" onClick={() => setAssigning(true)}>Assign workers</Button>
          {loc.is_active ? (
            <Button variant="ghost" className="!text-rani" disabled={busy}
              onClick={() => confirm(`Deactivate ${loc.name}? Nobody can record stock there until it is reactivated.`) && patch({ is_active: false })}>Deactivate</Button>
          ) : (
            <Button variant="ghost" disabled={busy} onClick={() => patch({ is_active: true })}>Reactivate</Button>
          )}
        </div>
      )}
      <div className="mt-2"><ErrorNote error={error} /></div>
    </article>
  );
}

export default function LocationsPage() {
  const { data, error, loading, reload } = useStaffData<StockLocation[]>("/admin/inventory/locations");
  const staff = useStaffData<Staff[]>("/admin/users");
  const workers = (staff.data ?? []).filter((s) => s.is_active && s.roles.includes("worker"));
  return (
    <>
      <PageTitle title="Locations" />
      <div className="space-y-6">
        <NewLocation onDone={reload} />
        <ErrorNote error={error ?? staff.error} />
        {loading ? <Spinner /> : data && data.length === 0 ? <Empty title="No locations yet">Add the shop and the warehouse above.</Empty> : (
          <div className="grid gap-3 lg:grid-cols-2">
            {data?.map((l) => <LocationCard key={`${l.id}-${l.name}-${l.kind}-${l.is_active}-${l.workers.map((w) => w.id).join(".")}`} loc={l} workers={workers} onDone={reload} />)}
          </div>
        )}
      </div>
    </>
  );
}
