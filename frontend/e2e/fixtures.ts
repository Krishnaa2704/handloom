import { expect, test as base, type Page } from "@playwright/test";

type Problems = { console: string[]; csp: string[] };

/** Every test fails on console errors, uncaught exceptions or CSP violations unless it opts out. */
export const test = base.extend<{ problems: Problems; allowConsole: RegExp[] }>({
  allowConsole: [[], { option: true }],
  problems: [async ({ page, allowConsole }, use) => {
    const problems: Problems = { console: [], csp: [] };
    await page.addInitScript(() => {
      document.addEventListener("securitypolicyviolation", (e) => {
        console.error(`CSP violation: ${e.violatedDirective} ${e.blockedURI}`);
      });
    });
    page.on("console", (msg) => {
      if (msg.type() !== "error") return;
      const text = msg.text();
      if (allowConsole.some((re) => re.test(text))) return;
      (text.startsWith("CSP violation") || /Content Security Policy/i.test(text) ? problems.csp : problems.console).push(text);
    });
    page.on("pageerror", (err) => problems.console.push(`pageerror: ${err.message}`));
    await use(problems);
    expect(problems.csp, "CSP violations").toEqual([]);
    expect(problems.console, "console errors").toEqual([]);
  }, { auto: true }],
});

export { expect };

/** Fails if the page is wider than the viewport (horizontal scrolling). */
export async function expectNoHorizontalOverflow(page: Page) {
  const { scroll, client } = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth,
    client: document.documentElement.clientWidth,
  }));
  expect(scroll, `page is ${scroll}px wide in a ${client}px viewport`).toBeLessThanOrEqual(client);
}

/** First product in the catalogue (seeded data), via the public API through the Next.js proxy. */
export async function firstProducts(page: Page, count = 2, params = "") {
  const res = await page.request.get(`/api/products?page_size=${count}&sort=newest${params}`);
  expect(res.ok()).toBeTruthy();
  const data = (await res.json()) as { items: { id: number; slug: string; name: string; availability_state?: string }[] };
  expect(data.items.length, "the catalogue needs seeded, published sarees").toBeGreaterThanOrEqual(count);
  return data.items;
}
