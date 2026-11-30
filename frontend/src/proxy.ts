import { type NextRequest, NextResponse } from "next/server";

import { buildCsp, HSTS } from "@/lib/security-headers";

/** Per-request CSP nonce for HTML pages, plus HSTS when served over HTTPS in production. */
export function proxy(request: NextRequest) {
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
  const response = NextResponse.next({ request: { headers: requestHeaders } });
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
