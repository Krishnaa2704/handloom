// The pre-deploy check refuses development build settings (run: npm test).
import assert from "node:assert/strict";
import { test } from "node:test";

import { deployProblems } from "../scripts/check-deploy-env.mjs";

const good = {
  BACKEND_INTERNAL_URL: "https://handlooms-api.onrender.com",
  NEXT_PUBLIC_FIREBASE_API_KEY: "key",
  NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN: "shop.firebaseapp.com",
  NEXT_PUBLIC_FIREBASE_PROJECT_ID: "shop",
  NEXT_PUBLIC_FIREBASE_APP_ID: "1:2:web:3",
  SITE_URL: "https://handlooms-web.someone.workers.dev",
};

test("accepts production settings", () => {
  assert.deepEqual(deployProblems(good), []);
});

test("refuses local backends, demo Firebase config and the emulator", () => {
  const problems = deployProblems({
    ...good,
    BACKEND_INTERNAL_URL: "http://localhost:8000",
    NEXT_PUBLIC_FIREBASE_PROJECT_ID: "demo-handlooms",
    NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_URL: "http://localhost:9099",
    SITE_URL: "",
  });
  assert.equal(problems.length, 4);
  assert.match(problems.join("\n"), /BACKEND_INTERNAL_URL/);
  assert.match(problems.join("\n"), /EMULATOR/);
});
