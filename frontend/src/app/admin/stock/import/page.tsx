"use client";

import { useState } from "react";

import { useAction } from "@/components/admin/hooks";
import { Notice, itemLabel, useLocations, useSubmissionKey } from "@/components/admin/stock/shared";
import type { ImportPreview, ImportResult } from "@/components/admin/stock/types";
import { Button, Card, ErrorNote, Field, PageTitle } from "@/components/admin/ui";
import { useAuth } from "@/lib/auth";

type Mode = "count" | "receipt";

function downloadTemplate(codes: string[]) {
  const code = codes[0] ?? "SHOP";
  const csv = `sku,location_code,quantity\nEXAMPLE-SKU-1,${code},3\nEXAMPLE-SKU-2,${codes[1] ?? code},0\n`;
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: "stock-import-template.csv" });
  a.click();
  URL.revokeObjectURL(url);
}

export default function ImportPage() {
  const { call } = useAuth();
  const { locations } = useLocations(true);
  const previewAct = useAction();
  const confirmAct = useAction();
  const { key, rotate } = useSubmissionKey();
  const [file, setFile] = useState<File | null>(null);
  const [mode, setMode] = useState<Mode>("count");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [done, setDone] = useState<ImportResult | null>(null);
  const [onlyErrors, setOnlyErrors] = useState(false);

  const form = (extra: Record<string, string> = {}) => {
    const f = new FormData();
    f.append("file", file as File);
    f.append("mode", mode);
    for (const [k, v] of Object.entries(extra)) f.append(k, v);
    return f;
  };
  const reset = () => {
    setPreview(null);
    confirmAct.setError(null);
  };
  const rows = (preview?.rows ?? []).filter((r) => !onlyErrors || r.errors.length > 0);

  return (
    <>
      <PageTitle title="Import stock from CSV">
        <Button variant="secondary" onClick={() => downloadTemplate(locations.map((l) => l.code))}>Download template</Button>
      </PageTitle>
      <p className="mb-4 max-w-3xl text-sm text-muted">
        Columns: <code>sku</code>, <code>location_code</code>, <code>quantity</code> (header row required). Location codes:{" "}
        {locations.length ? locations.map((l) => l.code).join(", ") : "none yet"}. The file is checked first; nothing is saved until you
        confirm, and then every row is applied or none is.
      </p>
      {done ? (
        <Notice>
          <p className="font-semibold">{done.replayed ? "This import was already applied (not applied twice)." : `Imported ${done.applied_rows} row(s).`}</p>
          <Button variant="secondary" className="mt-2" onClick={() => { rotate(); setDone(null); setPreview(null); setFile(null); }}>Import another file</Button>
        </Notice>
      ) : (
        <div className="space-y-6">
          <Card title="1. Choose file">
            <div className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
              <Field label="CSV file (max 2 MB)">
                <input className="field-input" type="file" accept=".csv,text/csv" onChange={(e) => { setFile(e.target.files?.[0] ?? null); reset(); }} />
              </Field>
              <Field label="The quantity column is…">
                <select className="field-input" value={mode} onChange={(e) => { setMode(e.target.value as Mode); reset(); }}>
                  <option value="count">A physical count (set the balance to it)</option>
                  <option value="receipt">Stock received (add it to the balance)</option>
                </select>
              </Field>
              <Button disabled={!file || previewAct.busy}
                onClick={() => previewAct.run(async () => setPreview(await call<ImportPreview>("/admin/inventory/import/preview", { form: form() })))}>
                {previewAct.busy ? "Checking…" : "Check file"}
              </Button>
            </div>
            <div className="mt-3"><ErrorNote error={previewAct.error} /></div>
          </Card>

          {preview && (
            <Card title="2. Preview" actions={
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={onlyErrors} onChange={(e) => setOnlyErrors(e.target.checked)} /> Only rows with errors</label>
            }>
              <p className={`mb-3 text-sm font-semibold ${preview.ok ? "text-parrot" : "text-rani"}`}>
                {preview.total_rows} row(s){preview.error_rows ? `, ${preview.error_rows} with errors. Fix the file and check it again; nothing can be imported until every row is valid.` : ", all valid."}
              </p>
              <div className="max-h-[60vh] overflow-auto">
                <table className="w-full text-sm">
                  <thead className="sticky top-0 bg-white text-left text-muted">
                    <tr><th className="py-1">Row</th><th className="py-1">SKU</th><th className="py-1">Location</th><th className="py-1 text-right">Quantity</th><th className="py-1 text-right">Now</th><th className="py-1 text-right">After</th><th className="py-1">Problems</th></tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.row} className={`border-t border-line align-top ${r.errors.length ? "bg-[#fdf0f4]" : ""}`}>
                        <td className="py-1">{r.row}</td>
                        <td className="py-1"><span className="font-mono">{r.sku}</span> {r.item && <span className="text-muted">{itemLabel(r.item)}</span>}</td>
                        <td className="py-1">{r.location_code}</td>
                        <td className="py-1 text-right">{r.quantity ?? ""}</td>
                        <td className="py-1 text-right">{r.current_on_hand ?? ""}</td>
                        <td className="py-1 text-right font-semibold">{r.new_on_hand ?? ""}</td>
                        <td className="py-1 text-rani">{r.errors.join("; ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-4 space-y-2">
                <ErrorNote error={confirmAct.error} />
                <Button variant="success" disabled={!preview.ok || confirmAct.busy}
                  onClick={() => confirm(`Apply all ${preview.total_rows} row(s) as ${mode === "count" ? "counts" : "receipts"}?`) && confirmAct.run(async () => {
                    setDone(await call<ImportResult>("/admin/inventory/import/confirm", { form: form({ preview_token: preview.preview_token, idempotency_key: key }) }));
                  })}>
                  {confirmAct.busy ? "Importing…" : confirmAct.error ? "Retry import" : `Import ${preview.total_rows} row(s)`}
                </Button>
              </div>
            </Card>
          )}
        </div>
      )}
    </>
  );
}
