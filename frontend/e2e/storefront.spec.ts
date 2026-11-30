import { expect, expectNoHorizontalOverflow, firstProducts, test } from "./fixtures";

type Ld = {
  "@type": string; name?: string; sku?: string; brand?: { name?: string };
  offers?: { priceCurrency?: string; price?: string; availability?: string };
  aggregateRating?: unknown; review?: unknown; itemListElement?: unknown[];
};

test.describe("home", () => {
  test("renders the showroom and What's new", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("region", { name: /Showroom/ })).toBeVisible();
    await expect(page.locator("#whats-new")).toBeVisible();
    // What's new lists real product cards linking to product pages.
    const section = page.locator("section", { has: page.locator("#whats-new") });
    await expect(section.locator('a[href^="/sarees/"]').first()).toBeVisible();
  });
});

test.describe("catalogue", () => {
  test("filter and sort update the URL and the results", async ({ page }) => {
    await page.goto("/sarees");
    const count = page.locator("section[aria-live] > div > p").first();
    await expect(count).toHaveText(/\d+ sarees?/);
    const total = Number((await count.innerText()).match(/\d+/)![0]);

    // Pick the first weave in the (desktop) filter panel.
    const box = page.getByRole("group", { name: "Weave" }).filter({ visible: true }).getByRole("checkbox").first();
    // The checkbox mirrors the URL, so it only turns checked once the router has navigated.
    await box.click();
    await expect(page).toHaveURL(/[?&]category=[a-z0-9-]+/);
    await expect(box).toBeChecked();
    await expect(count).not.toHaveText(`${total} sarees`);
    const filtered = Number((await count.innerText()).match(/\d+/)![0]);
    expect(filtered).toBeGreaterThan(0);
    expect(filtered).toBeLessThan(total);

    await page.getByLabel("Sort").selectOption("price_asc");
    await expect(page).toHaveURL(/sort=price_asc/);
    await expect(page).toHaveURL(/category=/);
    const prices = await page.locator("article p.flex > span.font-semibold").allInnerTexts();
    const values = prices.map((p) => Number(p.replace(/[^\d.]/g, "")));
    expect(values.length).toBe(filtered > 12 ? 12 : filtered);
    expect([...values].sort((a, b) => a - b)).toEqual(values);
  });

  test("search results are noindex and canonical drops tracking parameters", async ({ page }) => {
    await page.goto("/sarees?q=silk&utm_source=newsletter");
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", /noindex/);
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\/sarees$/);
    await page.goto("/sarees?utm_campaign=x&gclid=1");
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", /\/sarees$/);
    expect(await page.locator('meta[name="robots"][content*="noindex"]').count()).toBe(0);
  });
});

test.describe("product page", () => {
  test("shows availability, breadcrumb and valid JSON-LD", async ({ page }) => {
    const [p] = await firstProducts(page, 1);
    const res = await page.goto(`/sarees/${p.slug}`);
    expect(res?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1, name: p.name })).toBeVisible();
    await expect(page.getByTestId("availability")).toHaveText(/\S/);

    const crumbs = page.getByRole("navigation", { name: "Breadcrumb" });
    await expect(crumbs.getByRole("link", { name: "Home" })).toBeVisible();
    await expect(crumbs.locator('[aria-current="page"]')).toHaveText(p.name);

    const blocks = await page.locator('script[type="application/ld+json"]').allTextContents();
    const docs = blocks.map((b) => JSON.parse(b) as Ld);
    const product = docs.find((d) => d["@type"] === "Product")!;
    expect(product).toBeTruthy();
    expect(product.name).toBe(p.name);
    expect(product.sku).toBeTruthy();
    expect(product.brand?.name).toBeTruthy();
    expect(product.offers?.priceCurrency).toBe("INR");
    expect(Number(product.offers?.price)).toBeGreaterThan(0);
    expect(product.aggregateRating).toBeUndefined();
    expect(product.review).toBeUndefined();
    const expected: Record<string, string | undefined> = {
      available: "https://schema.org/InStock", limited: "https://schema.org/InStock",
      sold_out: "https://schema.org/OutOfStock", confirm: undefined,
    };
    if (p.availability_state) expect(product.offers?.availability).toBe(expected[p.availability_state]);
    const crumbsLd = docs.find((d) => d["@type"] === "BreadcrumbList")!;
    expect(crumbsLd.itemListElement).toHaveLength(3);

    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", new RegExp(`/sarees/${p.slug}$`));
    await expect(page.locator('meta[property="og:image"]').first()).toHaveAttribute("content", /\/api\/media\//);
  });

  test.describe(() => {
    // The browser logs the document's own 404 status as a console error; that is the point of the test.
    test.use({ allowConsole: [/status of 404/] });
    test("unknown saree returns 404 with the not-available page", async ({ page }) => {
      const res = await page.goto("/sarees/this-saree-does-not-exist-e2e");
      expect(res?.status()).toBe(404);
      await expect(page.getByRole("heading", { name: /no longer available/i })).toBeVisible();
      await expect(page.locator('meta[name="robots"][content*="noindex"]').first()).toBeAttached();
    });
  });
});

test.describe("enquiries", () => {
  test("product form enquiry shows an HL- reference", async ({ page }) => {
    const [p] = await firstProducts(page, 1);
    await page.goto(`/sarees/${p.slug}`);
    await page.getByRole("button", { name: "Enquire by email" }).click();
    await page.getByLabel("Your name").fill("E2E Smoke Test");
    await page.getByLabel("Email", { exact: true }).fill("e2e-smoke@example.com");
    await page.getByLabel("Message").fill("Automated smoke test, please ignore.");
    await page.getByRole("button", { name: "Send enquiry" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Enquiry sent" })).toContainText(/HL-[A-Z0-9-]+/);
  });

  test("wishlist: save from the catalogue and product page, then see both on /wishlist", async ({ page }) => {
    const [a, b] = await firstProducts(page, 2);
    await page.goto("/sarees?sort=newest");
    await page.getByRole("button", { name: `Save ${a.name} to wishlist` }).click();
    await expect(page.getByRole("button", { name: `Remove ${a.name} from wishlist` })).toBeVisible();

    await page.goto(`/sarees/${b.slug}`);
    await page.getByRole("button", { name: "Save to wishlist" }).click();
    await expect(page.getByRole("button", { name: "Saved to wishlist" })).toBeVisible();

    // Client-side navigation through the header link, then a full reload.
    await page.getByRole("link", { name: /Wishlist and enquiry basket, 2 saved/ }).click();
    await expect(page).toHaveURL(/\/wishlist$/);
    const list = page.locator("main ul").first();
    await expect(list.getByRole("link", { name: a.name })).toBeVisible();
    await expect(list.getByRole("link", { name: b.name })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("link", { name: a.name })).toBeVisible();
    await expect(page.getByRole("link", { name: b.name })).toBeVisible();
    await expect(page.locator('meta[name="robots"][content*="noindex"]').first()).toBeAttached();
  });

  test("wholesale basket with quantities sends one enquiry", async ({ page }) => {
    const [a, b] = await firstProducts(page, 2);
    await page.goto("/sarees?sort=newest");
    await page.getByRole("button", { name: `Save ${a.name} to wishlist` }).click();
    await page.getByRole("button", { name: `Save ${b.name} to wishlist` }).click();
    await page.goto("/wishlist");
    await page.getByText("Wholesale / bulk").click();

    await expect(page.getByRole("spinbutton", { name: "Quantity" })).toHaveCount(2);
    const row = (name: string) => page.locator("li", { has: page.getByRole("link", { name, exact: true }) });
    await row(a.name).getByRole("spinbutton", { name: "Quantity" }).fill("12");
    await row(b.name).getByRole("spinbutton", { name: "Quantity" }).fill("25");

    const posts: { items: { product_id: number; quantity: number }[]; enquiry_type: string }[] = [];
    page.on("request", (r) => {
      if (r.method() === "POST" && r.url().endsWith("/api/enquiries")) posts.push(r.postDataJSON());
    });
    await page.getByLabel("Your name").fill("E2E Wholesale Buyer");
    await page.getByLabel("Phone").fill("+91 98765 43210");
    await page.getByRole("button", { name: "Request wholesale quotation" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Enquiry sent" })).toContainText(/HL-/);

    expect(posts).toHaveLength(1);
    expect(posts[0].enquiry_type).toBe("wholesale");
    const byId = Object.fromEntries(posts[0].items.map((i) => [i.product_id, i.quantity]));
    expect(byId).toEqual({ [a.id]: 12, [b.id]: 25 });
  });
});

test.describe("crawlers", () => {
  test("robots.txt allows the shop, blocks private areas and points to the sitemap", async ({ request }) => {
    const res = await request.get("/robots.txt");
    expect(res.status()).toBe(200);
    const body = await res.text();
    expect(body).toMatch(/User-Agent: \*/i);
    for (const path of ["/admin", "/account", "/wishlist", "/api/"]) expect(body).toContain(`Disallow: ${path}`);
    expect(body).toContain("Allow: /api/media/");
    expect(body).toMatch(/Sitemap: https?:\/\/\S+\/sitemap\.xml/);
  });

  test("sitemap.xml lists pages, collections and published sarees", async ({ request, page }) => {
    const res = await request.get("/sitemap.xml");
    expect(res.status()).toBe(200);
    expect(res.headers()["content-type"]).toContain("xml");
    const xml = await res.text();
    expect(xml).toMatch(/^<\?xml/);
    expect(xml).toContain("<urlset");
    const locs = [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
    expect(locs.some((l) => /\/sarees$/.test(l))).toBeTruthy();
    expect(locs.some((l) => /\/collections\/[^/]+$/.test(l))).toBeTruthy();
    const [p] = await firstProducts(page, 1);
    expect(locs.some((l) => l.endsWith(`/sarees/${p.slug}`))).toBeTruthy();
    expect(xml).toContain("<lastmod>");
    expect(xml).toContain("<image:loc>");
    expect(locs.some((l) => /\/(admin|account|wishlist)/.test(l))).toBeFalsy();
  });
});

test.describe("mobile layout (393 px)", () => {
  test.use({ viewport: { width: 393, height: 852 }, isMobile: true, hasTouch: true });

  for (const path of ["/", "/sarees", "/wishlist", "/collections", "/contact"]) {
    test(`no horizontal overflow on ${path}`, async ({ page }) => {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await expectNoHorizontalOverflow(page);
    });
  }

  test("no horizontal overflow on a product page", async ({ page }) => {
    const [p] = await firstProducts(page, 1);
    await page.goto(`/sarees/${p.slug}`);
    await page.waitForLoadState("networkidle");
    await expectNoHorizontalOverflow(page);
  });
});
