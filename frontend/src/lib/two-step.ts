"use client";

/**
 * Two-step login with an authenticator app (TOTP), shared by the staff console and customer accounts.
 *
 * Firebase Authentication with Identity Platform (free on the Spark plan) issues and checks the
 * codes; there are no SMS costs and no backup codes, so people are encouraged to add a second
 * authenticator. Imported only by code that already loads Firebase Auth (guests never load it).
 */
import {
  type Auth,
  EmailAuthProvider,
  getMultiFactorResolver,
  type MultiFactorError,
  type MultiFactorResolver,
  multiFactor,
  reauthenticateWithCredential,
  TotpMultiFactorGenerator,
  type TotpSecret,
  type User,
} from "firebase/auth";

export type MfaFactor = { uid: string; displayName: string | null; factorId: string; enrolledAt: string | null };

/** A pending sign-in (or re-authentication) that needs a code from an authenticator app. */
export type MfaChallenge = {
  factors: MfaFactor[];
  /** Factors this app can't use (e.g. an old SMS factor); the person needs an admin reset. */
  unsupported: number;
  resolve: (factorUid: string, code: string) => Promise<void>;
};

function toFactor(f: { uid: string; displayName?: string | null; factorId: string; enrollmentTime?: string }): MfaFactor {
  return { uid: f.uid, displayName: f.displayName ?? null, factorId: f.factorId, enrolledAt: f.enrollmentTime ?? null };
}

function challengeFrom(resolver: MultiFactorResolver): MfaChallenge {
  const totp = resolver.hints.filter((h) => h.factorId === TotpMultiFactorGenerator.FACTOR_ID);
  return {
    factors: totp.map(toFactor),
    unsupported: resolver.hints.length - totp.length,
    async resolve(factorUid, code) {
      await resolver.resolveSignIn(TotpMultiFactorGenerator.assertionForSignIn(factorUid, code.trim()));
    },
  };
}

/** The TOTP challenge behind an `auth/multi-factor-auth-required` error, or null for any other error. */
export function mfaChallenge(auth: Auth, err: unknown): MfaChallenge | null {
  if ((err as { code?: string })?.code !== "auth/multi-factor-auth-required") return null;
  return challengeFrom(getMultiFactorResolver(auth, err as MultiFactorError));
}

export function enrolledFactors(user: User): MfaFactor[] {
  return multiFactor(user).enrolledFactors.map(toFactor);
}

export type TotpEnrolment = { secret: TotpSecret; secretKey: string; uri: string; qrDataUrl: string };

export async function startTotpEnrolment(user: User, issuer: string): Promise<TotpEnrolment> {
  const session = await multiFactor(user).getSession();
  const secret = await TotpMultiFactorGenerator.generateSecret(session);
  const uri = secret.generateQrCodeUrl(user.email ?? "account", issuer);
  const { toDataURL } = await import("qrcode");
  const qrDataUrl = await toDataURL(uri, { margin: 1, width: 220, errorCorrectionLevel: "M" });
  return { secret, secretKey: secret.secretKey, uri, qrDataUrl };
}

export async function finishTotpEnrolment(user: User, enrolment: TotpEnrolment, code: string, name: string) {
  const assertion = TotpMultiFactorGenerator.assertionForEnrollment(enrolment.secret, code.trim());
  await multiFactor(user).enroll(assertion, name.trim() || "Authenticator");
}

/** Confirm the password again (Firebase asks for a recent sign-in before changing second factors). */
export async function reauthenticate(auth: Auth, user: User, password: string): Promise<MfaChallenge | null> {
  try {
    await reauthenticateWithCredential(user, EmailAuthProvider.credential(user.email ?? "", password));
    return null;
  } catch (err) {
    const challenge = mfaChallenge(auth, err);
    if (challenge) return challenge;
    throw err;
  }
}

export { twoStepError } from "./two-step-errors";
