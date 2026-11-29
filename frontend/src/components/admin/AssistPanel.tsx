"use client";

import { useAuth } from "@/lib/auth";
import type { AssistResult } from "@/lib/types";

import { endpoints, type Mode } from "./endpoints";
import { useAction } from "./hooks";
import { Button, Card, ErrorNote } from "./ui";

export function AssistPanel({ mode, productId, result, setResult, onApply, editable }: {
  mode: Mode; productId: number; result: AssistResult | null; setResult: (r: AssistResult) => void;
  onApply: (field: "short_description" | "description" | "tags" | "search_keywords", value: string | string[]) => void;
  editable: boolean;
}) {
  const { call } = useAuth();
  const { busy, error, run } = useAction();
  const s = result?.suggestions;
  const tone = { error: "border-rani text-rani-dark", warning: "border-zari text-ink", info: "border-neel text-neel" };

  return (
    <Card
      title="Listing check"
      actions={<Button variant="secondary" disabled={busy} onClick={() => run(async () => setResult(await call<AssistResult>(endpoints(mode).assist(productId))))}>{busy ? "Checking…" : result ? "Check again" : "Check this listing"}</Button>}
    >
      <ErrorNote error={error} />
      {!result ? (
        <p className="text-sm text-muted">Finds missing details, unusual prices, unverified origin claims and weak photos. Save your changes first.</p>
      ) : (
        <div className="space-y-4 text-sm">
          <p className={`font-semibold ${result.ready_to_submit ? "text-parrot" : "text-rani"}`}>
            {result.ready_to_submit ? "Nothing blocking. Review the notes below." : "Fix the red items before submitting."}
          </p>
          <ul className="space-y-1.5">
            {result.issues.map((i, n) => (
              <li key={n} className={`border-l-4 bg-mist px-3 py-1.5 ${tone[i.severity]}`}>{i.message}</li>
            ))}
          </ul>
          {s && editable && (
            <div className="space-y-3 border-t border-line pt-3">
              <p className="font-semibold">Suggested copy <span className="font-normal text-muted">(built only from your fields)</span></p>
              {s.short_description && (
                <Suggestion label="Short description" text={s.short_description} onUse={() => onApply("short_description", s.short_description!)} />
              )}
              {s.description && <Suggestion label="Description" text={s.description} onUse={() => onApply("description", s.description!)} />}
              {s.tags.length > 0 && <Suggestion label="Tags" text={s.tags.join(", ")} onUse={() => onApply("tags", s.tags)} />}
              {s.search_keywords && <Suggestion label="Search keywords" text={s.search_keywords} onUse={() => onApply("search_keywords", s.search_keywords!)} />}
              <p className="text-xs text-muted">{result.note} Using a suggestion fills the form; click Save to keep it.</p>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

function Suggestion({ label, text, onUse }: { label: string; text: string; onUse: () => void }) {
  return (
    <div className="rounded-md border border-line p-2.5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-muted">{label}</span>
        <button className="text-xs font-semibold text-neel underline" onClick={onUse}>Use this</button>
      </div>
      <p className="mt-1 whitespace-pre-line">{text}</p>
    </div>
  );
}
