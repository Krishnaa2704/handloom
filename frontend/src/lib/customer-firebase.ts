"use client";

/**
 * Firebase sign-in for storefront customers. Loaded on demand (dynamic import), so
 * guests never download the Firebase SDK.
 *
 * Uses its own named Firebase app, so the customer session is independent of the staff
 * console's session in the same browser: signing in to one never signs you in or out of the other.
 */
import { getApps, initializeApp } from "firebase/app";
import { type Auth, connectAuthEmulator, getAuth } from "firebase/auth";

export {
  createUserWithEmailAndPassword,
  onIdTokenChanged,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signOut,
  type User,
} from "firebase/auth";
export { mfaChallenge, type MfaChallenge } from "./two-step";

const APP_NAME = "customer";
let auth: Auth | null = null;

export function customerAuth(): Auth {
  if (auth) return auth;
  const app =
    getApps().find((a) => a.name === APP_NAME) ??
    initializeApp(
      {
        apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY || "demo-api-key",
        authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN || "demo-handlooms.firebaseapp.com",
        projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID || "demo-handlooms",
        appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID || "demo-app",
      },
      APP_NAME,
    );
  auth = getAuth(app);
  const emulator = process.env.NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL || "";
  if (emulator) connectAuthEmulator(auth, emulator, { disableWarnings: true });
  return auth;
}
