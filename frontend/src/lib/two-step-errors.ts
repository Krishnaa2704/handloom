/** Friendly messages for two-step login errors (no Firebase import, so guest pages stay light). */
export function twoStepError(err: unknown): string {
  const code = (err as { code?: string })?.code ?? "";
  const map: Record<string, string> = {
    "auth/invalid-verification-code": "That code is wrong or has expired. Enter the current code from your app.",
    "auth/missing-code": "Enter the 6-digit code from your authenticator app.",
    "auth/totp-challenge-timeout": "Setup took too long. Start again to get a new QR code.",
    "auth/requires-recent-login": "Confirm your password to continue.",
    "auth/unverified-email": "Verify your email address before setting up two-step login.",
    "auth/operation-not-allowed":
      "Two-step login with an authenticator app isn't switched on for this site yet. The owner turns it on once with: python -m app.auth_setup enable-totp",
    "auth/admin-restricted-operation":
      "Two-step login with an authenticator app isn't switched on for this site yet. The owner turns it on once with: python -m app.auth_setup enable-totp",
    "auth/maximum-second-factor-count-exceeded": "This account already has the maximum number of authenticators.",
    "auth/second-factor-already-in-use": "This authenticator is already set up for this account.",
    "auth/invalid-credential": "Email or password is incorrect.",
    "auth/wrong-password": "Email or password is incorrect.",
    "auth/too-many-requests": "Too many attempts. Wait a few minutes and try again.",
    "auth/network-request-failed": "Can't reach the sign-in service. Check your connection and try again.",
  };
  if (code === "auth/invalid-argument" && process.env.NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL) {
    return "The local Firebase Auth emulator doesn't support authenticator apps (only SMS). Test two-step login against a real Firebase project.";
  }
  return map[code] ?? ((err as Error)?.message || "Something went wrong. Try again.");
}
