"use client";

import {
  type User,
  onIdTokenChanged,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signOut as fbSignOut,
} from "firebase/auth";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, ApiError, type RequestOptions } from "./api";
import { firebaseAuth } from "./firebase";
import { mfaChallenge, type MfaChallenge } from "./two-step";
import type { Me } from "./types";

type Status = "loading" | "signed_out" | "needs_verification" | "needs_mfa" | "not_staff" | "ready" | "offline";

type AuthCtx = {
  status: Status;
  me: Me | null;
  user: User | null;
  problem: string | null;
  /** Resolves with a challenge when the account has two-step login (enter a code next). */
  signIn: (email: string, password: string) => Promise<{ mfa?: MfaChallenge }>;
  resetPassword: (email: string) => Promise<void>;
  sendVerification: () => Promise<void>;
  /** Reload the Firebase account after the person clicked the verification link. */
  checkVerified: () => Promise<boolean>;
  /** Refresh the session after enrolling an authenticator; true once two-step is satisfied. */
  afterEnrol: () => Promise<boolean>;
  signOut: () => Promise<void>;
  call: <T>(path: string, opts?: Omit<RequestOptions, "token">) => Promise<T>;
  refresh: () => Promise<void>;
};

const Ctx = createContext<AuthCtx | null>(null);

export function friendlyAuthError(err: unknown): string {
  const code = (err as { code?: string })?.code ?? "";
  const map: Record<string, string> = {
    "auth/invalid-credential": "Email or password is incorrect.",
    "auth/wrong-password": "Email or password is incorrect.",
    "auth/user-not-found": "Email or password is incorrect.",
    "auth/user-disabled": "This account has been disabled. Ask an admin to re-enable it.",
    "auth/too-many-requests": "Too many attempts. Wait a few minutes and try again.",
    "auth/invalid-verification-code": "That code is wrong or has expired. Enter the current code from your app.",
    "auth/requires-recent-login": "Sign in again before changing two-step login.",
    "auth/network-request-failed": "Can't reach the sign-in service. Check that the Firebase emulator is running.",
    "auth/unverified-email": "This account's email isn't verified yet.",
  };
  if (map[code]) return map[code];
  if (err instanceof ApiError) return err.message;
  return (err as Error)?.message || "Something went wrong. Try again.";
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const [problem, setProblem] = useState<string | null>(null);

  const loadMe = useCallback(async (u: User | null) => {
    if (!u) {
      setMe(null);
      setStatus("signed_out");
      return;
    }
    try {
      // Verified since this token was issued (link opened elsewhere): use a fresh token with the new claim.
      const stale = u.emailVerified && !(await u.getIdTokenResult()).claims.email_verified;
      const token = await u.getIdToken(stale);
      const profile = await api<Me>("/auth/me", { token });
      setMe(profile);
      setProblem(null);
      setStatus(
        !profile.email_verified ? "needs_verification" : profile.mfa_required && !profile.mfa_passed ? "needs_mfa" : "ready",
      );
    } catch (err) {
      setMe(null);
      if (err instanceof ApiError && err.status === 403) {
        setProblem(err.message);
        setStatus("not_staff");
      } else if (err instanceof ApiError && err.status === 401) {
        setStatus("signed_out");
      } else {
        setProblem(friendlyAuthError(err));
        setStatus("offline");
      }
    }
  }, []);

  useEffect(() => {
    const auth = firebaseAuth();
    return onIdTokenChanged(auth, (u) => {
      setUser(u);
      void loadMe(u);
    });
  }, [loadMe]);

  const value = useMemo<AuthCtx>(() => ({
    status,
    me,
    user,
    problem,
    async signIn(email, password) {
      try {
        await signInWithEmailAndPassword(firebaseAuth(), email.trim(), password);
        return {};
      } catch (err) {
        const mfa = mfaChallenge(firebaseAuth(), err);
        if (mfa) return { mfa };
        throw err;
      }
    },
    async resetPassword(email) {
      try {
        await sendPasswordResetEmail(firebaseAuth(), email.trim());
      } catch (err) {
        // Neutral answer either way: never reveal whether an account exists for this email.
        const code = (err as { code?: string }).code;
        if (code !== "auth/user-not-found" && code !== "auth/invalid-email") throw err;
      }
    },
    async sendVerification() {
      const u = firebaseAuth().currentUser;
      if (u) await sendEmailVerification(u);
    },
    async checkVerified() {
      const u = firebaseAuth().currentUser;
      if (!u) return false;
      await u.reload();
      if (!u.emailVerified) return false;
      await u.getIdToken(true); // onIdTokenChanged reloads /auth/me with the new claim
      return true;
    },
    async afterEnrol() {
      const u = firebaseAuth().currentUser;
      if (!u) return false;
      await u.getIdToken(true);
      const profile = await api<Me>("/auth/me", { token: await u.getIdToken() });
      await loadMe(u);
      return !profile.mfa_required || profile.mfa_passed;
    },
    async signOut() {
      await fbSignOut(firebaseAuth());
    },
    async call<T>(path: string, opts: Omit<RequestOptions, "token"> = {}) {
      const u = firebaseAuth().currentUser;
      const token = u ? await u.getIdToken() : null;
      try {
        return await api<T>(path, { ...opts, token });
      } catch (err) {
        if (err instanceof ApiError && err.code === "mfa_required") setStatus("needs_mfa");
        if (err instanceof ApiError && err.code === "email_unverified") setStatus("needs_verification");
        if (err instanceof ApiError && err.status === 401) setStatus("signed_out");
        throw err;
      }
    },
    refresh: () => loadMe(firebaseAuth().currentUser),
  }), [status, me, user, problem, loadMe]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
