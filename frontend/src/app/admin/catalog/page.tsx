"use client";

import { useState } from "react";

import { useAction, useStaffData } from "@/components/admin/hooks";
import { Button, ErrorNote, PageTitle, Spinner, StatusBadge } from "@/components/admin/ui";
import { useAuth } from "@/lib/auth";

type Kind = "categories" | "materials" | "colors";
type Item = { id: number; name: string; slug: string; description?: string | null; region?: string | null; hex?: string; sort_order?: number; is_active: boolean };

const TABS: [Kind, string][] = [["categories", "Weaves"], ["materials", "Fabrics"], ["colors", "Colours"]];

function blank(): Item {
  return { id: 0, name: "", slug: "", description: "", region: "", hex: "#C2185B", sort_order: 0, is_active: true };
}

function payload(kind: Kind, it: Item) {
  if (kind === "colors") return { name: it.name, hex: it.hex, is_active: it.is_active };
  if (kind === "materials") return { name: it.name, description: it.description || null, is_active: it.is_active };
  return { name: it.name, description: it.description || null, region: it.region || null, sort_order: Number(it.sort_order) || 0, is_active: it.is_active };
}

function Row({ kind, item, onDone, onCancel }: { kind: Kind; item: Item; onDone: () => void; onCancel?: () => void }) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const [it, setIt] = useState(item);
  const [editing, setEditing] = useState(item.id === 0);
  const set = (k: keyof Item, v: unknown) => setIt({ ...it, [k]: v });

  if (!editing) {
    return (
      <tr>
        <td className="px-3 py-2 font-medium">
          {kind === "colors" && <span className="mr-2 inline-block h-4 w-4 rounded-full border border-black/10 align-middle" style={{ background: it.hex }} />}
          {it.name}
        </td>
        <td className="px-3 py-2 text-muted">{kind === "colors" ? it.hex : kind === "categories" ? it.region : it.description}</td>
        <td className="px-3 py-2">{it.is_active ? <StatusBadge status="published" label="Active" /> : <StatusBadge status="archived" label="Inactive" />}</td>
        <td className="px-3 py-2 text-right">
          <Button variant="ghost" onClick={() => setEditing(true)}>Edit</Button>
          <Button variant="ghost" className="!text-rani" disabled={busy}
            onClick={() => confirm(`Delete ${it.name}?`) && run(async () => { await call(`/admin/${kind}/${it.id}`, { method: "DELETE" }); onDone(); })}>
            Delete
          </Button>
          <ErrorNote error={error} />
        </td>
      </tr>
    );
  }
  return (
    <tr className="bg-mist">
      <td className="px-3 py-2" colSpan={4}>
        <form className="grid gap-2 md:grid-cols-[1fr_1fr_1.4fr_auto_auto]" onSubmit={(e) => {
          e.preventDefault();
          void run(async () => {
            await call(it.id ? `/admin/${kind}/${it.id}` : `/admin/${kind}`, { method: it.id ? "PUT" : "POST", body: payload(kind, it) });
            if (it.id) setEditing(false);
            onDone();
          });
        }}>
          <input className="field-input" placeholder="Name" required minLength={2} value={it.name} onChange={(e) => set("name", e.target.value)} aria-label="Name" />
          {kind === "colors" ? (
            <input type="color" className="h-10 w-full rounded border border-line" value={it.hex} onChange={(e) => set("hex", e.target.value)} aria-label="Colour" />
          ) : kind === "categories" ? (
            <input className="field-input" placeholder="Region" value={it.region ?? ""} onChange={(e) => set("region", e.target.value)} aria-label="Region" />
          ) : <span />}
          {kind !== "colors" ? (
            <input className="field-input" placeholder="Short description" value={it.description ?? ""} onChange={(e) => set("description", e.target.value)} aria-label="Description" />
          ) : <span />}
          <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={it.is_active} onChange={(e) => set("is_active", e.target.checked)} /> Active</label>
          <div className="flex gap-1">
            <Button type="submit" disabled={busy}>{it.id ? "Save" : "Add"}</Button>
            <Button variant="ghost" onClick={() => (it.id ? (setIt(item), setEditing(false)) : onCancel?.())}>Cancel</Button>
          </div>
          <div className="md:col-span-5"><ErrorNote error={error} /></div>
        </form>
      </td>
    </tr>
  );
}

export default function CatalogPage() {
  const [kind, setKind] = useState<Kind>("categories");
  const [adding, setAdding] = useState(false);
  const { data, error, loading, reload } = useStaffData<Item[]>(`/admin/${kind}`);
  return (
    <>
      <PageTitle title="Weaves, fabrics and colours">
        <Button onClick={() => setAdding(true)}>Add {TABS.find(([k]) => k === kind)![1].toLowerCase().replace(/s$/, "")}</Button>
      </PageTitle>
      <p className="-mt-3 mb-5 text-muted">Items used by products can&rsquo;t be deleted; mark them inactive to hide them from forms and filters.</p>
      <div className="mb-4 flex gap-1 rounded-lg bg-white p-1 shadow-sm" role="tablist">
        {TABS.map(([k, l]) => (
          <button key={k} role="tab" aria-selected={kind === k} onClick={() => { setKind(k); setAdding(false); }}
            className={`rounded-md px-4 py-2 text-sm font-semibold ${kind === k ? "bg-ink text-white" : "text-muted hover:bg-mist"}`}>{l}</button>
        ))}
      </div>
      <ErrorNote error={error} />
      {loading ? <Spinner /> : (
        <div className="overflow-x-auto rounded-lg border border-line bg-white">
          <table className="w-full text-left text-sm">
            <tbody className="divide-y divide-line">
              {adding && <Row key={`new-${kind}`} kind={kind} item={blank()} onDone={() => { setAdding(false); reload(); }} onCancel={() => setAdding(false)} />}
              {data?.map((it) => <Row key={`${kind}-${it.id}-${it.name}-${it.is_active}-${it.hex}`} kind={kind} item={it} onDone={reload} />)}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
