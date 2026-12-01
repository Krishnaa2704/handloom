"use client";

import { getApps, initializeApp } from "firebase/app";
import { type Auth, connectAuthEmulator, getAuth } from "firebase/auth";

export const emulatorUrl = process.env.NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL || "";
export const firebaseProjectId = process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID || "demo-handlooms";

let auth: Auth | null = null;

export function firebaseAuth(): Auth {
  if (auth) return auth;
  // The storefront's customer sign-in uses its own named app, so look for the default one by name.
  const app = getApps().find((a) => a.name === "[DEFAULT]") ??
    initializeApp({
        apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY || "demo-api-key",
        authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN || "demo-handlooms.firebaseapp.com",
        projectId: firebaseProjectId,
        appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID || "demo-app",
      });
  auth = getAuth(app);
  if (emulatorUrl) {
    connectAuthEmulator(auth, emulatorUrl, { disableWarnings: true });
  }
  return auth;
}
