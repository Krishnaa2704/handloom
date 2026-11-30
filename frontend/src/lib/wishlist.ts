"use client";

import { useSyncExternalStore } from "react";

export type WishItem = { id: number; slug: string; name: string; price: number; thumb: string | null };

const KEY = "handlooms.wishlist.v1";
const listeners = new Set<() => void>();
let cache: WishItem[] | null = null;

/** A change the visitor made (not a sync write). The customer account listens to keep the server list in step. */
export type WishOp = { type: "add" | "remove"; id: number };
const opListeners = new Set<(op: WishOp) => void>();

export function onWishlistOp(cb: (op: WishOp) => void) {
  opListeners.add(cb);
  return () => {
    opListeners.delete(cb);
  };
}

function emit(op: WishOp) {
  opListeners.forEach((l) => l(op));
}
const EMPTY: WishItem[] = [];

function read(): WishItem[] {
  if (cache) return cache;
  try {
    const parsed = JSON.parse(localStorage.getItem(KEY) || "[]");
    cache = Array.isArray(parsed) ? parsed.slice(0, 50) : [];
  } catch {
    cache = [];
  }
  return cache!;
}

function write(items: WishItem[]) {
  cache = items;
  try {
    localStorage.setItem(KEY, JSON.stringify(items));
  } catch {
    /* storage full or blocked: keep in memory */
  }
  listeners.forEach((l) => l());
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY) {
      cache = null;
      cb();
    }
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", onStorage);
  };
}

/** Current list outside React (for syncing). */
export function currentWishlist(): WishItem[] {
  return read();
}

/** Replace the list with the account's copy. Does not emit changes. */
export function replaceWishlist(items: WishItem[]) {
  write(items);
}

export function useWishlist() {
  const items = useSyncExternalStore(subscribe, read, () => EMPTY);
  return {
    items,
    has: (id: number) => items.some((i) => i.id === id),
    toggle: (item: WishItem) => {
      const saved = items.some((i) => i.id === item.id);
      write(saved ? items.filter((i) => i.id !== item.id) : [item, ...items]);
      emit({ type: saved ? "remove" : "add", id: item.id });
    },
    remove: (id: number) => {
      write(items.filter((i) => i.id !== id));
      emit({ type: "remove", id });
    },
    clear: () => {
      items.forEach((i) => emit({ type: "remove", id: i.id }));
      write([]);
    },
  };
}
