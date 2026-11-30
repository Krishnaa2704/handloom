import type { NextConfig } from "next";

import { STATIC_SECURITY_HEADERS } from "./src/lib/security-headers";

// Where the Next.js server reaches FastAPI. Browser code always calls /api/*,
// which is proxied here, so the backend never needs to be exposed separately.
const backend = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // Docker builds set NEXT_OUTPUT=standalone for a small runtime image.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        // Content-Security-Policy and HSTS are set per request in src/proxy.ts.
        headers: STATIC_SECURITY_HEADERS,
      },
    ];
  },
};

export default nextConfig;
