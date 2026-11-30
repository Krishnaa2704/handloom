import { type NextRequest, NextResponse } from "next/server";

import { buildCsp, HSTS } from "@/lib/security-headers";

const BACKEND = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";
const PRODUCT_PAGE = /^\/sarees\/([^/]+)\/?$/;

/**
 * Product pages stream (loading.tsx), so a notFound() in the page can only send a "soft" 404 with
 * noindex. For full document loads of /sarees/<slug> we ask the API first so crawlers get a real
 * 404 (never published) or 410 (taken down). Client-side navigations skip this; any API problem
 * fails open and the page renders as usual.
 */
async function productStatus(request: NextRequest): Promise<404 | 410 | null> {
  const match = PRODUCT_PAGE.exec(request.nextUrl.pathname);
  if (!match || request.method !== "GET" || request.headers.has("rsc")) return null;
  try {
    const res = await fetch(`${BACKEND}/products/${match[1]}`, { method: "GET", cache: "no-store", signal: AbortSignal.timeout(1500) });
    void res.body?.cancel();
    return res.status === 404 || res.status === 410 ? res.status : null;
  } catch {
    return null;
  }
}

/** Per-request CSP nonce for HTML pages, plus HSTS when served over HTTPS in production. */
export async function proxy(request: NextRequest) {
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const proto = request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim() ?? request.nextUrl.protocol.replace(":", "");
  const https = proto === "https";
  const production = process.env.NODE_ENV === "production";
  const csp = buildCsp({
    nonce,
    dev: process.env.NODE_ENV === "development",
    https: production && https,
    firebaseAuthDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN,
    authEmulatorUrl: process.env.NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL,
    extraImgSrc: process.env.CSP_EXTRA_IMG_SRC,
  });

  // Next.js reads the nonce from the request's CSP header and adds it to its scripts.
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", csp);
  const gone = await productStatus(request);
  const response = NextResponse.next({ request: { headers: requestHeaders }, ...(gone ? { status: gone } : {}) });
  response.headers.set("Content-Security-Policy", csp);
  if (production && https) response.headers.set("Strict-Transport-Security", HSTS);
  return response;
}

export const config = {
  matcher: [
    {
      // Pages only: not the /api proxy (uploads stream through untouched), static files or prefetches.
      source: "/((?!api(?:/|$)|_next/|favicon\\.ico|icon\\.svg|robots\\.txt|sitemap\\.xml).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
