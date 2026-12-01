/**
 * Throttle for verification emails. Firebase's free (Spark) plan sends at most 1,000
 * verification emails a day for the whole project, so each browser waits between resends
 * and sends automatically at most once every few hours per account.
 */
export const RESEND_SECONDS = 60;
const AUTO_SEND_HOURS = 6;
const key = (uid: string) => `handlooms.verify-sent.${uid}`;

function lastSent(uid: string): number {
  try {
    return Number(localStorage.getItem(key(uid)) ?? 0) || 0;
  } catch {
    return 0;
  }
}

export function markVerificationSent(uid: string) {
  try {
    localStorage.setItem(key(uid), String(Date.now()));
  } catch {
    /* storage blocked: Firebase's own rate limit still applies */
  }
}

export function secondsUntilResend(uid: string, now = Date.now()): number {
  return Math.max(0, Math.ceil((lastSent(uid) + RESEND_SECONDS * 1000 - now) / 1000));
}

export function shouldAutoSend(uid: string, now = Date.now()): boolean {
  return now - lastSent(uid) > AUTO_SEND_HOURS * 3600 * 1000;
}
