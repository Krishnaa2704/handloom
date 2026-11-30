// Refuses a Cloudflare production deploy built with development settings.
// The /api rewrite target and NEXT_PUBLIC_* values are baked into the build, so
// they must be right before `opennextjs-cloudflare build` runs (npm run cf:deploy).
// Reads the environment the way `next build` does (shell + .env files).
import { pathToFileURL } from "node:url";

import nextEnv from "@next/env";

const { combinedEnv: env } = nextEnv.loadEnvConfig(process.cwd(), false, { info() {}, error: console.error });

export function deployProblems(e) {
  const problems = [];
  const backend = e.BACKEND_INTERNAL_URL ?? "";
  if (!/^https:\/\/[^/]+/.test(backend) || /localhost|127\.0\.0\.1/.test(backend)) {
    problems.push("BACKEND_INTERNAL_URL must be the https:// URL of the Render API (e.g. https://handlooms-api.onrender.com)");
  }
  for (const key of ["NEXT_PUBLIC_FIREBASE_API_KEY", "NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN", "NEXT_PUBLIC_FIREBASE_PROJECT_ID", "NEXT_PUBLIC_FIREBASE_APP_ID"]) {
    const value = e[key] ?? "";
    if (!value || value.startsWith("demo-")) problems.push(`${key} must be set from the real Firebase web app config`);
  }
  if (e.NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL) {
    problems.push("NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL must be unset (check frontend/.env.local)");
  }
  if (!/^https:\/\//.test(e.SITE_URL ?? "")) problems.push("SITE_URL must be the public https:// address of the shop");
  return problems;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const problems = deployProblems(env);
  if (problems.length) {
    console.error("Not deploying: fix these build settings first (docs/DEPLOYMENT_GUIDE.md):");
    for (const p of problems) console.error(`  - ${p}`);
    process.exit(1);
  }
  console.log("Deploy settings look right.");
}
