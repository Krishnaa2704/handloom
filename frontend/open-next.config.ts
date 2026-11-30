// OpenNext adapter configuration for Cloudflare Workers.
// Every page renders per request (the CSP nonce in src/proxy.ts needs it), so no
// incremental cache (R2/KV) is configured: nothing is statically regenerated.
import { defineCloudflareConfig } from "@opennextjs/cloudflare";

export default defineCloudflareConfig({});
