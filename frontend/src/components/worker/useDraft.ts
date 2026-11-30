"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { newKey } from "@/lib/upload";

import { EMPTY, fingerprint, toForm, toPayload, type WorkerForm, type WorkerProduct } from "./form";

/**
 * Draft safety for the worker editor:
 * - autosaves to the server (debounced), one save at a time, never claiming a save the server didn't confirm;
 * - keeps a local recovery copy (localStorage) of anything not yet saved, offered back on return;
 * - sends expected_updated_at so two tabs/phones can't silently overwrite each other (409 edit_conflict),
 *   while a save whose response was lost is recognised and not reported as a conflict;
 * - creates the draft with an Idempotency-Key so a retried create never makes a second draft.
 */
export type SaveState =
  | "idle" | "dirty" | "saving" | "saved" | "needs_name" | "error" | "offline"
  | "conflict" | "invalid" | "locked" | "duplicate";

export type Recovery = { form: WorkerForm; at: string; base: string | null };

const DEBOUNCE_MS = 1500;
const storageKey = (userId: number, productId: number | null) => `hl-worker-draft:${userId}:${productId ?? "new"}`;

function readRecovery(key: string): Recovery | null {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as Recovery) : null;
  } catch {
    return null;
  }
}
function writeRecovery(key: string, value: Recovery | null) {
  try {
    if (value) localStorage.setItem(key, JSON.stringify(value));
    else localStorage.removeItem(key);
  } catch {
    /* storage full or blocked: the on-screen status still says "not saved" */
  }
}

export function useDraft(productId: number | null, userId: number | null, onCreated: (p: WorkerProduct) => void) {
  const { call } = useAuth();
  const [product, setProduct] = useState<WorkerProduct | null>(null);
  const [form, setFormState] = useState<WorkerForm>(EMPTY);
  const [state, setState] = useState<SaveState>("idle");
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loadError, setLoadError] = useState<unknown>(null);
  const [loaded, setLoaded] = useState(false);
  const [conflict, setConflict] = useState<WorkerProduct | null>(null);
  const [recovery, setRecovery] = useState<Recovery | null>(null);

  const formRef = useRef<WorkerForm>(EMPTY);
  const productRef = useRef<WorkerProduct | null>(null);
  const savedFp = useRef(fingerprint(EMPTY));
  const inflight = useRef<Promise<boolean> | null>(null);
  const again = useRef(false);
  const paused = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const retryTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const retryDelay = useRef(5000);
  const createKey = useRef(newKey());
  const allowDuplicate = useRef(false);
  const stateRef = useRef<SaveState>("idle");
  const onCreatedRef = useRef(onCreated);
  useEffect(() => {
    onCreatedRef.current = onCreated;
  }, [onCreated]);

  const setStatus = useCallback((s: SaveState) => {
    stateRef.current = s;
    setState(s);
  }, []);
  const recoveryKey = useCallback(
    () => (userId ? storageKey(userId, productRef.current?.id ?? productId) : null),
    [userId, productId],
  );
  const adopt = useCallback((p: WorkerProduct) => {
    productRef.current = p;
    setProduct(p);
  }, []);

  // ---------- load ----------
  useEffect(() => {
    if (!userId) return;
    let alive = true;
    const finish = (p: WorkerProduct | null) => {
      if (!alive) return;
      const f = p ? toForm(p) : EMPTY;
      if (p) adopt(p);
      formRef.current = f;
      setFormState(f);
      savedFp.current = fingerprint(f);
      setStatus(p ? "saved" : "idle");
      const key = storageKey(userId, productId);
      const rec = readRecovery(key);
      if (rec && fingerprint(rec.form) !== savedFp.current) setRecovery(rec);
      else writeRecovery(key, null);
      setLoaded(true);
    };
    if (productId) call<WorkerProduct>(`/worker/submissions/${productId}`).then(finish).catch((e) => alive && setLoadError(e));
    else finish(null);
    return () => {
      alive = false;
    };
  }, [productId, userId, call, adopt, setStatus]);

  // ---------- save ----------
  const flushRef = useRef<() => Promise<boolean>>(async () => false);

  const schedule = useCallback((ms = DEBOUNCE_MS) => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => void flushRef.current(), ms);
  }, []);

  const handleError = useCallback(async (e: unknown, sentFp: string): Promise<boolean> => {
    setError(e);
    const err = e instanceof ApiError ? e : null;
    const p = productRef.current;
    if (err?.code === "edit_conflict" && p) {
      try {
        const server = await call<WorkerProduct>(`/worker/submissions/${p.id}`);
        const serverFp = fingerprint(toForm(server));
        if (serverFp === sentFp || serverFp === savedFp.current) {
          // Our own earlier save landed but its answer was lost, or nothing really changed: carry on.
          adopt(server);
          savedFp.current = serverFp;
          setError(null);
          again.current = true;
          return true;
        }
        paused.current = true;
        setConflict(server);
        setStatus("conflict");
      } catch (inner) {
        setError(inner);
        setStatus("error");
      }
      return false;
    }
    if (err?.code === "possible_duplicate") {
      paused.current = true;
      setStatus("duplicate");
      return false;
    }
    if (err?.status === 422) {
      paused.current = true; // wait for the next edit; resending the same data won't help
      setStatus("invalid");
      return false;
    }
    if (err?.status === 403 || err?.code === "archived") {
      paused.current = true;
      setStatus("locked");
      if (p) call<WorkerProduct>(`/worker/submissions/${p.id}`).then(adopt).catch(() => undefined);
      return false;
    }
    if (!err || err.status === 0 || err.status >= 500) {
      setStatus(typeof navigator !== "undefined" && !navigator.onLine ? "offline" : "error");
      if (retryTimer.current) clearTimeout(retryTimer.current);
      retryTimer.current = setTimeout(() => void flushRef.current(), retryDelay.current);
      retryDelay.current = Math.min(retryDelay.current * 2, 60_000);
      return false;
    }
    setStatus("error");
    return false;
  }, [call, adopt, setStatus]);

  const flush = useCallback(async (): Promise<boolean> => {
    if (timer.current) clearTimeout(timer.current);
    if (inflight.current) {
      again.current = true;
      return inflight.current;
    }
    const run = (async (): Promise<boolean> => {
      const f = formRef.current;
      const fp = fingerprint(f);
      const p = productRef.current;
      if (fp === savedFp.current) {
        if (p) setStatus("saved");
        return true;
      }
      if (paused.current && stateRef.current === "conflict") return false;
      if (p && !p.can_edit) {
        setStatus("locked");
        return false;
      }
      if (f.name.trim().length < 3) {
        setStatus("needs_name");
        return false;
      }
      setStatus("saving");
      try {
        const body = toPayload(f);
        let res: WorkerProduct;
        if (p) {
          res = await call<WorkerProduct>(`/worker/submissions/${p.id}`, {
            method: "PUT", body: { ...body, expected_updated_at: p.updated_at },
          });
        } else {
          res = await call<WorkerProduct>(`/worker/submissions${allowDuplicate.current ? "?allow_duplicate=true" : ""}`, {
            method: "POST", body, headers: { "Idempotency-Key": createKey.current },
          });
          if (userId) {
            writeRecovery(storageKey(userId, null), null);
          }
          onCreatedRef.current(res);
        }
        adopt(res);
        savedFp.current = fp;
        retryDelay.current = 5000;
        setSavedAt(new Date());
        setError(null);
        return true;
      } catch (e) {
        return handleError(e, fp);
      }
    })();
    inflight.current = run;
    const ok = await run;
    inflight.current = null;
    const key = recoveryKey();
    const pending = fingerprint(formRef.current) !== savedFp.current;
    if (key) {
      writeRecovery(key, pending ? { form: formRef.current, at: new Date().toISOString(), base: productRef.current?.updated_at ?? null } : null);
    }
    if (ok && (again.current || pending)) {
      again.current = false;
      if (pending) return flushRef.current();
    }
    again.current = false;
    if (ok && !pending && productRef.current) setStatus("saved");
    return ok;
  }, [call, adopt, handleError, recoveryKey, setStatus, userId]);

  useEffect(() => {
    flushRef.current = flush;
  }, [flush]);

  // ---------- edits ----------
  const setForm = useCallback((update: (f: WorkerForm) => WorkerForm) => {
    const next = update(formRef.current);
    formRef.current = next;
    setFormState(next);
    const key = recoveryKey();
    const dirty = fingerprint(next) !== savedFp.current;
    if (key) writeRecovery(key, dirty ? { form: next, at: new Date().toISOString(), base: productRef.current?.updated_at ?? null } : null);
    if (stateRef.current === "conflict") return; // the person has to choose first
    paused.current = false;
    if (dirty) {
      if (stateRef.current !== "saving") setStatus("dirty");
      schedule();
    } else if (productRef.current) {
      setStatus("saved");
    }
  }, [recoveryKey, schedule, setStatus]);

  const setField = useCallback(<K extends keyof WorkerForm>(k: K, v: WorkerForm[K]) => setForm((f) => ({ ...f, [k]: v })), [setForm]);

  // ---------- connectivity and leaving ----------
  useEffect(() => {
    const online = () => {
      if (["error", "offline"].includes(stateRef.current)) void flushRef.current();
    };
    const hidden = () => {
      if (document.visibilityState === "hidden" && fingerprint(formRef.current) !== savedFp.current) void flushRef.current();
    };
    const offline = () => {
      if (fingerprint(formRef.current) !== savedFp.current) setStatus("offline");
    };
    const leave = (e: BeforeUnloadEvent) => {
      if (fingerprint(formRef.current) !== savedFp.current) e.preventDefault();
    };
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    document.addEventListener("visibilitychange", hidden);
    window.addEventListener("beforeunload", leave);
    return () => {
      window.removeEventListener("online", online);
      window.removeEventListener("offline", offline);
      document.removeEventListener("visibilitychange", hidden);
      window.removeEventListener("beforeunload", leave);
      if (timer.current) clearTimeout(timer.current);
      if (retryTimer.current) clearTimeout(retryTimer.current);
    };
  }, [setStatus]);

  // ---------- choices the person makes ----------
  const resolveConflict = useCallback((keep: "theirs" | "mine") => {
    const server = conflict;
    if (!server) return;
    setConflict(null);
    paused.current = false;
    adopt(server);
    if (keep === "theirs") {
      const f = toForm(server);
      formRef.current = f;
      setFormState(f);
      savedFp.current = fingerprint(f);
      const key = recoveryKey();
      if (key) writeRecovery(key, null);
      setError(null);
      setStatus("saved");
    } else {
      setStatus("dirty");
      void flushRef.current(); // now based on the other version, so it replaces it deliberately
    }
  }, [conflict, adopt, recoveryKey, setStatus]);

  const saveAsNew = useCallback(() => {
    allowDuplicate.current = true;
    paused.current = false;
    void flushRef.current();
  }, []);

  const restoreRecovery = useCallback(() => {
    if (!recovery) return;
    setRecovery(null);
    setForm(() => recovery.form);
  }, [recovery, setForm]);

  const discardRecovery = useCallback(() => {
    setRecovery(null);
    const key = recoveryKey();
    if (key) writeRecovery(key, null);
  }, [recoveryKey]);

  /** Take a newer server copy (after photo uploads or a workflow action) without touching the form. */
  const replaceProduct = useCallback((p: WorkerProduct) => {
    const cur = productRef.current;
    if (cur && new Date(p.updated_at) < new Date(cur.updated_at)) {
      adopt({ ...cur, images: p.images, completeness: p.completeness });
    } else {
      adopt(p);
    }
  }, [adopt]);

  return {
    product, form, loaded, loadError, state, savedAt, error, conflict, recovery,
    setField, setForm, flush, resolveConflict, saveAsNew, restoreRecovery, discardRecovery, replaceProduct,
    hasUnsaved: () => fingerprint(formRef.current) !== savedFp.current,
  };
}
