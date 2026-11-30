"use client";

import { useState } from "react";

import { useAction } from "@/components/admin/hooks";
import {
  LineErrorSummary, LocationSelect, Notice, SkuInput, itemLabel, lineErrors, signed, useLocations, useSubmissionKey,
} from "@/components/admin/stock/shared";
import type { CountPreview, RecordResult } from "@/components/admin/stock/types";
import { Button, Card, ErrorNote, Field, PageTitle, Spinner } from "@/components/admin/ui";
import { useAuth } from "@/lib/auth";

type Row = { sku: string; counted: string };

/** "SKU, 3" / "SKU<tab>3" / "SKU 3" per line; a header line is skipped. */
function parsePaste(text: string): { rows: Row[]; bad: string[] } {
  const rows: Row[] = [];
  const bad: string[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    const m = /^(\S+?)[\s,;]+(\d+)$/.exec(line);
    if (m) rows.push({ sku: m[1], counted: m[2] });
    else if (!/sku/i.test(line)) bad.push(line);
  }
  return { rows, bad };
}

export default function CountsPage() {
  const { call } = useAuth();
  const { locations, loading } = useLocations(true);
  const preview = useAction();
  const confirmAct = useAction();
  const { key, rotate } = useSubmissionKey();
  const [location, setLocation] = useState<number | "">("");
  const [rows, setRows] = useState<Row[]>([{ sku: "", counted: "" }]);
  const [paste, setPaste] = useState("");
  const [pasteBad, setPasteBad] = useState<string[]>([]);
  const [note, setNote] = useState("");
  const [result, setResult] = useState<CountPreview | null>(null);
  const [saved, setSaved] = useState<RecordResult | null>(null);

  const edit = (next: Row[]) => {
    setRows(next);
    setResult(null);
  };
  const setRow = (i: number, p: Partial<Row>) => edit(rows.map((r, n) => (n === i ? { ...r, ...p } : r)));
  const { byLine } = lineErrors(preview.error);
  const confirmErrors = lineErrors(confirmAct.error).byLine;
  const changes = result?.lines.filter((l) => l.difference !== 0).length ?? 0;

  if (loading) return <Spinner />;
  if (saved) {
    return (
      <>
        <PageTitle title="Opening counts" />
        <Notice>
          <p className="font-semibold">{saved.replayed ? "This count was already saved (not recorded twice)." : `Count saved: ${saved.movements.length} line(s).`}</p>
          <Button variant="secondary" className="mt-2" onClick={() => { rotate(); setSaved(null); setResult(null); edit([{ sku: "", counted: "" }]); setNote(""); }}>Start another count</Button>
        </Notice>
      </>
    );
  }
  const body = () => ({
    location_id: location, note: note.trim() || null,
    lines: rows.map((r) => ({ sku: r.sku.trim(), counted: Number(r.counted) })),
  });
  return (
    <>
      <PageTitle title="Opening counts" />
      <p className="mb-4 max-w-3xl text-sm text-muted">
        Enter what you physically counted. The balance at the location is set to the counted number, and the difference is recorded
        as a count movement. Preview first: nothing is saved until you confirm.
      </p>
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="1. Counts">
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Location"><LocationSelect value={location} onChange={(v) => { setLocation(v); setResult(null); }} locations={locations} required /></Field>
              <Field label="Note (optional)"><input className="field-input" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
            </div>
            <details className="rounded border border-line p-3">
              <summary className="cursor-pointer text-sm font-semibold">Paste from a spreadsheet</summary>
              <textarea className="field-input mt-2 h-32 font-mono" placeholder={"SKU-001, 4\nSKU-002\t0"} value={paste} onChange={(e) => setPaste(e.target.value)} aria-label="Pasted counts" />
              <Button variant="secondary" className="mt-2" onClick={() => {
                const { rows: parsed, bad } = parsePaste(paste);
                setPasteBad(bad);
                if (parsed.length) edit([...rows.filter((r) => r.sku.trim()), ...parsed]);
              }}>Add pasted rows</Button>
              {pasteBad.length > 0 && <p className="mt-1 text-xs text-rani">Skipped {pasteBad.length} line(s) that were not &ldquo;SKU, number&rdquo;: {pasteBad.slice(0, 5).join(" | ")}</p>}
            </details>
            {rows.map((r, i) => (
              <div key={i}>
                <div className="grid grid-cols-[1fr_100px_auto] gap-2">
                  <SkuInput value={r.sku} onChange={(v) => setRow(i, { sku: v })} label={`Row ${i + 1} SKU`} invalid={!!byLine[i]} />
                  <input className="field-input" type="number" min={0} max={100000} required placeholder="Counted" aria-label={`Row ${i + 1} counted`}
                    value={r.counted} onChange={(e) => setRow(i, { counted: e.target.value })} />
                  <Button variant="ghost" disabled={rows.length === 1} onClick={() => edit(rows.filter((_, n) => n !== i))}>Remove</Button>
                </div>
                {byLine[i]?.map((m, n) => <p key={n} className="mt-0.5 text-xs font-medium text-rani">Row {i + 1}: {m}</p>)}
              </div>
            ))}
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" disabled={rows.length >= 500} onClick={() => edit([...rows, { sku: "", counted: "" }])}>Add row</Button>
              <Button disabled={preview.busy || !location || rows.some((r) => !r.sku.trim() || r.counted === "")}
                onClick={() => preview.run(async () => setResult(await call<CountPreview>("/admin/inventory/counts/preview", { method: "POST", body: body() })))}>
                {preview.busy ? "Checking…" : "Preview differences"}
              </Button>
            </div>
            <LineErrorSummary error={preview.error} />
          </div>
        </Card>

        <Card title="2. Check and confirm">
          {!result ? <p className="text-sm text-muted">Preview the counts to see the differences here.</p> : (
            <div className="space-y-3">
              <p className="text-sm">{result.location.name}: {result.lines.length} row(s), {changes} with a difference.</p>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-muted"><tr><th className="py-1">#</th><th className="py-1">SKU</th><th className="py-1 text-right">System</th><th className="py-1 text-right">Counted</th><th className="py-1 text-right">Difference</th></tr></thead>
                  <tbody>
                    {result.lines.map((l) => (
                      <tr key={l.row} className={`border-t border-line ${l.error || confirmErrors[l.row - 1] ? "bg-[#fdf0f4]" : ""}`}>
                        <td className="py-1">{l.row}</td>
                        <td className="py-1">
                          <span className="font-mono">{l.sku}</span> {l.item && <span className="text-muted">{itemLabel(l.item)}</span>}
                          {!l.has_record && !l.error && <span className="text-xs text-muted"> (first record here)</span>}
                          {l.error && <p className="text-xs font-medium text-rani">{l.error}</p>}
                          {confirmErrors[l.row - 1]?.map((m, n) => <p key={n} className="text-xs font-medium text-rani">{m}</p>)}
                        </td>
                        <td className="py-1 text-right">{l.current_on_hand}</td>
                        <td className="py-1 text-right">{l.counted}</td>
                        <td className={`py-1 text-right font-semibold ${l.difference < 0 ? "text-rani" : l.difference > 0 ? "text-parrot" : "text-muted"}`}>{l.difference === 0 ? "0" : signed(l.difference)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <LineErrorSummary error={confirmAct.error} />
              {!result.ok && <ErrorNote error="Fix the rows marked in red, then preview again." />}
              <Button variant="success" disabled={!result.ok || confirmAct.busy}
                onClick={() => confirm(`Set stock at ${result.location.name} to these counts (${changes} change(s))?`) && confirmAct.run(async () => {
                  const r = await call<RecordResult>("/admin/inventory/counts/confirm", {
                    method: "POST",
                    body: { ...body(), idempotency_key: key, lines: result.lines.map((l) => ({ sku: l.sku, counted: l.counted, expected_on_hand: l.current_on_hand })) },
                  });
                  setSaved(r);
                })}>
                {confirmAct.busy ? "Saving…" : confirmAct.error ? "Retry confirm" : "Confirm counts"}
              </Button>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}
