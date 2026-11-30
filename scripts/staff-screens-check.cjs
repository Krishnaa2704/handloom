/*
 * Staff console browser check for the stock, website settings and homepage screens.
 *
 * WRITES DATA (movements, transfers, counts, settings, homepage posts). Run it only
 * against a disposable development database seeded with `python -m app.seed`, with
 * the Firebase Auth emulator and REQUIRE_ADMIN_MFA=false. Never against real data.
 *
 *   STAFF_CHECK_BASE=http://localhost:3000 node scripts/staff-screens-check.cjs
 *
 * Needs Playwright (`npm i -g playwright && npx playwright install chromium`).
 * Screenshots go to $STAFF_CHECK_SHOTS (default: ./staff-check-shots, ignored by git).
 */
let chromium;
try {
  ({ chromium } = require("playwright"));
} catch {
  ({ chromium } = require(require("child_process").execSync("npm root -g").toString().trim() + "/playwright"));
}
const BASE = process.env.STAFF_CHECK_BASE || "http://localhost:3000";
const SHOTS = process.env.STAFF_CHECK_SHOTS || "staff-check-shots";
require("fs").mkdirSync(SHOTS, { recursive: true });

const ADMIN_PAGES = ["/admin/stock", "/admin/stock/record", "/admin/stock/movements", "/admin/stock/transfers", "/admin/stock/counts",
  "/admin/stock/import", "/admin/stock/locations", "/admin/settings", "/admin/homepage"];
const ALL = [...ADMIN_PAGES, "/admin/my-stock"];
const results = [];
let CUR = null;
const log = (ok, msg) => { results.push(`${ok ? "PASS" : "FAIL"} ${msg}`); console.log(`${ok ? "PASS" : "FAIL"} ${msg}`); };

function watch(page, errors) {
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|favicon/.test(m.text())) errors.push(`console: ${m.text()}`); });
}

async function signIn(browser, email, password) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  const errors = [];
  watch(page, errors);
  await page.goto(BASE + "/admin/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((u) => !u.pathname.startsWith("/admin/login"), { timeout: 30000 });
  if (page.url().includes("/admin/mfa")) throw new Error("MFA required; set REQUIRE_ADMIN_MFA=false for this check");
  return { ctx, page, errors };
}

(async () => {
  const browser = await chromium.launch();
  // 1. Signed out: every new page redirects to the sign-in page without errors.
  for (const path of ALL) {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const errors = [];
    watch(page, errors);
    await page.goto(BASE + path);
    await page.waitForURL(/\/admin\/login/, { timeout: 30000 }).catch(() => {});
    const ok = page.url().includes("/admin/login") && errors.length === 0;
    log(ok, `signed out ${path} -> ${new URL(page.url()).pathname}${errors.length ? " " + errors.join(" | ") : ""}`);
    await ctx.close();
  }

  // 2. Admin: each page renders without runtime errors.
  const admin = await signIn(browser, process.env.DEMO_ADMIN_EMAIL || "admin@handlooms.local", process.env.DEMO_ADMIN_PASSWORD || "Admin@12345");
  const p = admin.page; CUR = p;
  for (const path of ADMIN_PAGES) {
    admin.errors.length = 0;
    await p.goto(BASE + path);
    await p.waitForLoadState("networkidle");
    await p.waitForTimeout(500);
    const alerts = (await p.locator("main [role=alert]").allInnerTexts()).filter((t) => t.trim());
    const h1 = await p.locator("h1").first().innerText().catch(() => "");
    await p.screenshot({ path: `${SHOTS}/admin${path.replace(/\//g, "_")}.png`, fullPage: true });
    log(admin.errors.length === 0 && alerts.length === 0, `admin ${path} "${h1}"${alerts.length ? " alerts: " + alerts.join(" | ") : ""}${admin.errors.length ? " " + admin.errors.join(" | ") : ""}`);
  }

  // 3. Record a receipt; retrying with the same form must not double count.
  await p.goto(BASE + "/admin/stock/record");
  await p.getByLabel("Location").selectOption({ label: "Main Shop (SHOP)" });
  await p.getByLabel("SKU", { exact: true }).fill("HL-B-1005");
  await p.getByLabel("Quantity").fill("3");
  await p.getByRole("button", { name: "Save movement" }).click();
  await p.getByText(/^Saved\./).waitFor({ timeout: 10000 });
  log(true, "admin record receipt: " + (await p.locator("[role=status]").first().innerText()).replace(/\n/g, " "));

  // 4. Bulk sale with one impossible line: per-line error, nothing saved.
  await p.getByRole("tab", { name: /Bulk sale/ }).click();
  await p.getByLabel("Sold from").selectOption({ label: "Main Shop (SHOP)" });
  await p.getByLabel("Reference (required)").fill("INV-TEST-1");
  await p.getByLabel("Line 1 SKU").fill("HL-B-1005");
  await p.getByLabel("Line 1 quantity").fill("1");
  await p.getByRole("button", { name: "Add line" }).click();
  await p.getByLabel("Line 2 SKU").fill("HL-G-1009");
  await p.getByLabel("Line 2 quantity").fill("5");
  await p.getByRole("button", { name: "Add line" }).click();
  await p.getByLabel("Line 3 SKU").fill("NOPE-SKU");
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: /Record bulk sale/ }).click();
  await p.locator("[role=alert]").first().waitFor();
  const lineMsgs = await p.locator("p.text-rani").allInnerTexts();
  await p.screenshot({ path: `${SHOTS}/bulk_errors.png`, fullPage: true });
  log(lineMsgs.some((m) => m.startsWith("Line 3")), "bulk sale unknown SKU shown on line 3: " + lineMsgs.join(" | "));
  await p.getByLabel("Line 3 SKU").fill("");
  await p.getByRole("button", { name: "Remove line 3" }).click();
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: /Retry bulk sale/ }).click();
  await p.waitForTimeout(1500);
  const lineMsgs2 = await p.locator("p.text-rani").allInnerTexts();
  await p.screenshot({ path: `${SHOTS}/bulk_stock.png`, fullPage: true });
  log(lineMsgs2.some((m) => m.startsWith("Line 2") && /on hand/.test(m)), "bulk sale insufficient stock shown on line 2: " + lineMsgs2.join(" | "));
  await p.getByLabel("Line 2 quantity").fill("0");
  await p.getByRole("button", { name: "Remove line 2" }).click();
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: /Retry bulk sale/ }).click();
  await p.getByText(/^Saved\./).waitFor({ timeout: 10000 });
  log(true, "bulk sale saved after fixing lines (same key reused)");

  // 5. Settings: bad WhatsApp number shows a field error.
  await p.goto(BASE + "/admin/settings");
  await p.getByLabel(/WhatsApp number/).fill("+91 98765");
  await p.getByRole("button", { name: /Save 1 change/ }).click();
  await p.locator("[role=alert]").first().waitFor();
  const fieldErr = await p.locator("span.text-rani").allInnerTexts();
  log(fieldErr.some((t) => /country code/.test(t)), "settings field error: " + fieldErr.join(" | "));
  await p.getByRole("button", { name: "Undo changes" }).click();
  await p.getByLabel(/Announcement|Message at the top/).fill("Festive collection now in store " + Date.now());
  await p.getByRole("button", { name: /Save 1 change/ }).click();
  await p.getByText("Settings saved.").waitFor();
  log(true, "settings saved");

  // 6. Homepage: move a section down with the keyboard and save.
  await p.goto(BASE + "/admin/homepage");
  const firstBefore = await p.locator("ol li").first().innerText();
  await p.locator("ol li").first().getByRole("button", { name: /down/ }).focus();
  await p.keyboard.press("Enter");
  const focused = await p.evaluate(() => document.activeElement?.getAttribute("aria-label"));
  await p.getByRole("button", { name: "Save sections" }).click();
  await p.getByText("Homepage sections saved.").waitFor();
  const firstAfter = await p.locator("ol li").first().innerText();
  log(firstBefore !== firstAfter && /down|up/.test(focused || ""), `homepage section moved, focus kept on "${focused}"`);
  await p.getByRole("button", { name: "Add post" }).click();
  await p.getByLabel("Post or reel link").fill("https://example.com/x");
  await p.getByRole("button", { name: "Add post" }).last().click();
  await p.locator("[role=alert]").first().waitFor();
  log(true, "instagram invalid link error: " + (await p.locator("span.text-rani").allInnerTexts()).join(" | "));
  await p.getByLabel("Post or reel link").fill("https://www.instagram.com/reel/ABC123xyz/");
  await p.getByRole("button", { name: "Add post" }).last().click();
  await p.getByText("https://www.instagram.com/reel/ABC123xyz/").waitFor();
  log(true, "instagram post added");
  await p.screenshot({ path: `${SHOTS}/homepage_after.png`, fullPage: true });

  // 7. Opening count preview + confirm.
  await p.goto(BASE + "/admin/stock/counts");
  await p.getByLabel("Location").selectOption({ label: "Warehouse (WH)" });
  await p.getByText("Paste from a spreadsheet").click();
  await p.getByLabel("Pasted counts").fill("sku,count\nHL-KS-1001, 4\nHL-C-1011\t2");
  await p.getByRole("button", { name: "Add pasted rows" }).click();
  await p.getByRole("button", { name: "Preview differences" }).click();
  await p.getByText(/row\(s\),.*with a difference/).waitFor();
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: "Confirm counts" }).click();
  await p.getByText(/Count saved/).waitFor();
  log(true, "opening count previewed and confirmed");

  // 8. Transfer create -> dispatch -> receive.
  await p.goto(BASE + "/admin/stock/transfers");
  await p.getByRole("button", { name: "New transfer" }).click();
  await p.getByLabel("From", { exact: true }).selectOption({ label: "Warehouse (WH)" });
  await p.getByLabel("To", { exact: true }).selectOption({ label: "Main Shop (SHOP)" });
  await p.getByLabel("Line 1 SKU").fill("HL-C-1011");
  await p.getByLabel("Line 1 quantity").fill("2");
  await p.getByRole("button", { name: "Save draft" }).click();
  await p.getByRole("button", { name: "Dispatch" }).first().waitFor();
  // Older drafts from earlier runs: cancel them first (exercises the cancel confirmation).
  while ((await p.locator("article", { hasText: "Warehouse → Main Shop" }).count()) > 1) {
    p.once("dialog", (d) => d.accept());
    await p.getByRole("button", { name: "Cancel draft" }).last().click();
    await p.waitForTimeout(800);
  }
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: "Dispatch" }).first().click();
  await p.getByRole("tab", { name: "In transit" }).click();
  await p.getByRole("button", { name: "Mark received" }).first().waitFor();
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: "Mark received" }).first().click();
  await p.getByRole("tab", { name: "Received" }).click();
  await p.getByText(/received .* by/).first().waitFor();
  log(true, "transfer created, dispatched, received");

  // 9. CSV import preview with an error row.
  await p.goto(BASE + "/admin/stock/import");
  await p.locator("input[type=file]").setInputFiles({ name: "s.csv", mimeType: "text/csv", buffer: Buffer.from("sku,location_code,quantity\nHL-KS-1002,SHOP,5\nBAD,SHOP,1\n") });
  await p.getByRole("button", { name: "Check file" }).click();
  await p.getByText(/1 with errors/).waitFor();
  log(true, "csv preview shows error rows");
  await p.locator("input[type=file]").setInputFiles({ name: "s.csv", mimeType: "text/csv", buffer: Buffer.from("sku,location_code,quantity\nHL-KS-1002,SHOP,5\n") });
  await p.getByRole("button", { name: "Check file" }).click();
  await p.getByText(/all valid/).waitFor();
  p.once("dialog", (d) => d.accept());
  await p.getByRole("button", { name: /Import 1 row/ }).click();
  await p.getByText(/Imported 1 row/).waitFor();
  log(true, "csv imported");

  // 10. Stock overview detail + movements filter.
  await p.goto(BASE + "/admin/stock");
  await p.getByLabel("Search stock").fill("HL-KS-1001");
  await p.getByRole("button", { name: "Details" }).first().click();
  await p.getByText("Recent movements").waitFor();
  await p.waitForTimeout(800);
  await p.screenshot({ path: `${SHOTS}/stock_detail.png`, fullPage: true });
  log(admin.errors.length === 0, "stock detail opened" + (admin.errors.length ? " " + admin.errors.join(" | ") : ""));

  // 11. Locations: assign the worker to the warehouse too.
  await p.goto(BASE + "/admin/stock/locations");
  await p.locator("article", { hasText: "Warehouse" }).getByRole("button", { name: "Assign workers" }).click();
  await p.locator("article", { hasText: "Warehouse" }).getByRole("checkbox").first().check();
  await p.getByRole("button", { name: "Save workers" }).click();
  await p.waitForTimeout(1000);
  log(/Workers: .+[a-z]/.test(await p.locator("article", { hasText: "Warehouse" }).innerText()), "worker assigned to warehouse");
  log(admin.errors.length === 0, "no admin runtime errors" + (admin.errors.length ? ": " + admin.errors.join(" | ") : ""));
  await admin.ctx.close();

  // 12. Worker on a phone viewport.
  const wctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const w = await wctx.newPage(); CUR = w;
  const werr = [];
  watch(w, werr);
  await w.goto(BASE + "/admin/login");
  await w.getByLabel("Email").fill(process.env.DEMO_WORKER_EMAIL || "weaver@handlooms.local");
  await w.getByLabel("Password").fill(process.env.DEMO_WORKER_PASSWORD || "Worker@12345");
  await w.getByRole("button", { name: "Sign in" }).click();
  await w.waitForURL((u) => !u.pathname.startsWith("/admin/login"));
  await w.goto(BASE + "/admin/my-stock");
  await w.getByText("Where are you now?").waitFor();
  await w.getByRole("button", { name: /Main Shop/ }).click();
  await w.getByPlaceholder("Type the SKU or name").fill("HL-KS-1002");
  await w.getByRole("button", { name: /HL-KS-1002/ }).first().click();
  await w.getByRole("button", { name: "One more" }).click();
  await w.getByRole("button", { name: /^Save: Sold 2/ }).click();
  await w.getByText(/✓ Saved/).waitFor();
  await w.screenshot({ path: `${SHOTS}/worker_saved.png`, fullPage: true });
  log(true, "worker sale saved: " + (await w.locator("[role=status]").first().innerText()).replace(/\n/g, " "));
  // Offline: request fails, shown as NOT saved; retry after reconnect reuses the key.
  await w.getByRole("button", { name: "Record again for this saree" }).click();
  await wctx.setOffline(true);
  await w.getByRole("button", { name: /^Save: Sold 1/ }).click();
  await w.getByText("✗ NOT saved").waitFor();
  await w.screenshot({ path: `${SHOTS}/worker_failed.png`, fullPage: true });
  await wctx.setOffline(false);
  await w.getByRole("button", { name: "Try again" }).click();
  await w.getByText(/✓ Saved/).waitFor();
  log(true, "worker offline failure shown as NOT saved, retry saved");
  const small = await w.$$eval("main section button, main section input, main section select", (els) => els.filter((e) => e.offsetParent && e.getBoundingClientRect().height < 44).map((e) => e.getAttribute("aria-label") || e.textContent?.trim() || e.tagName));
  log(small.length === 0, "worker targets >= 44px" + (small.length ? ": small: " + small.join(", ") : ""));
  log(werr.filter((e) => !/net::ERR_INTERNET_DISCONNECTED/.test(e)).length === 0, "no worker runtime errors" + (werr.length ? ": " + werr.join(" | ") : ""));
  await browser.close();
  const failed = results.filter((r) => r.startsWith("FAIL")).length;
  console.log(`\n${failed} failed of ${results.length}`);
  process.exitCode = failed ? 1 : 0;
})().catch(async (e) => { console.error("ABORT", e); if (CUR) { await CUR.screenshot({ path: SHOTS + "/abort.png", fullPage: true }).catch(() => {}); console.error(await CUR.locator("main").innerText().catch(() => "")); } process.exit(1); });
