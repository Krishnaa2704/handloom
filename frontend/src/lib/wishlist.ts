"use client";

import { useSyncExternalStore } from "react";

export type WishItem = { id: number; slug: string; name: string; price: number; thumb: string | null };

const KEY = "handlooms.wishlist.v1";
const listeners = new Set<() => void>();
let cache: WishItem[] | null = null;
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

export function useWishlist() {
  const items = useSyncExternalStore(subscribe, read, () => EMPTY);
  return {
    items,
    has: (id: number) => items.some((i) => i.id === id),
    toggle: (item: WishItem) =>
      write(items.some((i) => i.id === item.id) ? items.filter((i) => i.id !== item.id) : [item, ...items]),
    remove: (id: number) => write(items.filter((i) => i.id !== id)),
    clear: () => write([]),
  };
}
