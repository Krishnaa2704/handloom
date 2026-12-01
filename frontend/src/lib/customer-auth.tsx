"use client";

/**
 * Optional customer sign-in for the storefront. Guests never need it and never load Firebase:
 * the SDK is only fetched when someone opens the account pages or was signed in before.
 *
 * While signed in, the browser wishlist is kept in step with the account: on sign-in the
 * device's list is merged into the account's list, then every save/remove is sent to the
 * server. The sync state is shown honestly; nothing claims "saved to your account" until
 * the server has confirmed it.
 */
import type { Auth, User } from "firebase/auth";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { api, ApiError, type RequestOptions } from "./api";
import type { CustomerProfile, CustomerWishlist } from "./customer-types";
import type { MfaChallenge } from "./two-step";
import { markVerificationSent } from "./verify-email";
import { currentWishlist, onWishlistOp, replaceWishlist, type WishItem, type WishOp } from "./wishlist";

type FirebaseModule = typeof import("./customer-firebase");
type Status = "loading" | "signed_out" | "signed_in";
export type SyncState = { state: "idle" | "syncing" | "synced" | "error"; message?: string };

type CustomerCtx = {
  status: Status;
  email: string | null;
  uid: string | null;
  emailVerified: boolean;
  profile: CustomerProfile | null;
  sync: SyncState;
  /** Resolves with a challenge when the account has two-step login turned on. */
  signIn: (email: string, password: string) => Promise<{ mfa?: MfaChallenge }>;
  register: (data: { name: string; email: string; password: string; consent: boolean }) => Promise<void>;
  resetPassword: (email: string) => Promise<void>;
  sendVerification: () => Promise<void>;
  /** Reload the account after the verification link was opened; true once verified. */
  checkVerified: () => Promise<boolean>;
  /** Firebase Auth and the signed-in user, for the optional two-step setup (account page only). */
  firebaseUser: () => Promise<{ auth: Auth; user: User } | null>;
  signOut: () => Promise<void>;
  /** A fresh ID token, or null for guests. */
  getToken: () => Promise<string | null>;
  call: <T>(path: string, opts?: Omit<RequestOptions, "token">) => Promise<T>;
  setProfile: (p: CustomerProfile) => void;
};

const SESSION_FLAG = "handlooms.customer.v1";
const BASELINE = (uid: string) => `handlooms.wishlist.synced.${uid}`;

function store(key: string, value: string | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch {
    /* storage blocked: the session still works for this tab */
  }
}
function load(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function friendlyCustomerError(err: unknown): string {
  const code = (err as { code?: string })?.code ?? "";
  const map: Record<string, string> = {
    "auth/invalid-credential": "Email or password is incorrect.",
    "auth/wrong-password": "Email or password is incorrect.",
    "auth/user-not-found": "Email or password is incorrect.",
    "auth/invalid-email": "Enter a valid email address.",
    "auth/email-already-in-use": "An account with this email already exists. Sign in instead.",
    "auth/weak-password": "Choose a longer password (at least 8 characters).",
    "auth/user-disabled": "This account has been disabled. Contact us for help.",
    "auth/too-many-requests": "Too many attempts. Wait a few minutes and try again.",
    "auth/network-request-failed": "Can't reach the sign-in service. Check your connection and try again.",
    "auth/invalid-verification-code": "That code is wrong or has expired. Enter the current code from your app.",
  };
  if (map[code]) return map[code];
  if (err instanceof ApiError) return err.message;
  return (err as Error)?.message || "Something went wrong. Try again.";
}

const toItem = (p: CustomerWishlist["items"][number]): WishItem => ({
  id: p.id, slug: p.slug, name: p.name, price: p.price, thumb: p.image?.thumb_url ?? null,
});

const GUEST: CustomerCtx = {
  status: "signed_out", email: null, uid: null, emailVerified: false, profile: null, sync: { state: "idle" },
  signIn: async () => { throw new Error("Account sign-in is not available here."); },
  register: async () => { throw new Error("Account sign-in is not available here."); },
  resetPassword: async () => {}, sendVerification: async () => {}, signOut: async () => {},
  checkVerified: async () => false, firebaseUser: async () => null,
  getToken: async () => null,
  call: (path, opts) => api(path, opts),
  setProfile: () => {},
};

const Ctx = createContext<CustomerCtx>(GUEST);

type QueuedOp = WishOp | { type: "sync" };

export function CustomerProvider({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<Status>("loading");
  const [email, setEmail] = useState<string | null>(null);
  const [userId, setUserId] = useState<string | null>(null);
  const [emailVerified, setEmailVerified] = useState(false);
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  const [sync, setSync] = useState<SyncState>({ state: "idle" });
  const fb = useRef<FirebaseModule | null>(null);
  const loading = useRef<Promise<FirebaseModule> | null>(null);
  const uid = useRef<string | null>(null);
  const queue = useRef<QueuedOp[]>([]);
  const running = useRef(false);
  const retry = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pumpRef = useRef<() => Promise<void>>(async () => {});

  const getToken = useCallback(async () => {
    const u = fb.current?.customerAuth().currentUser;
    return u ? u.getIdToken() : null;
  }, []);

  const call = useCallback(async <T,>(path: string, opts: Omit<RequestOptions, "token"> = {}) => {
    return api<T>(path, { ...opts, token: await getToken() });
  }, [getToken]);

  // ---- wishlist sync: one operation at a time, in order ----
  const pump = useCallback(async () => {
    if (running.current || !uid.current) return;
    running.current = true;
    const owner = uid.current;
    setSync({ state: "syncing" });
    let last: CustomerWishlist | null = null;
    let skipped: string | undefined;
    try {
      while (queue.current.length && uid.current === owner) {
        const op = queue.current[0];
        try {
          if (op.type === "sync") {
            const local = currentWishlist().map((i) => i.id);
            const raw = load(BASELINE(owner));
            const baseline: number[] | null = raw ? JSON.parse(raw) : null;
            // First sign-in on this device: merge everything. Afterwards: only changes made here since.
            const adds = baseline ? local.filter((id) => !baseline.includes(id)) : local;
            const removes = baseline ? baseline.filter((id) => !local.includes(id)) : [];
            last = await call<CustomerWishlist>("/me/wishlist", { method: "PUT", body: { product_ids: adds } });
            for (const id of removes) last = await call<CustomerWishlist>(`/me/wishlist/${id}`, { method: "DELETE" });
          } else if (op.type === "add") {
            last = await call<CustomerWishlist>("/me/wishlist", { method: "PUT", body: { product_ids: [op.id] } });
          } else {
            last = await call<CustomerWishlist>(`/me/wishlist/${op.id}`, { method: "DELETE" });
          }
          queue.current.shift();
        } catch (err) {
          // A request the server refuses (e.g. list full) will never succeed: report it and move on.
          if (err instanceof ApiError && err.status >= 400 && err.status < 500 && ![401, 408, 429].includes(err.status)) {
            skipped = err.message;
            queue.current.shift();
            continue;
          }
          throw err;
        }
      }
      if (uid.current === owner) {
        if (last) {
          replaceWishlist(last.items.map(toItem));
          store(BASELINE(owner), JSON.stringify(last.product_ids));
        }
        setSync(skipped ? { state: "error", message: skipped } : { state: "synced" });
      }
    } catch (err) {
      setSync({ state: "error", message: err instanceof ApiError ? err.message : "Couldn't reach your account." });
      if (retry.current) clearTimeout(retry.current);
      retry.current = setTimeout(() => void pumpRef.current(), 15_000);
    } finally {
      running.current = false;
    }
  }, [call]);

  useEffect(() => {
    pumpRef.current = pump;
  }, [pump]);

  useEffect(() => onWishlistOp((op) => {
    if (!uid.current) return;
    queue.current.push(op);
    void pump();
  }), [pump]);

  useEffect(() => {
    const online = () => uid.current && queue.current.length && void pump();
    window.addEventListener("online", online);
    return () => window.removeEventListener("online", online);
  }, [pump]);

  // ---- session ----
  const loadFirebase = useCallback(() => {
    if (!loading.current) {
      loading.current = import("./customer-firebase").then((mod) => {
        fb.current = mod;
        mod.onIdTokenChanged(mod.customerAuth(), async (u) => {
          if (!u) {
            uid.current = null;
            queue.current = [];
            store(SESSION_FLAG, null);
            setEmail(null);
            setUserId(null);
            setEmailVerified(false);
            setProfile(null);
            setSync({ state: "idle" });
            setStatus("signed_out");
            return;
          }
          store(SESSION_FLAG, "1");
          setEmail(u.email);
          setUserId(u.uid);
          setEmailVerified(u.emailVerified);
          setStatus("signed_in");
          if (uid.current !== u.uid) {
            uid.current = u.uid;
            queue.current = [{ type: "sync" }];
            try {
              // Verified since this token was issued (e.g. link opened in another tab): get a fresh one first.
              const stale = u.emailVerified && !(await u.getIdTokenResult()).claims.email_verified;
              setProfile(await api<CustomerProfile>("/me/profile", { token: await u.getIdToken(stale) }));
            } catch {
              /* shown as "couldn't load" on the account pages; the sync below retries on its own */
            }
            void pump();
          }
        });
        return mod;
      });
    }
    return loading.current;
  }, [pump]);

  useEffect(() => {
    // Only returning customers load Firebase on every page; guests stay light.
    if (load(SESSION_FLAG)) void loadFirebase();
    // Deferred so the first render matches the server render ("loading").
    else queueMicrotask(() => setStatus("signed_out"));
  }, [loadFirebase]);

  const value = useMemo<CustomerCtx>(() => ({
    status, email, uid: userId, emailVerified, profile, sync, getToken, call, setProfile,
    async signIn(mail, password) {
      const mod = await loadFirebase();
      try {
        await mod.signInWithEmailAndPassword(mod.customerAuth(), mail.trim(), password);
        return {};
      } catch (err) {
        const mfa = mod.mfaChallenge(mod.customerAuth(), err);
        if (mfa) return { mfa };
        throw err;
      }
    },
    async register({ name, email: mail, password, consent }) {
      const mod = await loadFirebase();
      const cred = await mod.createUserWithEmailAndPassword(mod.customerAuth(), mail.trim(), password);
      markVerificationSent(cred.user.uid);
      const token = await cred.user.getIdToken();
      setProfile(await api<CustomerProfile>("/me/profile", {
        method: "PATCH", token, body: { full_name: name.trim() || null, marketing_consent: consent },
      }));
      mod.sendEmailVerification(cred.user).catch(() => undefined);
    },
    async resetPassword(mail) {
      const mod = await loadFirebase();
      try {
        await mod.sendPasswordResetEmail(mod.customerAuth(), mail.trim());
      } catch (err) {
        // Neutral answer either way: never reveal whether an account exists for this email.
        if ((err as { code?: string }).code !== "auth/user-not-found") throw err;
      }
    },
    async checkVerified() {
      const mod = await loadFirebase();
      const u = mod.customerAuth().currentUser;
      if (!u) return false;
      await u.reload();
      setEmailVerified(u.emailVerified);
      if (!u.emailVerified) return false;
      const token = await u.getIdToken(true);
      // The API copies the verified flag from the new token into the customer record.
      setProfile(await api<CustomerProfile>("/me/profile", { token }));
      return true;
    },
    async firebaseUser() {
      const mod = await loadFirebase();
      const auth = mod.customerAuth();
      return auth.currentUser ? { auth, user: auth.currentUser } : null;
    },
    async sendVerification() {
      const mod = await loadFirebase();
      const u = mod.customerAuth().currentUser;
      if (u) await mod.sendEmailVerification(u);
    },
    async signOut() {
      const mod = await loadFirebase();
      const owner = uid.current;
      await mod.signOut(mod.customerAuth());
      // Shared devices: the next visitor shouldn't see this customer's saved sarees.
      replaceWishlist([]);
      if (owner) store(BASELINE(owner), null);
    },
  }), [status, email, userId, emailVerified, profile, sync, getToken, call, loadFirebase]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Customer session; outside the storefront it behaves as a guest. */
export function useCustomer() {
  return useContext(Ctx);
}
