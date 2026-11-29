"use client";

import {
  type MultiFactorResolver,
  type User,
  getMultiFactorResolver,
  multiFactor,
  onIdTokenChanged,
  PhoneAuthProvider,
  PhoneMultiFactorGenerator,
  RecaptchaVerifier,
  signInWithEmailAndPassword,
  signOut as fbSignOut,
  type MultiFactorError,
} from "firebase/auth";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { api, ApiError, type RequestOptions } from "./api";
import { firebaseAuth } from "./firebase";
import type { Me } from "./types";

type Status = "loading" | "signed_out" | "needs_mfa" | "not_staff" | "ready" | "offline";

type AuthCtx = {
  status: Status;
  me: Me | null;
  user: User | null;
  problem: string | null;
  signIn: (email: string, password: string) => Promise<{ resolver?: MultiFactorResolver }>;
  sendSignInCode: (resolver: MultiFactorResolver, buttonId: string) => Promise<{ verificationId: string; phone: string }>;
  finishSignInCode: (resolver: MultiFactorResolver, verificationId: string, code: string) => Promise<void>;
  sendEnrolCode: (phone: string, buttonId: string) => Promise<string>;
  finishEnrolCode: (verificationId: string, code: string) => Promise<void>;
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
    "auth/invalid-verification-code": "That code is wrong. Check it and try again.",
    "auth/code-expired": "That code has expired. Send a new one.",
    "auth/invalid-phone-number": "Enter the phone number with country code, for example +91 98765 43210.",
    "auth/second-factor-already-in-use": "This phone number is already set up for this account.",
    "auth/requires-recent-login": "Sign in again before setting up two-step verification.",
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
  const verifier = useRef<RecaptchaVerifier | null>(null);

  const loadMe = useCallback(async (u: User | null) => {
    if (!u) {
      setMe(null);
      setStatus("signed_out");
      return;
    }
    try {
      const token = await u.getIdToken();
      const profile = await api<Me>("/auth/me", { token });
      setMe(profile);
      setProblem(null);
      setStatus(profile.mfa_required && !profile.mfa_passed ? "needs_mfa" : "ready");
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

  const getVerifier = useCallback((buttonId: string) => {
    verifier.current?.clear();
    verifier.current = new RecaptchaVerifier(firebaseAuth(), buttonId, { size: "invisible" });
    return verifier.current;
  }, []);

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
        if ((err as { code?: string }).code === "auth/multi-factor-auth-required") {
          return { resolver: getMultiFactorResolver(firebaseAuth(), err as MultiFactorError) };
        }
        throw err;
      }
    },
    async sendSignInCode(resolver, buttonId) {
      const hint = resolver.hints.find((h) => h.factorId === PhoneMultiFactorGenerator.FACTOR_ID) ?? resolver.hints[0];
      const provider = new PhoneAuthProvider(firebaseAuth());
      const verificationId = await provider.verifyPhoneNumber(
        { multiFactorHint: hint, session: resolver.session },
        getVerifier(buttonId),
      );
      return { verificationId, phone: (hint as { phoneNumber?: string }).phoneNumber ?? "" };
    },
    async finishSignInCode(resolver, verificationId, code) {
      const cred = PhoneAuthProvider.credential(verificationId, code.trim());
      await resolver.resolveSignIn(PhoneMultiFactorGenerator.assertion(cred));
    },
    async sendEnrolCode(phone, buttonId) {
      const u = firebaseAuth().currentUser;
      if (!u) throw new Error("Sign in first.");
      const session = await multiFactor(u).getSession();
      const provider = new PhoneAuthProvider(firebaseAuth());
      return provider.verifyPhoneNumber({ phoneNumber: phone, session }, getVerifier(buttonId));
    },
    async finishEnrolCode(verificationId, code) {
      const u = firebaseAuth().currentUser;
      if (!u) throw new Error("Sign in first.");
      const cred = PhoneAuthProvider.credential(verificationId, code.trim());
      await multiFactor(u).enroll(PhoneMultiFactorGenerator.assertion(cred), "Phone");
      await u.getIdToken(true);
      await loadMe(u);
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
        if (err instanceof ApiError && err.status === 401) setStatus("signed_out");
        throw err;
      }
    },
    refresh: () => loadMe(firebaseAuth().currentUser),
  }), [status, me, user, problem, getVerifier, loadMe]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
