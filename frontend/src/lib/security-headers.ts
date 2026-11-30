/**
 * Content-Security-Policy and related headers for HTML pages.
 *
 * Scripts: a fresh nonce per request plus 'strict-dynamic' (see src/proxy.ts).
 * Next.js adds the nonce to its own scripts during server rendering, so every
 * page must render per request (the root layout calls `connection()`).
 * Scripts loaded by trusted scripts (Firebase Auth's reCAPTCHA and sign-in
 * helper) are allowed through 'strict-dynamic'; the host list is a fallback for
 * browsers without CSP level 3.
 * Styles: 'unsafe-inline' because React renders `style` attributes, which nonces
 * cannot cover. Images: same origin (media is served through /api/media), data:
 * and blob: (photo previews before upload). WhatsApp links are plain navigation.
 */

export type CspOptions = {
  nonce: string;
  dev?: boolean;
  /** Add upgrade-insecure-requests (only when the page itself is served over HTTPS). */
  https?: boolean;
  /** Firebase auth domain, e.g. "my-project.firebaseapp.com" (sign-in helper iframe). */
  firebaseAuthDomain?: string;
  /** Local Auth emulator URL, e.g. "http://localhost:9099" (development only). */
  authEmulatorUrl?: string;
  /** Extra image origins, space- or comma-separated (e.g. a media CDN). */
  extraImgSrc?: string;
};

const FIREBASE_CONNECT = [
  "https://identitytoolkit.googleapis.com",
  "https://securetoken.googleapis.com",
  "https://www.googleapis.com",
];
const RECAPTCHA_SCRIPTS = ["https://www.google.com/recaptcha/", "https://www.gstatic.com/recaptcha/", "https://apis.google.com"];
const RECAPTCHA_FRAMES = ["https://www.google.com/recaptcha/", "https://recaptcha.google.com/recaptcha/"];

function origin(url: string | undefined): string | null {
  if (!url) return null;
  try {
    return new URL(url.includes("://") ? url : `https://${url}`).origin;
  } catch {
    return null;
  }
}

function list(value: string | undefined): string[] {
  return (value ?? "").split(/[\s,]+/).filter((v) => /^https:\/\/[^\s;'"]+$/.test(v));
}

export function buildCsp(o: CspOptions): string {
  const emulator = origin(o.authEmulatorUrl);
  const authDomain = origin(o.firebaseAuthDomain);
  const directives: [string, string[]][] = [
    ["default-src", ["'self'"]],
    ["script-src", ["'self'", `'nonce-${o.nonce}'`, "'strict-dynamic'", ...RECAPTCHA_SCRIPTS, ...(o.dev ? ["'unsafe-eval'"] : [])]],
    ["style-src", ["'self'", "'unsafe-inline'"]],
    ["img-src", ["'self'", "data:", "blob:", ...list(o.extraImgSrc)]],
    ["font-src", ["'self'"]],
    ["connect-src", ["'self'", ...FIREBASE_CONNECT, ...(emulator ? [emulator] : []), ...(o.dev ? ["ws:", "wss:"] : [])]],
    ["frame-src", ["'self'", ...(authDomain ? [authDomain] : []), ...RECAPTCHA_FRAMES, ...(emulator ? [emulator] : [])]],
    ["worker-src", ["'self'", "blob:"]],
    ["manifest-src", ["'self'"]],
    ["object-src", ["'none'"]],
    ["base-uri", ["'self'"]],
    ["form-action", ["'self'"]],
    ["frame-ancestors", ["'self'"]],
  ];
  const policy = directives.map(([name, values]) => `${name} ${values.join(" ")}`);
  if (o.https) policy.push("upgrade-insecure-requests");
  return policy.join("; ");
}

export const HSTS = "max-age=31536000; includeSubDomains";

/** Workers capture photos with the camera; nothing else needs device access. */
export const PERMISSIONS_POLICY = "camera=(self), microphone=(), geolocation=(), payment=(), usb=()";

/** Headers for every response (set in next.config.ts). */
export const STATIC_SECURITY_HEADERS = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "X-Frame-Options", value: "SAMEORIGIN" },
  { key: "Permissions-Policy", value: PERMISSIONS_POLICY },
];
